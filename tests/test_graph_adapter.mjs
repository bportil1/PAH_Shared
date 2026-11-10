import test from 'node:test';
import assert from 'node:assert/strict';
import {GraphContractError,validateGraphModel,graphViewport,renderGraphSVG} from '../src/pah_shared/static/graph_adapter.mjs';
const sample=()=>({schema:'pah-shared.graph@1',title:'MI graph',nodes:[{id:'a',label:'input',x:0,y:0},{id:'b',label:'latent',x:5,y:7}],edges:[{id:'e1',source:'a',target:'b',directed:true}]});
const doc={createElementNS(_ns,name){return {name,attrs:{},children:[],setAttribute(k,v){this.attrs[k]=v;},appendChild(c){this.children.push(c);},set textContent(t){this.text=t;}};}};
test('preserves node coordinates and explicit edge direction',()=>{
 const m=validateGraphModel(sample()); assert.equal(m.nodes[1].x,5);assert.equal(m.edges[0].directed,true);
 assert.equal(graphViewport(sample()).model.nodes.length,2);
});
test('rejects malformed graphs and missing endpoints',()=>{
 for(const mutate of [m=>m.schema='unknown',m=>m.nodes[0].x=NaN,m=>m.nodes[1].id='a',m=>m.edges[0].target='missing',m=>m.edges[0].directed='yes',m=>m.edges.push({...m.edges[0]})]){
  const m=sample();mutate(m);assert.throws(()=>validateGraphModel(m),GraphContractError);
 }
});
test('SVG is text-safe and shows directed and undirected edges',()=>{
 const m=sample();m.title='<script>alert(1)</script>';m.nodes[0].label='<img src=x>';
 m.edges.push({id:'e2',source:'b',target:'a',directed:false});
 const svg=renderGraphSVG(m,{document:doc});assert.equal(svg.children[0].text,m.title);
 const edges=svg.children[1].children;
 assert.equal(edges[0].children.filter(x=>x.name==='polygon').length,1);
 assert.equal(edges[1].children.filter(x=>x.name==='polygon').length,0);
 assert.equal(svg.children[2].children[0].children[0].text,m.nodes[0].label);
});
test('single node, empty graph, and self-loop are supported',()=>{
 const m=sample();m.nodes=[{id:'a',x:4,y:4}];m.edges=[{id:'loop',source:'a',target:'a'}];
 const svg=renderGraphSVG(m,{document:doc});assert.equal(svg.children[1].children[0].children[1].name,'path');
 m.nodes=[];m.edges=[];assert.equal(graphViewport(m).model.nodes.length,0);
 assert.throws(()=>renderGraphSVG(m,{document:doc,width:100}),GraphContractError);
});
