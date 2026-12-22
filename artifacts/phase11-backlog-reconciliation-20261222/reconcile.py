"""Mirror the authoritative original requirements; do not create acceptance claims."""
from pathlib import Path
import json,re,hashlib,collections
repo=Path(__file__).resolve().parents[2];out=Path(__file__).resolve().parent
inventory=repo/'artifacts/phase11-full-scope-20261129/requirements.json';requirements=json.loads(inventory.read_text())['requirements']
page=repo/'docs/PHASE11-PROGRAMME-BACKLOG.md';text=page.read_text();heading='## Frozen requirement ledger'
assert heading in text,'This script reconciles the historical ledger exactly once; later edits use the authoritative current ledger.'
prefix,old=text.split(heading,1);original={}
for line in old.splitlines():
 parts=[p.strip() for p in line.split('|')]
 if len(parts)==7 and re.fullmatch('[A-M][0-9]{2}',parts[1]):original[parts[1]]={'area':parts[2],'criterion':parts[3],'status':parts[4],'remaining':parts[5]}
assert len(original)==len(requirements)==93
frozen=repo/'artifacts/phase11-programme-20261130/frozen-backlog.json'
report={'source_inventory':str(inventory.relative_to(repo)),'source_inventory_sha256':hashlib.sha256(inventory.read_bytes()).hexdigest(),'preserved_frozen_backlog_sha256':hashlib.sha256(frozen.read_bytes()).hexdigest(),'original_requirement_count':93,'acceptance_counts':dict(collections.Counter(row['status'] for row in requirements)),'updated_rows':[],'scope':'Documentation-only reconciliation; no acceptance promotions, feature reimplementation or restricted execution.'}
lines=['## Current requirement ledger — reconciled 22 December 2026','','The original frozen assignment remains preserved in `artifacts/phase11-programme-20261130/frozen-backlog.json` and Git history. This current ledger mirrors the authoritative inventory status, original completion criterion and exact remaining work. Evidence IDs refer to the inventory; implemented/unaccepted is not missing code. All93original IDs and area assignments are retained.','','| ID | Programme area | Original completion criterion | Current status | Existing evidence | Exact remaining work/acceptance |','|---|---|---|---|---|---|']
for row in requirements:
 id=row['id'];before=original[id];refs=list(dict.fromkeys(re.findall(r'\bE[0-9]{2}\b',row['evidence'])))
 lines.append(f"| {id} | {before['area']} | {row['completion_criterion']} | {row['status']} | {', '.join(refs) if refs else 'See authoritative inventory'} | {row['remaining']} |")
 if before['status']!=row['status'] or before['remaining']!=row['remaining'] or before['criterion']!=row['completion_criterion']:report['updated_rows'].append({'id':id,'old_status':before['status'],'current_status':row['status'],'old_remaining':before['remaining'],'current_remaining':row['remaining']})
prefix=prefix.replace('The frozen assignment table below retains its original starting statuses;','The current requirement ledger below is reconciled with the authoritative inventory; the original frozen assignment remains historical in frozen-backlog.json;')
prefix=prefix.replace('Separate Git worktrees/branches start from the frozen baseline.', 'The isolated area worktrees/branches were created from the frozen baseline. Current ordinary continuation uses only the explicitly approved /tmp/apexpos-phase11 checkout; all divergent area worktrees are preserved, with no blind tip merges or ownership reassignment.')
page.write_text(prefix+'\n'.join(lines)+'\n')
(out/'result.json').write_text(json.dumps(report,indent=2)+'\n')
print('Reconciled',len(report['updated_rows']),'stale rows against93original requirements; acceptance counts unchanged:',report['acceptance_counts'])
