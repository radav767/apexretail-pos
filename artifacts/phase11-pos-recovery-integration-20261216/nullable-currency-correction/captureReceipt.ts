/** Validate and copy the original immutable snapshot. No catalog/settings/cart fallback. */
import type {ReceiptSnapshot} from '../printing/types';
import {splitPaymentRows} from '../printing/splitReceipt';
import {scopeKey,SplitCaptureError} from './protocol';
import type {Scope} from './protocol';
const fields='id receipt_number company_id device_id shop_id shop_name shop_address branch_id branch_name business_name pos_name pos_number receipt_header receipt_footer created_at shift_id cashier_name customer_name customer_code subtotal_amount discount_amount sale_discount_amount tax_name tax_rate tax_amount tax_inclusive total_amount amount_received change_due payment_method split_accounting base_currency_code payment_currency_code exchange_rate_id exchange_rate_snapshot payment_amount_original tendered_amount_original change_amount_original status items'.split(' ');
const itemFields='product_id variant_id product_name variant_name name quantity selling_unit unit_price line_total line_discount_amount tax_rate_snapshot tax_amount tax_exempt_snapshot price_level_name_snapshot'.split(' ');
const addressFields='address_line_1 address_line_2 city state_province country phone tax_vat_number'.split(' ');
const splitFields='version scope provider_confirmed original_sale_id base_code legs rows'.split(' ');
const legFields='id kind method currency_code currency_places applied_base applied_original tendered_original change_original rate currency_config_version'.split(' ');
const uuid=/^[a-f0-9]{8}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{12}$/,decimal=/^-?[0-9]{1,30}(?:\.[0-9]{1,12})?$/;
function fail():never{throw new SplitCaptureError('Original saved receipt requires review; no current cart or catalog was substituted')}
function record(value:unknown):Record<string,any>{if(!value||typeof value!=='object'||Array.isArray(value))fail();return value as Record<string,any>}
function keys(value:Record<string,any>,allowed:string[],exact=true){const actual=Object.keys(value);if(actual.some(key=>!allowed.includes(key))||exact&&(actual.length!==allowed.length||allowed.some(key=>!(key in value))))fail()}
function string(value:unknown,nullable=false){if(nullable&&value===null)return;if(typeof value!=='string'||value.length>65536)fail()}
function money(value:unknown,nullable=false){if(nullable&&value===null)return;if(typeof value!=='string'||value.length>64||!decimal.test(value))fail()}
/** Null is only the historical missing-snapshot case, never an invalid snapshot. */
export function captureReceiptSnapshot(value:unknown,scope:Scope):ReceiptSnapshot|null{
 scopeKey(scope);const result=record(value),sale=record(result.sale);
 if(result.contract_version!=='split-v2'||sale.company_id!==scope.company||sale.branch_id!==scope.branch||sale.device_id!==scope.device||sale.payment_method!=='split'||!uuid.test(sale.id))fail();
 if(result.capture_receipt===undefined)return null;
 const receipt=record(result.capture_receipt);keys(receipt,['contract_version','provider_confirmed','scope','snapshot']);
 if(receipt.contract_version!=='capture-receipt-v1'||receipt.provider_confirmed!==false||receipt.scope!=='original captured sale; not current refund budget')fail();
 const snapshot=record(receipt.snapshot);keys(snapshot,fields);
 if(snapshot.id!==sale.id||snapshot.company_id!==scope.company||snapshot.branch_id!==scope.branch||snapshot.device_id!==scope.device||snapshot.payment_method!=='split'||snapshot.status!=='completed'||snapshot.total_amount!==sale.total_amount||typeof snapshot.tax_inclusive!=='boolean'||!Number.isFinite(Date.parse(snapshot.created_at))||new TextEncoder().encode(JSON.stringify(receipt)).length>512*1024)fail();
 for(const key of ['id','company_id','branch_id','device_id'])if(typeof snapshot[key]!=='string'||!uuid.test(snapshot[key]))fail();
 for(const key of ['shop_id','shift_id','exchange_rate_id'])if(snapshot[key]!==null&&(typeof snapshot[key]!=='string'||!uuid.test(snapshot[key])))fail();
 for(const key of ['receipt_number','business_name','created_at','base_currency_code'])string(snapshot[key]);
 string(snapshot.payment_currency_code,true);
 if(!snapshot.receipt_number||!snapshot.business_name||snapshot.base_currency_code!==sale.base_currency_code&&sale.base_currency_code!==undefined)fail();
 for(const key of ['shop_name','branch_name','pos_name','pos_number','receipt_header','receipt_footer','cashier_name','customer_name','customer_code','tax_name'])string(snapshot[key],true);
 for(const key of ['subtotal_amount','tax_rate','tax_amount','total_amount','amount_received','change_due'])money(snapshot[key]);
 for(const key of ['discount_amount','sale_discount_amount','exchange_rate_snapshot','payment_amount_original','tendered_amount_original','change_amount_original'])money(snapshot[key],true);
 if(snapshot.shop_address!==null){const address=record(snapshot.shop_address);keys(address,addressFields,false);for(const item of Object.values(address))string(item,true)}
 if(!Array.isArray(snapshot.items)||snapshot.items.length<1||snapshot.items.length>100)fail();
 for(const value of snapshot.items){const item=record(value);keys(item,itemFields);if(!uuid.test(item.product_id)||item.variant_id!==null&&!uuid.test(item.variant_id)||typeof item.tax_exempt_snapshot!=='boolean')fail();for(const key of ['product_name','name','selling_unit'])string(item[key]);for(const key of ['variant_name','price_level_name_snapshot'])string(item[key],true);for(const key of ['quantity','unit_price','line_total','tax_rate_snapshot','tax_amount'])money(item[key]);money(item.line_discount_amount,true)}
 const split=record(snapshot.split_accounting);keys(split,splitFields);if(split.version!=='split-receipt-v2'||split.scope!=='recorded accounting only'||split.provider_confirmed!==false||split.original_sale_id!==null||split.base_code!==snapshot.base_currency_code||!Array.isArray(split.legs)||split.legs.length<2||split.legs.length>20||!Array.isArray(split.rows)||split.rows.length>102)fail();
 for(const value of split.legs){const leg=record(value);keys(leg,legFields);if(!uuid.test(leg.id))fail()}
 // Reuse the existing exact-string disclosure validator; never replace saved rows.
 const expected=splitPaymentRows(split as any,snapshot.total_amount,'split');
 if(expected[0]?.[0]!=='Payment'||JSON.stringify(expected)!==JSON.stringify(split.rows))fail();
 return structuredClone(snapshot) as ReceiptSnapshot;
}
