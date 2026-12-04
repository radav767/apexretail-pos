"""Local component harness, explicitly not first-party persisted/API/hardware acceptance."""
import json,subprocess,signal,os,sys
from pathlib import Path
kind=sys.argv[1] if len(sys.argv)>1 else 'chromium';assert kind in ['chromium','firefox']
repo=Path(__file__).resolve().parents[2];state=json.loads(Path('/tmp/phase11-programme-pos-build.json').read_text());source=Path(state['source']);assert str(source).startswith('/tmp/apex-phase11-pos-count-build-')
entry=source/'pos-web'/'programme-component.tsx';entry.write_text('''import React,{useState} from 'react';import {createRoot} from 'react-dom/client';import {CustomerDisplayView,customerDisplayToken,useCustomerDisplay} from './src/presentation/CustomerDisplay';import './src/presentation/selling.css';import {useSellingPreferences} from './src/presentation/useSellingPreferences';
let hold=false;const controls=window as any;const client={async get<T>(){if(hold){hold=false;controls.__prefEntered=true;await new Promise<void>(resolve=>controls.__prefRelease=resolve)}return {data:{contract_version:'pos-selling-preferences-v1',effective:{customer_display:'cart'}} as T}}};function Controller(){const [scope,setScope]=useState('synthetic-a'),[quantity,setQuantity]=useState('1 each');const preferences=useSellingPreferences('synthetic-company','synthetic-branch',scope,client,true),display=useCustomerDisplay(preferences.loaded&&preferences.values.customer_display==='cart',scope,{lines:[{name:'Synthetic display item',quantity,amount:'$2.00'}],subtotal:'$2.00',tax:'$0.00',total:'$2.00',currency:'USD',discount:'$0.00'});return <><button disabled={!preferences.loaded} onClick={display.open}>Open test customer window</button><button onClick={()=>setQuantity('2 each')}>Change synthetic cart</button><button onClick={()=>setScope('synthetic-b')}>Change synthetic identity</button><button onClick={()=>{hold=true;controls.__prefEntered=false}}>Hold preference refresh</button><button onClick={display.clear}>Clear synthetic display</button></> };const token=customerDisplayToken();createRoot(document.getElementById('root')!).render(token?<CustomerDisplayView token={token}/>:<Controller/>);
''')
(source/'pos-web'/'programme-component.html').write_text('<!doctype html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"></head><body><div id="root"></div><script type="module" src="/programme-component.tsx"></script></body></html>')
server=None
try:
 with (repo/f'artifacts/phase11-programme-pos-20261130/{kind}-component-vite.log').open('w') as log:server=subprocess.Popen([str(source/'pos-web/node_modules/.bin/vite'),'--host','127.0.0.1','--port','18149','--strictPort'],cwd=source/'pos-web',env={'PATH':'/usr/local/bin:/usr/bin:/bin','HOME':'/tmp'},stdout=log,stderr=subprocess.STDOUT,start_new_session=True)
 import time,urllib.request
 for _ in range(100):
  assert server.poll() is None,'Owned component server exited'
  try:
   with urllib.request.urlopen('http://127.0.0.1:18149/programme-component.html',timeout=1) as r:
    if r.status==200:break
  except OSError:time.sleep(.1)
 else:raise AssertionError('Owned component server timeout')
 r=subprocess.run(['node',str(repo/'artifacts/phase11-programme-pos-20261130/browser-component.mjs')],cwd=repo,env={'PATH':'/usr/local/bin:/usr/bin:/bin','HOME':'/tmp','PLAYWRIGHT_BROWSERS_PATH':'/tmp/apex-phase11-browser-cache-20261129','PHASE11_COMPONENT_BROWSER':kind},capture_output=True,text=True,timeout=120)
 (repo/f'artifacts/phase11-programme-pos-20261130/{kind}-customer-display-component.log').write_text(r.stdout+r.stderr);assert r.returncode==0,'Inspect component browser log';print('Customer display component checks passed; no physical display/API acceptance')
finally:
 if server is not None and server.poll() is None:os.killpg(server.pid,signal.SIGINT);server.wait(timeout=10)
