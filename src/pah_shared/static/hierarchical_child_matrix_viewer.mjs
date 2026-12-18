/** HDM-07 generic temporary hierarchical child DataMatrix viewer.
 * Read-only projections, explicit full materialization, and owner-bound
 * structured-cell inspection. This never treats typed values as table-v1 data.
 */
export const CHILD_MATRIX_SCHEMA = 'pah-shared.hierarchical-child-datamatrix@1';
const valid=(yes,msg)=>{if(!yes)throw Error(`Invalid child DataMatrix: ${msg}`);};
const obj=x=>x!==null&&typeof x==='object'&&!Array.isArray(x);
const eq=(a,b)=>JSON.stringify(a)===JSON.stringify(b);
const copy=x=>JSON.parse(JSON.stringify(x));

export function mountHierarchicalChildMatrixViewer(root,{preview,materialize,inspectCell,pageSize=40}={}){
  if(!root||typeof root.replaceChildren!=='function'||![preview,materialize,inspectCell].every(f=>typeof f==='function')||
      !Number.isSafeInteger(pageSize)||pageSize<1)throw new TypeError('Child DataMatrix viewer requires a root and owner callbacks');
  const doc=root.ownerDocument;
  const el=(tag,text='')=>{const node=doc.createElement(tag);node.textContent=String(text);return node;};
  const btn=(name,cb)=>{const node=el('button',name);node.type='button';node.addEventListener('click',cb);return node;};
  const header=el('h3','Child DataMatrix (temporary)'),note=el('p','Preview only; explicit materialization stays in memory and does not register a dataset.'),
    status=el('p','Choose a detached extraction root.'),toolbar=el('div'),content=el('div');
  status.setAttribute('role','status');status.setAttribute('aria-live','polite');
  toolbar.className='hdm-viewer-tabs'; content.className='hdm-viewer-content';
  const prev=btn('Previous',()=>go(Math.max(0,offset-pageSize))),next=btn('Next',()=>go(offset+pageSize));
  const full=btn('Materialize complete child DataMatrix',()=>materializeFull());
  const reset=btn('Return to paged preview',()=>{complete=null;go(0);});
  toolbar.append(full,reset);root.replaceChildren(header,note,toolbar,status,content);
  let binding=null,offset=0,complete=null,disposed=false,epoch=0,busy=false;
  function checkMatrix(m,expectedScope){
    valid(obj(m)&&m.schema===CHILD_MATRIX_SCHEMA&&m.scope===expectedScope&&!m.registered,'schema/scope');
    valid(obj(m.source)&&typeof m.matrix_id==='string'&&m.source.artifact_id===m.matrix_id&&
      obj(m.provenance)&&m.provenance.extraction_artifact_id===binding.artifact.artifact_id&&
      m.provenance.root_index===binding.rootIndex,'origin identity');
    if(complete)valid(eq(complete.source,m.source),'source changed');
    valid(Array.isArray(m.columns)&&Array.isArray(m.rows)&&Number.isSafeInteger(m.row_count)&&
      m.row_count>=0&&Number.isSafeInteger(m.offset)&&m.offset>=0&&m.offset+m.rows.length<=m.row_count,'row metadata');
    valid(new Set(m.columns.map(c=>c.id)).size===m.columns.length&&
      m.columns.every(c=>obj(c)&&typeof c.id==='string'&&typeof c.key==='string'&&typeof c.title==='string'),'columns');
    const colIds=m.columns.map(c=>c.id);
    valid(new Set(m.rows.map(r=>r.id)).size===m.rows.length,'duplicate row IDs');
    for(const row of m.rows){
      valid(obj(row)&&typeof row.id==='string'&&obj(row.segment)&&obj(row.cells)&&
        colIds.every(id=>Object.hasOwn(row.cells,id))&&Object.keys(row.cells).length===colIds.length,'row structure');
      for(const c of m.columns){
        const cell=row.cells[c.id];
        valid(obj(cell)&&(cell.state==='absent'||cell.state==='present'),'cell state');
        if(cell.state==='absent')valid(Object.keys(cell).length===1,'absent cells cannot contain a value');
        else valid(typeof cell.kind==='string'&&typeof cell.json_text==='string'&&Array.isArray(cell.segments),'typed cell');
      }
    }
    return m;
  }
  function present(cell){
    if(cell.kind==='null')return 'null';
    if(cell.kind==='object'||cell.kind==='array')return `${cell.kind} · inspect nested value`;
    if(cell.kind==='string'){
      try{return JSON.parse(cell.json_text);}catch{return cell.json_text;}
    }
    return cell.json_text;
  }
  function draw(matrix){
    const table=el('table'),thead=el('thead'),tr=el('tr'),tbody=el('tbody'),wrap=el('div');
    wrap.className='hdm-viewer-table-scroll';
    for(const label of ['Record',...matrix.columns.map(c=>c.title)])tr.append(el('th',label));
    thead.append(tr);
    const rows=matrix.scope==='temporary_complete'?matrix.rows.slice(offset,offset+pageSize):matrix.rows;
    for(const row of rows){
      const tr=el('tr');tr.append(el('th',row.label));
      for(const column of matrix.columns){
        const cell=row.cells[column.id],td=el('td');td.dataset.state=cell.state;
        if(cell.state==='absent')td.textContent='— (absent)';
        else{
          td.dataset.kind=cell.kind;
          const value=el('span',present(cell));td.append(value);
          const open=btn('Inspect',async()=>{
            const token=++epoch;status.textContent='Inspecting child cell…';
            try{await inspectCell({artifact:binding.artifact,rootIndex:binding.rootIndex,
              source:matrix.source,row_id:row.id,column_id:column.id,
              row_segment:row.segment,column_key:column.key});
              if(!disposed&&token===epoch)status.textContent='Child cell opened in structural browser.';
            }catch(error){if(!disposed&&token===epoch)status.textContent=error.message;}
          });
          open.setAttribute('aria-label',`Inspect ${row.label} / ${column.title}`);td.append(' ',open);
        }
        tr.append(td);
      }
      tbody.append(tr);
    }
    table.append(thead,tbody);wrap.append(table);
    const end=offset+rows.length;
    const footer=el('p',`${matrix.row_count===0?0:offset+1}–${end} of ${matrix.row_count} records · ${matrix.columns.length} attributes · ${matrix.scope==='temporary_complete'?'materialized in memory':'paged preview'}`);
    prev.disabled=offset===0;next.disabled=end>=matrix.row_count;
    const pagination=el('div');pagination.className='hdm-viewer-pagination';pagination.append(prev,footer,next);
    content.replaceChildren(wrap,pagination);
    full.disabled=busy||matrix.scope==='temporary_complete';reset.disabled=busy||matrix.scope!=='temporary_complete';
    status.textContent=`${matrix.projection} · source bound · no dataset registration`;
  }
  async function go(at){
    if(!binding||disposed||busy)return;
    const token=++epoch;offset=at;busy=true;status.textContent='Loading child matrix records…';
    try{
      if(complete){draw(complete);return;}
      const page=checkMatrix(await preview({artifact:binding.artifact,rootIndex:binding.rootIndex,offset:at,limit:pageSize}),'read_only_window');
      if(disposed||token!==epoch)return;
      valid(page.offset===at&&page.rows.length<=pageSize,'page boundary');
      draw(page);
    }catch(error){if(!disposed&&token===epoch)status.textContent=error.message||String(error);}
    finally{busy=false;full.disabled=!!complete;reset.disabled=!complete;}
  }
  async function materializeFull(){
    if(!binding||disposed||busy)return;
    const token=++epoch;busy=true;full.disabled=true;status.textContent='Materializing complete in-memory child DataMatrix…';
    try{
      const result=checkMatrix(await materialize({artifact:binding.artifact,rootIndex:binding.rootIndex}),'temporary_complete');
      if(disposed||token!==epoch)return;
      valid(result.offset===0&&result.rows.length===result.row_count&&result.next_offset===null,'materialization completeness');
      complete=result;offset=0;draw(result);
    }catch(error){if(!disposed&&token===epoch)status.textContent=error.message||String(error);}
    finally{busy=false;full.disabled=!!complete;reset.disabled=!complete;}
  }
  async function open({artifact,rootIndex}={}){
    if(disposed)return;
    valid(obj(artifact)&&typeof artifact.artifact_id==='string'&&Array.isArray(artifact.roots)&&
      Number.isSafeInteger(rootIndex)&&rootIndex>=0&&rootIndex<artifact.roots.length,'extraction binding');
    binding={artifact:copy(artifact),rootIndex};complete=null;offset=0;await go(0);
  }
  return {open,materialize:materializeFull,getState:()=>({offset,materialized:!!complete,
    rowCount:complete?.row_count??null}),destroy:()=>{disposed=true;epoch++;complete=null;binding=null;root.replaceChildren();}};
}
