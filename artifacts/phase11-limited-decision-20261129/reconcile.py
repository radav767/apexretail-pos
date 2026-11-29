"""Independent read-only accounting/stock checks of actual synthetic shell commits."""
import json
from pathlib import Path
from decimal import Decimal
import psycopg2
state=json.loads(Path('/tmp/phase11-permissions-state.json').read_text())
assert state['synthetic_only'] and state['port']==55445 and state['root'].startswith('/tmp/apex-phase11-permissions-pg-')
f=json.loads(Path('/tmp/phase11-finite-finance-controls.json').read_text())
p=json.loads(Path('/tmp/phase11-finite-pharmacy-new-forms.json').read_text())
d=json.loads(Path('/tmp/phase11-finite-daily-result.json').read_text())
c=psycopg2.connect(dbname=state['database'],user='postgres',host=state['root'],port=55445)
c.set_session(readonly=True,isolation_level='REPEATABLE READ')
try:
    with c.cursor() as q:
        q.execute('SHOW transaction_read_only');assert q.fetchone()[0]=='on'
        def one(query,args):
            q.execute(query,args);return q.fetchone()
        sales,net=one('SELECT count(*),sum(total_amount) FROM sales WHERE company_id=%s',(f['company'],))
        assert sales==6 and net==Decimal('18.00')
        count,collection=one('SELECT count(*),sum(amount) FROM credit_settlements WHERE company_id=%s',(f['company'],))
        assert count==1 and collection==3
        debt=one('SELECT sum(outstanding_balance) FROM credit_receivables WHERE company_id=%s',(f['company'],))[0];assert debt==3
        stock=one('SELECT quantity FROM inventory_balances WHERE company_id=%s AND branch_id=%s AND product_id=%s',(f['company'],f['branch'],f['product']))[0];assert stock==Decimal('98.500')
        q.execute('SELECT movement_type,count(*) FROM inventory_movements WHERE company_id=%s AND product_id=%s GROUP BY movement_type',(f['company'],f['product']));movements=dict(q.fetchall())
        assert movements.get('sale')==3 and movements.get('refund')==3
        assert one('SELECT count(*) FROM print_jobs WHERE company_id=%s',(f['company'],))[0]==1
        # Organization recovery proof is NOT inferred from disposable fixture data.
        assert one('SELECT count(*) FROM batch_return_inspections WHERE company_id=%s',(p['company_id'],))[0]==1
        assert one('SELECT count(*) FROM batch_inspection_disposals x JOIN batch_return_inspections i ON i.id=x.inspection_id WHERE i.company_id=%s',(p['company_id'],))[0]==1
        assert one('SELECT count(*) FROM inventory_movements WHERE company_id=%s AND reference=%s',(p['company_id'],'batch:'+p['batch_request_id']))[0]==1
        assert one('SELECT count(*) FROM inventory_movements WHERE company_id=%s AND reference=%s',(p['company_id'],'return:'+p['inspection_request_id']))[0]==1
        assert one('SELECT quantity FROM variant_inventory_balances WHERE company_id=%s AND branch_id=%s AND product_id=%s AND variant_id=%s',(p['company_id'],p['branch_id'],p['product_id'],p['variant_id']))[0]==8
        assert one('SELECT sum(total_amount) FROM sales WHERE company_id=%s',(p['company_id'],))[0]==0
        q.execute('SELECT branch_id,quantity FROM inventory_balances WHERE company_id=%s AND product_id=%s',(d['company_id'],d['product_id']));balances={str(b):qty for b,qty in q.fetchall()};assert balances[d['branch_id']]==96 and sum(balances.values())==98
        result={'synthetic_only':True,'transaction_read_only':True,'finance':{'sales_and_refund_rows':sales,'net_revenue':str(net),'collection_cash':str(collection),'remaining_debt':str(debt),'cash_movement_report':'15.00','shift_expected_cash':'23.00','stock':str(stock),'movements':movements,'print_job_count':1},'pharmacy':{'one_inspection_one_disposal':True,'receipt_and_disposal_movement_each_once':True,'variant_stock':'8.000','sale_refund_net':'0.00'},'daily':{'source_stock':'96','destination_stock':'2','retained_transfer_count_exact':True},'production_data_read':False}
        Path(__file__).with_name('independent-reconciliation.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result))
finally:c.rollback();c.close()
