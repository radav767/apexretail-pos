from fastapi import HTTPException
from sqlalchemy import text
from app.models import WorkflowCommand,WorkflowCancellation
from .core import WorkflowService,atomic
from . import schema
from .po_issue import POIssueInput,POIssueService
from app.sales.commands import fingerprint
from .supplier_ledger import EvidenceInput,InvoiceInput,CreditInput,ApplicationInput
from .return_plans import ReturnPlanInput
from .invoice_matching import InvoiceInputV2,ApplicationInputV2
from app.business_settings.pos_preferences import SaveSelling
from app.communications.document_schema import MailConsentInput,MailEnqueueInput,MailVersionInput,MailCancelInput
from app.accounting.foundation import MappingInput,PrepareInput
from .design_schema import DesignInput
from .presentation_schema import PresentationInput
from app.dispatch.schema import Create as DispatchCreate,Transition as DispatchTransition,Enable as DispatchEnable
from .media_monochrome import MonochromeInput
INPUTS={
 "media_monochrome":MonochromeInput,
 'po_issue':POIssueInput,
 'dispatch_policy':DispatchEnable,'dispatch_create':DispatchCreate,**{'dispatch_'+action:DispatchTransition for action in ('pick','pack','assign','dispatch','deliver','cancel')},
 'document_presentation':PresentationInput,
 'template_design_publish':DesignInput,
 'accounting_mapping':MappingInput,'accounting_intent':PrepareInput,
 'document_mail_consent':MailConsentInput,'document_mail_enqueue':MailEnqueueInput,'document_mail_revoke':MailVersionInput,'document_mail_cancel':MailCancelInput,
 'pos_selling_prefs':SaveSelling,
 'supplier_invoice_v2':InvoiceInputV2,'supplier_application_v2':ApplicationInputV2,
 'return_plan_create':ReturnPlanInput,'return_plan_review':schema.ReviewInput,'return_plan_approve':schema.VersionCommand,'return_plan_cancel':schema.ReviewInput,
 "supplier_evidence":EvidenceInput,"supplier_invoice":InvoiceInput,"supplier_credit":CreditInput,"supplier_application":ApplicationInput,
 "media_retention":schema.MediaRetentionInput,
 "media_upload":schema.MediaInput,
 "document_output":schema.OutputInput,
 "delivery_consent":schema.ConsentInput,"delivery_revoke":schema.VersionCommand,"delivery_enqueue":schema.DeliveryInput,"delivery_capture":schema.DeliveryAction,"delivery_cancel":schema.DeliveryAction,
 "supplier_create":schema.SupplierInput,"supplier_update":schema.SupplierUpdate,"po_create":schema.POInput,"po_edit":schema.PODraftUpdate,
 "po_approve":schema.VersionCommand,"po_cancel":schema.ReviewInput,"po_receive":schema.ReceiveInput,"supplier_return":schema.SupplierReturnInput,
 "count_create":schema.CountInput,"count_measure":schema.MeasureInput,"count_submit":schema.VersionCommand,"count_recount":schema.ReviewInput,
 "count_approve":schema.ReviewInput,"count_reject":schema.ReviewInput,"template_publish":schema.TemplateInput,"document_render":schema.DocumentInput}

