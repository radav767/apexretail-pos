import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {collectionPaymentRows} from '../src/printing/collectionReceipt.ts';
import {buildReceiptHtml,buildEscPosPayload} from '../src/printing/receiptFormatter.ts';
import type {ReceiptSnapshot,PrinterConfig} from '../src/printing/types.ts';
const snapshot=JSON.parse(readFileSync(process.env.PHASE11_COLLECTION_RECEIPT_FIXTURE!,'utf8')) as ReceiptSnapshot;
const rows=collectionPaymentRows(snapshot.collection_accounting,snapshot.total_amount);
assert.deepEqual(rows,(snapshot.collection_accounting as unknown as {rows:string[][]}).rows);
for(const paperWidth of ['58mm','80mm'] as const){const config:PrinterConfig={enabled:true,connectionType:'system',selectedPrinterId:'',selectedPrinterName:'',paperWidth,copies:1,autoPrint:false,cutPaper:false};const html=buildReceiptHtml(snapshot,config),text=new TextDecoder().decode(buildEscPosPayload(snapshot,config));for(const [label,value] of rows){assert.ok(html.includes(label)&&html.includes(value),label);assert.ok(text.includes(value),value)}assert.ok(!html.includes('<span>Paid</span>'));const broken=structuredClone(snapshot);broken.collection_accounting!.cash_refund_base='999';assert.ok(buildReceiptHtml(broken,config).includes('UNAVAILABLE'));}
console.log('Actual API/queued/HTML/58mm/80mm original collection disclosures agree; no physical print claimed');
