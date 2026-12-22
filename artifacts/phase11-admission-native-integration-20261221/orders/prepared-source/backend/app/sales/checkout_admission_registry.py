"""Fixed server-owned ingress factories. No source/policy DTO or client callbacks.

Construct only in protected root application assembly. No router is registered
here. The policy provider is an internal service dependency, not request input.
"""
from dataclasses import dataclass, replace
from types import SimpleNamespace
from datetime import datetime, timezone
from fastapi import HTTPException
from sqlalchemy import select
from app.models import (CommerceOrder, CommerceOrderItem, CashierShift, CompanySetting,
                        ShiftCommandReceipt, OfflineSaleResolution, EmployeeRole, Sale, SaleCommandReceipt, Device)
from app.workflows.core import WorkflowService
from app.employees.service import EmployeeService
from app.printing.service import permit
from app.sales.commands import fingerprint
from app.sales.split_capture_proof import canonical, digest
from app.sales.checkout_admission_v2 import SourceDescriptor, QualifiedPolicy, admit
from app.business_operations.settlement_source import prepare_payment, source_facts
from .offline_source import lease_source, queue_payload_sha256


@dataclass(frozen=True)
class OrderRequest:
    service: object
    order_id: object
    data: object


@dataclass(frozen=True)
class OfflineRequest:
    sale: object
    manager_service: object = None
    resolution: object = None


@dataclass(frozen=True)
class LegacyRequest:
    original: object


@dataclass(frozen=True)
class CaptureRequest:
    original: object


