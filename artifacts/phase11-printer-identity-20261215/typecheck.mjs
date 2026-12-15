/** Virtual overlay only: read real current dependencies, emit/write nothing. */
import {createRequire} from 'node:module';
import {readFileSync} from 'node:fs';
import {fileURLToPath} from 'node:url';
import assert from 'node:assert/strict';
const require=createRequire(import.meta.url),ts=require('/tmp/apex-phase11-purchase-review-ui-dvcljokr/source/pos-web/node_modules/typescript/lib/typescript.js');
const root='/tmp/apexpos-phase11',base=fileURLToPath(new URL('./proposal/',import.meta.url));
const names=['pos-web/src/printing/printerConfig.ts','pos-web/src/printing/queue.ts'];
const overlays=new Map(names.map(name=>[root+'/'+name,readFileSync(base+name,'utf8')]));
const options={target:ts.ScriptTarget.ES2023,module:ts.ModuleKind.ESNext,moduleResolution:ts.ModuleResolutionKind.Bundler,strict:true,skipLibCheck:true,noEmit:true,allowImportingTsExtensions:true,types:[],jsx:ts.JsxEmit.ReactJSX};
const host=ts.createCompilerHost(options),original=host.getSourceFile.bind(host);
host.getSourceFile=(file,language,onError,shouldCreate)=>overlays.has(file)?ts.createSourceFile(file,overlays.get(file),language,true):original(file,language,onError,shouldCreate);
const program=ts.createProgram([...overlays.keys(),root+'/pos-web/node_modules/vite/client.d.ts'],options,host);
const diagnostics=ts.getPreEmitDiagnostics(program);
if(diagnostics.length)process.stdout.write(ts.formatDiagnosticsWithColorAndContext(diagnostics,{getCanonicalFileName:p=>p,getCurrentDirectory:()=>root,getNewLine:()=> '\n'}));
assert.equal(diagnostics.length,0,'Strict virtual printer/queue typecheck');
console.log('Strict TypeScript '+ts.version+' virtual printer/queue overlay passed; no source/build/dependencies written');
