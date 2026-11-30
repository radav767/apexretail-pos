import assert from "node:assert/strict";
import test from "node:test";
import {
  clearAuthenticationPreservingDeviceIdentity,
  getOrCreateDeviceKey,
  getPinLoginDeviceIdentity,
  rememberDeviceIdentity,
  type DeviceIdentityStorage,
} from "../src/deviceIdentity.ts";

class MemoryStorage implements DeviceIdentityStorage {
  constructor(private values = new Map<string, string>()) {}
  get length() { return this.values.size; }
  key(index: number) { return [...this.values.keys()][index] ?? null; }
  getItem(key: string) { return this.values.get(key) ?? null; }
  setItem(key: string, value: string) { this.values.set(key, value); }
  removeItem(key: string) { this.values.delete(key); }
  clear() { this.values.clear(); }
}

function preparedDevice(storage = new MemoryStorage()) {
  const key = getOrCreateDeviceKey("company-a", storage);
  rememberDeviceIdentity("company-a", key, "terminal-a", storage);
  storage.setItem("employee_token", "session-a");
  storage.setItem("employee_id", "cashier-a");
  return { storage, key };
}

test("same-device reload, Back navigation, restart, and in-place upgrade retain identity", () => {
  const { storage, key } = preparedDevice();
  for (const lifecycle of ["reload", "back", "restart", "upgrade"]) {
    assert.equal(getOrCreateDeviceKey("company-a", storage), key, lifecycle);
    assert.equal(getPinLoginDeviceIdentity("company-a", storage).device_id, "terminal-a");
  }
});

test("repeated login and a second tab reuse the device and current session", () => {
  const sharedValues = new Map<string, string>();
  const firstTab = new MemoryStorage(sharedValues);
  const secondTab = new MemoryStorage(sharedValues);
  const { key } = preparedDevice(firstTab);
  assert.deepEqual(getPinLoginDeviceIdentity("company-a", firstTab), {
    device_id: "terminal-a", device_key: key, session_token: "session-a",
  });
  assert.deepEqual(
    getPinLoginDeviceIdentity("company-a", secondTab),
    getPinLoginDeviceIdentity("company-a", firstTab),
  );
});

test("expired authentication and offline recovery do not replace device identity", () => {
  const { storage, key } = preparedDevice();
  storage.removeItem("employee_token");
  storage.removeItem("employee_id");
  const recovered = getPinLoginDeviceIdentity("company-a", storage);
  assert.equal(recovered.device_key, key);
  assert.equal(recovered.device_id, "terminal-a");
  assert.equal(recovered.session_token, undefined);
});

test("full logout removes authentication but preserves the terminal identity", () => {
  const { storage, key } = preparedDevice();
  storage.setItem("token", "owner-token");
  storage.setItem("shop_id", "shop-a");
  storage.setItem("branch_id", "branch-a");
  storage.setItem("branch_name", "Main Branch");
  clearAuthenticationPreservingDeviceIdentity(storage);
  assert.equal(storage.getItem("token"), null);
  assert.equal(storage.getItem("employee_token"), null);
  assert.equal(storage.getItem("device_key"), key);
  assert.equal(storage.getItem("device_id"), "terminal-a");
  assert.equal(storage.getItem("shop_id"), "shop-a");
  assert.equal(storage.getItem("branch_id"), "branch-a");
  assert.equal(storage.getItem("branch_name"), "Main Branch");
});

test("a genuinely different browser gets a different identity", () => {
  const first = preparedDevice();
  const secondStorage = new MemoryStorage();
  const secondKey = getOrCreateDeviceKey("company-a", secondStorage);
  assert.notEqual(secondKey, first.key);
  assert.equal(getPinLoginDeviceIdentity("company-a", secondStorage).device_id, undefined);
});

test("approved takeover atomically persists the returned terminal binding", () => {
  const { storage, key: formerKey } = preparedDevice();
  const approvedDeviceKey = "approved-new-device-key";

  // This mirrors the successful PIN response handler: the server-returned
  // terminal and identity replace the prior binding together.
  rememberDeviceIdentity(
    "company-a", approvedDeviceKey, "terminal-b", storage,
  );
  storage.setItem("employee_token", "renewed-session");

  assert.deepEqual(getPinLoginDeviceIdentity("company-a", storage), {
    device_id: "terminal-b",
    device_key: approvedDeviceKey,
    session_token: "renewed-session",
  });
  assert.notEqual(storage.getItem("device_key"), formerKey);

  clearAuthenticationPreservingDeviceIdentity(storage);
  assert.equal(getOrCreateDeviceKey("company-a", storage), approvedDeviceKey);
  assert.equal(storage.getItem("device_id"), "terminal-b");
});

test("switching tenants rotates identity instead of crossing tenant ownership", () => {
  const { storage, key } = preparedDevice();
  const nextKey = getOrCreateDeviceKey("company-b", storage);
  assert.notEqual(nextKey, key);
  assert.equal(storage.getItem("device_id"), null);
  assert.equal(storage.getItem("device_company_id"), "company-b");
});

test("logout retains exact original transaction/queue evidence while dropping every credential/cache", () => {
  const {storage}=preparedDevice();
  const retained=['apexpos_refund_command_v1:c:s','apexpos_collection_refund_v1:c:s','apexretail_unpaid_order_outbox_v1:c:e:d','apexretail_batch_command_v1:c:e','apexretail_return_inspection_v1:c:e','apexretail_tip_record_v1:c:e','apexretail_open_order_request_v1:c:d:e','apexretail_transfer_confirmation_v1:c:e','apexretail_checkout_customer_v1:c:e','apexretail_receipt_archive_v1','apexretail_print_intents_v1'];
  for(const key of retained)storage.setItem(key,'{ unconfirmed original bytes and signed transaction proof }');
  for(const key of ['token','employee_token','employee_id','company_id','apexpos_offline_cashiers_v1','apexpos_entitlement_snapshot_v1','unknown_cached_credential'])storage.setItem(key,'synthetic-credential-must-go');
  storage.setItem('device_assignment_revision','7');
  clearAuthenticationPreservingDeviceIdentity(storage);
  for(const key of retained)assert.equal(storage.getItem(key),'{ unconfirmed original bytes and signed transaction proof }',key);
  for(const key of ['token','employee_token','employee_id','company_id','apexpos_offline_cashiers_v1','apexpos_entitlement_snapshot_v1','unknown_cached_credential'])assert.equal(storage.getItem(key),null,key);
  assert.equal(storage.getItem('device_assignment_revision'),'7');
});