class IngressRegistry:
    def __init__(self, protected_policy_provider):
        self._qualified = protected_policy_provider

    async def current_policy(self, db):
        policy = await self._qualified(db)
        if type(policy) is not QualifiedPolicy:
            raise HTTPException(503, 'Protected checkout policy is unavailable')
        return policy

    async def _authority(self, db, actor, native):
        proof = await WorkflowService(db, actor).current_context(native.company_id, native.branch_id)
        if actor.employee:
            if actor.employee.role_id:
                await db.execute(select(EmployeeRole).where(EmployeeRole.id == actor.employee.role_id,
                    EmployeeRole.company_id == actor.company_id).execution_options(populate_existing=True))
            actor.permissions = await EmployeeService.effective_permissions(actor.employee, db)
        return proof

    async def _command_scope(self, db, native, source):
        # Original nullable DTO fields stay untouched. These are only the
        # separately resolved receipt attribution, never current-manager scope.
        if native.branch_id is None:
            raise HTTPException(409, 'Original branch resolution requires review')
        revision = None
        if source.kind != 'offline-manager' and native.device_id is not None:
            values = (await db.execute(select(Device.assignment_revision).where(
                Device.id == native.device_id, Device.company_id == native.company_id,
                Device.branch_id == native.branch_id))).one_or_none()
            if values is None:
                raise HTTPException(409, 'Original resolved device requires review')
            revision = values[0]
        return replace(source, command_branch_id=native.branch_id,
            command_device_id=native.device_id, command_assignment_revision=revision)

    async def current_authority(self, db, actor, native):
        proof = await self._authority(db, actor, native)
        permit(actor, 'sales_process')
        return proof

    async def _order(self, request, *, final=False):
        service, data = request.service, request.data
        values = (await service.db.execute(select(*CommerceOrder.__table__.c).where(CommerceOrder.id == request.order_id,
            CommerceOrder.company_id == service.actor.company_id))).mappings().one_or_none()
        row = SimpleNamespace(**dict(values)) if values else None
        if not row:
            raise HTTPException(404, 'Order not found')
        await self.current_authority(service.db, service.actor, data.payment.model_copy(update={
            'company_id': row.company_id, 'branch_id': row.branch_id}))
        if service.actor.employee and (not service.actor.pos_session or service.actor.pos_session.device_id != row.device_id):
            raise HTTPException(403, 'Settle on the assigned register')
        if data.payment.company_id != row.company_id:
            raise HTTPException(403, 'Forbidden')
        permit(service.actor, 'orders_settle')
        own_sale_id = row.sale_id if final and row.status == 'settled' else None
        if final and row.status == 'settled' and row.sale_id is not None and row.version == data.version+1:
            from app.sales.commands import actor_identity
            if (row.settlement_actor_type, row.settlement_actor_id) != (service.actor.actor_type, actor_identity(service.actor, row.company_id)) or row.settlement_payload_hash != fingerprint(data):
                raise HTTPException(409, 'Actual original settlement transition differs')
            row.version = data.version
            row.status = 'open'
        elif row.status != 'open' or row.version != data.version:
            raise HTTPException(409, 'Order changed or requires original settlement recovery')
        if data.payment.client_created_at or data.payment.offline_shift_token:
            raise HTTPException(409, 'Order settlement is online-only')
        await service.require_write('wholesale' if row.kind == 'quotation' else 'hospitality' if row.kind == 'room_service' else 'restaurant')
        if row.kind == 'quotation':
            if data.charge_to_room:
                raise HTTPException(409, 'Quotation customer terms cannot become room charges')
            from app.business_operations.quotation_admission_source import require_accepted_snapshot
            await require_accepted_snapshot(service.db, row, data.payment, final=final, own_sale_id=own_sale_id)
        all_items = [SimpleNamespace(**dict(value)) for value in (await service.db.execute(
            select(*CommerceOrderItem.__table__.c).where(CommerceOrderItem.order_id == row.id)
            .order_by(CommerceOrderItem.id))).mappings().all()]
        items = [item for item in all_items if item.quantity > 0]
        if not items:
            raise HTTPException(400, 'Order is empty')
        if row.kind != 'quotation' and any(item.quantity != item.sent_quantity for item in all_items):
            raise HTTPException(409, 'Dispatch item changes before settlement')
        customer = row.customer_id
        if data.charge_to_room:
            permit(service.actor, 'hospitality_manage')
            if not row.guest_id or data.payment.payment_method != 'credit':
                raise HTTPException(409, 'Room charging requires an assigned guest and credit payment')
            # Proposal patches guest's default lock unchanged. This admission
            # read never takes the guest/domain lock; actual settle still does.
            customer = (await service.guest(row.guest_id, row.branch_id, _for_update=False)).customer_id
        native = prepare_payment(row, items, data, customer)
        if service.actor.actor_type == 'employee':
            native = native.model_copy(update={'employee_id': service.actor.employee.id})
        return native, await self._command_scope(service.db, native, SourceDescriptor(**source_facts(row, items, data, customer, service.actor)))

    async def order_replay(self, service, order_id, data):
        values = (await service.db.execute(select(*CommerceOrder.__table__.c).where(CommerceOrder.id == order_id,
            CommerceOrder.company_id == service.actor.company_id))).mappings().one_or_none()
        row = SimpleNamespace(**dict(values)) if values else None
        if not row or row.status != 'settled':
            return None
        authority = await self.current_authority(service.db, service.actor, data.payment.model_copy(update={
            'company_id': row.company_id, 'branch_id': row.branch_id}))
        if service.actor.employee and (not service.actor.pos_session or service.actor.pos_session.device_id != row.device_id):
            raise HTTPException(403, 'Original settlement register required')
        if data.payment.company_id != row.company_id or (row.settlement_actor_type, row.settlement_actor_id) != (authority['actor_type'], authority['actor_id']):
            raise HTTPException(403, 'Original settlement actor/company differs')
        if not row.settlement_payload_hash or row.settlement_payload_hash != fingerprint(data):
            raise HTTPException(409, 'Original settlement payload differs')
        return {'sale_id': row.sale_id, 'order': await service.order_out(row), 'already_settled': True}

    async def admit_order(self, service, order_id, data, *, attempt_id, predecessor_id=None):
        request = OrderRequest(service, order_id, data.model_copy(deep=True))
        native, _ = await self._order(request)
        async def derive(db, original):
            fresh, descriptor = await self._order(request)
            if fingerprint(fresh) != fingerprint(original):
                raise HTTPException(409, 'Original order native financial input changed')
            return descriptor
        return await admit(service.db, native, fingerprint(data), attempt_id=attempt_id, predecessor_id=predecessor_id, derive=derive,
            current=lambda db, original: self.current_authority(db, service.actor, original), qualified=self.current_policy)

    async def _offline(self, db, actor, request):
        sale = request.sale
        await self.current_authority(db, actor, sale)
        if request.manager_service:
            if request.manager_service.repo.db is not db or not request.manager_service._can_manage_shifts(actor):
                raise HTTPException(403, 'Current manager authority required')
            if request.resolution is None or request.resolution.action != 'post_to_original_shift':
                raise HTTPException(409, 'Quarantine retention is not a financial admission')
            if queue_payload_sha256(request.resolution.sale) != queue_payload_sha256(sale):
                raise HTTPException(409, 'Original manager resolution queue body differs')
            native, facts = await lease_source(db, sale, actor, manager=True)
            # Bind the actual existing resolution command, not only its sale.
            normalized = request.resolution.model_copy(update={'idempotency_key': request.resolution.idempotency_key.strip()})
            facts = {**facts, 'source_command_sha256': fingerprint(normalized), 'source_sha256': digest(canonical({
                'lease_source_sha256': facts['source_sha256'],
                'resolution_command_fingerprint': fingerprint(normalized)}))}
        elif sale.offline_shift_token:
            native, facts = await lease_source(db, sale, actor)
        else:
            # The existing unverified legacy form is accepted only where the
            # actual server shift cutoff does not require signed shift evidence.
            if sale.client_created_at is None or sale.shift_id is not None:
                raise HTTPException(409, 'Original unsigned queue shape requires review')
            setting_values = (await db.execute(select(*CompanySetting.__table__.c).where(
                CompanySetting.company_id == sale.company_id, CompanySetting.deleted.is_(False)))).mappings().one_or_none()
            settings = SimpleNamespace(**dict(setting_values)) if setting_values else None
            cutoff = settings.shift_required_from if settings else None
            if settings and settings.shift_enforcement_enabled and (cutoff is None or sale.client_created_at >= cutoff):
                raise HTTPException(409, 'Verified original shift evidence is required')
            if actor.actor_type != 'employee' or not actor.pos_session or sale.device_id != actor.pos_session.device_id:
                raise HTTPException(409, 'Unsigned legacy queue requires its current original POS register')
            native = sale.model_copy(update={'employee_id': actor.employee.id})
            projection = {'kind': 'legacy-unsigned-under-server-cutoff', 'shift_required_from': cutoff.isoformat() if cutoff else None,
                          'enforcement': bool(settings and settings.shift_enforcement_enabled),
                          'capture_time_evidence': 'client-declared; not verified capture time',
                          'native_fingerprint': fingerprint(native)}
            facts = {'kind': 'offline-auto', 'original_queue_sha256': fingerprint(sale),
                     'original_queue_payload_sha256': queue_payload_sha256(sale),
                     'source_id': sale.client_sale_id, 'version': 1,
                     'source_sha256': digest(canonical(projection)), 'native_fingerprint': fingerprint(native)}
        if native.branch_id is None or native.device_id is None:
            raise HTTPException(409, 'Retain original queue: historical register/branch evidence requires review')
        if request.manager_service and actor.actor_type == 'employee':
            # Existing SalesService materializes command_data this way while
            # retaining resolved_employee separately for historical sale attribution.
            native = native.model_copy(update={'employee_id': actor.employee.id})
        return native, await self._command_scope(db, native, SourceDescriptor(**facts))

    async def admit_offline(self, db, actor, sale, *, attempt_id, predecessor_id=None):
        return await self._admit_offline(db, actor, OfflineRequest(sale.model_copy(deep=True)), attempt_id=attempt_id, predecessor_id=predecessor_id)

    async def admit_manager(self, service, data, actor, *, attempt_id, predecessor_id=None):
        return await self._admit_offline(service.repo.db, actor,
            OfflineRequest(data.sale.model_copy(deep=True), service, data.model_copy(deep=True)), attempt_id=attempt_id, predecessor_id=predecessor_id)

    async def _admit_offline(self, db, actor, request, *, attempt_id, predecessor_id=None):
        native, _ = await self._offline(db, actor, request)
        async def derive(current_db, original):
            fresh, facts = await self._offline(current_db, actor, request)
            if fingerprint(fresh) != fingerprint(original):
                raise HTTPException(409, 'Original offline financial input changed')
            return facts
        declared = fingerprint(request.resolution.model_copy(update={'idempotency_key': request.resolution.idempotency_key.strip()})) if request.manager_service else fingerprint(request.sale)
        return await admit(db, native, declared, attempt_id=attempt_id, predecessor_id=predecessor_id, derive=derive,
            current=lambda current_db, original: self.current_authority(current_db, actor, original), qualified=self.current_policy)

    async def revalidate_binding(self, db, actor, native, source, original_request, final=False):
        if type(original_request) is LegacyRequest:
            if original_request.original.client_created_at is not None or original_request.original.offline_shift_token:
                prepared, facts = await self._offline(db, actor, OfflineRequest(original_request.original))
                if facts != source or fingerprint(prepared) != fingerprint(native):
                    raise HTTPException(409, 'Original queued financial source differs')
                return facts
            return await self.derive_native_source(db, actor, native)
        if type(original_request) is CaptureRequest:
            wrapper = original_request.original
            original = wrapper.original_v2.model_copy(deep=True)
            if actor.actor_type == 'employee':
                original.employee_id = actor.employee.id
            await self.current_authority(db, actor, native)
            if fingerprint(original) != fingerprint(native):
                raise HTTPException(409, 'Original complete capture financial input differs')
            return await self._command_scope(db, native, SourceDescriptor('split-capture', native.client_sale_id, 1,
                digest(canonical(wrapper)), fingerprint(native)))
        if type(original_request) is OrderRequest:
            if original_request.service.db is not db or original_request.service.actor is not actor:
                raise HTTPException(403, 'Original order service context differs')
            prepared, facts = await self._order(original_request, final=final)
        elif type(original_request) is OfflineRequest:
            prepared, facts = await self._offline(db, actor, original_request)
        else:
            raise HTTPException(409, 'Only a fixed prepared domain ingress can own this writer')
        if facts != source or fingerprint(prepared) != fingerprint(native):
            raise HTTPException(409, 'Original prepared source changed; retain original request')
        await self.current_authority(db, actor, native)
        return facts

    async def manager_replay(self, service, data, actor):
        await self._authority(service.repo.db, actor, data.sale)
        if not service._can_manage_shifts(actor):
            raise HTTPException(403, 'Current manager authority required')
        native, facts = await lease_source(service.repo.db, data.sale, actor, manager=True)
        source = SourceDescriptor(**facts)
        from app.inventory.command_policy import context, verify_row
        authority = await context(service.repo.db, actor, actor.company_id, native.branch_id)
        key = data.idempotency_key.strip()
        old = await service.repo.db.get(ShiftCommandReceipt, (actor.company_id, 'resolution', key), populate_existing=True)
        if old is None:
            return None
        verify_row(old, authority)
        if old.payload_hash != fingerprint(data.model_copy(update={'idempotency_key': key})) or old.shift_id != source.source_id:
            raise HTTPException(409, 'Original resolution command differs')
        row = await service.repo.db.get(OfflineSaleResolution, old.resolution_id, populate_existing=True)
        if not row or row.company_id != actor.company_id or row.client_sale_id != data.sale.client_sale_id or row.original_shift_id != old.shift_id:
            raise HTTPException(409, 'Original manager resolution linkage requires review')
        return service._resolution_view(row)

    async def validate_no_effect_source(self, db, actor, row, original_request):
        # Called only by the short retirement transaction under the native UUID
        # mutex, after actual committed/collision probes. Never financial auth.
        if type(original_request) is OrderRequest:
            request = original_request
            if request.service.db is not db or request.service.actor is not actor:
                raise HTTPException(403, 'Original order context differs')
            if request.order_id != row.source_id or request.data.version != row.source_version or fingerprint(request.data) != row.declared_financial_sha256:
                raise HTTPException(409, 'Original order request differs')
            values = (await db.execute(select(*CommerceOrder.__table__.c).where(
                CommerceOrder.id == row.source_id, CommerceOrder.company_id == row.company_id))).mappings().one_or_none()
            order = SimpleNamespace(**dict(values)) if values else None
            if not order or order.status not in {'open', 'cancelled'} or order.version < row.source_version:
                raise HTTPException(409, 'Original order requires committed source recovery')
            await self.current_authority(db, actor, request.data.payment.model_copy(update={
                'company_id': order.company_id, 'branch_id': order.branch_id}))
            items = [SimpleNamespace(**dict(value)) for value in (await db.execute(
                select(*CommerceOrderItem.__table__.c).where(CommerceOrderItem.order_id == order.id)
                .order_by(CommerceOrderItem.id))).mappings().all()]
            # Current state, not a reconstruction of an old source snapshot.
            current = digest(canonical({'id': str(order.id), 'version': order.version,
                'status': order.status, 'quotation_terms': order.quotation_terms,
                'items': [{'id': str(i.id), 'quantity': str(i.quantity), 'unit': i.unit,
                           'product': str(i.product_id), 'variant': str(i.variant_id) if i.variant_id else None}
                          for i in items]}))
            return {'source_id': str(order.id), 'source_kind': 'commerce-order',
                    'original_source_sha256': row.source_sha256,
                    'current_source_sha256': current, 'current_source_version': order.version}
        if type(original_request) is OfflineRequest and original_request.manager_service:
            normalized = original_request.resolution.model_copy(update={
                'idempotency_key': original_request.resolution.idempotency_key.strip()})
            if fingerprint(normalized) != row.declared_financial_sha256:
                raise HTTPException(409, 'Original manager review request differs')
            native, source = await self._offline(db, actor, original_request)
            if source.source_id != row.source_id or native.client_sale_id != row.client_sale_id:
                raise HTTPException(409, 'Original queue source differs')
            return {'source_id': str(source.source_id), 'source_kind': source.kind,
                    'original_source_sha256': row.source_sha256,
                    'current_source_sha256': source.source_sha256, 'current_source_version': source.version}
        raise HTTPException(409, 'Retain original queued request for qualified source review')

    async def validate_manager_transfer(self, db, actor, previous, native, original_request):
        # This is only the verified source side. Core owns the UUID mutex,
        # committed-evidence precedence, active-slot transaction and proof link.
        if type(original_request) is not OfflineRequest or original_request.manager_service is None:
            raise HTTPException(409, 'Original signed manager source is required')
        if previous.purpose != 'offline-auto' or previous.actor_type != 'employee':
            raise HTTPException(409, 'Only an original cashier offline attempt can transfer')
        sale = original_request.sale
        if not sale.offline_shift_token or sale.client_sale_id != previous.client_sale_id:
            raise HTTPException(409, 'Original signed queue identity differs')
        original_queue = fingerprint(sale)
        if not previous.original_queue_sha256 or previous.original_queue_sha256 != original_queue or previous.original_queue_payload_sha256 != queue_payload_sha256(sale):
            raise HTTPException(409, 'Original pre-attribution queue financial proof differs')
        prepared, source = await self._offline(db, actor, original_request)
        if source.kind != 'offline-manager' or source.source_id != previous.source_id or source.original_queue_sha256 != original_queue or source.original_queue_payload_sha256 != previous.original_queue_payload_sha256:
            raise HTTPException(409, 'Original signed shift source differs')
        original_employee = (await db.execute(select(CashierShift.employee_id).where(
            CashierShift.id == source.source_id, CashierShift.company_id == previous.company_id))).scalar_one_or_none()
        if original_employee != previous.actor_id or previous.company_id != actor.company_id:
            raise HTTPException(403, 'Original cashier/tenant source differs')
        if fingerprint(prepared) != fingerprint(native) or fingerprint(native) != source.native_fingerprint:
            raise HTTPException(409, 'Current manager native financial projection differs')
        # No original queue field, native UUID, timestamp or lease is modified.
        return source

    async def resolve_entry(self, db, actor, native, entry):
        # Server-constant kind is independent of the untrusted attempt reference.
        request = entry.original_request
        kinds = {LegacyRequest: 'legacy-online', CaptureRequest: 'split-capture',
                 OrderRequest: 'commerce-order', OfflineRequest: None}
        if type(request) not in kinds:
            raise HTTPException(409, 'A fixed original financial entry is required')
        expected = kinds[type(request)]
        if type(request) is OfflineRequest:
            expected = 'offline-manager' if request.manager_service else 'offline-auto'
        if type(request) is LegacyRequest and entry.kind == 'native-sale':
            if native.client_created_at is not None or native.offline_shift_token:
                prepared, source = await self._offline(db, actor, OfflineRequest(request.original.model_copy(deep=True)))
                if fingerprint(prepared) != fingerprint(native):
                    raise HTTPException(409, 'Original queue native projection differs')
                return source
            return await self.derive_native_source(db, actor, native)
        if entry.kind != expected:
            raise HTTPException(409, 'Original entry purpose differs')
        if type(request) is LegacyRequest:
            return await self.derive_native_source(db, actor, native)
        if type(request) is CaptureRequest:
            return await self.revalidate_binding(db, actor, native, None, request)
        if type(request) is OrderRequest:
            prepared, source = await self._order(request)
        else:
            prepared, source = await self._offline(db, actor, request)
        if fingerprint(prepared) != fingerprint(native):
            raise HTTPException(409, 'Original prepared native input differs')
        return source

    async def derive_terminal_source(self, db, actor, native, row):
        # Frozen descriptor is historical evidence only. No mutable source
        # re-pricing or newest-attempt selection, never a NEW-writer callback.
        await self.current_authority(db, actor, native)
        if fingerprint(native) != row.native_fingerprint:
            raise HTTPException(409, 'Original terminal financial projection differs')
        return SourceDescriptor(row.purpose, row.source_id, row.source_version,
            row.source_sha256, row.native_fingerprint, original_queue_sha256=row.original_queue_sha256,
            source_command_sha256=row.source_command_sha256, original_queue_payload_sha256=row.original_queue_payload_sha256,
            command_branch_id=row.command_branch_id, command_device_id=row.command_device_id,
            command_assignment_revision=row.command_assignment_revision)

    async def validate_terminal_source(self, db, actor, row, proof):
        if proof.get('status') != 'committed' or proof.get('client_sale_id') != str(row.client_sale_id):
            raise HTTPException(409, 'Exact committed native proof is required')
        sale_id = proof.get('sale_id')
        if row.purpose == 'commerce-order':
            values = (await db.execute(select(*CommerceOrder.__table__.c).where(
                CommerceOrder.id == row.source_id, CommerceOrder.company_id == row.company_id))).mappings().one_or_none()
            order = SimpleNamespace(**dict(values)) if values else None
            if not order or order.id != row.client_sale_id or order.status != 'settled' or str(order.sale_id) != sale_id or order.version != row.source_version+1 or order.settlement_payload_hash != row.declared_financial_sha256 or (order.settlement_actor_type, order.settlement_actor_id) != (row.actor_type, row.actor_id):
                raise HTTPException(409, 'Original settled order journal differs')
        elif row.purpose == 'offline-manager':
            values = (await db.execute(select(*OfflineSaleResolution.__table__.c).where(
                OfflineSaleResolution.company_id == row.company_id,
                OfflineSaleResolution.client_sale_id == row.client_sale_id))).mappings().one_or_none()
            resolution = SimpleNamespace(**dict(values)) if values else None
            if not resolution or str(resolution.sale_id) != sale_id or resolution.original_shift_id != row.source_id or resolution.action != 'post_to_original_shift' or resolution.payload_sha256 != row.original_queue_payload_sha256:
                raise HTTPException(409, 'Original manager resolution journal differs')
            resolver = resolution.resolved_by_user_id if row.actor_type == 'user' else resolution.resolved_by_employee_id
            command = (await db.execute(select(*ShiftCommandReceipt.__table__.c).where(
                ShiftCommandReceipt.company_id == row.company_id, ShiftCommandReceipt.kind == 'resolution',
                ShiftCommandReceipt.resolution_id == resolution.id))).mappings().one_or_none()
            if resolver != row.actor_id or command is None or command['payload_hash'] != row.declared_financial_sha256 or command['shift_id'] != row.source_id or (command['actor_type'], command['actor_id']) != (row.actor_type, row.actor_id):
                raise HTTPException(409, 'Original manager command proof differs')
        elif row.purpose == 'offline-auto':
            values = (await db.execute(select(Sale.shift_id).where(Sale.company_id == row.company_id,
                Sale.client_sale_id == row.client_sale_id))).scalar_one_or_none()
            if values is not None and values != row.source_id:
                raise HTTPException(409, 'Original posted queue shift differs')
        elif row.purpose == 'split-capture':
            from app.models.split_capture import SplitCaptureOrigin
            origin = await db.get(SplitCaptureOrigin, row.client_sale_id)
            if not origin or origin.outcome != 'captured' or str(origin.sale_id) != sale_id or origin.wrapper_sha256 != row.source_sha256 or origin.native_fingerprint != row.native_fingerprint:
                raise HTTPException(409, 'Original captured wrapper journal differs')
        elif row.purpose != 'legacy-online':
            raise HTTPException(409, 'Unknown original source purpose')

    async def derive_native_source(self, db, actor, native):
        from .split_schema import SplitSaleCreate
        authority = await self.current_authority(db, actor, native)
        if isinstance(native, SplitSaleCreate) or native.client_created_at is not None or native.offline_shift_token:
            raise HTTPException(409, 'Prepared original capture/offline ingress is required')
        if actor.actor_type != 'employee' or not actor.pos_session or native.device_id != authority['device_id'] or native.assignment_revision != authority['assignment_revision'] or native.client_sale_id is None:
            raise HTTPException(403, 'Current original POS actor/register is required')
        value = fingerprint(native)
        return await self._command_scope(db, native, SourceDescriptor('legacy-online', native.client_sale_id, 1,
            digest(canonical({'kind': 'legacy-online', 'native_fingerprint': value})), value))


