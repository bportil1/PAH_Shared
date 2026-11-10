import test from 'node:test';
import assert from 'node:assert/strict';
import {HierarchyContractError,validateHierarchyModel,hierarchyRows,renderHierarchyDOM} from '../src/pah_shared/static/hierarchy_adapter.mjs';
const fixture=()=>({schema:'pah-shared.hierarchy@1',title:'XML structure',nodes:[{id:'c',parent_id:'r',label:'<content>',kind:'element'},{id:'r',parent_id:null,label:'root'},{id:'d',parent_id:'r',label:'second'},{id:'other',label:'orphan root'}]});
const doc={createElement(name){return {name,attrs:{},children:[],setAttribute(k,v){this.attrs[k]=v;},appendChild(ch){this.children.push(ch);},set textContent(v){this.text=v;}};}};
test('explicit parents, stable sibling order and depth',()=>{
 const result=validateHierarchyModel(fixture());assert.deepEqual(result.roots,['r','other']);
 assert.deepEqual(hierarchyRows(fixture()).map(x=>[x.id,x.depth]),[['r',0],['c',1],['d',1],['other',0]]);
});
test('rejects dangling, cyclic, repeated, invalid and excessive structures',()=>{
 const variants=[x=>x.schema='other',x=>x.nodes.push({...x.nodes[0]}),x=>x.nodes[0].parent_id='absent',x=>x.nodes[1].parent_id='c',x=>x.nodes[0].parent_id='c',x=>x.nodes[0].label=7];
 for(const mutate of variants){const x=fixture();mutate(x);assert.throws(()=>validateHierarchyModel(x),HierarchyContractError);}
 const tooDeep={schema:'pah-shared.hierarchy@1',nodes:Array.from({length:66},(_,i)=>({id:String(i),parent_id:i?String(i-1):null}))};
 assert.throws(()=>validateHierarchyModel(tooDeep),HierarchyContractError);
});
test('renders safe static semantic nested lists',()=>{
 const tree=renderHierarchyDOM(fixture(),{document:doc});assert.equal(tree.name,'section');
 assert.equal(tree.children[1].name,'ul');assert.equal(tree.children[1].children[0].attrs['data-node-id'],'r');
 assert.equal(tree.children[1].children[0].children[0].text,'root');
 assert.equal(tree.children[1].children[0].children[1].children[0].children[0].text,'<content>');
});
test('does not mutate input; handles empty forest and missing DOM',()=>{
 const model=fixture(),before=JSON.stringify(model);renderHierarchyDOM(model,{document:doc});assert.equal(JSON.stringify(model),before);
 assert.deepEqual(hierarchyRows({schema:'pah-shared.hierarchy@1',nodes:[]}),[]);
 assert.throws(()=>renderHierarchyDOM(model),HierarchyContractError);
});
