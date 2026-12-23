import {chromium} from '/tmp/apex-phase11-browser-tools/node_modules/playwright/index.mjs';
import {readFileSync,writeFileSync} from 'node:fs';
import {X509Certificate,createHash} from 'node:crypto';
import assert from 'node:assert/strict';
const directory=new URL('.',import.meta.url),state=JSON.parse(readFileSync(new URL('environment.json',directory))),root=state.root,credentials=JSON.parse(readFileSync(root+'/private/login.json')),fixture=JSON.parse(readFileSync(root+'/private/fixture.json'));
const leaf=new X509Certificate(readFileSync(root+'/private/localhost.pem')),pin=createHash('sha256').update(leaf.publicKey.export({type:'spki',format:'der'})).digest('base64');
const browser=await chromium.launch({headless:true,executablePath:'/root/.cache/ms-playwright/chromium_headless_shell-1243/chrome-headless-shell-linux64/chrome-headless-shell',args:['--ignore-certificate-errors-spki-list='+pin]});
const context=await browser.newContext({serviceWorkers:'block'}),page=await context.newPage(),errors=[],external=[];
page.on('pageerror',e=>errors.push(e.message));await context.route('**/*',route=>{const u=new URL(route.request().url());if(u.hostname==='localhost'&&u.port==='18443')return route.continue();external.push(u.origin);return route.abort()});
const result={source:state.source_commit,environment:state.environment_id,browser:'chromium',version:browser.version(),real_candidate_api:true,real_synthetic_database:true,staging_leaf_spki_sha256_base64:pin,global_https_ignore:false,financial_posts_executed:false,actual_recipient_send:false,checks:[]};
async function check(name,run){try{await run();result.checks.push({name,passed:true});console.log(name,'PASS')}catch(error){result.checks.push({name,passed:false,error:String(error)});throw error}finally{writeFileSync(new URL('browser-result.json',directory),JSON.stringify(result,null,2)+'\n')}}
try{
 await check('actual Backoffice login with ordinary managed session over staging HTTPS',async()=>{
  await page.goto(state.backoffice_url);await page.locator('input[type=email]').fill(credentials.owner_email);await page.locator('input[type=password]').fill(credentials.owner_password);await page.getByRole('button',{name:'Login',exact:true}).click();await page.getByRole('button',{name:'Log out',exact:true}).first().waitFor();
 });
 await check('current count workspace and original count-sheet PDF over fixed private API',async()=>{
  await page.goto(state.backoffice_url+'?page=inventory&inventory_tab=workflows&workflow_tab=counts&workflow_record='+fixture.output_id);await page.getByRole('button',{name:'Download original count sheet PDF',exact:true}).waitFor();await page.getByRole('button',{name:'Preview saved count sheet',exact:true}).click();assert.ok((await page.locator('iframe[title="Saved count sheet preview"]').getAttribute('srcdoc')).includes('Synthetic operator count sheet'));
 });
 await check('actual POS owner login PIN and ordinary selling view without a sale',async()=>{
  await page.goto(state.pos_url);await page.locator('input[type=email]').fill(credentials.owner_email);await page.locator('input[type=password]').fill(credentials.owner_password);await page.getByRole('button',{name:'Sign in',exact:true}).last().click();
  await page.getByRole('button',{name:'Open POS',exact:true}).waitFor();await page.waitForLoadState('networkidle');await page.locator('input').filter({visible:true}).first().fill(credentials.owner_pin);await page.getByRole('button',{name:'Open POS',exact:true}).click();await page.getByLabel('Opening cash · USD').fill('0');await page.getByRole('button',{name:'OPEN SHIFT',exact:true}).click();if(await page.getByRole('button',{name:'Return to Sales',exact:true}).count())await page.getByRole('button',{name:'Return to Sales',exact:true}).click();await page.getByRole('button',{name:'Transaction History',exact:true}).waitFor();
 });
 assert.deepEqual(external,[]);assert.deepEqual(errors,[]);result.external_requests=external;result.page_errors=errors;writeFileSync(new URL('browser-result.json',directory),JSON.stringify(result,null,2)+'\n');
}finally{await browser.close()}
