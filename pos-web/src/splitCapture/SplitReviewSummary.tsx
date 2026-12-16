type Summary=Record<string,unknown>;
/** Render saved Decimal strings verbatim; this never computes money or rates. */
export function savedMoney(value:unknown,code:string){return typeof value==='string'&&value.length<=64&&/^-?\d+(?:\.\d+)?$/.test(value)?`${value} ${code}`:'Unavailable';}
export default function SplitReviewSummary({summary}:{summary:Summary}){
 const code=typeof summary.base_currency_code==='string'&&/^[A-Z0-9]{3,8}$/.test(summary.base_currency_code)?summary.base_currency_code:'(currency unavailable)';
 const name=typeof summary.customer_name_snapshot==='string'&&summary.customer_name_snapshot.trim()?summary.customer_name_snapshot:summary.customer_id?'Customer name unavailable':'Walk-in customer';
 const tax=typeof summary.tax_name==='string'&&summary.tax_name.trim()?summary.tax_name:'Tax';
 return <dl aria-label="Reviewed sale totals"><dt>Customer</dt><dd>{name}</dd><dt>Subtotal</dt><dd>{savedMoney(summary.subtotal_amount,code)}</dd><dt>{tax}</dt><dd>{savedMoney(summary.tax_amount,code)}</dd><dt>Sale total</dt><dd>{savedMoney(summary.total_amount,code)}</dd><dt>Base currency</dt><dd>{code}</dd><dt>Cash tender value in base currency</dt><dd>{savedMoney(summary.amount_received,code)}</dd><dt>Cash change value in base currency</dt><dd>{savedMoney(summary.change_due,code)}</dd></dl>;
}
