"""New synthetic peer-authenticated PostgreSQL14 cluster; no host account changes."""
import json,os,pwd,grp,subprocess,tempfile
from pathlib import Path
root=Path(tempfile.mkdtemp(prefix='apex-phase11-permissions-pg-'));output=Path(tempfile.mkdtemp(prefix='apex-phase11-permissions-evidence-'));apphome=Path(tempfile.mkdtemp(prefix='apex-phase11-unpriv-home-'));pg=pwd.getpwnam('postgres');app=pwd.getpwnam('nobody')
os.chown(root,pg.pw_uid,app.pw_gid);root.chmod(0o750);os.chown(apphome,app.pw_uid,app.pw_gid);apphome.chmod(0o700)
env={'PATH':'/usr/local/bin:/usr/bin:/bin','HOME':'/tmp'}
def postgres(args):
 r=subprocess.run(['/usr/sbin/runuser','-u','postgres','-g',grp.getgrgid(app.pw_gid).gr_name,'--',*args],env=env,capture_output=True,text=True)
 if r.returncode:raise RuntimeError('Synthetic cluster command failed; no production action')
 return r
postgres(['/usr/lib/postgresql/14/bin/initdb','-D',str(root/'data'),'-A','peer','--no-locale','-E','UTF8'])
(root/'data/pg_ident.conf').write_text('phase11_roles root postgres\nphase11_roles postgres postgres\nphase11_roles nobody apex_user\n')
(root/'data/pg_hba.conf').write_text('local all all peer map=phase11_roles\n')
for p in [root/'data/pg_ident.conf',root/'data/pg_hba.conf']:os.chown(p,pg.pw_uid,pg.pw_gid);p.chmod(0o600)
postgres(['/usr/lib/postgresql/14/bin/pg_ctl','-D',str(root/'data'),'-l',str(root/'server.log'),'-o',f'-c listen_addresses= -c unix_socket_permissions=0770 -c unix_socket_group={app.pw_gid} -k {root} -p 55445','start'])
postgres(['/usr/lib/postgresql/14/bin/createuser','-h',str(root),'-p','55445','-U','postgres','--login','apex_user'])
postgres(['/usr/lib/postgresql/14/bin/createdb','-h',str(root),'-p','55445','-U','postgres','apexretail_phase7c_test_phase7e'])
state={'synthetic_only':True,'root':str(root),'port':55445,'database':'apexretail_phase7c_test_phase7e','output':str(output),'app_home':str(apphome),'app_os_user':'nobody','app_db_role':'apex_user','peer_map_enforces_principal':True}
(output/'state.json').write_text(json.dumps(state,indent=2));(output/'state.json').chmod(0o600);Path('/tmp/phase11-permissions-state.json').write_text(json.dumps(state,indent=2));Path('/tmp/phase11-permissions-state.json').chmod(0o600)
print(json.dumps(state))
