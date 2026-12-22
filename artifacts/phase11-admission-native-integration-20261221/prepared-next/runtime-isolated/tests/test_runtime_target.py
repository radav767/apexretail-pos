import unittest
from runtime_target import validate_target,verify_activation_environment,ISOLATED,PRODUCTION
class TargetTests(unittest.TestCase):
    def setUp(self):
        self.connection=dict(database='apexretail_phase7c_test_runtime_ba',port='55450',socket_directory='/tmp/apex-phase11-private/socket')
        self.observed=dict(database_name=self.connection['database'],port='55450',socket_directory=self.connection['socket_directory'],schema_head='p11ba_checkout_protocol',client_address=None)
    def check(self,observed=None,connection=None,environment=ISOLATED,host=None):
        return validate_target(observed or self.observed,connection or self.connection,environment,'p11ba_checkout_protocol',host or self.connection['socket_directory'])
    def test_actual_isolated_connection(self):self.assertIn(b'isolated-production-qualification',self.check())
    def test_isolated_cannot_target_production_database_port_or_socket(self):
        for field,value in [('database','apexretail_pos'),('port','5432'),('socket_directory','/var/run/postgresql')]:
            c={**self.connection,field:value};o={**self.observed,{'database':'database_name'}.get(field,field):value}
            with self.subTest(field=field):
                with self.assertRaises(ValueError):self.check(o,c,host=c['socket_directory'])
    def test_tcp_host_server_mismatch_schema_and_unprotected_environment_deny(self):
        for o,c,e,host in [({**self.observed,'client_address':'127.0.0.1'},self.connection,ISOLATED,None),(self.observed,self.connection,ISOLATED,'localhost'),({**self.observed,'schema_head':'old'},self.connection,ISOLATED,None),(self.observed,self.connection,'test',None),(self.observed,self.connection,PRODUCTION,None)]:
            with self.assertRaises(ValueError):self.check(o,c,e,host)
    def test_production_remains_exact(self):
        c=dict(database='apexretail_pos',port='5432',socket_directory='/var/run/postgresql')
        o=dict(database_name=c['database'],port='5432',socket_directory=c['socket_directory'],schema_head='p11ba_checkout_protocol',client_address=None)
        self.assertIn(b'production',self.check(o,c,PRODUCTION,host=c['socket_directory']))
    def test_activation_synthetic_flag_is_exact_boolean_and_environment_bound(self):
        for environment,synthetic in [(ISOLATED,True),(PRODUCTION,False)]:
            verify_activation_environment(dict(database_name='target',synthetic=synthetic),environment,'target')
            for flag in [not synthetic,int(synthetic),None]:
                with self.assertRaises(ValueError):verify_activation_environment(dict(database_name='target',synthetic=flag),environment,'target')
if __name__=='__main__':unittest.main()
