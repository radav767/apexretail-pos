"""Pure publisher validation/rollback tests. No database acceptance claimed."""
import importlib.util
from pathlib import Path
import unittest
spec=importlib.util.spec_from_file_location('publication',Path(__file__).parents[1]/'ops/phase11/checkout_protocol_publication.py')
s=importlib.util.module_from_spec(spec);spec.loader.exec_module(s)

class Cursor:
    def __init__(self,owner):self.owner=owner
    def __enter__(self):return self
    def __exit__(self,*args):pass
    def execute(self,sql,args=None):self.owner.calls.append((sql,args))
    def fetchone(self):return self.owner.rows.pop(0)
class Connection:
    def __init__(self,rows):self.rows=list(rows);self.calls=[];self.commits=0;self.rollbacks=0;self.sessions=[]
    def rollback(self):self.rollbacks+=1
    def commit(self):self.commits+=1
    def cursor(self):return Cursor(self)
    def set_session(self,**kw):self.sessions.append(kw)

class PublicationTests(unittest.TestCase):
    def setUp(self):
        self.value={n:'a'*64 for n in s.COLUMNS}
        self.value.update(generation=1,previous_sha256=None,database_name='apexretail_phase7c_test_protocol',synthetic=True,protocol='admission-required-v2',source_commit='b'*40,schema_head='p11ba_checkout_protocol')
    def test_predecessor_types_and_boolean_generation_fail_with_bounded_error(self):
        for field,value in [('previous_sha256',123),('previous_sha256',False),('generation',True),('synthetic',1)]:
            with self.subTest(field=field,value=value):
                with self.assertRaises(ValueError):s.record({**self.value,field:value})
    def test_target_or_write_fence_failure_never_inserts_and_restores_readonly(self):
        for rows in [[('other','postgres',self.value['schema_head'])],[(self.value['database_name'],'postgres',self.value['schema_head']),(False,True,0)],[(self.value['database_name'],'postgres',self.value['schema_head']),(True,True,1)]]:
            c=Connection(rows)
            with self.assertRaises(ValueError):s.publish(c,self.value)
            self.assertEqual(c.commits,0);self.assertEqual(c.rollbacks,2)
            self.assertFalse(any(sql.startswith('INSERT') for sql,_ in c.calls))
            self.assertEqual(c.sessions[-1],dict(readonly=True,isolation_level='REPEATABLE READ'))
    def test_synthetic_target_cannot_publish_to_production(self):
        value={**self.value,'database_name':'apexretail_pos'}
        c=Connection([('apexretail_pos','postgres',value['schema_head']),(True,True,0)])
        with self.assertRaises(ValueError):s.publish(c,value)
        self.assertEqual(c.commits,0)
    def test_fixed_parameterized_insert_and_exact_record(self):
        c=Connection([(self.value['database_name'],'postgres',self.value['schema_head']),(True,True,0)])
        result=s.publish(c,self.value)
        sql,args=c.calls[-1]
        self.assertTrue(sql.startswith('INSERT INTO public.pos_checkout_protocol_activations ('))
        self.assertNotIn(self.value['database_name'],sql)
        self.assertEqual(result['record_sha256'],s.record(self.value)['record_sha256'])
        self.assertEqual(c.commits,1)

if __name__=='__main__':unittest.main()
