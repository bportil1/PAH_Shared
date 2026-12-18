/** Opt-in working matrix editor. The owner provides authoritative preview/export callbacks. */
import {mountMatrixColumnInspector, validateMatrixColumnProfile} from './matrix_inspector.mjs';
import {parseMatrixTSV, formatMatrixTSV} from './matrix_editor.mjs';
const workbenchClone = x => JSON.parse(JSON.stringify(x));
const equalSource = (a,b) => a && b && ['owner','artifact_id','revision'].every(k=>a[k]===b[k]);
export function mountMatrixWorkbench(root, {source, preview, finalize, register, onInspect=null, pageSize=50, initialPreview=null, allowDuration=true}={}) {
  if (!root || typeof root.replaceChildren!=='function' || typeof preview!=='function' || typeof finalize!=='function') throw new TypeError('Working matrix requires owner preview and finalize callbacks');
  source=workbenchClone(source);
  const doc=root.ownerDocument, el=(tag,text='')=>{const e=doc.createElement(tag);e.textContent=text;return e;};
  const input=(label,type='text')=>{const x=el('input');x.type=type;x.setAttribute('aria-label',label);return x;};
  const select=(label,options=[])=>{const x=el('select');x.setAttribute('aria-label',label);fill(x,options);return x;};
  function fill(x,options){const old=x.value;x.replaceChildren(...options.map(([v,t])=>{const o=el('option',t);o.value=v;return o;}));if(options.some(([v])=>v===old))x.value=old;}
  const button=(label,fn)=>{const b=el('button',label);b.type='button';b.addEventListener('click',fn);return b;};
  const labelled=(label,node)=>{const l=el('label',label+' ');l.append(node);return l;};
  let state=null, ops=[], redoStack=[], layout=[], inspector=null, busy=false, dead=false, exported=null;
  let anchor=null, active=null, editing=false;
  const status=el('p','Loading working matrix…');status.setAttribute('role','status');
  const inspectorRoot=el('div'), grid=el('table');grid.className='matrix-grid';grid.setAttribute('aria-label','Working matrix values');
  const gridWrap=el('div');gridWrap.className='matrix-scroll';gridWrap.append(grid);
  const pageLabel=el('span'), prior=button('Previous page',()=>refresh(ops,state.page-1)), next=button('Next page',()=>refresh(ops,state.page+1));
  const operation=select('Operation',[...(allowDuration?[['derive_duration','Derive duration']]:[]),['rename_column','Rename column'],['declare_type','Declare statistical type'],['set_cells','Edit cell']]);
  const start=select('Start column'), end=select('End column'), target=select('Target column'), row=select('Row ID');
  const title=input('New column title'), mode=select('Temporal format',[['timestamp','ISO timestamp'],['time_of_day','Clock time']]);
  const unit=select('Duration units',['milliseconds','seconds','minutes','hours'].map(v=>[v,v]));unit.value='seconds';
  const negative=select('Negative interval policy');
  const durationHelp=el('p','Select the start and end columns yourself. Use ISO timestamps or clock times. Naive timestamps are wall-clock values; no timezone is inferred. Empty or invalid temporal text and incompatible timezones produce missing durations. Negative intervals are missing by default; no rollover is inferred.');
  durationHelp.className='matrix-note';
  const semantic=select('Statistical type'), typeHelp=el('p','A statistical declaration describes intended scientific meaning; it does not convert stored values. Scientific consumers validate their inputs.'), value=input('Cell value'), nullValue=input('Set explicit null','checkbox');
  const durationFields=el('div'), targetFields=el('div'), nameField=labelled('New title',title), typeField=el('div'), cellFields=el('div');
  durationFields.append(durationHelp);typeField.append(labelled('Type',semantic),typeHelp);
  for(const [label,node] of [['Format',mode],['Start',start],['End',end],['Units',unit],['Negative intervals',negative]]) durationFields.append(labelled(label,node));
  targetFields.append(labelled('Column',target));cellFields.append(labelled('Row',row),labelled('Value',value),labelled('Null',nullValue));
  const types={text:['continuous','discrete','count','nominal','ordinal','binary','identifier','free_text','timestamp','date','time_of_day'],integer:['continuous','discrete','count','nominal','ordinal','binary','identifier','duration','timestamp'],number:['continuous','discrete','count','nominal','ordinal','binary','identifier','duration','timestamp'],boolean:['binary','nominal']};
  function updateOperation(){const k=operation.value;durationFields.hidden=k!=='derive_duration';targetFields.hidden=k==='derive_duration';nameField.hidden=!['derive_duration','rename_column'].includes(k);typeField.hidden=k!=='declare_type';cellFields.hidden=k!=='set_cells';const c=state?.columns.find(c=>c.id===target.value);const choices=c?.derivation?[c.statistical_type]:['unspecified',...(types[c?.kind]||[])];fill(semantic,choices.map(v=>[v,v]));semantic.value=c?.statistical_type||(c?.kind==='boolean'?'binary':'unspecified');}
  function updateDurationChoices(reset=false){
    const temporal=state?.columns.filter(c=>c.kind==='text'&&['unspecified',mode.value].includes(c.statistical_type||'unspecified')).map(c=>[c.id,c.title])||[];
    fill(start,[['','Choose start column…'],...temporal]);fill(end,[['','Choose end column…'],...temporal]);
    fill(negative,[['missing','Flag as missing (default)'],['keep','Keep signed value'],...(mode.value==='time_of_day'?[['next_day','Explicitly assume next day for negative clock intervals']]:[])]);
    if(reset){start.value='';end.value='';negative.value='missing';}
  }
  operation.addEventListener('change',updateOperation);target.addEventListener('change',updateOperation);
  mode.addEventListener('change',()=>updateDurationChoices(true));
  function makeOp(){
    const k=operation.value;
    if(k==='derive_duration'){
      if(!title.value.trim()||start.value===end.value||!start.value||!end.value)throw Error('Choose distinct temporal columns and a new title');
      let i=1;while(state.columns.some(c=>c.id===`duration:${i}`))i++;
      return {op:k,start_column:start.value,end_column:end.value,column_id:`duration:${i}`,title:title.value.trim(),input_mode:mode.value,unit:unit.value,negative_policy:negative.value};
    }
    if(k==='rename_column')return {op:k,column_id:target.value,title:title.value.trim()};
    if(k==='declare_type')return {op:k,column_id:target.value,statistical_type:semantic.value};
    return {op:k,edits:[{row_id:row.value,column_id:target.value,value:parseCell(target.value,value.value,nullValue.checked)}]};
  }
  function parseCell(cid, raw, explicitNull=false){
    const col=state.columns.find(c=>c.id===cid);let v=raw;
    if(!col)throw Error('Unknown working column');
    if(col.derivation)throw Error('Derived duration values are read-only; undo the derivation to change its inputs');
    if(explicitNull)v=null;
    else if(col.kind!=='text'){
      if(col.kind==='boolean'){if(!['true','false'].includes(v))throw Error('Boolean must be true or false');v=v==='true';}
      else {if(!/^[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?$/.test(v.trim()))throw Error('Enter a finite numeric value');v=Number(v);if(!Number.isFinite(v)||col.kind==='integer'&&!Number.isSafeInteger(v))throw Error('Invalid numeric value');}
    }
    return v;
  }
  const apply=button('Preview operation',()=>{try{refresh([...ops,makeOp()],state.page,false,'edit');}catch(e){status.textContent=e.message;}});
  const undo=button('Undo last operation',()=>refresh(ops.slice(0,-1),state.page,false,'undo'));
  const redo=button('Redo operation',()=>refresh([...ops,redoStack.at(-1)],state.page,false,'redo'));
  const reset=button('Reset working matrix',()=>refresh([],0,true,'reset'));
  const recipe=el('ol');recipe.setAttribute('aria-label','Working transformation recipe');
  const diagnostics=el('ul');diagnostics.setAttribute('aria-label','Transformation diagnostics');
  const fmt=select('Export format',[['csv','CSV'],['tsv','TSV']]);
  const exportButton=button('Finalize extraction',exportMatrix);
  const registerButton=button('Save as project dataset',registerMatrix);
  const inspectButton=button('Inspect structured cell',()=>{
    if(!active||!state||typeof onInspect!=='function'||busy||editing)return;
    const row=state.rows[active.r], column=state.columns.find(c=>c.id===layout[active.c]);
    if(!row||!column||column.derivation)return;
    status.textContent='Inspecting the original source cell (not working edits)…';
    try {Promise.resolve(onInspect({source:workbenchClone(source),row_id:row.id,column_id:column.id}))
      .catch(e=>{if(!dead)status.textContent=e.message;});}
    catch(e){status.textContent=e.message;}
  });
  const downloads=el('div');
  function download(text,name,type){const url=URL.createObjectURL(new Blob([text],{type}));const a=el('a');a.href=url;a.download=name;doc.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),1000);}
  function invalidate(){exported=null;downloads.replaceChildren();}
  function controls(){
    const locked=busy||editing||!state;
    for(const x of [operation,start,end,target,row,title,mode,unit,negative,semantic,value,nullValue,fmt])x.disabled=locked;
    apply.disabled=locked;undo.disabled=locked||!ops.length;redo.disabled=locked||!redoStack.length;
    reset.disabled=locked;prior.disabled=locked||state.page===0;next.disabled=locked||state.page+1>=state.page_count;
    exportButton.disabled=registerButton.disabled=locked||!layout.length;inspectorRoot.inert=busy||editing;grid.inert=busy;
    copyButton.disabled=locked||!active;editNull.disabled=locked||!active;
    inspectButton.disabled=locked||!active||typeof onInspect!=='function'||!!state?.columns.find(c=>c.id===layout[active?.c])?.derivation;
  }
  function selectedRange(){return active&&anchor?{r1:Math.min(anchor.r,active.r),r2:Math.max(anchor.r,active.r),c1:Math.min(anchor.c,active.c),c2:Math.max(anchor.c,active.c)}:null;}
  const cellAt=(r,c)=>grid.querySelector(`td[data-row="${r}"][data-col="${c}"]`);
  function highlight(){
    const range=selectedRange();
    for(const td of grid.querySelectorAll('td[data-row]')){
      const r=Number(td.dataset.row),c=Number(td.dataset.col);
      const selected=!!range&&r>=range.r1&&r<=range.r2&&c>=range.c1&&c<=range.c2;
      td.classList.toggle('matrix-selected',selected);td.classList.toggle('matrix-active',!!active&&r===active.r&&c===active.c);
      td.setAttribute('aria-selected',String(selected));
    }controls();
  }
  function choose(r,c,extend=false,focus=true){
    if(busy||editing||!state||r<0||r>=state.rows.length||c<0||c>=layout.length)return;
    if(!extend||!anchor)anchor={r,c};active={r,c};highlight();if(focus)cellAt(r,c)?.focus({preventScroll:true});
  }
  function editAt(r,c,raw,explicitNull=false){return {row_id:state.rows[r].id,column_id:layout[c],value:parseCell(layout[c],raw,explicitNull)};}
  function submitEdits(edits){return refresh([...ops,{op:'set_cells',edits}],state.page,false,'edit');}
  function beginEdit(initial){
    if(busy||editing||!active)return;
    const {r,c}=active, td=cellAt(r,c), cid=layout[c], old=state.rows[r].values[cid];
    if(!td)return;
    if(state.columns.find(col=>col.id===cid)?.derivation){status.textContent='Derived duration values are read-only; undo the derivation to change its inputs';return;}
    editing=true;controls();
    const field=el('textarea');field.setAttribute('aria-label','Edit working cell');field.value=initial===undefined?String(old??''):initial;
    let touched=initial!==undefined;field.addEventListener('input',()=>{touched=true;});
    td.replaceChildren(field);field.focus();if(initial===undefined)field.select();
    function finish(commit,move,blur=false){
      if(!editing)return;
      let edit;
      try{if(commit&&touched)edit=editAt(r,c,field.value);}catch(e){status.textContent=e.message;field.setAttribute('aria-invalid','true');if(blur)field.focus();return;}
      editing=false;renderGrid();choose(r,c,false,!blur);
      if(edit&&(old!==edit.value||!Object.hasOwn(state.rows[r].values,cid)))submitEdits([edit]).then(ok=>{if(ok&&move)choose(r+move[0],c+move[1]);});
      else if(move)choose(r+move[0],c+move[1]);
    }
    field.addEventListener('keydown',e=>{e.stopPropagation();if(e.key==='Escape'){e.preventDefault();finish(false);}else if(e.key==='Enter'&&!e.shiftKey){e.preventDefault();finish(true,[1,0]);}else if(e.key==='Tab'){e.preventDefault();finish(true,[0,e.shiftKey?-1:1]);}});
    field.addEventListener('blur',()=>finish(true,undefined,true));
  }
  function copyRange(){const range=selectedRange();if(!range)return '';const values=[];for(let r=range.r1;r<=range.r2;r++){values.push(layout.slice(range.c1,range.c2+1).map(id=>String(state.rows[r].values[id]??'')));}return formatMatrixTSV(values);}
  const copyButton=button('Copy range',async()=>{try{await navigator.clipboard.writeText(copyRange());status.textContent='Range copied as plain TSV; missing cells copy as blank.';}catch(e){status.textContent='Clipboard unavailable; use Ctrl/Cmd+C on selected cells.';}});
  const editNull=button('Set selected cells to null',()=>{const a=selectedRange();if(!a)return;try{const edits=[];for(let r=a.r1;r<=a.r2;r++)for(let c=a.c1;c<=a.c2;c++)edits.push(editAt(r,c,'',true));submitEdits(edits);}catch(e){status.textContent=e.message;}});
  grid.addEventListener('copy',e=>{if(busy||editing||!active||!e.clipboardData)return;e.preventDefault();e.clipboardData.setData('text/plain',copyRange());});
  grid.addEventListener('paste',e=>{
    if(busy||editing||!active||!e.clipboardData)return;e.preventDefault();
    try{const rectangle=parseMatrixTSV(e.clipboardData.getData('text/plain')), {r,c}=active;
      if(r+rectangle.length>state.rows.length||c+rectangle[0].length>layout.length)throw Error('Pasted rectangle exceeds the displayed page or selected columns; nothing was changed');
      const edits=rectangle.flatMap((line,i)=>line.map((v,j)=>editAt(r+i,c+j,v)));submitEdits(edits);
    }catch(e){status.textContent=e.message;}
  });
  grid.addEventListener('keydown',e=>{
    if(busy||editing||!active)return;
    const movement={ArrowUp:[-1,0],ArrowDown:[1,0],ArrowLeft:[0,-1],ArrowRight:[0,1],Tab:[0,e.shiftKey?-1:1]};
    if((e.ctrlKey||e.metaKey)&&e.key.toLowerCase()==='z'){e.preventDefault();if(e.shiftKey){if(redoStack.length)redo.click();}else if(ops.length)undo.click();}
    else if((e.ctrlKey||e.metaKey)&&e.key.toLowerCase()==='y'){e.preventDefault();if(redoStack.length)redo.click();}
    else if(movement[e.key]){const r=active.r+movement[e.key][0],c=active.c+movement[e.key][1];if(e.key==='Tab'&&!cellAt(r,c))return;e.preventDefault();choose(r,c,e.shiftKey&&e.key!=='Tab');}
    else if(e.key==='Enter'||e.key==='F2'){e.preventDefault();beginEdit();}
    else if(e.key==='Delete'||e.key==='Backspace'){e.preventDefault();beginEdit('');}
    else if(e.key.length===1&&!e.ctrlKey&&!e.metaKey&&!e.altKey){e.preventDefault();beginEdit(e.key);}
  });
  function renderGrid(){
    const byId=new Map(state.columns.map(c=>[c.id,c]));const head=el('thead'), header=el('tr');header.append(el('th','Row'));
    for(const id of layout){const col=byId.get(id),th=el('th',col.title);if(col.derivation)th.title=`Derived duration (${col.unit}); read-only values`;header.append(th);}head.append(header);const body=el('tbody');
    state.rows.forEach((r,i)=>{const tr=el('tr');const label=el('th',String(state.page*state.page_size+i+1));label.title=r.id;tr.append(label);
      layout.forEach((id,j)=>{const present=Object.hasOwn(r.values,id), v=r.values[id];const td=el('td',!present?'—':v===null?'∅':String(v));
        td.classList.toggle('matrix-missing',!present||v===null);td.title=!present?'Absent':v===null?'Explicit null':v===''?'Empty text':String(v);td.tabIndex=0;td.dataset.row=i;td.dataset.col=j;
        td.addEventListener('focus',()=>{if(!active||active.r!==i||active.c!==j)choose(i,j,false,false);});
        td.addEventListener('pointerdown',e=>{if(e.button===0&&!editing){e.preventDefault();choose(i,j,e.shiftKey);}});td.addEventListener('dblclick',()=>{choose(i,j);beginEdit();});
        td.addEventListener('pointerenter',e=>{if(e.buttons===1&&active&&!editing)choose(i,j,true,false);});tr.append(td);});body.append(tr);});
    grid.replaceChildren(head,body);if(active&&(!cellAt(active.r,active.c)||!cellAt(anchor.r,anchor.c)))active=anchor=null;
    pageLabel.textContent=`Page ${state.page+1} of ${state.page_count} · ${state.profile.coverage.row_count} rows total · ${layout.length} selected columns`;highlight();
  }
  function render(rebuild=true,proposal=null){
    if(rebuild){inspector?.destroy();const ids=state.columns.map(c=>c.id);inspector=mountMatrixColumnInspector(inspectorRoot,state.profile,{initialLayout:proposal||{order:[...layout,...ids.filter(id=>!layout.includes(id))],selected:layout},onApply:proposal=>{if(busy||!equalSource(proposal.source,state.working_source))throw Error('Stale working layout');layout=[...proposal.column_ids];active=anchor=null;invalidate();renderGrid();}});}
    const options=state.columns.map(c=>[c.id,c.title]);fill(target,options);updateDurationChoices();fill(row,state.rows.map((r,i)=>[r.id,`Row ${state.page*state.page_size+i+1}`]));updateOperation();
    recipe.replaceChildren(...ops.map(op=>el('li',`${op.op}: ${op.title||op.column_id||`${op.edits?.length||0} cell edits`}`)));
    const pageRows=new Map(state.rows.map((r,i)=>[r.id,state.page*state.page_size+i+1]));
    const issueLabels={absent:'Absent start or end observation',null:'Null start or end observation',invalid:'Invalid or empty temporal text',mixed_timezone:'Mixed offset-aware and naive timestamps',negative:'End precedes start'};
    diagnostics.replaceChildren(...state.diagnostics.map(d=>{
      const item=el('li',`${d.op}${d.counts?': '+Object.entries(d.counts).map(([k,v])=>`${k}: ${v}`).join(', '):''}`);
      if(d.op==='derive_duration'){
        const col=state.columns.find(c=>c.id===d.column_id), op=col?.derivation;
        const details=el('details');details.append(el('summary',`Interval diagnostics — ${col?.title||d.column_id} (${col?.unit||''})`));
        details.append(el('p',`Counts cover all ${state.profile.coverage.row_count} rows. Negative intervals may overlap computed or rollover counts. Policy: ${op?.negative_policy||'unknown'}. All issue identities are retained in the extraction provenance.`));
        const issues=(d.issues||[]).filter(issue=>pageRows.has(issue.row_id));
        details.append(el('p',`${issues.length} flagged intervals on this display page.`));
        const list=el('ul');for(const issue of issues){const rowIssue=el('li',`Row ${pageRows.get(issue.row_id)}: ${issueLabels[issue.code]||issue.code}`);rowIssue.title=issue.row_id;list.append(rowIssue);}details.append(list);item.append(details);
      }return item;
    }));
    renderGrid();
  }
  async function refresh(proposed,page,clear=false,action='page',initial=null){
    if(busy||dead||editing)return;const refocus=grid.contains(doc.activeElement);busy=true;invalidate();controls();status.textContent='Replaying working matrix…';
    try{
      const result=initial||await preview({source:workbenchClone(source),operations:workbenchClone(proposed),page,page_size:pageSize});if(dead)return;
      if(result?.schema!=='pah-shared.matrix-workbench-preview@1'||!equalSource(result.source,source)||!equalSource(result.profile?.source,result.working_source))throw Error('Invalid or stale working preview');
      validateMatrixColumnProfile(result.profile);
      const ids=result.columns.map(c=>c.id), oldIds=new Set(state?.columns.map(c=>c.id)||[]);
      const rebuild=!state||clear||!equalSource(state.working_source,result.working_source);
      const previousProposal=!clear&&rebuild&&inspector?.getProposal();
      const added=ids.filter(id=>!oldIds.has(id));
      const proposal=previousProposal?{order:[...previousProposal.order.filter(id=>ids.includes(id)),...added],selected:[...previousProposal.selected.filter(id=>ids.includes(id)),...added]}:null;
      if(clear||!state)layout=ids;else layout=[...layout.filter(id=>ids.includes(id)),...ids.filter(id=>!oldIds.has(id))];
      if(action==='undo')redoStack.push(ops.at(-1));else if(action==='redo')redoStack.pop();else if(action==='edit'||action==='reset')redoStack=[];
      if(!state||state.page!==result.page||clear)active=anchor=null;
      if(clear){start.value='';end.value='';negative.value='missing';}
      state=result;ops=workbenchClone(result.operations);invalidate();render(rebuild,proposal);status.textContent='Working preview updated. Original source unchanged.';return true;
    }catch(e){if(!dead)status.textContent=e.message;return false;}finally{busy=false;if(!dead){controls();if(refocus&&active)cellAt(active.r,active.c)?.focus({preventScroll:true});}}
  }
  async function exportMatrix(){
    if(busy||dead||!state||!layout.length)return;busy=true;invalidate();controls();status.textContent='Finalizing complete matrix…';
    try{const format=fmt.value;const result=await finalize({source:workbenchClone(source),working_source:workbenchClone(state.working_source),operations:workbenchClone(ops),column_ids:[...layout],row_ids:null,format});if(dead)return;if(result?.schema!=='pah-shared.matrix-delimited-export@1'||typeof result.text!=='string'||result.manifest?.format!==format)throw Error('Invalid export response');exported=result;downloads.append(button(`Download ${format.toUpperCase()}`,()=>download(result.text,`matrix.${format}`,'text/plain;charset=utf-8')),button('Download matrix manifest JSON',()=>download(JSON.stringify(result.manifest,null,2),`matrix.${format}.matrix.json`,'application/json')));status.textContent='Extraction ready. Keep the table and its .matrix.json companion together with matching filenames for lossless reopening. Raw text is preserved; use a safe text import in spreadsheets.';}catch(e){if(!dead)status.textContent=e.message;}finally{busy=false;if(!dead)controls();}
  }
  async function registerMatrix(){
    if(busy||editing||dead||!state||!layout.length||typeof register!=='function')return;
    busy=true;invalidate();controls();status.textContent='Saving complete matrix…';
    try{
      const result=await register({source:workbenchClone(source),working_source:workbenchClone(state.working_source),operations:workbenchClone(ops),column_ids:[...layout],row_ids:null,format:fmt.value});
      if(dead)return;
      if(typeof result?.message!=='string'||!Array.isArray(result.links))throw Error('Invalid dataset registration response');
      status.textContent=result.message;
      for(const [label,url] of result.links){
        if(typeof label!=='string'||typeof url!=='string'||!url.startsWith('/')||url.startsWith('//')||url.includes('\\'))continue;
        const link=el('a',label);link.href=url;downloads.append(link,doc.createTextNode(' '));
      }
    }catch(e){if(!dead)status.textContent=e.message;}finally{busy=false;if(!dead)controls();}
  }
  fmt.addEventListener('change',invalidate);
  const tools=el('section');tools.className='matrix-working-tools';tools.append(el('h3','Working transformations'),labelled('Operation',operation),durationFields,targetFields,nameField,typeField,cellFields,apply,undo,redo,reset,recipe,diagnostics);
  const nav=el('div');nav.className='matrix-pagination';nav.append(prior,pageLabel,next);
  const exportArea=el('section');exportArea.append(el('h3','Final extraction'),el('p','Exports all source rows in the explicitly applied column layout; paging is inspection only.'),labelled('Format',fmt),exportButton);if(typeof register==='function')exportArea.append(registerButton);exportArea.append(downloads);
  root.classList.add('ps-matrix-workspace');const gridTools=el('div');gridTools.className='matrix-toolbar';gridTools.append(copyButton,editNull,inspectButton,el('span','Double-click or type to edit; Enter, Tab or leaving the cell commits; Escape cancels. Shift-click or drag selects a range. Paste applies to the visible page only. ∅ denotes explicit null; — denotes absent. Empty text is blank. Clipboard TSV copies missing values as blank; finalized extraction preserves them.'));
  root.replaceChildren(status,inspectorRoot,tools,gridTools,gridWrap,nav,exportArea);updateOperation();const ready=refresh([],0,false,'page',initialPreview);
  return {ready,getLayout:()=>[...layout],getOperations:()=>workbenchClone(ops),getExport:()=>exported&&workbenchClone(exported),destroy:()=>{dead=true;inspector?.destroy();root.replaceChildren();}};
}
