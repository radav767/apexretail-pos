# E04/C10 print enqueue authority —16December2026 UTC

Observed defect, reproduced before application changes: canonical opaque authentication completed before `enqueue` waited for its station FOR UPDATE. A distinct session revoked that exact POS session during the verified wait; legacy cash enqueue still returned200 and committed one job. Actual holder1463252, reader1463253, writer1463255 and pg_blocking_pids evidence are retained in the failing baseline log. Stock99 remained owned only by the original sale. No printer transport or provider was invoked. The baseline pytest case **FAILS5.59s**; the driver exits0 only to classify that genuine observed failure, never as application acceptance.

The original agent proposal/fixture remains under `/tmp/apexpos-phase11-printer-enqueue-20261215`. Pre-execution inspection showed its inherited fixture did not define self.station_id. A separate16December directory creates one synthetic system receipt station and refreshes the expired session object before taking its UUID. Original handoff/source files are retained separately; the corrected source binding is not falsely presented as the original handoff. No application permission, hardware connection or database privilege was changed for the fixture.

Actual coordinator commands from `/tmp/apexpos-phase11-printer-enqueue-20261216`:

```sh
python3 qualify-baseline.py prepare
python3 qualify-baseline.py baseline
python3 qualify-fixed.py prepare
python3 qualify-fixed.py tests
python3 qualify-direct.py prepare
python3 qualify-direct.py tests
```

Each qualifier verifies the reviewed controls and exact running synthetic integrations55450/AW PostgreSQL14.25 Unix-only database, source/runtime hashes and zero competing fixture workers, then makes a fresh sealed backend copy. Generic environment inheritance, database start/stop/reset/restore/migration, production settings and privilege changes are excluded. Existing synthetic FILE runtime keys are reused without reading/printing their private contents. No real output occurs; tests enqueue metadata only. Source, failing logs, later result bindings and original data/SQL guards remain preserved.

Correction in `PrintingService`: capture current actor/register proof before the station wait; refresh after it and before cached-job return or new-job commit. Re-resolve actual custom-role permissions after the shared context refresh, preserving canonical authentication and its revocation policy. Repeat the original operation's permission checks against fresh policy. Reprint grants are consumed once as before; a cached job is recovered without consuming another grant or regenerating its payload. A grant-free new reprint must retain current permission at finalization. All failure exits roll back new job/audit/approval effects at the public service boundary. No DTO, request key, claim/ready/result protocol, original job body or printer configuration snapshot changed.

Five actual API cases **PASS8.52s**: independently blocked station waits with revocation, direct custom-role policy change and register revision change deny; permitted original and owner reprint retries preserve complete job values/counts; missing reprint approval denies; final precommit retirement rolls back job/audit. A separate direct-service-only case **PASS4.86s,5deselected** proves the service itself leaves no open transaction/new ORM state or job/audit effects after denial. The five passed API cases were not repeated for that direct-service check. The single consolidated six-case repository fixture contains the qualified final test source; historical source filenames/result hashes remain in the artifacts.

`INTEGRATION-SOURCE.json` binds module, fixture and preserved artifacts. The source tests run only on isolated synthetic data. This fixes the demonstrated enqueue boundary; it does not qualify physical/native/desktop printing, the immutable captured-receipt job-source adapter, the full affected manager/kitchen matrix, first-party App composition or production deployment. Those remain explicit acceptance work. The callback transport fix in0aa7267 and existing queue evidence remain intact.

Recovery constraint: UI/static rollback must retain this backend current-session/custom-role/register finalization check and the earlier revocation/queue/proof safeguards. Use compatible forward repair; do not restore older security behavior, data or credentials over newer sales/revocations. No production service/configuration/credential/provider/message/payment/APK action occurred; Super Admin remains closed.
