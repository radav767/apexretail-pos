# Preserve the original split wrapper

The prior review override bypassed SplitRepository.begin_command, unintentionally skipping its test-mode gate, stable tender-leg locks and tender-identity conflict check. Earlier bounded passes did not exercise that wrapper and are not full review acceptance.

This revised candidate places a protected `_begin_native_command` hook beneath SalesRepository.begin_command. The base still stages command actor and original command, then the ordinary hook always calls financial commands.begin. Exact ReviewRepository overrides only this inner hook to call the exact nonpersisting commands.begin_review. SplitRepository.begin_command remains byte-identical, so both review and actual split writers retain its original replay-first/mode/tender mutex/collision sequence.

No auth/replay/fence/subscription logic copied or weakened. Exact ReviewDB write/flush/commit restrictions unchanged. No mode, public flag or client selector grants bypass. Real repositories and SQL/outer commit safeguards remain financial writers.

Five focused tests prepared against the actual shared wrapper cover ordered tender locks and probe, existing-leg collision, default-disabled mode, committed replay early return and financial native dispatch. Only lower shared command entry is mocked; actual SplitRepository and ReviewRepository inheritance executes. These are unexecuted unit tests, not accounting/API acceptance. Root must execute affected actual capture/finance acceptance. No DB or Git operation by this agent.

Full repository candidate includes already prepared writer hooks; apply the delta patch to the coordinator's corresponding candidate, not directly to an older checkout. Original proposal/failures/passes are preserved.
