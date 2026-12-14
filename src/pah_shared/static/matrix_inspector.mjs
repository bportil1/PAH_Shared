/** Complete owner-profile metadata only; never estimate statistics from a page. */
export const MATRIX_COLUMN_PROFILE_SCHEMA = 'pah-shared.matrix-column-profile@1';
const kinds = new Set(['text', 'integer', 'number', 'boolean']);
const types = {
  text: ['continuous','discrete','count','nominal','ordinal','binary','identifier','free_text','timestamp','date','time_of_day'],
  integer: ['continuous','discrete','count','nominal','ordinal','binary','identifier','duration','timestamp'],
  number: ['continuous','discrete','count','nominal','ordinal','binary','identifier','duration','timestamp'],
  boolean: ['binary','nominal'],
};
const inferredTypes = new Set(['unspecified', ...Object.values(types).flat()]);
const effectiveType = c => c.statistical_type !== 'unspecified' ? c.statistical_type : (c.inferred_statistical_type || 'unspecified');
const typeLabel = c => c.statistical_type === 'unspecified' && effectiveType(c) !== 'unspecified' ? `${words(effectiveType(c))} (suggested)` : words(c.statistical_type);
const count = n => Number.isSafeInteger(n) && n >= 0;
const rate = n => n === null || (typeof n === 'number' && Number.isFinite(n) && n >= 0 && n <= 1);
const same = (a,b) => a === null || b === null ? a === b : Math.abs(a-b) < 1e-12;
const validTitle = v => typeof v === 'string' && !!v.trim() && !v.includes('\0');
const identity = v => typeof v === 'string' && !!v.trim() && v.length <= 256 && !v.includes('\0');
const clone = x => JSON.parse(JSON.stringify(x));
const percent = v => v === null ? '—' : `${(100*v).toFixed(1)}%`;
const words = s => s.replaceAll('_', ' ');
export function validateMatrixColumnProfile(payload) {
  if (payload?.schema !== MATRIX_COLUMN_PROFILE_SCHEMA || payload.coverage?.scope !== 'complete' || !count(payload.coverage.row_count)) throw Error('A complete owner column profile is required');
  const {source, capabilities, columns, coverage} = payload;
  if (!source || !['owner','artifact_id','revision'].every(k=>identity(source[k]))) throw Error('Invalid profile source identity');
  if (!capabilities || !['select','export'].every(k=>typeof capabilities[k]==='boolean')) throw Error('Invalid profile capabilities');
  if (!Array.isArray(columns) || !columns.length) throw Error('Profile columns are required');
  const seen = new Set();
  for (const c of columns) {
    if (!c || !identity(c.column_id) || !validTitle(c.title) || seen.has(c.column_id) || !kinds.has(c.storage_kind) || !['unspecified', ...types[c.storage_kind]].includes(c.statistical_type)) throw Error('Invalid or duplicate profile column');
    seen.add(c.column_id);
    if ('inferred_statistical_type' in c || 'inference_reason' in c) {
      if (!inferredTypes.has(c.inferred_statistical_type) || typeof c.inference_reason !== 'string' || !c.inference_reason.trim() || c.inference_reason.includes('\0')) throw Error('Invalid owner type inference');
    }
    const n = c.non_missing_count, u = c.unique_count, m = c.missing_count;
    if (!['row_count','non_missing_count','unique_count','missing_count','absent_count','null_count'].every(k=>count(c[k])) || c.row_count!==coverage.row_count || n+m!==c.row_count || c.absent_count+c.null_count!==m || u>n || (n>0&&u===0)) throw Error('Inconsistent profile counts');
    if (!['missing_rate','cardinality_ratio','dominant_value_rate'].every(k=>rate(c[k])) || !same(c.missing_rate,c.row_count?m/c.row_count:null) || !same(c.cardinality_ratio,n?u/n:null) || (n===0)!==(c.dominant_value_rate===null) || (n>0&&c.dominant_value_rate<1/u-1e-12) || (u===1&&c.dominant_value_rate!==1) || (u>1&&c.dominant_value_rate>=1)) throw Error('Inconsistent profile rates');
    if (c.constant!==(u===1) || c.all_missing!==(c.row_count>0&&n===0) || c.near_constant!==(u>1&&c.dominant_value_rate>=.95)) throw Error('Inconsistent profile flags');
  }
  // Return only the public profile fields. No raw data or display values.
  return clone({schema:payload.schema,source,coverage,capabilities:{select:capabilities.select,export:capabilities.export},columns:columns.map(c=>Object.fromEntries(['column_id','title','storage_kind','statistical_type','row_count','non_missing_count','unique_count','missing_count','absent_count','null_count','missing_rate','cardinality_ratio','dominant_value_rate','constant','all_missing','near_constant',...('inferred_statistical_type' in c ? ['inferred_statistical_type','inference_reason'] : [])].map(k=>[k,c[k]])))});
}
function groupKey(c, by) {
  return by==='statistical_type' && effectiveType(c)!=='unspecified' ? `Statistical: ${words(effectiveType(c))}` : `Storage: ${c.storage_kind}`;
}
/** State model is independent of rendering and retains IDs, not display indices. */
export function createMatrixColumnSelection(payload) {
  const p = validateMatrixColumnProfile(payload), map = new Map(p.columns.map(c=>[c.column_id,c]));
  const original = [...map.keys()];
  let order = [...original], selected = new Set(original);
  const check = ids => {
    if (!Array.isArray(ids) || new Set(ids).size!==ids.length || ids.some(id=>!map.has(id))) throw Error('Unknown or duplicate column IDs');
  };
  const allowed = () => {if (!p.capabilities.select) throw Error('Column selection is not permitted');};
  const columns = () => order.map(id=>map.get(id));
  return {
    profile: () => clone(p),
    visible({search='', filter='all', sort='layout'}={}) {
      const q = search.toLowerCase();
      let result = columns().filter(c=> (c.title.toLowerCase().includes(q)||c.column_id.toLowerCase().includes(q)) && (filter==='all'||filter==='selected'&&selected.has(c.column_id)||filter==='constant'&&c.constant||filter==='near_constant'&&c.near_constant||filter==='missing'&&c.missing_count>0||filter==='all_missing'&&c.all_missing||filter===`type:${effectiveType(c)}`||filter===`storage:${c.storage_kind}`));
      const comparator = {name:(a,b)=>a.title.localeCompare(b.title),unique:(a,b)=>a.unique_count-b.unique_count,missing:(a,b)=>(b.missing_rate??-1)-(a.missing_rate??-1),dominant:(a,b)=>(b.dominant_value_rate??-1)-(a.dominant_value_rate??-1)}[sort];
      if (sort!=='layout'&&!comparator) throw Error('Unknown inspection sort');
      if(comparator) result.sort(comparator);
      return clone(result);
    },
    isSelected: id => selected.has(id),
    select(ids, value=true) {allowed(); check(ids); for(const id of ids) value?selected.add(id):selected.delete(id);},
    group(by) {allowed(); if(!['statistical_type','storage_kind'].includes(by)) throw Error('Unknown group type'); const groups=new Map(); for(const c of columns()){const key=groupKey(c,by); if(!groups.has(key))groups.set(key,[]); groups.get(key).push(c.column_id);} order=[...groups.values()].flat();},
    setOrder(ids) {allowed();check(ids);if(ids.length!==original.length)throw Error('Layout must contain every visible column');order=[...ids];},
    reset() {allowed();order=[...original];selected=new Set(original);},
    layout() {return {source:clone(p.source), column_ids:order.filter(id=>selected.has(id))};},
    order: () => [...order],
  };
}