_installed = None

def _assemble_once(protected_policy_provider):
    """Root-owned startup composition only; never a route or request dependency."""
    global _installed
    if _installed is not None:
        raise RuntimeError('Checkout registry already assembled')
    _installed = IngressRegistry(protected_policy_provider)

def _registry():
    if _installed is None:
        raise HTTPException(503, 'Protected checkout registry is unavailable')
    return _installed

async def current_policy(db):
    return await _registry().current_policy(db)

async def current_authority(db, actor, native):
    return await _registry().current_authority(db, actor, native)

async def derive_native_source(db, actor, native):
    return await _registry().derive_native_source(db, actor, native)

async def revalidate_binding(db, actor, native, source, original_request, final=False):
    return await _registry().revalidate_binding(db, actor, native, source, original_request, final=final)

async def validate_no_effect_source(db, actor, row, original_request):
    return await _registry().validate_no_effect_source(db, actor, row, original_request)

async def validate_manager_transfer(db, actor, previous, native, original_request):
    return await _registry().validate_manager_transfer(db, actor, previous, native, original_request)

async def resolve_entry(db, actor, native, entry):
    return await _registry().resolve_entry(db, actor, native, entry)

async def derive_terminal_source(db, actor, native, row):
    return await _registry().derive_terminal_source(db, actor, native, row)

async def validate_terminal_source(db, actor, row, proof):
    return await _registry().validate_terminal_source(db, actor, row, proof)
