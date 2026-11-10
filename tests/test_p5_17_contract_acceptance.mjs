// P5-17: representative consumer boundary fixtures, not live producer integration.
import test from 'node:test';
import assert from 'node:assert/strict';
import {validatePlotModel, PlotContractError} from '../src/pah_shared/static/plot_adapter.mjs';
import {validateGraphModel, GraphContractError} from '../src/pah_shared/static/graph_adapter.mjs';
import {validateHierarchyModel, hierarchyRows, HierarchyContractError} from '../src/pah_shared/static/hierarchy_adapter.mjs';

const plot = () => ({schema:'pah-shared.plot@1', title:'Training energy',
  axes:{x:{label:'Epoch'},y:{label:'Energy'}},
  series:[{id:'trial-1',label:'Student-t',kind:'line',points:[{x:2,y:1},{x:1,y:2},null,{x:3,y:4}]}]});
const mi = () => ({schema:'pah-shared.graph@1',title:'MI',
  nodes:[{id:'measure:1',label:'CWE-89',x:0,y:2},{id:'latent:1',label:'unit',x:3,y:2}],
  edges:[{id:'association',source:'measure:1',target:'latent:1',directed:false,label:'MI'}]});
const calls = () => ({schema:'pah-shared.graph@1',title:'Call network',
  nodes:[{id:'a',label:'a()',x:0,y:0},{id:'b',label:'b()',x:1,y:1}],
  edges:[{id:'call-1',source:'a',target:'b',directed:true,label:'calls'}]});
const xml = () => ({schema:'pah-shared.hierarchy@1',title:'XML structure',
  nodes:[{id:'/root',parent_id:null,label:'root',kind:'xml-element'},
    {id:'/root/{urn:example~1v1}item',parent_id:'/root',label:'item',kind:'xml-element'},
    {id:'/root/{urn:example~1v1}attribute',parent_id:'/root',label:'attribute',kind:'xml-element'}]});

test('HSQA plot keeps observation sequence and intentional breaks',()=>{
  const input=plot(), before=JSON.stringify(input), model=validatePlotModel(input);
  assert.deepEqual(model.series[0].points,input.series[0].points);
  assert.equal(JSON.stringify(input),before);
  const invalid=plot();invalid.series[0].points[1]={x:1,y:Infinity};
  assert.throws(()=>validatePlotModel(invalid),PlotContractError);
});
test('pyPIQUE graph association is not inferred to be a directed edge',()=>{
  const input=mi(), before=JSON.stringify(input), model=validateGraphModel(input);
  assert.equal(model.edges[0].directed,false);
  assert.deepEqual(model.nodes.map(n=>[n.id,n.x,n.y]),input.nodes.map(n=>[n.id,n.x,n.y]));
  assert.equal(JSON.stringify(input),before);
  const bad=mi();bad.edges[0].target='another-network';
  assert.throws(()=>validateGraphModel(bad),GraphContractError);
});
test('Code Analyzer call direction and parallel-edge identity remain explicit',()=>{
  const input=calls(); input.edges.push({...input.edges[0],id:'call-2'});
  const model=validateGraphModel(input);
  assert.deepEqual(model.edges.map(e=>[e.id,e.source,e.target,e.directed]),
    [['call-1','a','b',true],['call-2','a','b',true]]);
  const bad=calls();bad.nodes[0].x=null;
  assert.throws(()=>validateGraphModel(bad),GraphContractError);
});
test('ML_Lab canonical QName paths and sibling order survive hierarchy projection',()=>{
  const input=xml(), before=JSON.stringify(input), rows=hierarchyRows(input);
  assert.deepEqual(rows.map(n=>n.id),input.nodes.map(n=>n.id));
  assert.equal(rows[1].parent_id,'/root');
  assert.equal(rows[1].id.includes('~1'),true);
  assert.equal(JSON.stringify(input),before);
  const bad=xml();bad.nodes[1].parent_id='/absent';
  assert.throws(()=>validateHierarchyModel(bad),HierarchyContractError);
});