/** Shared, opt-in DOM inspector. No file I/O; owner receives an explicit proposal. */
export function mountMatrixColumnInspector(root, payload, {onApply, initialLayout}={}) {
  if (!root || typeof root.replaceChildren!=='function') throw TypeError('Inspector root must be an element');
  const model=createMatrixColumnSelection(payload), p=model.profile(), doc=root.ownerDocument;
  if(initialLayout) {
    model.setOrder(initialLayout.order);
    model.select(model.order(),false);
    model.select(initialLayout.selected);
  }
  const enabled=p.capabilities.select, byId=new Map(p.columns.map(c=>[c.column_id,c]));
  let group=null, inspected=p.columns[0].column_id;
  const el=(tag,text='',cls='')=>{const e=doc.createElement(tag);if(text)e.textContent=text;if(cls)e.className=cls;return e;};
  const button=(label,action,disabled=false)=>{const b=el('button',label);b.type='button';b.disabled=disabled;b.addEventListener('click',action);return b;};
  const select=(label,options)=>{const s=el('select');s.setAttribute('aria-label',label);for(const [value,title] of options){const o=el('option',title);o.value=value;s.append(o);}return s;};
  root.classList.add('matrix-column-inspector');
  const heading=el('h3','Column inspector');
  const scope=el('p',`Exact profile · ${p.coverage.row_count} source rows · ${p.columns.length} visible columns. Grouping and selection change only the proposed layout.${p.columns.some(c=>'inferred_statistical_type' in c) ? ' Suggested types are owner estimates, not declarations or conversions.' : ''}`, 'matrix-subtle');
  const toolbar=el('div','','matrix-toolbar');
  const search=el('input');search.type='search';search.placeholder='Search column names or IDs';search.setAttribute('aria-label','Search columns');
  const filter=select('Filter columns',[['all','All columns'],['selected','Selected'],['constant','Constant'],['near_constant','Near-constant'],['missing','Has missing'],['all_missing','All missing'],...[...new Set(p.columns.map(effectiveType))].map(t=>[`type:${t}`,`Type: ${words(t)}`]),...[...new Set(p.columns.map(c=>c.storage_kind))].map(t=>[`storage:${t}`,`Storage: ${t}`])]);
  const sort=select('Inspection sort',[['layout','Proposed order'],['name','Name'],['unique','Unique count (ascending)'],['missing','Missing rate (descending)'],['dominant','Dominant state (descending)']]);
  const grouping=select('Group proposed layout',[['none','No grouping'],['statistical_type','Statistical type'],['storage_kind','Storage type']]);grouping.disabled=!enabled;
  const table=el('table','','matrix-inspector-table');table.setAttribute('aria-label','Column profiles');
  const wrap=el('div','','matrix-inspector-scroll');wrap.append(table);
  const details=el('section','','matrix-inspector-details');details.setAttribute('aria-label','Selected column details');
  const preview=el('p','','matrix-inspector-preview');preview.setAttribute('aria-live','polite');
  const output=el('div','','matrix-inspector-scroll');output.setAttribute('aria-label','Proposed extraction order');
  const status=el('p','','matrix-subtle');status.setAttribute('role','status');
  const moveColumn=select('Column to move',[]), moveGroup=select('Group to move',[]);
  function fillMove(node, choices){const old=node.value;node.replaceChildren(...choices.map(([value,label])=>{const o=el('option',label);o.value=value;return o;}));if(choices.some(([value])=>value===old))node.value=old;}
  const moveColumnBy=delta=>{
    const selected=model.layout().column_ids, index=selected.indexOf(moveColumn.value), other=selected[index+delta];
    if(index<0||!other)return;
    const order=model.order(), a=order.indexOf(moveColumn.value),b=order.indexOf(other);
    [order[a],order[b]]=[order[b],order[a]];model.setOrder(order);group=null;grouping.value='none';sort.value='layout';render();
  };
  function groups(){const map=new Map();if(group)for(const id of model.order()){const key=groupKey(byId.get(id),group);if(!map.has(key))map.set(key,[]);map.get(key).push(id);}return [...map];}
  const moveGroupBy=delta=>{const blocks=groups(), index=blocks.findIndex(([key])=>key===moveGroup.value);if(index<0||!blocks[index+delta])return;[blocks[index],blocks[index+delta]]=[blocks[index+delta],blocks[index]];model.setOrder(blocks.flatMap(([,ids])=>ids));sort.value='layout';render();};
  const columnUp=button('Move column earlier',()=>moveColumnBy(-1)),columnDown=button('Move column later',()=>moveColumnBy(1));
  const groupUp=button('Move group earlier',()=>moveGroupBy(-1)),groupDown=button('Move group later',()=>moveGroupBy(1));
  const moves=el('div','','matrix-toolbar');moves.append(moveColumn,columnUp,columnDown);
  const groupMoves=el('div','','matrix-toolbar');groupMoves.append(moveGroup,groupUp,groupDown);
  function updateMoves(){const ids=model.layout().column_ids, i=ids.indexOf(moveColumn.value), blocks=groups(), j=blocks.findIndex(([key])=>key===moveGroup.value);moveColumn.disabled=!enabled||!ids.length;columnUp.disabled=!enabled||i<=0;columnDown.disabled=!enabled||i<0||i>=ids.length-1;groupMoves.hidden=!group;moveGroup.disabled=!enabled||!blocks.length;groupUp.disabled=!enabled||j<=0;groupDown.disabled=!enabled||j<0||j>=blocks.length-1;}
  moveColumn.addEventListener('change',updateMoves);moveGroup.addEventListener('change',updateMoves);
  const shown=()=>model.visible({search:search.value,filter:filter.value,sort:sort.value});
  const apply=button('Use proposed column layout',()=>{const layout=model.layout();if(!layout.column_ids.length)return;try{onApply(layout);status.textContent='Layout proposed to owner. No data saved or exported.';}catch(e){status.textContent=e.message;}},!enabled||typeof onApply!=='function');
  toolbar.append(search,filter,sort,grouping,
    button('Select filtered',()=>{model.select(shown().map(c=>c.column_id));render();},!enabled),
    button('Deselect filtered',()=>{model.select(shown().map(c=>c.column_id),false);render();},!enabled),
    button('Use inspection sort as order',()=>{model.setOrder(model.visible({sort:sort.value}).map(c=>c.column_id));group=null;grouping.value='none';sort.value='layout';render();},!enabled),
    button('Reset layout',()=>{model.reset();group=null;grouping.value='none';render();},!enabled));
  function renderDetails(){
    const c=byId.get(inspected);if(!c)return;
    details.replaceChildren(el('h4',c.title));const dl=el('dl');
    const values=[['Column ID',c.column_id],['Storage kind',c.storage_kind],['Declared statistical type',words(c.statistical_type)],...('inferred_statistical_type' in c ? [['Suggested type',words(c.inferred_statistical_type)],['Inference basis',c.inference_reason]] : []),['Observed',c.non_missing_count],['Unique',c.unique_count],['Cardinality',percent(c.cardinality_ratio)],['Missing',`${c.missing_count} (${percent(c.missing_rate)})`],['Absent',c.absent_count],['Explicit null',c.null_count],['Dominant state',percent(c.dominant_value_rate)],['Constant',c.constant?'Yes':'No'],['Near-constant (≥95%)',c.near_constant?'Yes':'No'],['All missing',c.all_missing?'Yes':'No']];
    for(const [k,v] of values)dl.append(el('dt',k),el('dd',String(v)));details.append(dl);
  }
  function render(){
    const rows=shown(), head=el('thead'), tr=el('tr');for(const title of ['Use','Column','Storage','Statistical type','Unique','Missing','Flags'])tr.append(el('th',title));head.append(tr);const body=el('tbody');let previous;
    for(const c of rows){
      if(group&&sort.value==='layout'){const key=groupKey(c,group);if(key!==previous){const r=el('tr','','matrix-inspector-group'),h=el('th',key);h.colSpan=7;r.append(h);body.append(r);previous=key;}}
      const r=el('tr'), check=el('input');check.type='checkbox';check.checked=model.isSelected(c.column_id);check.disabled=!enabled;check.setAttribute('aria-label',`Select ${c.title} (${c.column_id})`);check.addEventListener('change',()=>{model.select([c.column_id],check.checked);renderOutput();if(filter.value==='selected')render();});
      const td=el('td');td.append(check);const name=el('td');name.append(button(c.title,()=>{inspected=c.column_id;renderDetails();}));
      r.append(td,name,el('td',c.storage_kind),el('td',typeLabel(c)),el('td',String(c.unique_count)),el('td',percent(c.missing_rate)),el('td',[c.constant?'Constant':'',c.near_constant?'Near-constant':'',c.all_missing?'All missing':''].filter(Boolean).join(', ')||'—'));body.append(r);
    }
    table.replaceChildren(head,body);renderDetails();renderOutput();
  }
  function renderOutput(){
    const ids=model.layout().column_ids;preview.textContent=`${ids.length} of ${p.columns.length} selected · ${shown().length} matching columns. Inspection sorting does not change extraction order.`;
    const list=el('ol');for(const id of ids){const c=byId.get(id),li=el('li',c.title);li.title=id;list.append(li);}output.replaceChildren(list);
    fillMove(moveColumn,ids.map(id=>[id,byId.get(id).title]));fillMove(moveGroup,groups().map(([key])=>[key,key]));updateMoves();
    apply.disabled=!enabled||!ids.length||typeof onApply!=='function';status.textContent='';
  }
  for(const node of [filter,sort])node.addEventListener('change',render);
  search.addEventListener('input',render);
  grouping.addEventListener('change',()=>{group=grouping.value==='none'?null:grouping.value;if(group)model.group(group);else model.setOrder(p.columns.map(c=>c.column_id));sort.value='layout';render();});
  root.replaceChildren(heading,scope,toolbar,wrap,details,preview,output,moves,groupMoves,apply,status);render();
  return {getLayout:()=>model.layout(),getProposal:()=>({order:model.order(),selected:model.layout().column_ids}),destroy:()=>root.replaceChildren()};
}
