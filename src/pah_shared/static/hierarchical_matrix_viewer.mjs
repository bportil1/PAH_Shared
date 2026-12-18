/** HDM-04: opt-in read-only hierarchical cell browser.
 * Owner callbacks authorize all source reads and return paged, revision-bound
 * results. No parsing, file access, mutation, or whole-tree fetch happens here.
 */
export const HIERARCHICAL_VIEWER_SCHEMA = 'pah-shared.hierarchical-datamatrix@1';
const CHILDREN_SCHEMA = 'pah-shared.hierarchical-children-page@1';
const TABLE_SCHEMA = 'ml-lab.hierarchical-table-page@1';
const RAW_SCHEMA = 'ml-lab.hierarchical-raw@1';
const SELECTION_SCHEMA = 'pah-shared.hierarchical-selection@1';
const SELECTION_PREVIEW_SCHEMA = 'pah-shared.hierarchical-selection-preview@1';
const EXTRACTION_SCHEMA = 'pah-shared.hierarchical-subtree-extract@1';
const isObject = x => x !== null && typeof x === 'object' && !Array.isArray(x);
const sameSource = (a,b) => isObject(a) && isObject(b) && ['owner','artifact_id','revision'].every(k=>a[k]===b[k]);
const isContainer = node => node?.kind === 'array' || node?.kind === 'object';
const isCount = n => Number.isSafeInteger(n) && n >= 0;
const clone = x => JSON.parse(JSON.stringify(x));
function requireValid(ok,message){if(!ok)throw Error(`Invalid owner hierarchy response: ${message}`);}

