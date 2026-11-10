import test from 'node:test';
import assert from 'node:assert/strict';
import {PlotContractError,validatePlotModel,plotViewport,renderPlotSVG} from '../src/pah_shared/static/plot_adapter.mjs';
const make=()=>({schema:'pah-shared.plot@1',title:'T',axes:{x:{label:'epoch'},y:{label:'energy'}},series:[{id:'a',kind:'line',points:[{x:0,y:2},null,{x:2,y:4}]}]});
test('canonical normalization preserves gap and scientific values',()=>{
 const data=validatePlotModel(make()); assert.deepEqual(data.series[0].points,[{x:0,y:2},null,{x:2,y:4}]);
 assert.deepEqual(plotViewport(make()).x,[0,2]);
});
test('rejects untrusted schema, malformed coordinates, and ID collisions',()=>{
 for (const mutate of [m=>m.schema='v2',m=>m.series[0].points[0].x=NaN,m=>m.series.push({...m.series[0]}),m=>m.series[0].kind='bar',m=>m.axes.x.domain=[1,1]]) {
  const v=make();mutate(v);assert.throws(()=>validatePlotModel(v),PlotContractError);
 }
});
test('null gap and bounds remain explicit',()=>{
 const x=make();x.axes.x.domain=[-1,3];assert.deepEqual(plotViewport(x).x,[-1,3]);
 const v=make();v.series[0].points=[{x:7,y:0}];assert.deepEqual(plotViewport(v).x,[6,8]);
});
test('creates text-safe SVG and does not connect across null gaps',()=>{
 const document={createElementNS(ns,name){return {name,attrs:{},children:[],setAttribute(k,v){this.attrs[k]=v;},appendChild(child){this.children.push(child);},set textContent(v){this.text=v;}};}};
 const v=make();v.title='<script>alert(1)</script>';v.series[0].points=[{x:0,y:0},null,{x:1,y:1},{x:2,y:2}];
 const svg=renderPlotSVG(v,{document});assert.equal(svg.name,'svg');assert.equal(svg.children[0].text,v.title);
 const group=svg.children.at(-1);assert.equal(group.children.filter(c=>c.name==='polyline').length,1);
 assert.throws(()=>renderPlotSVG(v,{document,width:100}),PlotContractError);
});
