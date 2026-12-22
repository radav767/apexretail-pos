"""Targeted ordinary application evidence; never promotes acceptance statuses."""
from pathlib import Path
import json,sys
batch=sys.argv[1]
updates={
 'catalogue':('E61','catalogue.md','Existing management selector adopted by unit-conversion and barcode-label forms; Chromium/Firefox synthetic pagination/search/keyboard/filter/preview acceptance.',{
  'D01':('Unit and barcode management forms now reuse existing bounded management selector (E61).','Remaining required operational/management form and realistic-scale acceptance; existing composite/component semantics stay separate and recipes disabled.'),
  'D03':('E61 extends explicit management state/branch/search selection to units and barcode labels, retaining selected IDs across filters.','Complete remaining dedicated management/business-position semantics and final operational acceptance; no recipe/component enablement.') }),
 'display':('E62','display.md','Customer-display unchanged-heartbeat rendering, accessible status/line values and narrow reflow; Chromium/Firefox synthetic component acceptance.',{
  'D09':('E62 view suppresses unchanged-heartbeat DOM updates and resets sequence per token; two-browser cart/total/clear behavior.','Assembled real POS shell and actual display/device acceptance; isolated view checks are not installed or hardware acceptance.'),
  'D11':('E62 atomic accessible cart status, named quantities/amounts and two-browser 320px long-name reflow; unchanged heartbeat produces no DOM mutations.','Full keyboard/focus/native AT/installed browser/device acceptance across required customization surfaces; bounded component reflow is not full accessibility acceptance.') }),
 'documents':('E63','documents-navigation.md','Existing-output picker, read-only workflow bookmarks and retained-request context; separate refund source, mail validation/history and existing WhatsApp share path exercised in two browsers.',{
  'D04':('E63 actual synthetic two-browser settings ten-section/bookmark/existing units-link checks.','Complete every existing option/leaf/permission and required mixed-screen behavior across final integrated configuration.'),
  'D05':('E63 workflow record bookmarks restore saved outputs on reload/back; retained exact request body is unchanged and navigation issues GETs only.','Full report/page/role/pending-recovery/back-forward matrix in the integrated installed candidate; no complete report-navigation claim from isolated workflow/settings checks.'),
  'I01':('E63 existing saved-output history is selectable again after reload, with paginated document_output discovery.','Full recipient/UI/layout release acceptance and configured original delivery reuse; synthetic PDF selection is not renderer/output acceptance.'),
  'I02':('E63 first-party saved-output selection, browser-valid recipient input, existing recipient permission and original-output enqueue controls exercised with synthetic adapter.','Chosen protected provider/worker commissioning and authorized recipient delivery, plus integrated current-candidate/operator acceptance; fixture callbacks send no email.'),
  'I03':('E63 existing first-party original-PDF preparation/permission/manual WhatsApp compose path exercised in Chromium/Firefox; no new provider integration.','Actual supported OS/WhatsApp handoff and explicitly approved recipient/application acceptance with the installed assembled candidate; intent does not confirm delivery.'),
  'I04':('E63 existing mail events endpoint exposed as read-only per-job attempt/state/reason history; uncertain jobs offer no linked resend in synthetic browser checks.','Configured first-party and genuine provider outcomes/recipient acceptance; inherited consent/retry/revocation behavior still requires final integrated acceptance.'),
  'L01':('E63 invoice copy retains original sale source; credit-note UI now has a separately labelled committed-refund ID and uses the existing purpose endpoint.','Complete remaining originally required source purposes and final configured/operator/immutable-output acceptance; component callback checks do not establish backend document generation.') })
}
evidence,report,summary,rows=updates[batch]
md=Path('docs/PHASE11-ACCEPTANCE-INVENTORY.md')
s=md.read_text();entry=f'- **{evidence}:** [Ordinary application batch](../artifacts/phase11-ordinary-application-20261222/{report}). {summary} No deployment or full-scope acceptance.\n\n'
assert f'**{evidence}:**' not in s
s=s.replace('## Single checklist',entry+'## Single checklist',1)
lines=s.splitlines()
for id,(add,remaining) in rows.items():
 matches=[i for i,line in enumerate(lines) if line.startswith('| '+id+' |')];assert len(matches)==1,id
 i=matches[0];parts=lines[i].split('|');assert len(parts)==9,(id,len(parts));parts[4]=parts[4].rstrip()+'; '+add+' ';parts[5]=' '+remaining+' ';lines[i]='|'.join(parts)
md.write_text('\n'.join(lines)+'\n')
p=Path('artifacts/phase11-full-scope-20261129/requirements.json');doc=json.loads(p.read_text());found=set()
for row in doc['requirements']:
 if row['id'] in rows:
  add,remaining=rows[row['id']];row['evidence']+='; '+add;row['remaining']=remaining;found.add(row['id'])
assert found==set(rows)
p.write_text(json.dumps(doc,indent=2,ensure_ascii=False)+'\n')
print(batch,': updated matching Markdown and JSON evidence; statuses preserved')
