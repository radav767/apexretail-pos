"""Prepared pure source-permission tests; not opaque-session/DB acceptance."""
import unittest
from types import SimpleNamespace as N
from fastapi import HTTPException
from app.sales.checkout_terminal_permissions import require_terminal_permission

class TerminalCurrentPermissionTests(unittest.TestCase):
    def actor(self, **permissions):
        return N(actor_type='employee', role='cashier', permissions=permissions)

    def test_original_manager_losing_manage_permission_cannot_recover_or_ack(self):
        actor = self.actor(shifts_manage=True, sales_process=True)
        require_terminal_permission(actor, 'offline-manager')
        actor.permissions = {'sales_process': True}
        with self.assertRaises(HTTPException) as denied:
            require_terminal_permission(actor, 'offline-manager')
        self.assertEqual(denied.exception.status_code, 403)

    def test_existing_dual_permission_manager_policy_preserved(self):
        actor = self.actor(approve_restricted_actions=True, shifts_close=True)
        require_terminal_permission(actor, 'offline-manager')
        actor.permissions = {'shifts_close': True}
        with self.assertRaises(HTTPException):
            require_terminal_permission(actor, 'offline-manager')

    def test_existing_manager_role_policy_preserved(self):
        actor = self.actor()
        actor.role = 'manager'
        require_terminal_permission(actor, 'offline-manager')
        actor.role = 'cashier'
        with self.assertRaises(HTTPException):
            require_terminal_permission(actor, 'offline-manager')

    def test_order_and_quotation_replay_keep_existing_settle_permission(self):
        actor = self.actor(orders_settle=True, sales_process=True)
        require_terminal_permission(actor, 'commerce-order')
        actor.permissions = {'sales_process': True, 'quotations_manage': True, 'orders_manage': True}
        with self.assertRaises(HTTPException):
            require_terminal_permission(actor, 'commerce-order')

    def test_owner_recovery_has_no_mode_or_expiry_dependency(self):
        owner = N(actor_type='user', role='owner', permissions={})
        require_terminal_permission(owner, 'offline-manager')
        require_terminal_permission(owner, 'commerce-order')

    def test_other_terminal_sources_do_not_inherit_new_management_permissions(self):
        actor = self.actor(sales_process=True)
        for purpose in ('legacy-online', 'offline-auto', 'split-capture'):
            require_terminal_permission(actor, purpose)
        with self.assertRaises(HTTPException):
            require_terminal_permission(actor, 'invented-purpose')
