/** Virtual source overlay only: no checkout mutation, install, build, DB or server. */
import assert from 'node:assert/strict';
import {createRequire} from 'node:module';
import {readFileSync,writeFileSync} from 'node:fs';
import {resolve,dirname,join} from 'node:path';
import {fileURLToPath} from 'node:url';
import {createHash} from 'node:crypto';
const out=dirname(fileURLToPath(import.meta.url)),root='/tmp/apexpos-phase11',capture='/tmp/apexpos-phase11-programme-split-ui',area=capture+'/artifacts/phase11-split-capture-20261206',seed='/tmp/apex-phase11-purchase-review-ui-dvcljokr/source/pos-web';
assert.equal(process.version,'v20.20.2');const require=createRequire(import.meta.url),ts=require(seed+'/node_modules/typescript');assert.equal(ts.version,'6.0.3');
const sha=path=>createHash('sha256').update(readFileSync(path)).digest('hex'),base=JSON.parse(readFileSync(out+'/BASELINE.json'));
assert.equal(sha(root+'/pos-web/src/App.tsx'),base.App_sha256,'Root App drift');
assert.equal(sha(area+'/PANEL-PROPOSAL.json'),base.panel_proposal_sha256,'Reviewed panel proposal drift');
const overlay=new Map([[root+'/pos-web/src/App.tsx',out+'/proposal/App.tsx']]);
for(const [name,digest]of Object.entries(base.dedicated_module_sha256)){assert.equal(sha(capture+'/'+name),digest,'Original dedicated module drift');overlay.set(root+'/'+name,capture+'/'+name)}
for(const [target,source]of [['SplitCapturePanel.tsx','integration-proposal/SplitCapturePanel.tsx'],['store.ts','integration-proposal/store.ts']]){assert.equal(sha(area+'/'+source),base.panel_files[source]);overlay.set(root+'/pos-web/src/splitCapture/'+target,area+'/'+source)}
const archivePath=area+'/ARCHIVE-FRONTEND-SOURCE.json',archive=JSON.parse(readFileSync(archivePath));
assert.equal(sha(archivePath),'7f8d4f578da5d40c6d54d9cf48f91e47f3007e47e33925605afa35290fa0c7d4');
for(const [target,source]of Object.entries(archive.copy_targets)){assert.equal(sha(capture+'/'+source),archive.files[source]);overlay.set(root+'/'+target,capture+'/'+source)}
const options={noEmit:true,strict:true,noUnusedLocals:true,noUnusedParameters:true,target:ts.ScriptTarget.ES2023,module:ts.ModuleKind.ESNext,moduleResolution:ts.ModuleResolutionKind.Bundler,allowImportingTsExtensions:true,jsx:ts.JsxEmit.ReactJSX,skipLibCheck:true,lib:['lib.es2023.d.ts','lib.dom.d.ts','lib.dom.iterable.d.ts'],types:[]};
const host=ts.createCompilerHost(options),read=host.readFile.bind(host),exists=host.fileExists.bind(host),directory=host.directoryExists?.bind(host);
host.readFile=path=>read(overlay.get(path)??path);host.fileExists=path=>overlay.has(path)||exists(path);
host.directoryExists=path=>path===root+'/pos-web/src/splitCapture'||Boolean(directory?.(path));
host.resolveModuleNames=(names,containing)=>names.map(name=>ts.resolveModuleName(name,containing,options,host).resolvedModule??ts.resolveModuleName(name,seed+'/src/synthetic-typecheck.tsx',options,host).resolvedModule);
const files=[root+'/pos-web/src/App.tsx',seed+'/node_modules/vite/client.d.ts'],program=ts.createProgram(files,options,host),diagnostics=ts.getPreEmitDiagnostics(program),text=diagnostics.length?ts.formatDiagnosticsWithColorAndContext(diagnostics,{getCurrentDirectory:()=>root,getCanonicalFileName:p=>p,getNewLine:()=> '\n'}):'Virtual App + dedicated frozen panel/archive modules strict typecheck PASS; root source unchanged.\n';
writeFileSync(out+'/typecheck.log',text);console.log(text);
if(diagnostics.length)process.exitCode=1;
else writeFileSync(out+'/typecheck-result.json',JSON.stringify({proposal_only:true,typescript:ts.version,node:process.version,App_proposal_sha256:sha(out+'/proposal/App.tsx'),root_App_sha256:sha(root+'/pos-web/src/App.tsx'),root_source_changed:false,archive_frontend_manifest_sha256:sha(archivePath),overlaid_files:overlay.size,build_DB_browser_or_first_party_acceptance:false},null,2)+'\n');
