import test from 'node:test';
import assert from 'node:assert/strict';
import {mountHierarchicalMatrixViewer} from '../src/pah_shared/static/hierarchical_matrix_viewer.mjs';

class Element {
  constructor(tag,doc){this.tag=tag;this.ownerDocument=doc;this.children=[];this.handlers={};this.attrs={};this.dataset={};this.disabled=false;this._text='';}
  set textContent(value){this.children=[];this._text=String(value);}
  get textContent(){return this._text + this.children.map(child=>child.textContent||'').join('');}
  append(...nodes){this.children.push(...nodes);}
  replaceChildren(...nodes){this.children=nodes;this._text='';}
  setAttribute(k,v){this.attrs[k]=v;}
  addEventListener(event,fn){this.handlers[event]=fn;}
  click(){return this.handlers.click?.();}
}
const doc={createElement(name){return new Element(name,doc);}};
const source={owner:'ml_lab',artifact_id:'matrix-01',revision:'rev-01',file_sha256:'hash'};
const slim={owner:source.owner,artifact_id:source.artifact_id,revision:source.revision};
const rootNode={id:'root',parent_id:null,label:'Events',kind:'array',child_count:4,children_ref:'children-root'};
const events=['eop0','eop1','eop2','eop3'];
const record=(i)=>({id:`item-${i}`,parent_id:'root',label:`[${i}]`,segment:{index:i},kind:'object',child_count:1,children_ref:`children-${i}`});
const attr=(i)=>({id:`attr-${i}`,parent_id:`item-${i}`,label:'attribute3',segment:{key:'attribute3'},kind:'string',inline_value:events[i]});
const tick=()=>new Promise(resolve=>setImmediate(resolve));
function setup({corrupt=false,pageSize=4}={}){
  const calls=[];
  const open=async req=>{calls.push(['open',req]);return {schema:'ml-lab.structured-cell-inspection@1',status:'parsed',source,
    row_id:'row-1',column_id:'col-1',original_text:'[{"attribute3":"eop0"}]',
    hierarchical_matrix:{schema:'pah-shared.hierarchical-datamatrix@1',source:slim,matrix_id:'m-1',
      cells:[{row_id:'row-1',column_id:'col-1',state:'present',root_id:'root',source_ref:'opaque'}],nodes:[rootNode]}};};
  const children=async req=>{
    calls.push(['children',req]);const index=req.segments[0]?.index;
    const parent=req.node_id==='root'?rootNode:record(index);
    const all=req.node_id==='root'?events.map((_,i)=>record(i)):[attr(index)];
    const items=all.slice(req.offset,req.offset+req.limit).map((node,i)=>({position:req.offset+i,node}));
    return {schema:'pah-shared.hierarchical-children-page@1',source:corrupt?{...slim,revision:'bad'}:slim,
      matrix_id:'m-1',parent_id:req.node_id,children_ref:parent.children_ref,
      offset:req.offset,total:all.length,next_offset:req.offset+items.length<all.length?req.offset+items.length:null,items};
  };
  const table=async req=>{calls.push(['table',req]);return {schema:'ml-lab.hierarchical-table-page@1',source:slim,
    parent_id:req.node_id,offset:req.offset,total:4,next_offset:null,scope:'page_only_not_materialized',
    columns:['attribute3'],rows:events.map((v,i)=>({id:`item-${i}`,label:`[${i}]`,cells:[{state:'present',kind:'string',text:v}]}))};};
  const raw=async req=>{calls.push(['raw',req]);return {schema:'ml-lab.hierarchical-raw@1',source:slim,node_id:req.node_id,
    text:'[{"attribute3":"eop0"}]',exact_original:req.segments.length===0};};
  const root=doc.createElement('section');
  const viewer=mountHierarchicalMatrixViewer(root,{open,children,table,raw,pageSize});
  return {root,viewer,calls};
}

test('four-event cell: safe local labels, drill-down, breadcrumb and exact raw view',async()=>{
 const {root,viewer,calls}=setup();
 assert.equal(await viewer.inspect({source,row_id:'row-1',column_id:'col-1'}),true);
 assert.equal(viewer.getState().active,'root');
 assert.match(root.textContent,/\[2\]/);assert.match(root.textContent,/4 of 4/);
 viewer.selectNode('item-2');await tick();
 assert.equal(viewer.getState().active,'item-2');
 assert.match(root.textContent,/attribute3/);
 viewer.selectNode('attr-2');await tick();
 assert.equal(viewer.getState().active,'attr-2');
 assert.match(root.textContent,/eop2/);
 viewer.changeView('raw');await tick();
 assert.equal(viewer.getState().view,'raw');
 assert.match(root.textContent,/Normalized JSON/);
 const last=calls.at(-1);assert.deepEqual(last[1].segments,[{index:2},{key:'attribute3'}]);
 viewer.selectNode('root');await tick();viewer.changeView('raw');await tick();
 assert.match(root.textContent,/Exact original source cell text/);
 viewer.destroy();assert.equal(root.children.length,0);
});

test('table projection is read-only and page-scoped',async()=>{
 const {root,viewer,calls}=setup();await viewer.inspect({source,row_id:'row-1',column_id:'col-1'});
 viewer.changeView('table');await tick();
 assert.equal(calls.at(-1)[0],'table');assert.match(root.textContent,/not a materialized child DataMatrix/);
 assert.match(root.textContent,/eop3/);
 assert.equal(root.textContent.includes('Save as project dataset'),false);
});

test('stale child pages are rejected and do not register foreign descendants',async()=>{
 const {root,viewer}=setup({corrupt:true});
 await viewer.inspect({source,row_id:'row-1',column_id:'col-1'});
 assert.equal(viewer.getState().active,'root');
 assert.match(root.textContent,/Invalid owner hierarchy response: stale source/);
 viewer.selectNode('item-0');
 assert.equal(viewer.getState().active,'root');
});

test('inspection error does not invent a structured root or render fake children',async()=>{
 const root=doc.createElement('section');
 const viewer=mountHierarchicalMatrixViewer(root,{open:async()=>({schema:'ml-lab.structured-cell-inspection@1',source,
    row_id:'row-1',column_id:'col-1',status:'invalid_json',diagnostic:{message:'Strict parse failure'}}),
    children:async()=>{throw Error('unexpected');},table:async()=>{throw Error('unexpected');},raw:async()=>{throw Error('unexpected');}});
 assert.equal(await viewer.inspect({source,row_id:'row-1',column_id:'col-1'}),false);
 assert.match(root.textContent,/Strict parse failure/);
 assert.equal(viewer.getState().active,null);
});

test('paging navigates four records in two pages without a total-item cap',async()=>{
 const {root,viewer}=setup({pageSize:2});
 await viewer.inspect({source,row_id:'row-1',column_id:'col-1'});
 assert.match(root.textContent,/1–2 of 4/);
 const findButton=(node,label)=>{
   if(node.tag==='button' && node._text===label)return node;
   for(const child of node.children){const found=findButton(child,label);if(found)return found;}
   return null;
 };
 assert.equal(findButton(root,'Previous').disabled,true);
 findButton(root,'Next').click();await tick();
 assert.equal(viewer.getState().offset,2);
 assert.match(root.textContent,/3–4 of 4/);
 assert.equal(findButton(root,'Next').disabled,true);
 findButton(root,'Previous').click();await tick();
 assert.equal(viewer.getState().offset,0);
});
