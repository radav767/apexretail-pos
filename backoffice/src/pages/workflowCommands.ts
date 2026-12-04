const root='/inventory/workflows';
// Retained legacy URLs remain valid; read-only reviews never become durable writes.
export function isWorkflowPath(path:string){
  return new RegExp('^'+root+'/(?:(suppliers|purchase-orders|counts|templates|documents|media|outputs)(/[0-9a-f-]{36}(/(approve|receive|returns|cancel|measure|submit|recount|reject))?)?|purchase-orders/v2|purchase-orders/[0-9a-f-]{36}/terms-v2|return-plans(/[0-9a-f-]{36}/(review|approve|cancel))?|supplier-matching/(invoices|applications)|supplier-ledger/(evidence|invoices|credits|applications)|retention/media|document-mail/(consents(/[0-9a-f-]{36}/revoke)?|outbox(/[0-9a-f-]{36}/cancel)?)|delivery/(consents|outbox)(/[0-9a-f-]{36}/(revoke|capture|cancel))?)$').test(path);
}
export function workflowReviewIdentity(path:string){
  if(!isWorkflowPath(path))throw Error('Unrecognized retained workflow path');
  const parts=path.slice(root.length+1).split('/'),[group,record,action]=parts;
  const original_kind=group==='document-mail'?(record==='consents'?(parts[3]==='revoke'?'document_mail_revoke':'document_mail_consent'):parts[3]==='cancel'?'document_mail_cancel':'document_mail_enqueue'):group==='supplier-matching'?(record==='invoices'?'supplier_invoice_v2':'supplier_application_v2'):group==='return-plans'?(action?'return_plan_'+action:'return_plan_create'):group==='supplier-ledger'?({evidence:'supplier_evidence',invoices:'supplier_invoice',credits:'supplier_credit',applications:'supplier_application'}[record]):group==='retention'?'media_retention':group==='delivery'?(record==='consents'?(parts[3]==='revoke'?'delivery_revoke':'delivery_consent'):parts[3]==='capture'?'delivery_capture':parts[3]==='cancel'?'delivery_cancel':'delivery_enqueue'):group==='suppliers'?(record?'supplier_update':'supplier_create'):group==='purchase-orders'?(record==='v2'?'po_create':action==='terms-v2'?'po_edit':action==='returns'?'supplier_return':action?'po_'+action:record?'po_edit':'po_create'):group==='counts'?(action?'count_'+action:'count_create'):group==='templates'?'template_publish':group==='media'?'media_upload':group==='outputs'?'document_output':'document_render';
  const record_id=group==='document-mail'?(parts[2]||null):group==='supplier-matching'||group==='supplier-ledger'||group==='retention'||record==='v2'?null:group==='delivery'?(parts[2]||null):(record||null);
  return {original_kind,record_id};
}
