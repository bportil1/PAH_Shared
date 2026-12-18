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
function find(root,label){if(root.tag==='button'&&root.textContent===label)return root;
  for(const child of root.children){const found=find(child,label);if(found)return found;}return null;}
const source={owner:'ml_lab',artifact_id:'source',revision:'rev'};
const node={id:'root',parent_id:null,label:'Events',kind:'array',child_count:0};
const opened={schema:'ml-lab.structured-cell-inspection@1',status:'parsed',source,row_id:'row',column_id:'payload',
  hierarchical_matrix:{schema:'pah-shared.hierarchical-datamatrix@1',source,matrix_id:'matrix',
    cells:[{row_id:'row',column_id:'payload',root_id:'root'}],nodes:[node]}};
const tick=()=>new Promise(resolve=>setImmediate(resolve));
function build({fail=false}={}){
 const dom=doc.createElement('main'),requests=[],artifacts=[];
 const viewer=mountHierarchicalMatrixViewer(dom,{
  open:async()=>opened,
  children:async req=>({schema:'pah-shared.hierarchical-children-page@1',source,matrix_id:'matrix',
     parent_id:'root',children_ref:null,offset:req.offset,total:0,next_offset:null,items:[]}),
  table:async()=>{throw Error('not used');},raw:async()=>{throw Error('not used');},
  previewSelection:async()=>{throw Error('not used');},
  extractSelection:async req=>{
    requests.push(req);if(fail)throw Error('Source revision changed');
    return {schema:'pah-shared.hierarchical-subtree-extract@1',scope:'detached_unpublished',
      source,matrix_id:'matrix',cell:{row_id:'row',column_id:'payload'},selection:req.selection,
      artifact_id:'hdm-extract:sample',derived_source:{owner:'ml_lab.hdm_extract',artifact_id:'hdm-extract:sample',revision:'sha256:example'},
      roots:[{source_node_id:'root',source_segments:[],label:'Events',kind:'array',json_text:'[]',content_sha256:'sha256:somehash',extracted_root_id:'root-derived'}],
      content_fingerprint:'sha256:example'};
  },onExtracted:async artifact=>artifacts.push(artifact)
 });
 return {dom,viewer,requests,artifacts};
}
test('explicit subtree extraction invokes owner once without changing selection',async()=>{
 const {dom,viewer,requests,artifacts}=build();
 await viewer.inspect({source,row_id:'row',column_id:'payload'});
 assert.equal(viewer.markSelected('root'),true);
 await find(dom,'Extract selected subtrees').click();await tick();
 assert.equal(requests.length,1);
 assert.deepEqual(requests[0].selection.roots,[{node_id:'root',segments:[]}]);
 assert.equal(artifacts.length,1);
 assert.match(dom.textContent,/Extracted 1 detached subtree/);
 assert.equal(viewer.selectionRecipe().roots[0].node_id,'root');
 viewer.destroy();
});
test('owner extraction rejection is not misreported as successful',async()=>{
 const {dom,viewer,artifacts}=build({fail:true});
 await viewer.inspect({source,row_id:'row',column_id:'payload'});
 viewer.markSelected('root');await find(dom,'Extract selected subtrees').click();await tick();
 assert.equal(artifacts.length,0);
 assert.match(dom.textContent,/Source revision changed/);
 assert.doesNotMatch(dom.textContent,/Extracted 1 detached/);
 viewer.destroy();
});