class RecoveryService(WorkflowService):
    @atomic
    async def cancel_uncommitted(self,data):
        proof=await self.current_context(data.company_id)
        if data.original_kind=='dispatch_policy':self.authorize(data.company_id,'business_settings_manage',owner=True)
        elif data.original_kind.startswith('dispatch_'):self.authorize(data.company_id,'dispatch_manage')
        if data.original_kind=='template_design_publish':
            self.authorize(data.company_id,'business_settings_manage',owner=True)
        if data.original_kind in {'accounting_mapping','accounting_intent'}:
            self.authorize(data.company_id,'revenue_view',owner=True)
        if data.original_kind.startswith('document_mail_'):
            from app.communications.document_outbox import DocumentMailService
            await DocumentMailService(self.db,self.actor).authority(data.company_id)
        if data.original_kind=='pos_selling_prefs':
            self.authorize(data.company_id,'business_settings_manage',owner=True)
        try:
            if data.original_kind=='subscription_warning':
                from app.subscriptions.warnings import WarningPolicyInput,WarningService
                WarningService(self.db,self.actor).manager(data.company_id)
                original=WarningPolicyInput.model_validate(data.original_payload)
            elif data.original_kind in {'po_create','po_edit'} and data.original_payload.get('contract_version')=='purchase-terms-v2':
                from .purchase_terms import POInputV2,POEditV2
                original=(POEditV2 if data.original_kind=='po_edit' else POInputV2).model_validate(data.original_payload)
            else:original=INPUTS[data.original_kind].model_validate(data.original_payload)
        except (KeyError,ValueError):raise HTTPException(422,'Original workflow input requires review')
        if data.original_kind=='document_presentation':
            from .presentation_service import PresentationService
            await PresentationService(self.db,self.actor).authority(original)
        if data.original_kind=='po_issue':await POIssueService(self.db,self.actor).approval(data.company_id,original.po_id,original.approval_request_id)
        if original.company_id!=data.company_id or original.request_id!=data.request_id:raise HTTPException(409,'Original workflow identities differ')
        if not data.reason.strip():raise HTTPException(422,'Request cancellation reason is required')
        if data.original_kind.startswith('dispatch_'):
            from app.dispatch.recovery import authority as dispatch_recovery_authority
            await dispatch_recovery_authority(self,data,original)
        await self.db.execute(text('SELECT pg_advisory_xact_lock(hashtextextended(:key,0))'),{'key':'phase11-workflow:'+str(data.request_id)})
        if data.original_kind.startswith('document_mail_'):
            await DocumentMailService(self.db,self.actor).authority(data.company_id)
        if data.original_kind=='document_presentation':
            await PresentationService(self.db,self.actor).authority(original)
        current=await self.current_context(data.company_id)
        if current!=proof:raise HTTPException(403,'Workflow actor/register changed while waiting; retain the original request')
        if data.original_kind.startswith('dispatch_'):await dispatch_recovery_authority(self,data,original)
        if data.original_kind=='po_issue':await POIssueService(self.db,self.actor).approval(data.company_id,original.po_id,original.approval_request_id)
        key=(data.request_id,data.company_id,self.actor.actor_type,proof['actor_id'])
        cancelled=await self.db.get(WorkflowCancellation,key)
        if not cancelled:
            committed=await self.db.get(WorkflowCommand,data.request_id)
            if committed:
                if committed.company_id!=data.company_id or (committed.actor_type,committed.actor_id)!=(self.actor.actor_type,proof['actor_id']):raise HTTPException(403,'Original request belongs to another actor')
                if committed.kind!=data.original_kind or committed.payload_hash!=fingerprint(original) or data.record_id and committed.record_id!=data.record_id:raise HTTPException(409,'Original committed command differs; recover the original evidence')
                if committed.kind in {'accounting_mapping','accounting_intent'}:self.authorize(data.company_id,'revenue_view',owner=True)
                elif committed.kind=='pos_selling_prefs':self.authorize(data.company_id,'business_settings_manage',owner=True)
                elif committed.kind in {'supplier_create','supplier_update','po_create','po_edit','po_approve','po_cancel'}:self.authorize(data.company_id,owner=True)
                elif committed.kind in {'supplier_evidence','supplier_invoice','supplier_credit','supplier_application','supplier_invoice_v2','supplier_application_v2'}:self.authorize(data.company_id,owner=True);self.costs(data.company_id)
                elif committed.kind.startswith('return_plan_'):self.authorize(data.company_id,'inventory_adjust',owner=committed.kind=='return_plan_approve');self.costs(data.company_id)
                elif committed.kind=='po_receive':self.authorize(data.company_id,'inventory_receive');self.costs(data.company_id)
                elif committed.kind=='supplier_return':self.authorize(data.company_id,'inventory_adjust');self.costs(data.company_id)
                elif committed.kind.startswith('count_'):self.authorize(data.company_id,'inventory_count',owner=committed.kind in {'count_approve','count_reject'})
                elif committed.kind in {'template_publish','template_design_publish','media_upload','media_retention','media_monochrome'}:self.authorize(data.company_id,'business_settings_manage',owner=True)
                elif committed.kind=='document_presentation':
                    await PresentationService(self.db,self.actor).authority(original)
                elif committed.kind=='po_issue':await POIssueService(self.db,self.actor).approval(data.company_id,original.po_id,original.approval_request_id)
                elif committed.kind=='document_render':
                    self.document_authority(data.company_id,original.source_kind)
                elif committed.kind=='document_output':
                    record=await self.record(data.company_id,committed.record_id,'document_output');self.authorize_record(record)
                elif committed.kind.startswith('document_mail_'):
                    self.authorize(data.company_id,'business_settings_manage',owner=True)
                    record=await self.record(data.company_id,committed.record_id)
                    if record.kind=='delivery_mail_job':
                        from uuid import UUID
                        output=await self.record(data.company_id,UUID(record.payload['output_id']),'document_output');self.authorize_record(output)
                elif committed.kind.startswith('delivery_'):
                    record=await self.record(data.company_id,committed.record_id);self.authorize_record(record)
                if committed.kind=='dispatch_policy':self.authorize(data.company_id,'business_settings_manage',owner=True)
                elif committed.kind.startswith('dispatch_'):self.authorize(data.company_id,'dispatch_manage')
                if (committed.device_id,committed.assignment_revision)!=(proof['device_id'],proof['assignment_revision']):raise HTTPException(403,'Recover using the original authorized register assignment')
                record=await self.record(data.company_id,committed.record_id)
                if record.branch_id:await self.current_context(data.company_id,record.branch_id)
                return {'status':'committed','request_id':str(data.request_id),'company_id':str(data.company_id),'actor_id':str(proof['actor_id']),'result':committed.result}
            self.db.add(WorkflowCancellation(request_id=data.request_id,company_id=data.company_id,actor_type=self.actor.actor_type,actor_id=proof['actor_id'],reason=data.reason))
            current=await self.current_context(data.company_id)
            if current!=proof:raise HTTPException(403,'Workflow actor/register changed before cancellation; retain the original request')
            await self.db.commit()
        return {'status':'cancelled','request_id':str(data.request_id),'company_id':str(data.company_id),'actor_id':str(proof['actor_id'])}
