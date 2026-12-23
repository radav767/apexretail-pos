"""Manage only this explicitly identified disposable environment."""
import os,json,signal,subprocess,sys,time,shutil,socket,ssl,urllib.request
from pathlib import Path
root=Path(__file__).resolve().parent;identity=json.loads((root/'identity.json').read_text());assert root.parent==Path('/tmp') and root.name.startswith('apexpos-operator-20261223-') and root.name==identity['environment_id'] and str(root)==identity['root']
private=root/'private';runtime=root/'runtime/bin/python';pg=private/'postgres';pidsfile=private/'processes.json'
clean={'PATH':'/usr/bin:/bin','HOME':str(private)}
def demote():os.setgroups([]);os.setgid(65534);os.setuid(65534)
def pgctl(action):return subprocess.run(['/usr/sbin/runuser','-u','nobody','--','/usr/lib/postgresql/14/bin/pg_ctl','-D',str(pg),'-l',str(private/'postgres.log'),'-w',*action],env=clean,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
def owned(pid,kind):
 try:
  args=Path(f'/proc/{pid}/cmdline').read_bytes().decode().split('\0');env=dict(p.split('=',1) for p in Path(f'/proc/{pid}/environ').read_bytes().decode().split('\0') if '=' in p)
  return str(root/'gateway.py') in args if kind=='gateway' else 'app.main:app' in args and env.get('PYTHONPATH')==str(root/'source/backend')
 except OSError:return False
command=sys.argv[1] if len(sys.argv)>1 else 'status'
if command=='start':
 existing=json.loads(pidsfile.read_text()) if pidsfile.exists() else {}
 assert not any(owned(pid,kind) for kind,pid in existing.items()),'Already running; use status'
 for port in [18443,18445]:
  with socket.socket() as probe:probe.bind(('127.0.0.1',port))
 if pgctl(['status']).returncode:assert pgctl(['start']).returncode==0,'Own cluster did not start'
 env=json.loads((private/'environment.json').read_text());children={}
 for kind,args,cwd,childenv in [
  ('api',[str(runtime),'-m','uvicorn','app.main:app','--host','127.0.0.1','--port','18445','--no-access-log','--proxy-headers','--forwarded-allow-ips','127.0.0.1'],root/'source/backend',env),
  ('gateway',[str(runtime),str(root/'gateway.py'),str(root)],root,{'PATH':clean['PATH'],'HOME':str(private),'PYTHONDONTWRITEBYTECODE':'1'})]:
  log=(private/(kind+'.log')).open('ab');os.chmod(log.name,0o600)
  proc=subprocess.Popen(args,cwd=cwd,env=childenv,stdout=log,stderr=subprocess.STDOUT,preexec_fn=demote,start_new_session=True);log.close();children[kind]=proc.pid
  pidsfile.write_text(json.dumps(children));pidsfile.chmod(0o600)
  if kind=='api':
   for _ in range(100):
    assert proc.poll() is None,'API exited; inspect private api.log'
    try:
     if urllib.request.urlopen('http://127.0.0.1:18445/api/health',timeout=1).status==200:break
    except OSError:time.sleep(.1)
   else:raise RuntimeError('API health timeout')
 context=ssl.create_default_context(cafile=str(root/'staging-ca.pem'))
 for _ in range(100):
  try:
   if urllib.request.urlopen('https://localhost:18443/operator-status',context=context,timeout=1).status==200:break
  except OSError:time.sleep(.1)
 else:raise RuntimeError('Private gateway TLS readiness failed')
 print(json.dumps({'running':True,'pos':'https://localhost:18443/pos/','backoffice':'https://localhost:18443/','environment':root.name}))
elif command=='restart-gateway':
 children=json.loads(pidsfile.read_text());pid=children.get('gateway')
 if pid and owned(pid,'gateway'):os.killpg(pid,signal.SIGTERM)
 for _ in range(100):
  if not pid or not owned(pid,'gateway'):break
  time.sleep(.1)
 assert not pid or not owned(pid,'gateway')
 log=(private/'gateway.log').open('ab')
 proc=subprocess.Popen([str(runtime),str(root/'gateway.py'),str(root)],cwd=root,env={'PATH':clean['PATH'],'HOME':str(private),'PYTHONDONTWRITEBYTECODE':'1'},stdout=log,stderr=subprocess.STDOUT,preexec_fn=demote,start_new_session=True);log.close();children['gateway']=proc.pid;pidsfile.write_text(json.dumps(children));pidsfile.chmod(0o600)
 context=ssl.create_default_context(cafile=str(root/'staging-ca.pem'))
 for _ in range(100):
  try:
   if urllib.request.urlopen('https://localhost:18443/operator-status',context=context,timeout=1).status==200:break
  except OSError:time.sleep(.1)
 else:raise RuntimeError('Gateway restart readiness failed')
 print('Only private gateway restarted; API and new database preserved')
elif command in ['stop','cleanup']:
 children=json.loads(pidsfile.read_text()) if pidsfile.exists() else {}
 for kind in ['gateway','api']:
  pid=children.get(kind)
  if pid and owned(pid,kind):os.killpg(pid,signal.SIGTERM)
 for _ in range(100):
  if not any(owned(pid,kind) for kind,pid in children.items()):break
  time.sleep(.1)
 assert not any(owned(pid,kind) for kind,pid in children.items()),'Owned process still running; no cleanup'
 assert pgctl(['status']).returncode or pgctl(['stop','-m','fast']).returncode==0,'Own cluster stop failed'
 if pidsfile.exists():pidsfile.unlink()
 if command=='cleanup':shutil.rmtree(root)
 print(command+' completed for '+identity['environment_id'])
elif command=='status':
 children=json.loads(pidsfile.read_text()) if pidsfile.exists() else {};print(json.dumps({'environment':root.name,'processes':{kind:owned(pid,kind) for kind,pid in children.items()},'postgres_running':pgctl(['status']).returncode==0}))
else:raise SystemExit('Use start, status, stop or cleanup')
