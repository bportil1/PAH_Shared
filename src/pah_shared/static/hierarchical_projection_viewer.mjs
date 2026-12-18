/** HDM-08: generic, explicit, read-only projection planner for detached subtrees.
 * All data is obtained through injected owner callbacks. Nothing is persisted.
 */
export const PROJECTION_PLAN_SCHEMA='pah-shared.hierarchical-projection-plan@1';
const isObj=x=>x!==null&&typeof x==='object'&&!Array.isArray(x);
const clone=x=>JSON.parse(JSON.stringify(x));
const valid=(ok,msg)=>{if(!ok)throw Error(`Invalid hierarchical projection: ${msg}`);};
const key=x=>JSON.stringify(x);

export function mountHierarchicalProjectionViewer(root,{rootPreview,preview,materialize,inspectCell,pageSize=40}={}){
  if(!root||typeof root.replaceChildren!=='function'||![rootPreview,preview,materialize,inspectCell].every(x=>typeof x==='function')||
    !Number.isSafeInteger(pageSize)||pageSize<1)throw TypeError('Projection viewer requires root, callbacks and positive pageSize');
  const doc=root.ownerDocument,el=(tag,value='')=>{const x=doc.createElement(tag);x.textContent=String(value);return x;};
  const button=(label,action)=>{const x=el('button',label);x.type='button';x.addEventListener('click',action);return x;};
  const title=el('h3','Subtree projection (temporary)'),note=el('p','Select roots, records and columns. Column order is explicit. Preview does not save or modify data.'),
    status=el('p','Open a detached extraction to begin.'),rootBox=el('div'),columnBox=el('div'),filterBox=el('div'),
    actionBox=el('div'),output=el('div');
  status.setAttribute('role','status');status.setAttribute('aria-live','polite');
  actionBox.className='hdm-viewer-tabs';
  const previewButton=button('Preview selected projection',()=>run(false)),fullButton=button('Materialize complete projected DataMatrix',()=>run(true));
  actionBox.append(previewButton,fullButton);root.replaceChildren(title,note,rootBox,columnBox,filterBox,actionBox,status,output);
  let artifact=null,fields=[],selectedFields=[],rootChoices=[],rootInfo=new Map(),selectedRows=new Map(),filterSelected=false,
    currentRoot=0,offset=0,epoch=0,disposed=false,busy=false,lastMatrix=null,plan=null;
  const tell=x=>{if(!disposed)status.textContent=String(x);};
  const enabledRoots=()=>rootChoices.filter(r=>r.enabled).map(r=>r.index);
  const allowedFields=()=>rootInfo.get(enabledRoots()[0])?.columns.map(c=>c.key)||fields;
  function resetResult(){lastMatrix=null;plan=null;output.replaceChildren();}
  function checkRoot(m,rootIndex){
    valid(isObj(m)&&Array.isArray(m.columns)&&Array.isArray(m.rows)&&
      m.provenance?.root_index===rootIndex&&m.provenance?.extraction_artifact_id===artifact.artifact_id,
      'invalid owner child matrix');return m;
  }
  async function fetchRoot(index,at=0){
    if(!rootInfo.has(index)){
      const p=checkRoot(await rootPreview({artifact,rootIndex:index,offset:0,limit:pageSize}),index);
      rootInfo.set(index,{columns:p.columns});
      if(index===currentRoot&&at===0)return p;
    }
    return checkRoot(await rootPreview({artifact,rootIndex:index,offset:at,limit:pageSize}),index);
  }
  function renderRoots(){
    rootBox.replaceChildren(el('h4','Extraction roots'));
    rootChoices.forEach(r=>{
      const label=el('label'),check=doc.createElement('input');check.type='checkbox';check.checked=r.enabled;
      check.addEventListener('change',async()=>{
        if(busy){check.checked=r.enabled;return;}
        if(!check.checked&&enabledRoots().length===1){check.checked=true;tell('Keep at least one extraction root selected.');return;}
        r.enabled=check.checked;resetResult();
        if(r.enabled){try{await fetchRoot(r.index);}catch(err){r.enabled=false;check.checked=false;tell(err.message);return;}}
        const allowed=allowedFields();selectedFields=selectedFields.filter(f=>allowed.includes(f));
        if(!selectedFields.length)selectedFields=[...allowed];
        if(!enabledRoots().includes(currentRoot)){currentRoot=enabledRoots()[0];offset=0;}
        renderColumns();renderFilter();showRows().catch(err=>tell(err.message));
      });
      label.append(check,` ${artifact.roots[r.index].label} [${r.index}] `);rootBox.append(label);
    });
  }
  function renderColumns(){
    columnBox.replaceChildren(el('h4','Selected columns (output order)'));
    const available=allowedFields();
    for(const field of available){
      const row=el('div'),label=el('label'),check=doc.createElement('input');check.type='checkbox';check.checked=selectedFields.includes(field);
      check.addEventListener('change',()=>{
        if(check.checked&&!selectedFields.includes(field))selectedFields.push(field);
        if(!check.checked)selectedFields=selectedFields.filter(x=>x!==field);
        resetResult();renderColumns();
      });
      label.append(check,` ${field || '(empty key)'}`);row.append(label);
      if(check.checked){
        const pos=selectedFields.indexOf(field);
        const up=button('↑',()=>move(field,-1)),down=button('↓',()=>move(field,1));
        up.disabled=pos===0;down.disabled=pos===selectedFields.length-1;
        up.setAttribute('aria-label',`Move ${field} earlier`);down.setAttribute('aria-label',`Move ${field} later`);
        row.append(up,down);
      }
      columnBox.append(row);
    }
    columnBox.append(el('p',`Output order: ${selectedFields.join(' → ') || '(none)'}`));
  }
  function move(field,delta){
    const from=selectedFields.indexOf(field),to=from+delta;
    if(to<0||to>=selectedFields.length)return;
    [selectedFields[from],selectedFields[to]]=[selectedFields[to],selectedFields[from]];
    resetResult();renderColumns();
  }
  function renderFilter(){
    filterBox.replaceChildren(el('h4','Record filtering'));
    const choice=el('label'),check=doc.createElement('input');check.type='checkbox';check.checked=filterSelected;
    check.addEventListener('change',()=>{filterSelected=check.checked;resetResult();showRows().catch(err=>tell(err.message));});
    choice.append(check,' Include only checked records (across pages)');filterBox.append(choice);
    const selector=doc.createElement('select');
    for(const index of enabledRoots()){
      const option=el('option',artifact.roots[index].label+` [${index}]`);option.value=String(index);option.selected=index===currentRoot;selector.append(option);
    }
    selector.addEventListener('change',()=>{currentRoot=Number(selector.value);offset=0;showRows().catch(err=>tell(err.message));});
    filterBox.append(selector);
    const recordList=el('div');recordList.className='hdm-projection-records';recordList.dataset.role='record-list';filterBox.append(recordList);
  }
  async function showRows(){
    if(!artifact||disposed)return;
    const token=++epoch,index=currentRoot,at=offset;
    try{
      const page=await fetchRoot(index,at);
      if(disposed||token!==epoch)return;
      const list=filterBox.querySelector('[data-role="record-list"]');if(!list)return;
      list.replaceChildren();
      for(const row of page.rows){
        const label=el('label'),check=doc.createElement('input');check.type='checkbox';
        const selected=selectedRows.get(index)||new Map();check.checked=selected.has(key(row.segment));check.disabled=!filterSelected;
        check.addEventListener('change',()=>{
          let rows=selectedRows.get(index);if(!rows){rows=new Map();selectedRows.set(index,rows);}
          if(check.checked)rows.set(key(row.segment),clone(row.segment));else rows.delete(key(row.segment));resetResult();
        });
        label.append(check,` ${row.label}`);list.append(label);
      }
      const nav=el('div'),prev=button('Previous records',()=>{offset=Math.max(0,offset-pageSize);showRows().catch(err=>tell(err.message));}),
        next=button('Next records',()=>{offset+=pageSize;showRows().catch(err=>tell(err.message));});
      prev.disabled=at===0;next.disabled=page.next_offset===null;
      nav.append(prev,el('span',` ${at+1}–${at+page.rows.length} of ${page.row_count} `),next);list.append(nav);
    }catch(err){if(!disposed&&token===epoch)tell(err.message);}
  }
  function makePlan(){
    valid(selectedFields.length>0,'select at least one column');
    const indexes=enabledRoots();valid(indexes.length>0,'select at least one root');
    const roots=indexes.map(index=>({root_index:index,
      row_segments:filterSelected?[...(selectedRows.get(index)?.values()||[])].map(clone):null}));
    return {schema:PROJECTION_PLAN_SCHEMA,extraction_artifact_id:artifact.artifact_id,
      extraction_fingerprint:artifact.content_fingerprint,roots,columns:[...selectedFields]};
  }
  function present(cell){
    if(cell.state==='absent')return '— (absent)';
    if(cell.kind==='array'||cell.kind==='object')return `${cell.kind} · inspect`;
    if(cell.kind==='string'){try{return JSON.parse(cell.json_text);}catch{return cell.json_text;}}
    return cell.json_text;
  }
  function renderMatrix(matrix){
    valid(isObj(matrix)&&matrix.schema==='pah-shared.hierarchical-child-datamatrix@1'&&
      matrix.projection==='explicit_subtree_projection'&&matrix.provenance?.projection_plan?.extraction_artifact_id===artifact.artifact_id,
      'projection response does not match extraction');
    valid(matrix.source?.artifact_id===matrix.matrix_id&&Array.isArray(matrix.columns)&&Array.isArray(matrix.rows),
      'projection matrix identity');
    valid(JSON.stringify(matrix.columns.map(c=>c.key))===JSON.stringify(plan.columns), 'column order changed');
    const table=el('table'),head=el('tr'),body=el('tbody');
    head.append(el('th','Record'));for(const col of matrix.columns)head.append(el('th',col.title));
    const thead=el('thead');thead.append(head);
    for(const row of matrix.rows){
      const tr=el('tr');tr.append(el('th',`${row.root_index}:${row.label}`));
      for(const col of matrix.columns){
        const td=el('td'),cell=row.cells[col.id];valid(isObj(cell),'missing typed cell');
        td.dataset.state=cell.state;td.append(el('span',present(cell)));
        if(cell.state==='present'){
          const inspect=button('Inspect',async()=>{
            try{await inspectCell({artifact,plan:clone(plan),source:matrix.source,root_index:row.root_index,
              row_id:row.id,column_id:col.id,row_segment:row.segment,column_key:col.key});
              tell('Projected cell opened in hierarchical browser.');
            }catch(err){tell(err.message);}
          });inspect.setAttribute('aria-label',`Inspect ${row.label} / ${col.title}`);td.append(' ',inspect);
        }
        tr.append(td);
      }
      body.append(tr);
    }
    table.append(thead,body);output.replaceChildren(table,el('p',`${matrix.rows.length} displayed / ${matrix.row_count} selected records · ${matrix.columns.length} columns · ${matrix.scope==='temporary_complete'?'complete in memory':'paged preview'} · not registered`));
  }
  async function run(complete){
    if(disposed||busy||!artifact)return;
    const token=++epoch;busy=true;previewButton.disabled=true;fullButton.disabled=true;
    try{
      plan=makePlan();tell(complete?'Materializing projection in memory…':'Preparing read-only projection preview…');
      const result=await (complete?materialize({artifact,plan:clone(plan)}):preview({artifact,plan:clone(plan),offset:0,limit:pageSize}));
      if(disposed||token!==epoch)return;
      valid(result.scope===(complete?'temporary_complete':'read_only_window'),'materialization scope');
      if(complete)valid(result.rows.length===result.row_count&&result.next_offset===null,'incomplete materialization');
      lastMatrix=result;renderMatrix(result);tell('Projection ready. Original extraction and source remain unchanged.');
    }catch(err){if(!disposed&&token===epoch){resetResult();tell(err.message||String(err));}}
    finally{busy=false;previewButton.disabled=false;fullButton.disabled=false;}
  }
  async function open({extraction,rootIndex=0}={}){
    if(disposed)return;
    valid(isObj(extraction)&&Array.isArray(extraction.roots)&&typeof extraction.artifact_id==='string'&&
      Number.isSafeInteger(rootIndex)&&rootIndex>=0&&rootIndex<extraction.roots.length,'extraction binding');
    epoch++;artifact=clone(extraction);rootInfo.clear();selectedRows.clear();filterSelected=false;
    rootChoices=artifact.roots.map((_,i)=>({index:i,enabled:i===rootIndex}));currentRoot=rootIndex;offset=0;resetResult();
    try{const first=await fetchRoot(rootIndex);fields=first.columns.map(c=>c.key);selectedFields=[...fields];
      renderRoots();renderColumns();renderFilter();await showRows();tell('Choose attributes and optional record filters.');}
    catch(err){tell(err.message);}
  }
  return {open,preview:()=>run(false),materialize:()=>run(true),
    getState:()=>({plan:plan&&clone(plan),projected:!!lastMatrix,selectedFields:[...selectedFields],
      filterSelected,roots:enabledRoots()}),
    destroy:()=>{disposed=true;epoch++;root.replaceChildren();}};
}
