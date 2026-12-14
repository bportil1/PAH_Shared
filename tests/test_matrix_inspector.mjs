import test from 'node:test';
import assert from 'node:assert/strict';
import {createMatrixColumnSelection,validateMatrixColumnProfile,mountMatrixColumnInspector} from '../src/pah_shared/static/matrix_inspector.mjs';
function fixture(){
 const base={row_count:4,non_missing_count:4,missing_count:0,absent_count:0,null_count:0,missing_rate:0,unique_count:4,cardinality_ratio:1,dominant_value_rate:.25,constant:false,near_constant:false,all_missing:false};
 return {schema:'pah-shared.matrix-column-profile@1',source:{owner:'test',artifact_id:'data',revision:'r1'},coverage:{scope:'complete',row_count:4},capabilities:{select:true,export:true},columns:[
 {...base,column_id:'a',title:'Alpha',storage_kind:'number',statistical_type:'continuous'},
 {...base,column_id:'b',title:'Beta',storage_kind:'text',statistical_type:'nominal',unique_count:1,cardinality_ratio:.25,dominant_value_rate:1,constant:true},
 {...base,column_id:'c',title:'Gamma',storage_kind:'integer',statistical_type:'continuous'},
 {...base,column_id:'d',title:'Delta',storage_kind:'text',statistical_type:'unspecified',non_missing_count:3,missing_count:1,null_count:1,missing_rate:.25,unique_count:3,cardinality_ratio:1,dominant_value_rate:1/3},
 ]};
}
test('grouping stable, inspection sort and search do not alter layout',()=>{
 const p=fixture(), before=JSON.stringify(p), m=createMatrixColumnSelection(p);
 m.group('statistical_type');assert.deepEqual(m.order(),['a','c','b','d']);
 assert.deepEqual(m.visible({sort:'unique'}).map(c=>c.column_id),['b','d','a','c']);
 assert.deepEqual(m.visible({filter:'constant'}).map(c=>c.column_id),['b']);
 assert.deepEqual(m.visible({search:'gamma'}).map(c=>c.column_id),['c']);
 assert.deepEqual(m.layout().column_ids,['a','c','b','d']);assert.equal(JSON.stringify(p),before);
});
test('bulk selection, explicit ordering, reset and permission',()=>{
 const p=fixture(),m=createMatrixColumnSelection(p);m.select(m.visible({filter:'constant'}).map(c=>c.column_id),false);
 m.setOrder(['d','c','b','a']);assert.deepEqual(m.layout().column_ids,['d','c','a']);
 assert.throws(()=>m.setOrder(['a']),/every/);assert.throws(()=>m.select(['a','a']),/duplicate/);
 m.reset();assert.deepEqual(m.layout().column_ids,['a','b','c','d']);
 p.capabilities.select=false;const readOnly=createMatrixColumnSelection(p);assert.throws(()=>readOnly.group('storage_kind'),/not permitted/);
});
test('reject invalid scope, types, counts, flags, hidden or duplicate IDs',()=>{
 for(const mutate of [p=>p.coverage.scope='window',p=>p.columns[0].unique_count=5,p=>p.columns[0].constant=true,p=>p.columns[0].statistical_type='free_text',p=>p.columns.push(p.columns[0]),p=>p.columns[0].missing_rate=0.5]){
  const p=fixture();mutate(p);assert.throws(()=>validateMatrixColumnProfile(p));
 }
 assert.throws(()=>mountMatrixColumnInspector(null,fixture()),/element/);
});
test('profile and returned layout cannot mutate state',()=>{
 const m=createMatrixColumnSelection(fixture());m.profile().columns[0].title='x';m.layout().source.revision='new';m.order().reverse();
 assert.equal(m.profile().columns[0].title,'Alpha');assert.equal(m.layout().source.revision,'r1');assert.equal(m.order()[0],'a');
});
test('owner suggestions group raw text without overriding declarations',()=>{
 const p=fixture();
 Object.assign(p.columns[3],{inferred_statistical_type:'continuous',inference_reason:'Numeric text'});
 Object.assign(p.columns[1],{inferred_statistical_type:'continuous',inference_reason:'Suggestion only'});
 const m=createMatrixColumnSelection(p);
 m.group('statistical_type');assert.deepEqual(m.order(),['a','c','d','b']);
 assert.deepEqual(m.visible({filter:'type:continuous'}).map(c=>c.column_id),['a','c','d']);
 assert.equal(m.profile().columns[3].storage_kind,'text');
 assert.equal(m.profile().columns[3].statistical_type,'unspecified');
 assert.equal(m.profile().columns[3].inference_reason,'Numeric text');
 assert.deepEqual(m.layout().column_ids,['a','c','d','b']);
});
test('malformed owner suggestions fail validation',()=>{
 for(const fields of [{inferred_statistical_type:'bad',inference_reason:'x'},{inferred_statistical_type:'continuous'},{inference_reason:'x'},{inferred_statistical_type:'continuous',inference_reason:''}]){
  const p=fixture();Object.assign(p.columns[3],fields);assert.throws(()=>validateMatrixColumnProfile(p),/inference/);
 }
});
test('long hierarchy titles are data, not IDs',()=>{
 const p=fixture(), title='/report/'+ 'nested_population/'.repeat(80)+'measurement';
 p.columns[0].title=title;
 const m=createMatrixColumnSelection(p);
 assert.equal(m.profile().columns[0].title,title);
 assert.deepEqual(m.visible({search:'measurement'}).map(c=>c.column_id),['a']);
 for(const bad of ['', '   ', 'bad\0title']){p.columns[0].title=bad;assert.throws(()=>validateMatrixColumnProfile(p));}
 p.columns[0].title=title;p.columns[0].column_id='x'.repeat(257);assert.throws(()=>validateMatrixColumnProfile(p));
});
