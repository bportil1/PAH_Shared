import test from 'node:test';
import assert from 'node:assert/strict';
import {mountHierarchicalMatrixViewer} from '../src/pah_shared/static/hierarchical_matrix_viewer.mjs';

class Element {
 constructor(tag,doc){this.tag=tag;this.ownerDocument=doc;this.children=[];this.handlers={};this.attrs={};this.dataset={};this.disabled=false;this._text='';}
 set textContent(value){this.children=[];this._text=String(value);}
 get textContent(){return this._text+this.children.map(x=>x.textContent||'').join('');}
 append(...els){this.children.push(...els);}
 replaceChildren(...els){this.children=els;this._text='';}
 setAttribute(k,v){this.attrs[k]=v;}
 addEventListener(k,fn){this.handlers[k]=fn;}
 click(){if(!this.disabled)return this.handlers.click?.();}
}
const doc={createElement(tag){return new Element(tag,doc);}};
const source={owner:'ml_lab',artifact_id:'src',revision:'rev'};
const rootNode={id:'root',parent_id:null,label:'Events',kind:'array',child_count:4,children_ref:'next'};
const child=i=>({id:`eop-${i}`,parent_id:'root',label:`[${i}]`,segment:{index:i},kind:'object',child_count:1,children_ref:`next-${i}`});
const leaf=i=>({id:`field-${i}`,parent_id:`eop-${i}`,label:'attribute3',segment:{key:'attribute3'},kind:'string',inline_value:`eop${i}`});
const tick=()=>new Promise(resolve=>setImmediate(resolve));
function setup({reject=false}={}){
 let requests=[];
 const viewerRoot=doc.createElement('section');
 const handlers={
  open:async()=>({schema:'ml-lab.structured-cell-inspection@1',status:'parsed',source,
    row_id:'r1',column_id:'c1',hierarchical_matrix:{schema:'pah-shared.hierarchical-datamatrix@1',
      source,matrix_id:'m1',cells:[{row_id:'r1',column_id:'c1',root_id:'root'}],nodes:[rootNode]}}),
  children:async req=>{
    const all=req.node_id==='root'?[0,1,2,3].map(child):[leaf(req.segments[0].index)];
    const items=all.slice(req.offset,req.offset+req.limit).map((node,i)=>({position:req.offset+i,node}));
    return {schema:'pah-shared.hierarchical-children-page@1',source,matrix_id:'m1',parent_id:req.node_id,
      children_ref:req.node_id==='root'?'next':`next-${req.segments[0].index}`,
      offset:req.offset,total:all.length,next_offset:req.offset+items.length<all.length?req.offset+items.length:null,items};
  },
  table:async()=>{throw Error('not needed');},raw:async()=>{throw Error('not needed');},
  previewSelection:async req=>{
    requests.push(req);if(reject)throw Error('Source revision changed');
    const selected=req.selection.roots[0]?.segments.length===0?33:req.selection.roots.length*2;
    return {schema:'pah-shared.hierarchical-selection-preview@1',scope:'whole_cell_read_only',
      source,matrix_id:'m1',cell:{row_id:'r1',column_id:'c1'},selection:req.selection,
      totals:{source_nodes:33,included_nodes:selected,excluded_nodes:33-selected,
        source_record_nodes:4,included_record_nodes:req.selection.roots.length,
        included_null_nodes:0,included_absent_peer_fields:0},
      samples:{limit:req.sample_limit,included:{offset:req.sample_offset,next_offset:null,items:[]},
       excluded:{offset:req.sample_offset,next_offset:null,items:[]}}};
  },
 };
 const viewer=mountHierarchicalMatrixViewer(viewerRoot,{...handlers,pageSize:4});
 return {viewerRoot,viewer,requests};
}

test('select eop2 root, preview pinned plan and retain after navigation',async()=>{
 const {viewerRoot,viewer,requests}=setup();
 assert.equal(await viewer.inspect({source,row_id:'r1',column_id:'c1'}),true);
 assert.equal(viewer.markSelected('eop-2'),true);
 assert.deepEqual(viewer.selectionRecipe().roots,[{node_id:'eop-2',segments:[{index:2}]}]);
 viewer.selectNode('eop-2');await tick();
 assert.deepEqual(viewer.getState().selectedRoots.map(x=>x.node_id),['eop-2']);
 assert.equal(viewer.markSelected('field-2'),false);
 assert.match(viewerRoot.textContent,/overlaps/);
 await viewer.previewSelected();
 assert.equal(requests.length,1);
 assert.equal(requests[0].source.revision,'rev');
 assert.equal(requests[0].selection.mode,'complete_subtree');
 assert.match(viewerRoot.textContent,/Preview verified/);
 assert.match(viewerRoot.textContent,/no extraction/i);
 viewer.destroy();
});

test('whole root conflicts with child; disjoint roots preserve order; reinspection clears',async()=>{
 const {viewer,requests}=setup();
 await viewer.inspect({source,row_id:'r1',column_id:'c1'});
 assert.equal(viewer.markSelected('root'),true);
 assert.equal(viewer.markSelected('eop-0'),false);
 assert.equal(viewer.unmarkSelected('root'),true);
 assert.equal(viewer.markSelected('eop-3'),true);
 assert.equal(viewer.markSelected('eop-1'),true);
 assert.deepEqual(viewer.selectionRecipe().roots.map(x=>x.segments),[[{index:3}],[{index:1}]]);
 await viewer.previewSelected();assert.equal(requests.length,1);
 await viewer.inspect({source,row_id:'r1',column_id:'c1'});
 assert.equal(viewer.selectionRecipe(),null);
 assert.equal(viewer.getState().selectedRoots.length,0);
});

test('owner rejection is displayed without claiming a completed selection preview',async()=>{
 const {viewerRoot,viewer}=setup({reject:true});
 await viewer.inspect({source,row_id:'r1',column_id:'c1'});
 viewer.markSelected('eop-0');await viewer.previewSelected();
 assert.match(viewerRoot.textContent,/Source revision changed/);
 assert.equal(viewerRoot.textContent.includes('Preview verified'),false);
});
