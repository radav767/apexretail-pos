# Exact nonpersisting review entry

Observed defect: new admission writer check reads protected policy using raw SQL and demands a slot from stock-neutral split review. The unchanged exact ReviewDB correctly rejects that query, exposing the accidental financial-entry reuse.

Candidate adds `commands.begin_review` accepting only exact internal ReviewDB (not duck types/subclasses), and ReviewRepository selects it internally. Both financial and review commands share the same `_begin` auth, session refresh, native UUID mutex, legitimate replay, AV/AY fences, subscription and feature logic. Only the writer admission check is omitted for the nonpersisting entry. Public `begin` always requests that check; no client DTO, application mode, setting or HTTP flag can select the projection path.

ReviewDB stays byte-identical: business add/flush/commit remain rejected, SELECT-only facade/lock allowlist unchanged, cloned product/stock/lot calculation retained. Actual writer repository and outer commit checks plus mandatory SQL posting guard remain unchanged. Calling nonpersisting entry with a real session denies before shared processing.

`review-only.patch` is a delta against commands.py AFTER the prepared writer-hook check was applied, and current main ReviewRepository; full candidate files included. Four prepared focused tests cover exact facade boundary, public writer admission, shared processing dispatch and unchanged facade write/query denial. Syntax/hash checks only here; root must run them and actual changed review/native/API flow. No DB/Git operation executed by this agent.
