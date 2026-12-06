"""Fail-closed owner workflow tests; no production connections."""
import copy,hashlib,json,os,sys,tempfile,unittest
from pathlib import Path
from datetime import datetime,timezone,timedelta
sys.path.insert(0,str(Path(__file__).parent))
from release_guard import check_clearance,GateError,load,protected,payload,recovery,full_scope_acceptance
from snapshot import compare,PreservationError

class ReleaseGuardTests(unittest.TestCase):
 def setUp(self):
  self.now=datetime(2026,11,28,tzinfo=timezone.utc)
  self.plan={'commit':'1'*40,'database':'apex_phase11_release_fixture','manifest_sha256':'2'*64}
  self.clearance={**self.plan,'expires_at':(self.now+timedelta(minutes=10)).isoformat(),'sales_paused':True,'open_shifts':1,'queue_policy':'retain-and-replay-original-context-v1','device_queue_inventory_sha256':'3'*64,'revocations_must_survive':True,'synthetic':True}
 def test_valid_synthetic_is_not_production_authority(self):
  check_clearance(self.plan,self.clearance,False,self.now)
  with self.assertRaises(GateError):check_clearance(self.plan,self.clearance,True,self.now)
 def test_expiry_bindings_and_queue_revocation_fences(self):
  changes=[('expires_at',(self.now-timedelta(seconds=1)).isoformat()),('expires_at',(self.now+timedelta(minutes=16)).isoformat()),('commit','9'*40),('manifest_sha256','8'*64),('sales_paused',False),('open_shifts',True),('open_shifts',-1),('queue_policy','clear-storage'),('device_queue_inventory_sha256',''),('revocations_must_survive',False)]
  for field,value in changes:
   with self.subTest(field=field,value=value),self.assertRaises(GateError):check_clearance(self.plan,{**self.clearance,field:value},False,self.now)
 def test_private_hash_and_symlink_checks(self):
  with tempfile.TemporaryDirectory(prefix='phase11-guard-negative-') as name:
   p=Path(name)/'proof.json';p.write_text('{}');p.chmod(0o600)
   self.assertEqual(load(p,hashlib.sha256(p.read_bytes()).hexdigest()),{})
   with self.assertRaises(GateError):load(p,'0'*64)
   link=Path(name)/'linked';link.symlink_to(p)
   with self.assertRaises(GateError):load(link)
   p.chmod(0o644)
   with self.assertRaises(GateError):load(p)
 def test_hidden_nested_manifest_and_linked_directory_are_rejected(self):
  import release_guard
  with tempfile.TemporaryDirectory(prefix='phase11-payload-negative-') as name:
   root=Path(name);binary=root/'python';binary.write_text('synthetic executable')
   manifest=root/'PAYLOAD.sha256';manifest.write_text(hashlib.sha256(binary.read_bytes()).hexdigest()+'  python\n')
   plan={'payload':name,'manifest_sha256':hashlib.sha256(manifest.read_bytes()).hexdigest()}
   for key,path in [('runner',Path(release_guard.__file__)),('snapshot',Path(release_guard.__file__).with_name('snapshot.py')),('owner_worker',Path(release_guard.__file__).with_name('owner_worker.py')),('python',binary)]:plan[key]=str(path);plan[key+'_sha256']=hashlib.sha256(path.read_bytes()).hexdigest()
   self.assertEqual(payload(plan),root)
   (root/'nested').mkdir();extra=root/'nested/PAYLOAD.sha256';extra.write_text('unlisted')
   with self.assertRaises(GateError):payload(plan)
   extra.unlink();link=root/'linked-dir';link.symlink_to(root/'nested',target_is_directory=True)
   with self.assertRaises(GateError):payload(plan)
 def test_snapshot_rejects_data_revocation_queue_or_guard_loss(self):
  original={'tables':{'sales':'sale-hash','sessions':'revocation-hash','queue':'original-queue'},'numeric_controls':{'stock':98},'ownership':{},'open_shifts':1,'shift_enforcement':0,'app_role':{'connect':False,'schema_create':False},'triggers':[['table','immutable','guard']],'functions':{'immutable()':'original-body-hash'}}
  compare(original,copy.deepcopy(original))
  for field in original:
   changed=copy.deepcopy(original);changed[field]=[] if field=='triggers' else {} if field=='functions' else 'changed'
   with self.subTest(field=field),self.assertRaises(PreservationError):compare(original,changed)
 def test_explicit_one_vps_recovery_preserves_evidence_and_isolation_gates(self):
  from unittest.mock import patch
  plan={'commit':'1'*40,'database':'apexretail_pos','recovery_policy':'one-vps-hostinger-v1','recovery_review':'review','recovery_review_sha256':'review-hash'}
  proof={'commit':plan['commit'],'database':plan['database'],'policy':plan['recovery_policy'],'synthetic':False,**dict.fromkeys(['consistent_backup_verified','same_host_restore_verified','config_media_recovery_verified','provider_availability_verified','reviewed'],True)}
  receipts={'accepted_scope':{'policy':plan['recovery_policy'],'offserver_recovery_deferred':True,'same_host_limitations_accepted':True},'backup':{'database':plan['database'],'consistent_snapshot_verified':True,'final_predeployment_recovery_point':True,'write_pause_verified':True,'database_dump_sha256':'a'*64,'config_media_archive_sha256':'b'*64},'restore':{'source_dump_sha256':'a'*64,'scope':'same-host','all_original_controls_match':True,'production_overwritten':False,'application_workers_started':False},'config_media':{'archive_sha256':'b'*64,'all_file_hashes_match':True},'provider':{'provider_availability_recorded':True}}
  for name in receipts:proof[name+'_receipt']=name;proof[name+'_sha256']=name+'-hash'
  def read(path,digest):
   self.assertEqual(digest,'review-hash' if path=='review' else path+'-hash')
   return proof if path=='review' else receipts[path]
  with patch('release_guard.load',side_effect=read):
   recovery(plan)
   for field in ['consistent_backup_verified','same_host_restore_verified','config_media_recovery_verified','provider_availability_verified','reviewed']:
    proof[field]=False
    with self.subTest(field=field),self.assertRaises(GateError):recovery(plan)
    proof[field]=True
   for name,field,value in [('accepted_scope','same_host_limitations_accepted',False),('backup','database','other'),('backup','final_predeployment_recovery_point',False),('backup','write_pause_verified',False),('backup','config_media_archive_sha256',None),('backup','database_dump_sha256','x'),('restore','source_dump_sha256','c'*64),('restore','all_original_controls_match',False),('restore','production_overwritten',True),('restore','application_workers_started',True),('config_media','all_file_hashes_match',False),('provider','provider_availability_recorded',False)]:
    old=receipts[name][field];receipts[name][field]=value
    with self.subTest(receipt=name,field=field),self.assertRaises(GateError):recovery(plan)
    receipts[name][field]=old
   proof['synthetic']=True
   with self.assertRaises(GateError):recovery(plan)
   proof['synthetic']=False
   # An accidental missing/unknown policy cannot silently select the weaker route.
   with self.assertRaises(GateError):recovery({**plan,'recovery_policy':'unknown'})
   with self.assertRaises(GateError):recovery({k:v for k,v in plan.items() if k!='recovery_policy'})
 def test_full_scope_review_cannot_be_replaced_by_limited_or_test_totals(self):
  from unittest.mock import patch
  plan={'commit':'1'*40,'release_scope':'phase11-full-a-m','full_scope_review':'review','full_scope_review_sha256':'review-hash'}
  inventory=json.loads((Path(__file__).resolve().parents[2]/'artifacts/phase11-full-scope-20261129/requirements.json').read_text())
  rows=[{'id':r['id'],'status':'A','receipt':r['id'],'sha256':'fixture-hash'} for r in inventory['requirements']]
  review={'commit':plan['commit'],'reviewed':True,'synthetic':False,'super_admin_commissioning':'deferred_closed','requirements':rows}
  evidence={row['id']:{'requirement_id':row['id'],'qualified_for_real_use':True,'requested_behavior_accepted':True,'test_only_substitute':False} for row in rows}
  evidence['F09'].update({'predeployment_actions_accepted':True,'remaining_stage':'postdeployment_checks_only','postdeployment_checks_defined':True})
  with patch('release_guard.load',side_effect=lambda path,digest:review if path=='review' else evidence[path]):
   full_scope_acceptance(plan)
   review['synthetic']=True
   with self.assertRaises(GateError):full_scope_acceptance(plan)
   review['synthetic']=False
   with self.assertRaises(GateError):full_scope_acceptance({**plan,'release_scope':'limited'})
   for status in ['U','M','B','530 tests passed']:
    rows[0]['status']=status
    with self.subTest(status=status),self.assertRaises(GateError):full_scope_acceptance(plan)
   rows[0]['status']='A';evidence[rows[0]['id']]['test_only_substitute']=True
   with self.assertRaises(GateError):full_scope_acceptance(plan)
   evidence[rows[0]['id']]['test_only_substitute']=False;removed=rows.pop()
   with self.assertRaises(GateError):full_scope_acceptance(plan)
   rows.append(removed);review['super_admin_commissioning']='open'
   with self.assertRaises(GateError):full_scope_acceptance(plan)
   review['super_admin_commissioning']='deferred_closed';evidence['F09']['remaining_stage']='unknown_device_queues'
   with self.assertRaises(GateError):full_scope_acceptance(plan)
if __name__=='__main__':unittest.main()
