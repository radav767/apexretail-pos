"""Privilege-boundary, framing, pinning and cleanup checks; no DB/provider access."""
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import patch, MagicMock

sys.path.insert(0,str(Path(__file__).parent))
import owner_worker
from release_guard import OwnerSession, owner_migration, GateError


class Connection:
    def __init__(self, values):
        self.values=iter(values);self.closed=0;self.rollbacks=0;self.queries=[]
    def set_session(self, **values): self.session=values
    def cursor(self): return self
    def __enter__(self): return self
    def __exit__(self,*_): pass
    def execute(self,sql): self.queries.append(sql)
    def fetchone(self): return next(self.values)
    def rollback(self): self.rollbacks+=1
    def close(self): self.closed+=1


class OwnerWorkerTests(unittest.TestCase):
    target={'scope':'rehearsal','database':'apex_phase11_release_fixture','socket':'/tmp/apex-phase11-release-pg-fixture','port':55443}
    def test_fixed_scope_rejects_arbitrary_connection_or_sql_authority(self):
        self.assertEqual(owner_worker.connection_scope(self.target)['port'],55443)
        self.assertEqual(owner_worker.connection_scope({'scope':'production','database':'apexretail_pos','socket':'/var/run/postgresql','port':5432})['database'],'apexretail_pos')
        for change in [{'database':'apexretail_pos'},{'socket':'/var/run/postgresql'},{'port':5432},{'sql':'DROP DATABASE anything'},{'user':'root'},{'socket':'/tmp/apex-phase11-release-pg-fixture/../live'}]:
            with self.subTest(change=change),self.assertRaises(owner_worker.OwnerError):owner_worker.connection_scope({**self.target,**change})
    def test_owner_os_identity_required_before_any_db_connection(self):
        with patch.object(owner_worker.pwd,'getpwuid',return_value=SimpleNamespace(pw_name='root')),patch.object(owner_worker.psycopg2,'connect') as connect:
            with self.assertRaisesRegex(owner_worker.OwnerError,'OS identity'):owner_worker.main()
            connect.assert_not_called()
    def test_readonly_owner_identity_and_mutex_are_checked(self):
        conn=Connection([('on',),(self.target['database'],'postgres'),('postgres',),('postgres',),(0,),(True,)])
        with patch.object(owner_worker.psycopg2,'connect',return_value=conn) as connect:
            self.assertIs(owner_worker.initialize(self.target),conn)
            self.assertTrue(conn.session['readonly']);self.assertIn('default_transaction_read_only=on',connect.call_args.kwargs['options'])
            self.assertEqual(connect.call_args.kwargs['user'],'postgres')
            self.assertTrue(all(q.startswith(('SHOW ','SELECT ')) for q in conn.queries))
        conn=Connection([('on',),(self.target['database'],'postgres'),('unexpected',)])
        with patch.object(owner_worker.psycopg2,'connect',return_value=conn),self.assertRaises(owner_worker.OwnerError):owner_worker.initialize(self.target)
        self.assertEqual(conn.closed,1);self.assertEqual(conn.rollbacks,1)
    def test_eof_releases_connection_and_each_capture_ends_read_transaction(self):
        conn=Connection([]);input=io.BytesIO(b''.join(json.dumps(value).encode()+b'\n' for value in [
            {'operation':'start','connection':self.target},{'operation':'capture','columns':{'sales':['id']}}]))
        output=io.BytesIO();stdio=lambda value:SimpleNamespace(buffer=value)
        with patch.object(owner_worker.pwd,'getpwuid',return_value=SimpleNamespace(pw_name='postgres')),patch.object(owner_worker,'initialize',return_value=conn),patch.object(owner_worker,'capture',return_value={'safe_hash':'a'*64}) as capture,patch.object(owner_worker.sys,'stdin',stdio(input)),patch.object(owner_worker.sys,'stdout',stdio(output)):
            self.assertEqual(owner_worker.main(),0)
        self.assertEqual(capture.call_count,2);self.assertEqual(conn.rollbacks,3);self.assertEqual(conn.closed,1)
        self.assertEqual(len(output.getvalue().splitlines()),2)
    def test_unknown_operation_cannot_become_arbitrary_owner_sql(self):
        conn=Connection([]);input=io.BytesIO(json.dumps({'operation':'start','connection':self.target}).encode()+b'\n'+b'{"operation":"sql","query":"DROP TABLE sales"}\n')
        with patch.object(owner_worker.pwd,'getpwuid',return_value=SimpleNamespace(pw_name='postgres')),patch.object(owner_worker,'initialize',return_value=conn),patch.object(owner_worker,'capture',return_value={}),patch.object(owner_worker.sys,'stdin',SimpleNamespace(buffer=input)),patch.object(owner_worker.sys,'stdout',SimpleNamespace(buffer=io.BytesIO())),self.assertRaises(owner_worker.OwnerError):owner_worker.main()
        self.assertEqual(conn.closed,1);self.assertEqual(conn.queries,[])
    def test_private_parent_protocol_rejects_errors_and_multiple_frames(self):
        for reply,valid in [(b'{"snapshot":{"tables":{}}}\n',True),(b'{"error":"Owner identity mismatch"}\n',False),(b'{}\n{}\n',False),(b'{}',False)]:
            with self.subTest(reply=reply):
                session=OwnerSession({},False,Path('/tmp'))
                code='import sys;sys.stdin.buffer.readline();sys.stdout.buffer.write('+repr(reply)+');sys.stdout.buffer.flush()'
                session.process=subprocess.Popen([sys.executable,'-c',code],stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,start_new_session=True,env={'PATH':'/usr/bin:/bin','HOME':'/tmp'})
                try:
                    if valid:self.assertIn('snapshot',session.request({'operation':'start'}))
                    else:
                        with self.assertRaises(GateError):session.request({'operation':'start'})
                finally:session.__exit__()
                self.assertIsNotNone(session.process.poll())
    def test_migration_timeout_stops_owned_group_and_never_runs_as_root(self):
        process=MagicMock();process.pid=123456;process.poll.return_value=None;process.wait.side_effect=[subprocess.TimeoutExpired('synthetic',1),0]
        with patch('release_guard.subprocess.Popen',return_value=process) as popen,patch('release_guard.os.killpg') as kill:
            with self.assertRaises(subprocess.TimeoutExpired):owner_migration({'python':'/reviewed/python','_target_revision':'reviewed_revision'},Path('/reviewed/payload'),{'APP_ENV':'test'},io.StringIO(),1)
        command=popen.call_args.args[0];self.assertEqual(command[:4],['/usr/sbin/runuser','-u','postgres','--']);self.assertIn('/usr/bin/env',command);self.assertTrue(popen.call_args.kwargs['start_new_session']);kill.assert_called_once()


if __name__=='__main__':unittest.main()
