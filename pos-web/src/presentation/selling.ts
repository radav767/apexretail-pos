export const SELLING_CONTRACT='pos-selling-preferences-v1';
export const MENU_ACTIONS=['sales','business','activity','recovery','stock','device'] as const;
export type MenuAction=typeof MENU_ACTIONS[number];
export type SellingValues={color_scheme:'light'|'dark'|'system';product_view:'grid'|'list';density:'comfortable'|'compact';checkout_layout:'side_by_side'|'stacked';terminal_mode:'standard'|'touch';button_style:'labels'|'icons_and_labels';customer_display:'off'|'cart';menu_order:MenuAction[]};
export const DEFAULT_SELLING:SellingValues={color_scheme:'light',product_view:'grid',density:'comfortable',checkout_layout:'side_by_side',terminal_mode:'standard',button_style:'icons_and_labels',customer_display:'off',menu_order:[...MENU_ACTIONS]};
const choices:Record<Exclude<keyof SellingValues,'menu_order'>,readonly string[]>={color_scheme:['light','dark','system'],product_view:['grid','list'],density:['comfortable','compact'],checkout_layout:['side_by_side','stacked'],terminal_mode:['standard','touch'],button_style:['labels','icons_and_labels'],customer_display:['off','cart']};
/** Only bounded appearance values survive; never parse operational fields/URLs. */
export function sellingValues(raw:unknown):SellingValues{
 const result={...DEFAULT_SELLING,menu_order:[...MENU_ACTIONS]};if(!raw||typeof raw!=='object')return result;
 const source=raw as Record<string,unknown>;
 for(const [key,values] of Object.entries(choices))if(typeof source[key]==='string'&&values.includes(source[key] as string))(result as unknown as Record<string,unknown>)[key]=source[key];
 if(Array.isArray(source.menu_order)&&source.menu_order.length===MENU_ACTIONS.length&&new Set(source.menu_order).size===MENU_ACTIONS.length&&source.menu_order.every(value=>MENU_ACTIONS.includes(value)))result.menu_order=[...source.menu_order];
 return result;
}
export function reorderDailyActions<T extends {id:MenuAction}>(actions:readonly T[],order:readonly MenuAction[]):T[]{
 const permitted=new Map(actions.map(action=>[action.id,action]));return [...new Set([...order,...MENU_ACTIONS])].flatMap(id=>{const action=permitted.get(id);return action?[action]:[]});
}
/** Offline presentation can persist; a cache never enables a customer window or authority. */
export function cachedSellingValues(raw:unknown):SellingValues{return {...sellingValues(raw),customer_display:'off'}}
