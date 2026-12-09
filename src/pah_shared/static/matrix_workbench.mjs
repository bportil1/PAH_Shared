/** Opt-in working matrix editor. The owner provides authoritative preview/export callbacks. */
import {mountMatrixColumnInspector, validateMatrixColumnProfile} from './matrix_inspector.mjs';
const workbenchClone = x => JSON.parse(JSON.stringify(x));
const equalSource = (a,b) => a && b && ['owner','artifact_id','revision'].every(k=>a[k]===b[k]);
export function mountMatrixWorkbench(root, {source, preview, finalize, pageSize=50}={}) {
  if (!root || typeof root.replaceChildren!=='function' || typeof preview!=='function' || typeof finalize!=='function') throw new TypeError('Working matrix requires owner preview and finalize callbacks');
  source=workbenchClone(source);
  const doc=root.ownerDocument, el=(tag,text='')=>{const e=doc.createElement(tag);e.textContent=text;return e;};
  const input=(label,type='text')=>{const x=el('input');x.type=type;x.setAttribute('aria-label',label);return x;};
  const select=(label,options=[])=>{const x=el('select');x.setAttribute('aria-label',label);fill(x,options);return x;};
  function fill(x,options){const old=x.value;x.replaceChildren(...options.map(([v,t])=>{const o=el('option',t);o.value=v;return o;}));if(options.some(([v])=>v===old))x.value=old;}
  const button=(label,fn)=>{const b=el('button',label);b.type='button';b.addEventListener('click',fn);return b;};
  const labelled=(label,node)=>{const l=el('label',label+' ');l.append(node);return l;};
  let state=null, ops=[], layout=[], inspector=null, busy=false, dead=false, exported=null;
  const status=el('p','Loading working matrix…');status.setAttribute('role','status');
  const inspectorRoot=el('div'), grid=el('table');grid.className='matrix-grid';grid.setAttribute('aria-label','Working matrix values');
  const gridWrap=el('div');gridWrap.className='matrix-scroll';gridWrap.append(grid);
  const pageLabel=el('span'), prior=button('Previous page',()=>refresh(ops,state.page-1)), next=button('Next page',()=>refresh(ops,state.page+1));
  const operation=select('Operation',[['derive_duration','Derive duration'],['rename_column','Rename column'],['declare_type','Declare statistical type'],['set_cells','Edit cell']]);
  const start=select('Start column'), end=select('End column'), target=select('Target column'), row=select('Row ID');
  const title=input('New column title'), mode=select('Temporal format',[['timestamp','ISO timestamp'],['time_of_day','Clock time']]);
  const unit=select('Duration units',['milliseconds','seconds','minutes','hours'].map(v=>[v,v]));unit.value='seconds';
  const negative=select('Negative interval policy',[['missing','Flag as missing'],['keep','Keep signed value'],['next_day','Next day (clock only)']]);
  const semantic=select('Statistical type'), value=input('Cell value'), nullValue=input('Set explicit null','checkbox');
  const durationFields=el('div'), targetFields=el('div'), nameField=labelled('New title',title), typeField=labelled('Type',semantic), cellFields=el('div');
  for(const [label,node] of [['Start',start],['End',end],['Format',mode],['Units',unit],['Negative intervals',negative]]) durationFields.append(labelled(label,node));
  targetFields.append(labelled('Column',target));cellFields.append(labelled('Row',row),labelled('Value',value),labelled('Null',nullValue));
  const types={text:['nominal','ordinal','binary','identifier','free_text','timestamp','date','time_of_day'],integer:['continuous','discrete','count','nominal','ordinal','binary','identifier','duration','timestamp'],number:['continuous','discrete','count','nominal','ordinal','binary','identifier','duration','timestamp'],boolean:['binary','nominal']};
  function updateOperation(){const k=operation.value;durationFields.hidden=k!=='derive_duration';targetFields.hidden=k==='derive_duration';nameField.hidden=!['derive_duration','rename_column'].includes(k);typeField.hidden=k!=='declare_type';cellFields.hidden=k!=='set_cells';const c=state?.columns.find(c=>c.id===target.value);fill(semantic,['unspecified',...(types[c?.kind]||[])].map(v=>[v,v]));}
  operation.addEventListener('change',updateOperation);target.addEventListener('change',updateOperation);
  function makeOp(){
    const k=operation.value;
    if(k==='derive_duration'){
      if(!title.value.trim()||start.value===end.value||!start.value||!end.value)throw Error('Choose distinct temporal columns and a new title');
      let i=1;while(state.columns.some(c=>c.id===`duration:${i}`))i++;
      return {op:k,start_column:start.value,end_column:end.value,column_id:`duration:${i}`,title:title.value.trim(),input_mode:mode.value,unit:unit.value,negative_policy:negative.value};
    }
    if(k==='rename_column')return {op:k,column_id:target.value,title:title.value.trim()};
    if(k==='declare_type')return {op:k,column_id:target.value,statistical_type:semantic.value};
    const col=state.columns.find(c=>c.id===target.value);let v=value.value;
    if(nullValue.checked)v=null;
    else if(col.kind!=='text'){
      if(col.kind==='boolean'){if(!['true','false'].includes(v))throw Error('Boolean must be true or false');v=v==='true';}
      else {if(!/^[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?$/.test(v.trim()))throw Error('Enter a finite numeric value');v=Number(v);if(!Number.isFinite(v)||col.kind==='integer'&&!Number.isSafeInteger(v))throw Error('Invalid numeric value');}
    }
    return {op:k,edits:[{row_id:row.value,column_id:target.value,value:v}]};
  }
  const apply=button('Preview operation',()=>{try{refresh([...ops,makeOp()],state.page);}catch(e){status.textContent=e.message;}});
  const undo=button('Undo last operation',()=>refresh(ops.slice(0,-1),state.page));
  const reset=button('Reset working matrix',()=>refresh([],0,true));
  const recipe=el('ol');recipe.setAttribute('aria-label','Working transformation recipe');
  const diagnostics=el('ul');diagnostics.setAttribute('aria-label','Transformation diagnostics');
  const fmt=select('Export format',[['csv','CSV'],['tsv','TSV']]);
  const exportButton=button('Finalize extraction',exportMatrix);
  const downloads=el('div');
  function download(text,name,type){const url=URL.createObjectURL(new Blob([text],{type}));const a=el('a');a.href=url;a.download=name;doc.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),1000);}
  function invalidate(){exported=null;downloads.replaceChildren();}
  function controls(){for(const x of [operation,start,end,target,row,title,mode,unit,negative,semantic,value,nullValue,fmt])x.disabled=busy||!state;apply.disabled=busy||!state;undo.disabled=busy||!ops.length;reset.disabled=busy||!state;prior.disabled=busy||!state||state.page===0;next.disabled=busy||!state||state.page+1>=state.page_count;exportButton.disabled=busy||!state||!layout.length;inspectorRoot.inert=busy;}
  function renderGrid(){const byId=new Map(state.columns.map(c=>[c.id,c]));const head=el('thead'), header=el('tr');header.append(el('th','Row ID'));for(const id of layout)header.append(el('th',byId.get(id).title));head.append(header);const body=el('tbody');for(const r of state.rows){const tr=el('tr');tr.append(el('th',r.id));for(const id of layout){const v=Object.hasOwn(r.values,id)?r.values[id]:undefined;const td=el('td',v===null||v===undefined?'':String(v));if(v===null||v===undefined)td.title=Object.hasOwn(r.values,id)?'Explicit null':'Absent';tr.append(td);}body.append(tr);}grid.replaceChildren(head,body);pageLabel.textContent=`Page ${state.page+1} of ${state.page_count} · ${state.profile.coverage.row_count} rows total · ${layout.length} selected columns`;controls();}
  function render(rebuild=true){
    if(rebuild){inspector?.destroy();const ids=state.columns.map(c=>c.id);inspector=mountMatrixColumnInspector(inspectorRoot,state.profile,{initialLayout:{order:[...layout,...ids.filter(id=>!layout.includes(id))],selected:layout},onApply:proposal=>{if(busy||!equalSource(proposal.source,state.working_source))throw Error('Stale working layout');layout=[...proposal.column_ids];invalidate();renderGrid();}});}
    const options=state.columns.map(c=>[c.id,c.title]);fill(target,options);const temporal=state.columns.filter(c=>c.kind==='text'&&['unspecified','timestamp','time_of_day'].includes(c.statistical_type||'unspecified')).map(c=>[c.id,c.title]);fill(start,temporal);fill(end,temporal);fill(row,state.rows.map(r=>[r.id,r.id]));updateOperation();
    recipe.replaceChildren(...ops.map(op=>el('li',`${op.op}: ${op.title||op.column_id||`${op.edits?.length||0} cell edits`}`)));
    diagnostics.replaceChildren(...state.diagnostics.map(d=>el('li',`${d.op}${d.counts?': '+Object.entries(d.counts).map(([k,v])=>`${k}: ${v}`).join(', '):''}`)));
    renderGrid();
  }
  async function refresh(proposed,page,clear=false){
    if(busy||dead)return;busy=true;controls();status.textContent='Replaying working matrix…';
    try{
      const result=await preview({source:workbenchClone(source),operations:workbenchClone(proposed),page,page_size:pageSize});if(dead)return;
      if(result?.schema!=='pah-shared.matrix-workbench-preview@1'||!equalSource(result.source,source)||!equalSource(result.profile?.source,result.working_source))throw Error('Invalid or stale working preview');
      validateMatrixColumnProfile(result.profile);
      const ids=result.columns.map(c=>c.id), oldIds=new Set(state?.columns.map(c=>c.id)||[]);
      const rebuild=!state||clear||!equalSource(state.working_source,result.working_source);
      if(clear||!state)layout=ids;else layout=[...layout.filter(id=>ids.includes(id)),...ids.filter(id=>!oldIds.has(id))];
      state=result;ops=workbenchClone(result.operations);invalidate();render(rebuild);status.textContent='Working preview updated. Original source unchanged.';
    }catch(e){if(!dead)status.textContent=e.message;}finally{busy=false;if(!dead)controls();}
  }
  async function exportMatrix(){
    if(busy||dead||!state||!layout.length)return;busy=true;invalidate();controls();status.textContent='Finalizing complete matrix…';
    try{const format=fmt.value;const result=await finalize({source:workbenchClone(source),working_source:workbenchClone(state.working_source),operations:workbenchClone(ops),column_ids:[...layout],row_ids:null,format});if(dead)return;if(result?.schema!=='pah-shared.matrix-delimited-export@1'||typeof result.text!=='string'||result.manifest?.format!==format)throw Error('Invalid export response');exported=result;downloads.append(button(`Download ${format.toUpperCase()}`,()=>download(result.text,`matrix.${format}`,'text/plain;charset=utf-8')),button('Download provenance JSON',()=>download(JSON.stringify(result.manifest,null,2),'matrix.provenance.json','application/json')));status.textContent='Extraction ready. Download data and provenance together. Raw text is preserved; use a safe text import in spreadsheets.';}catch(e){if(!dead)status.textContent=e.message;}finally{busy=false;if(!dead)controls();}
  }
  fmt.addEventListener('change',invalidate);
  const tools=el('section');tools.className='matrix-working-tools';tools.append(el('h3','Working transformations'),labelled('Operation',operation),durationFields,targetFields,nameField,typeField,cellFields,apply,undo,reset,recipe,diagnostics);
  const nav=el('div');nav.className='matrix-pagination';nav.append(prior,pageLabel,next);
  const exportArea=el('section');exportArea.append(el('h3','Final extraction'),el('p','Exports all source rows in the explicitly applied column layout; paging is inspection only.'),labelled('Format',fmt),exportButton,downloads);
  root.classList.add('ps-matrix-workspace');root.replaceChildren(status,tools,inspectorRoot,gridWrap,nav,exportArea);updateOperation();const ready=refresh([],0);
  return {ready,getLayout:()=>[...layout],getOperations:()=>workbenchClone(ops),getExport:()=>exported&&workbenchClone(exported),destroy:()=>{dead=true;inspector?.destroy();root.replaceChildren();}};
}