/** One mounted viewer per root; state never leaks between workspace instances. */
export function mountHierarchicalMatrixViewer(root,{open,children,table,raw,previewSelection,extractSelection,onExtracted,pageSize=40}={}) {
  if(!root || typeof root.replaceChildren!=='function' || ![open,children,table,raw].every(x=>typeof x==='function') || !Number.isSafeInteger(pageSize)||pageSize<=0)
    throw new TypeError('Hierarchical viewer requires a DOM root, owner callbacks, and positive pageSize');
  const doc=root.ownerDocument;
  const el=(tag,text='')=>{const node=doc.createElement(tag);node.textContent=String(text);return node;};
  const button=(label,action)=>{const b=el('button',label);b.type='button';b.addEventListener('click',action);return b;};
  let disposed=false,epoch=0,binding=null,active=null,view='tree',offset=0,loading=false,nextAvailable=false;
  const nodes=new Map(), paths=new Map(), parentIds=new Map(), pages=new Map();
  const selectedRoots=new Map();let selectionOffset=0,selectionBusy=false,selectionRevision=0;
  if(previewSelection!==undefined && typeof previewSelection!=='function')
    throw new TypeError('previewSelection must be an owner callback');
  if(extractSelection!==undefined && (typeof extractSelection!=='function' || typeof onExtracted!=='function' || !previewSelection))
    throw new TypeError('extractSelection requires previewSelection and onExtracted callbacks');
  const head=el('div'),tabs=el('div'),location=el('nav'),content=el('div'),status=el('p','Select a matrix cell and choose Inspect structured cell.');
  const selectionBar=el('section'),selectionStatus=el('p','No subtrees selected.'),selectionResults=el('div');
  selectionBar.className='hdm-viewer-selection';selectionBar.setAttribute('aria-label','Subtree selection');
  selectionStatus.setAttribute('role','status');selectionStatus.setAttribute('aria-live','polite');
  head.className='hdm-viewer-header';tabs.className='hdm-viewer-tabs';location.className='hdm-viewer-breadcrumbs';
  content.className='hdm-viewer-content';status.setAttribute('role','status');status.setAttribute('aria-live','polite');
  const up=button('Parent',()=>{const id=parentIds.get(active);if(id)selectNode(id);});
  const back=button('Previous',()=>{if(offset>0){offset=Math.max(0,offset-pageSize);render();}});
  const forward=button('Next',()=>{offset+=pageSize;render();});
  const treeTab=button('Hierarchy',()=>changeView('tree'));
  const tableTab=button('Table',()=>changeView('table'));
  const rawTab=button('Raw',()=>changeView('raw'));
  for(const [tab,name] of [[treeTab,'tree'],[tableTab,'table'],[rawTab,'raw']]){tab.dataset.view=name;tabs.append(tab);}
  head.append(el('h3','Structured cell browser'),up);root.replaceChildren(head,location,tabs,status,content);
  const addSelected=button('Select current subtree',()=>markSelected(active));
  const removeSelected=button('Remove current subtree',()=>unmarkSelected(active));
  const clearSelected=button('Clear selection',()=>{selectedRoots.clear();invalidateSelection();selectionStatus.textContent='No subtrees selected.';drawSelectionControls();});
  const previewSelected=button('Preview selected',()=>loadSelectionPreview(0));
  const extractSelected=button('Extract selected subtrees',()=>extractCurrentSelection());
  const sampleBack=button('Previous preview page',()=>loadSelectionPreview(Math.max(0,selectionOffset-pageSize)));
  const sampleForward=button('Next preview page',()=>loadSelectionPreview(selectionOffset+pageSize));
  if(previewSelection){selectionBar.append(el('h4','Subtree selection (read-only)'),
    addSelected,removeSelected,clearSelected,previewSelected,
    ...(extractSelection?[extractSelected]:[]),selectionStatus,selectionResults);
    root.append(selectionBar);}
  function keyPath(segments){return JSON.stringify(segments);}
  function ancestor(a,b){return a.length<=b.length && a.every((seg,i)=>keyPath([seg])===keyPath([b[i]]));}
  function invalidateSelection(){selectionRevision++;selectionOffset=0;selectionResults.replaceChildren();}
  function drawSelectionControls(){
    if(!previewSelection)return;
    addSelected.disabled=!binding||!active||loading||selectionBusy;
    removeSelected.disabled=!active||!selectedRoots.has(active)||selectionBusy;
    clearSelected.disabled=!selectedRoots.size||selectionBusy;
    previewSelected.disabled=!binding||!selectedRoots.size||selectionBusy;
    extractSelected.disabled=!extractSelection||!binding||!selectedRoots.size||selectionBusy;
  }
  function markSelected(id){
    if(!previewSelection||!binding||!nodes.has(id)||selectionBusy)return false;
    const path=paths.get(id);
    if(selectedRoots.has(id)){selectionStatus.textContent='This subtree is already selected.';return false;}
    for(const selected of selectedRoots.values()){
      if(ancestor(selected.segments,path)||ancestor(path,selected.segments)){
        selectionStatus.textContent='Selection overlaps an existing ancestor or descendant. Remove it first.';
        return false;
      }
    }
    selectedRoots.set(id,{node_id:id,segments:clone(path)});
    invalidateSelection();selectionStatus.textContent=`${selectedRoots.size} disjoint subtree root(s) selected.`;
    drawSelectionControls();return true;
  }
  function unmarkSelected(id){
    if(!selectedRoots.delete(id))return false;
    invalidateSelection();selectionStatus.textContent=selectedRoots.size?`${selectedRoots.size} subtree root(s) selected.`:'No subtrees selected.';
    drawSelectionControls();return true;
  }
  function selectionRecipe(){
    if(!binding||!selectedRoots.size)return null;
    return {schema:SELECTION_SCHEMA,source:clone({owner:binding.source.owner,
      artifact_id:binding.source.artifact_id,revision:binding.source.revision}),
      matrix_id:binding.matrix_id,cell:{row_id:binding.row_id,column_id:binding.column_id},
      mode:'complete_subtree',roots:[...selectedRoots.values()].map(clone)};
  }
  async function extractCurrentSelection(){
    if(!extractSelection||!binding||!selectedRoots.size||selectionBusy)return;
    const recipe=selectionRecipe(),revision=selectionRevision,source=clone(binding.source);
    selectionBusy=true;drawSelectionControls();
    selectionStatus.textContent='Reauthorizing and extracting selected complete subtrees…';
    try{
      const result=await extractSelection({mode:'extract',source,
        row_id:binding.row_id,column_id:binding.column_id,selection:recipe});
      if(disposed||revision!==selectionRevision||!binding)return;
      requireValid(result?.schema===EXTRACTION_SCHEMA && result.scope==='detached_unpublished' &&
        sameSource(result.source,source) && result.matrix_id===binding.matrix_id &&
        result.cell?.row_id===binding.row_id && result.cell?.column_id===binding.column_id &&
        JSON.stringify(result.selection)===JSON.stringify(recipe) &&
        Array.isArray(result.roots) && result.roots.length===recipe.roots.length &&
        typeof result.artifact_id==='string' &&
        result.derived_source?.artifact_id===result.artifact_id &&
        typeof result.content_fingerprint==='string', 'detached extraction identity');
      for(let i=0;i<result.roots.length;i++){
        const extracted=result.roots[i],selected=recipe.roots[i];
        requireValid(extracted?.source_node_id===selected.node_id &&
          JSON.stringify(extracted.source_segments)===JSON.stringify(selected.segments) &&
          typeof extracted.json_text==='string' && typeof extracted.content_sha256==='string' &&
          typeof extracted.extracted_root_id==='string', 'extracted root binding');
      }
      // Owner subsequently validates hashes and JSON before detached browsing;
      // these UI checks are not cryptographic authentication of the response.
      await onExtracted(clone(result));
      if(!disposed&&revision===selectionRevision){
        selectionStatus.textContent=`Extracted ${result.roots.length} detached subtree(s). Source unchanged; artifact is not yet registered.`;
      }
    }catch(error){if(!disposed&&revision===selectionRevision)selectionStatus.textContent=error.message||String(error);}
    finally{selectionBusy=false;drawSelectionControls();}
  }
  async function loadSelectionPreview(at){
    if(!previewSelection||!binding||!selectedRoots.size||selectionBusy)return;
    const recipe=selectionRecipe(),revision=selectionRevision,source=clone(binding.source);
    selectionBusy=true;drawSelectionControls();selectionStatus.textContent='Validating selected subtrees against original source…';
    try{
      const result=await previewSelection({mode:'selection_preview',source,
        row_id:binding.row_id,column_id:binding.column_id,selection:recipe,
        sample_offset:at,sample_limit:pageSize});
      if(disposed||revision!==selectionRevision||!binding)return;
      requireValid(result?.schema===SELECTION_PREVIEW_SCHEMA && result.scope==='whole_cell_read_only' &&
        sameSource(result.source,source) && result.matrix_id===binding.matrix_id &&
        result.cell?.row_id===binding.row_id && result.cell?.column_id===binding.column_id &&
        JSON.stringify(result.selection)===JSON.stringify(recipe),'stale selection preview identity');
      const counts=result.totals,samples=result.samples;
      requireValid(isObject(counts) && ['source_nodes','included_nodes','excluded_nodes','included_record_nodes',
        'source_record_nodes','included_null_nodes','included_absent_peer_fields'].every(key=>isCount(counts[key])) &&
        counts.source_nodes===counts.included_nodes+counts.excluded_nodes &&
        isObject(samples) && isObject(samples.included) && isObject(samples.excluded) &&
        samples.limit===pageSize && samples.included.offset===at && samples.excluded.offset===at,
        'selection preview coverage');
      const panel=el('div');panel.className='hdm-viewer-preview';
      panel.append(el('strong',`Included ${counts.included_nodes} / ${counts.source_nodes} nodes; excluded ${counts.excluded_nodes}.`),
        el('p',`Records (object entries in arrays): ${counts.included_record_nodes} / ${counts.source_record_nodes}. `+
          `Explicit nulls: ${counts.included_null_nodes}. Missing peer fields: ${counts.included_absent_peer_fields}.`),
        el('p',`${recipe.roots.length} disjoint root(s); source revision pinned. Selection only — no extraction.`));
      for(const side of ['included','excluded']){
        const entry=samples[side];requireValid(Array.isArray(entry.items) && entry.items.length<=pageSize &&
          (entry.next_offset===null||isCount(entry.next_offset)),'selection preview sample');
        const list=el('ul');for(const item of entry.items){
          requireValid(typeof item?.node_id==='string'&&typeof item?.label==='string'&&
            typeof item?.kind==='string'&&Array.isArray(item?.segments),'sample identity');
          list.append(el('li',`${item.label} · ${item.kind} · ${item.node_id}`));
        }
        panel.append(el('h5',`${side==='included'?'Included':'Excluded'} node identities (page ${at+1})`),list);
      }
      sampleBack.disabled=at===0;sampleForward.disabled=
        samples.included.next_offset===null && samples.excluded.next_offset===null;
      panel.append(sampleBack,sampleForward);
      selectionResults.replaceChildren(panel);selectionOffset=at;
      selectionStatus.textContent='Preview verified. No source or dataset was modified.';
    }catch(error){if(!disposed&&revision===selectionRevision){selectionResults.replaceChildren();selectionStatus.textContent=error.message||String(error);}}
    finally{selectionBusy=false;drawSelectionControls();}
  }
  const pageKey=(id,at)=>`${JSON.stringify(id)}:${at}`;
  const request=(mode,node,at=offset)=>({mode,source:clone(binding.source),row_id:binding.row_id,
    column_id:binding.column_id,node_id:node.id,segments:clone(paths.get(node.id)),offset:at,limit:pageSize});
  const showError=e=>{if(!disposed)status.textContent=e instanceof Error?e.message:String(e);};
  const visible=token=>!disposed && token===epoch;
  function busyUI(flag){loading=flag;up.disabled=flag||!parentIds.has(active);back.disabled=flag||offset===0;forward.disabled=flag||!nextAvailable;}
  function changeView(next){if(disposed||!binding||loading)return;view=next;offset=0;render();}
  function selectNode(id){if(!nodes.has(id)||disposed)return;active=id;offset=0;view='tree';render();}
  function crumbs(){
    location.replaceChildren();if(!binding||!active)return;
    const chain=[],visited=new Set();let id=active;
    while(id!==null&&nodes.has(id)&&!visited.has(id)){visited.add(id);chain.push(nodes.get(id));id=parentIds.get(id)??null;}
    for(const node of chain.reverse())location.append(button(node.label,()=>selectNode(node.id)));
  }
  function renderChrome(){
    crumbs();for(const tab of [treeTab,tableTab,rawTab]){
      tab.setAttribute('aria-pressed',String(tab.dataset.view===view));tab.disabled=loading;
    }
    up.disabled=loading||!parentIds.has(active);drawSelectionControls();
  }
  function remember(page,parent){
    requireValid(isObject(page) && page.schema===CHILDREN_SCHEMA,'child-page schema');
    requireValid(sameSource(page.source,binding.source) && page.matrix_id===binding.matrix_id && page.parent_id===parent.id,
      'stale source, matrix or parent');
    requireValid((page.children_ref??null)===(parent.children_ref??null) && page.offset===offset,'stale child-page locator/offset');
    requireValid(Array.isArray(page.items) && page.items.length<=pageSize && isCount(page.total) && isCount(page.offset),'child-page counts');
    requireValid(page.total===parent.child_count && page.offset+page.items.length<=page.total,'child count changed');
    requireValid(page.next_offset===(page.offset+page.items.length<page.total?page.offset+page.items.length:null),'continuation');
    const pending=[],seenPageIds=new Set();
    for(let i=0;i<page.items.length;i++){
      const item=page.items[i],node=item?.node;
      requireValid(item.position===offset+i && isObject(node) && typeof node.id==='string' && !!node.id &&
        node.parent_id===parent.id && typeof node.label==='string','child identity/order');
      const segment=node.segment,kind=parent.kind==='array'?'index':'key';
      requireValid(isObject(segment)&&Object.keys(segment).length===1&&Object.hasOwn(segment,kind)&&
        (kind==='index'?segment.index===item.position:typeof segment.key==='string'&& !segment.key.includes('\0')),'child segment');
      requireValid(!seenPageIds.has(node.id),'duplicate node identity on page');
      seenPageIds.add(node.id);
      const existing=nodes.get(node.id);
      requireValid(!existing||JSON.stringify(existing)===JSON.stringify(node),'conflicting child identity');
      pending.push({node,segments:[...paths.get(parent.id),clone(segment)]});
    }
    // Commit atomically after verifying the entire page.
    for(const item of pending){nodes.set(item.node.id,clone(item.node));paths.set(item.node.id,item.segments);parentIds.set(item.node.id,parent.id);}
    pages.set(pageKey(parent.id,offset),clone(page));
  }
  async function getPage(node,token){
    const key=pageKey(node.id,offset);
    if(!pages.has(key)){
      const result=await children(request('children',node));
      if(!visible(token))return null;
      remember(result,node);
    }
    return pages.get(key);
  }
  function pager(total,next){
    const nav=el('div');nav.className='hdm-viewer-pagination';
    nav.append(back,el('span',`${total===0?0:offset+1}–${Math.min(total,offset+pageSize)} of ${total}`),forward);
    nextAvailable=next!==null;back.disabled=loading||offset===0;forward.disabled=loading||!nextAvailable;
    return nav;
  }
  function valueLabel(node){
    return Object.hasOwn(node,'inline_value') ? JSON.stringify(node.inline_value) :
      isContainer(node)?`${node.kind} · ${node.child_count??'?'} children`:`${node.kind} (owner held)`;
  }
  function renderTree(page,parent){
    const list=el('ul');list.className='hdm-viewer-tree';
    for(const {node} of page.items){
      const li=el('li'),b=button(node.label,()=>selectNode(node.id));
      b.className='hdm-viewer-node';li.append(b,el('small',` ${node.kind} · ${valueLabel(node)}`));
      list.append(li);
    }
    content.replaceChildren(el('p',`${parent.label} · ${parent.kind} · direct children`),list,pager(page.total,page.next_offset));
  }
  function renderTable(page,parent){
    requireValid(isObject(page)&&page.schema===TABLE_SCHEMA&&sameSource(page.source,binding.source)&&page.parent_id===parent.id&&page.offset===offset,'table source/offset');
    requireValid(Array.isArray(page.columns)&&page.columns.every(s=>typeof s==='string')&&Array.isArray(page.rows)&&
      page.rows.length<=pageSize&&page.scope==='page_only_not_materialized','table page');
    const wrap=el('div'),grid=el('table'),head=el('thead'),tr=el('tr');
    for(const heading of ['Child',...page.columns])tr.append(el('th',heading));head.append(tr);const body=el('tbody');
    for(const row of page.rows){
      requireValid(isObject(row)&&typeof row.id==='string'&&typeof row.label==='string'&&Array.isArray(row.cells)&&row.cells.length===page.columns.length,'table row');
      const tr=el('tr');tr.append(el('th',row.label));
      for(const cell of row.cells){
        requireValid(isObject(cell)&&(cell.state==='absent'||cell.state==='present')&&typeof cell.text==='string','table cell');
        const td=el('td',cell.text);td.dataset.state=cell.state;td.dataset.kind=cell.kind??'';
        tr.append(td);
      }body.append(tr);
    }
    grid.append(head,body);wrap.className='hdm-viewer-table-scroll';wrap.append(grid);
    content.replaceChildren(el('p','Read-only preview of this page only; not a materialized child DataMatrix.'),wrap,pager(page.total,page.next_offset));
  }
  async function render(){
    if(disposed||!binding||!active)return;const token=++epoch,node=nodes.get(active);
    renderChrome();busyUI(true);status.textContent='Loading selected view…';content.replaceChildren();
    try{
      if(view==='raw'){
        const result=await raw(request('raw',node,0));if(!visible(token))return;
        requireValid(result?.schema===RAW_SCHEMA&&sameSource(result.source,binding.source)&&result.node_id===node.id&&typeof result.text==='string','raw node');
        const note=el('p',result.exact_original?'Exact original source cell text.':'Normalized JSON for this descendant; not the original source substring.');
        const pre=el('pre',result.text);pre.className='hdm-viewer-raw';content.replaceChildren(note,pre);
      }else if(!isContainer(node)){
        content.replaceChildren(el('p',`${node.kind}: ${valueLabel(node)}`));
      }else if(view==='table'){
        const result=await table(request('table',node));if(!visible(token))return;
        renderTable(result,node);
      }else{
        const result=await getPage(node,token);if(!visible(token)||!result)return;
        renderTree(result,node);
      }
      status.textContent=`${node.label} · ${node.kind} · source revision pinned`;
    }catch(error){if(visible(token))showError(error);}finally{if(visible(token)){busyUI(false);renderChrome();}}
  }
  async function inspect({source,row_id,column_id}={}){
    if(disposed)return false;
    const token=++epoch;binding=null;active=null;nodes.clear();paths.clear();parentIds.clear();pages.clear();
    selectedRoots.clear();invalidateSelection();selectionStatus.textContent='No subtrees selected.';drawSelectionControls();
    content.replaceChildren();status.textContent='Inspecting original source cell…';nextAvailable=false;busyUI(true);
    try{
      const result=await open({mode:'open',source:clone(source),row_id,column_id});if(!visible(token))return false;
      requireValid(result?.schema==='ml-lab.structured-cell-inspection@1' && sameSource(result.source,source) &&
        result.row_id===row_id&&result.column_id===column_id,'cell inspection');
      if(result.status!=='parsed'){
        status.textContent=`Cannot inspect as JSON: ${result.diagnostic?.message||result.status}`;
        return false;
      }
      const hdm=result.hierarchical_matrix,cell=hdm?.cells?.[0],node=hdm?.nodes?.[0];
      requireValid(hdm?.schema===HIERARCHICAL_VIEWER_SCHEMA && sameSource(hdm.source,source) &&
        hdm.cells.length===1&&hdm.nodes.length>=1&&cell.row_id===row_id&&cell.column_id===column_id &&
        cell.root_id===node.id&&node.parent_id===null,'HDM root reference');
      binding={source:clone(source),matrix_id:hdm.matrix_id,row_id,column_id};
      nodes.set(node.id,clone(node));paths.set(node.id,[]);active=node.id;view='tree';offset=0;
      await render();return true;
    }catch(error){if(visible(token))showError(error);return false;}
    finally{if(!disposed&&!binding)busyUI(false);}
  }
  return {inspect,getState:()=>({active,view,offset,source:binding?clone(binding.source):null,
      selectedRoots:[...selectedRoots.values()].map(clone),selectionOffset}),
    selectNode,changeView,markSelected,unmarkSelected,selectionRecipe,
    previewSelected:()=>loadSelectionPreview(0),
    destroy:()=>{disposed=true;epoch++;selectionRevision++;nodes.clear();paths.clear();parentIds.clear();pages.clear();selectedRoots.clear();root.replaceChildren();}};
}
