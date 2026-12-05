"""Read public repository source/evidence only; do not import runtime Settings or run tests."""
import hashlib,json,re,subprocess
from pathlib import Path
reference=Path('/tmp/apexpos-phase11');out=Path(__file__).resolve().parent
head=subprocess.check_output(['git','rev-parse','HEAD'],cwd=reference,text=True).strip()
paths=[
 'docs/PHASE11-AUDIT-2026-11-18.md','docs/PHASE11-ACCEPTANCE-INVENTORY.md','docs/PHASE11-PURCHASING-CLOSEOUT.md','docs/PHASE11-PURCHASE-TERMS-CONTRACT.md','docs/PHASE11-PARTIAL-INVOICE-V2.md','docs/PHASE11-SPLIT-TENDER-POLICY.md','docs/PHASE11-SAVED-QUOTATION-PRICING.md','docs/PHASE11-COLLECTION-REFUND-CONTRACT.md',
 'backend/app/core/config.py','backend/app/sales/split.py','backend/app/sales/split_refunds.py','backend/app/sales/split_schema.py','backend/app/sales/collection_refunds.py','backend/app/sales/service.py','backend/app/accounting/planning.py','backend/app/workflows/purchase_terms.py','backend/app/workflows/supplier_ledger.py','backend/app/workflows/invoice_matching.py','backend/app/workflows/return_plans.py','backend/app/workflows/router.py','backend/app/business_operations/saved_pricing.py','backend/app/business_operations/quotations.py','backend/app/currencies/service.py','backend/app/currencies/schema.py','backend/app/dashboard/accounting.py','backend/app/dashboard/schema.py','backend/app/reports/schema.py','backend/app/reports/repository.py','backend/migrations/versions/p11ah_collection_refund_journal.py',
 'backoffice/src/pages/ReportsPage.tsx','backoffice/src/pages/StockWorkflowPanel.tsx','pos-web/src/App.tsx','ops/phase11/release_guard.py','ops/phase11/test_release_guard.py','artifacts/phase11-full-scope-20261129/requirements.json',
 'artifacts/phase11-purchasing-closeout-20261130/COMMANDS.md','artifacts/phase11-collection-atomic-20261129/COMMANDS.md','artifacts/phase11-quotation-acceptance-20261126/COMMANDS.md',
 'artifacts/phase11-programme-dispatch-20261204/CONTRACT.md','artifacts/phase11-programme-security-20261201/COMMANDS.md']
sources={path:(reference/path).read_text() for path in paths}
files={path:{'sha256':hashlib.sha256(text.encode()).hexdigest(),'bytes':len(text.encode())} for path,text in sources.items()}
def evidence(path,needle):
 text=sources[path];at=text.index(needle);return {'path':path,'line':text[:at].count('\n')+1,'excerpt':text.splitlines()[text[:at].count('\n')].strip()[:400]}
checks={}
for name in ['split_checkout_mode','collection_refund_mode','purchase_terms_mode','quotation_pricing_mode']:
 pattern=rf"{name}: Literal\['disabled','test'\] = 'disabled'";assert re.search(pattern,sources['backend/app/core/config.py']),name
 checks[name]={'configuration_values':['disabled','test'],'default':'disabled','production_supported_value_present':False,'evidence':evidence('backend/app/core/config.py',name+': Literal')}
checks['split_collected_excess_denied']=evidence('backend/app/accounting/planning.py','collected-credit payout needs reviewed collection allocations')
checks['C11_credit_original_only_API']=evidence('backend/app/sales/collection_refunds.py',"original.payment_method!='credit'")
checks['C11_credit_original_only_SQL']=evidence('backend/migrations/versions/p11ah_collection_refund_journal.py',"original.payment_method IS DISTINCT FROM 'credit'")
checks['cash_credit_only_split_DTO']=evidence('backend/app/sales/split_schema.py',"method:Literal['cash','credit']")
checks['saved_quote_exact_two_place_base']=evidence('backend/app/business_operations/saved_pricing.py',"result['minor_unit_places']!=2")
checks['base_configuration_permits_zero_or_one_places']=evidence('backend/app/currencies/service.py','if selected.decimal_places > 2:')
checks['dashboard_billed_basis']=evidence('backend/app/dashboard/accounting.py','s.total_amount AS net_sales')
checks['financial_report_explicit_tax_exclusive']=evidence('backend/app/reports/schema.py','net_sales_ex_tax:')
checks['quotation_sent_freezes_terms_without_delivery_proof']=evidence('backend/app/business_operations/quotations.py',"if data.action=='sent':")
checks['full_scope_gate']=evidence('ops/phase11/release_guard.py','def full_scope_acceptance(plan):')
checks['no_test_only_substitution']=evidence('ops/phase11/release_guard.py',"receipt.get('test_only_substitute') is False")
checks['exact_sale_refund_mutex']=evidence('backend/app/sales/service.py','await assert_source_refundable(self.repo.db, data.company_id, original_sale.id)')
inventory=json.loads(sources['artifacts/phase11-full-scope-20261129/requirements.json']);rows=[r for r in inventory['requirements'] if r['id'][0] in 'BC'];assert len(rows)==25 and len({r['id'] for r in rows})==25
assert subprocess.check_output(['git','rev-parse','HEAD'],cwd=reference,text=True).strip()==head,'Reference HEAD changed; recapture source before making claims'
(out/'source-evidence.json').write_text(json.dumps({'reference_worktree':str(reference),'reference_head':head,'reference_has_uncommitted_integration':True,'files':files,'static_findings':checks,'runtime_or_production_settings_imported':False,'production_database_or_configuration_inspected':False,'application_tests_or_builds_run':False,'provider_actions':False},indent=2)+'\n')
(out/'original-b-c-inventory-snapshot.json').write_text(json.dumps({'reference_head':head,'inventory_sha256':files['artifacts/phase11-full-scope-20261129/requirements.json']['sha256'],'requirements':rows,'statuses_are_existing_authoritative_classifications_not_new_acceptance':True},indent=2)+'\n')
print(json.dumps({'reference_head':head,'source_evidence_files':len(files),'original_B_C_rows':len(rows),'runtime_tests_run':0,'production_inspected':False}))
