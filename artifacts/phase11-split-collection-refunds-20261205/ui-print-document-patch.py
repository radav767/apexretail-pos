"""Prepare minimal lead-owned wiring only; never modify shared source."""
import ast,difflib,hashlib,json
from pathlib import Path
lead=Path('/tmp/apexpos-phase11');out=Path(__file__).parent;files={};before={}
def edit(path,old,new,count=1):
 value=files.get(path,(lead/path).read_text());assert value.count(old)==count,(path,old,value.count(old));before.setdefault(path,(lead/path).read_text());files[path]=value.replace(old,new)
edit('pos-web/src/printing/types.ts','import type { CollectionAccounting }','import type { SplitCollectionAccounting } from "../refunds/splitCollectionReceipt";\nimport type { CollectionAccounting }')
edit('pos-web/src/printing/types.ts','  collection_accounting?: CollectionAccounting | null;','  collection_accounting?: CollectionAccounting | null;\n  split_collection_accounting?: SplitCollectionAccounting | null;')
edit('pos-web/src/printing/receiptFormatter.ts','import {collectionPaymentRows}','import {splitCollectionPaymentRows} from "../refunds/splitCollectionReceipt";\nimport {collectionPaymentRows}')
p='pos-web/src/printing/receiptFormatter.ts';line=next(line for line in files[p].splitlines() if 'snapshot.payment_method==="collection_refund") return' in line)
edit(p,line,line.replace('"collection_refund"','"split_collection_refund"').replace('collectionPaymentRows(snapshot.collection_accounting','splitCollectionPaymentRows(snapshot.split_collection_accounting')+'\n'+line)
edit(p,'["split", "split_refund","collection_refund"]','["split", "split_refund","collection_refund","split_collection_refund"]')
edit(p,"snapshot.payment_method==='collection_refund'?'Recorded collected-credit allocations'","snapshot.payment_method==='split_collection_refund'?'Recorded original split-credit allocations':snapshot.payment_method==='collection_refund'?'Recorded collected-credit allocations'")
edit(p,'(snapshot.payment_method==="collection_refund"?collectionPaymentRows','(snapshot.payment_method==="split_collection_refund"?splitCollectionPaymentRows(snapshot.split_collection_accounting,snapshot.total_amount):snapshot.payment_method==="collection_refund"?collectionPaymentRows')
p='pos-web/src/printing/AllocationDetails.tsx'
edit(p,'import {collectionPaymentRows','import {splitCollectionPaymentRows,type SplitCollectionAccounting} from "../refunds/splitCollectionReceipt";\nimport {collectionPaymentRows')
edit(p,'{accounting,collection,total,method}:{accounting?:SplitAccounting|null;collection?:CollectionAccounting|null;','{accounting,collection,combined,total,method}:{accounting?:SplitAccounting|null;collection?:CollectionAccounting|null;combined?:SplitCollectionAccounting|null;')
line=next(line for line in files[p].splitlines() if "if (method==='collection_refund')" in line)
edit(p,line,line.replace("method==='collection_refund'","method==='split_collection_refund'").replace('collectionPaymentRows(collection,total)','splitCollectionPaymentRows(combined,total)').replace('Recorded collected-credit allocations','Recorded original split-credit allocations')+'\n'+line)
p='pos-web/src/PosModulePage.tsx'
edit(p,'import {CollectionRefundCommands}','import {SplitCollectionCommands} from "./refunds/splitCollectionCommand";\nimport SplitCollectionRefundPanel,{PendingSplitCollectionRefunds} from "./refunds/SplitCollectionRefundPanel";\nimport type {SplitCollectionAccounting} from "./refunds/splitCollectionReceipt";\nimport {CollectionRefundCommands}')
edit(p,'  collection_accounting?: CollectionAccounting | null;','  collection_accounting?: CollectionAccounting | null;\n  split_collection_accounting?: SplitCollectionAccounting | null;')
edit(p,'new CollectionRefundCommands(companyId,sale.id,refundActorStorageId()).load().pending);','new CollectionRefundCommands(companyId,sale.id,refundActorStorageId()).load().pending || new SplitCollectionCommands(companyId,sale.id,refundActorStorageId()).load().pending);')
edit(p,') && !new CollectionRefundCommands(companyId,sale.id,refundActorStorageId()).load().pending',') && !new CollectionRefundCommands(companyId,sale.id,refundActorStorageId()).load().pending && !new SplitCollectionCommands(companyId,sale.id,refundActorStorageId()).load().pending')
line=next(line for line in files[p].splitlines() if '<PendingCollectionRefunds company=' in line)
edit(p,line,line+'\n'+line.replace('PendingCollectionRefunds','PendingSplitCollectionRefunds'))
edit(p,'collection={receiptDialog.receipt.collection_accounting} total=','collection={receiptDialog.receipt.collection_accounting} combined={receiptDialog.receipt.split_collection_accounting} total=')
line=next(line for line in files[p].splitlines() if '<CollectionRefundPanel company=' in line)
edit(p,line,line+'\n'+line.replace("receiptDialog.receipt.payment_method === 'credit'","receiptDialog.receipt.payment_method === 'split' && receiptDialog.receipt.split_accounting?.legs.some(leg=>leg.method==='credit')").replace('<CollectionRefundPanel','<SplitCollectionRefundPanel'))
edit(p,'{receiptDialog.mode === "refund" && (\n                  <button','{receiptDialog.mode === "refund" && receiptDialog.receipt.payment_method !== "split" && (\n                  <button')
p='pos-web/src/App.tsx'
edit(p,'  collection_accounting?: ReceiptSnapshot["collection_accounting"];','  collection_accounting?: ReceiptSnapshot["collection_accounting"];\n  split_collection_accounting?: ReceiptSnapshot["split_collection_accounting"];')
edit(p,'      ...(sale.collection_accounting ? {collection_accounting:sale.collection_accounting}:{}),','      ...(sale.collection_accounting ? {collection_accounting:sale.collection_accounting}:{}),\n      ...(sale.split_collection_accounting ? {split_collection_accounting:sale.split_collection_accounting}:{}),')
p='backoffice/src/pages/SalesHistoryPage.tsx'
edit(p,'import type {CollectionAccounting}','import type {SplitCollectionAccounting} from "../../../pos-web/src/refunds/splitCollectionReceipt";\nimport type {CollectionAccounting}')
edit(p,'collection_accounting?:CollectionAccounting|null;','collection_accounting?:CollectionAccounting|null;split_collection_accounting?:SplitCollectionAccounting|null;')
edit(p,'collection={receipt.collection_accounting} total=','collection={receipt.collection_accounting} combined={receipt.split_collection_accounting} total=')
edit('pos-web/src/deviceIdentity.ts',"const durablePrefixes = ['apexpos_refund_command_v1:','apexpos_collection_refund_v1:',","const durablePrefixes = ['apexpos_refund_command_v1:','apexpos_collection_refund_v1:','apexpos_split_collection_refund_v1:',")
p='pos-web/src/refundCommand.ts'
edit(p,'  private collectionGeneration: number;','  private collectionGeneration: number;\n  private combinedGeneration: number;')
edit(p,"    if (!Number.isSafeInteger(this.collectionGeneration) || this.collectionGeneration<0) throw new Error('Retained collected-credit request needs review.');","    if (!Number.isSafeInteger(this.collectionGeneration) || this.collectionGeneration<0) throw new Error('Retained collected-credit request needs review.');\n    const rawCombined=this.storage.getItem('apexpos_split_collection_refund_v1:'+[company,originalSale].map(encodeURIComponent).join(':'));\n    this.combinedGeneration=rawCombined?JSON.parse(rawCombined).generation:0;\n    if (!Number.isSafeInteger(this.combinedGeneration) || this.combinedGeneration<0) throw new Error('Retained combined request needs review.');")
edit(p,'    return this.lock(this.key, () => {\n      const collection =',"    return this.lock(this.key, () => {\n      const combined=this.storage.getItem('apexpos_split_collection_refund_v1:'+[this.company,this.originalSale].map(encodeURIComponent).join(':'));\n      if ((combined?JSON.parse(combined).generation:0)!==this.combinedGeneration) throw new Error('Another original-source refund changed. Reload the original sale.');\n      if (combined && JSON.parse(combined).pending) throw new Error('Recover the retained original split-credit refund before creating another request.');\n      const collection =")
p='backend/app/printing/service.py'
edit(p,"{'split','split_refund','collection_refund'}","{'split','split_refund','collection_refund','split_collection_refund'}",3)
edit(p,"                    if sale.payment_method=='collection_refund':","                    if sale.payment_method=='split_collection_refund':\n                        from app.sales.split_collection_receipts import snapshot\n                        payload['split_collection_accounting']=await snapshot(self.db,sale)\n                    elif sale.payment_method=='collection_refund':")
p='backend/app/workflows/documents.py'
edit(p,"            if row.payment_method=='collection_refund':","            if row.payment_method=='split_collection_refund':\n                from app.sales.split_collection_receipts import snapshot\n                result['split_collection_accounting']=await snapshot(self.db,row)\n                result['payment_rows']=result['split_collection_accounting']['rows']\n            if row.payment_method=='collection_refund':")
p='backend/app/workflows/presentation_sources.py'
edit(p,'async def financial_journals(db,sale,source,*,refund):','async def financial_journals(db,sale,source,*,refund):\n    if sale.payment_method=="split_collection_refund":\n        from app.sales.split_collection_business_copy import extend\n        return await extend(db,sale,source,refund=refund)')
edit(p,"payment=(source['collection_allocations'] or source['split_allocations'] or {}).get('rows',[])","payment=(source.get('split_collection_allocations') or source['collection_allocations'] or source['split_allocations'] or {}).get('rows',[])")
for p,value in files.items():
 if p.endswith('.py'):ast.parse(value)
patch=''.join(''.join(difflib.unified_diff(before[p].splitlines(True),value.splitlines(True),fromfile='a/'+p,tofile='b/'+p)) for p,value in files.items());(out/'lead-ui-print-document.patch').write_text(patch);(out/'ui-baseline.json').write_text(json.dumps({'files':{p:hashlib.sha256(v.encode()).hexdigest() for p,v in before.items()},'patch_sha256':hashlib.sha256(patch.encode()).hexdigest(),'lead_source_changed':False,'accepted':False},indent=2)+'\n');print('UI/retention/print/document patch prepared only; not applied')
