"""Read only the explicitly identified synthetic runtime-rehearsal tenant."""
import json
from decimal import Decimal
from pathlib import Path
import psycopg2

root=Path(__file__).resolve().parent
result=json.loads((root/'runtime-cutover-result.json').read_text())
state=json.loads(Path('/tmp/phase11-permissions-state.json').read_text())
assert result['synthetic_only'] and not result['production_changes']
assert state['synthetic_only'] and state['database']=='apexretail_phase7c_test_phase7e' and state['port']==55445
assert state['root'].startswith('/tmp/apex-phase11-permissions-pg-')
connection=psycopg2.connect(dbname=state['database'],user='postgres',host=state['root'],port=55445,options='-c default_transaction_read_only=on')
try:
    connection.set_session(readonly=True,isolation_level='REPEATABLE READ')
    with connection.cursor() as cursor:
        cursor.execute('SHOW transaction_read_only');assert cursor.fetchone()[0]=='on'
        cursor.execute('SELECT id,total_amount,amount_received,change_due FROM sales WHERE company_id=%s ORDER BY id',(result['company'],))
        sales=cursor.fetchall();assert {str(row[0]) for row in sales}==set(result['sales'])
        assert all(row[1:]==(Decimal('12.00'),Decimal('20.00'),Decimal('8.00')) for row in sales)
        cursor.execute('SELECT quantity FROM inventory_balances WHERE company_id=%s AND product_id=%s',(result['company'],result['product']))
        assert cursor.fetchone()[0]==98
        cursor.execute("SELECT count(*) FROM inventory_movements WHERE company_id=%s AND product_id=%s AND movement_type='sale'",(result['company'],result['product']))
        assert cursor.fetchone()[0]==2
        proof={'synthetic_only':True,'transaction_read_only':True,'sale_rows':2,'sale_stock_movements':2,'net_revenue':'24.00','received_cash':'40.00','change_cash':'16.00','net_cash':'24.00','remaining_stock':'98.000','exact_replays_created_no_extra_effects':True,'production_rows_read':False}
        (root/'runtime-persistence-result.json').write_text(json.dumps(proof,indent=2)+'\n');print(json.dumps(proof))
finally:
    connection.rollback();connection.close()
