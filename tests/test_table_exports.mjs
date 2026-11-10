import assert from 'node:assert/strict';
import {exportCsv, exportTex, exportSvg} from '../src/pah_shared/static/table_exports.mjs';
import {TableContractError} from '../src/pah_shared/static/table_view.mjs';
function sample(){return {
  schema_version:'1.0',source:{owner:'test',artifact_id:'demo',revision:'r1'},data_scope:'complete',
  columns:[{id:'name',title:'Candidate',kind:'text'},{id:'distance',title:'Wasserstein',kind:'number'},{id:'hide',title:'Private',kind:'text',visible:false}],
  rows:[
    {id:'a',values:{name:'Alpha, "1"',distance:0.12,hide:'x'},display_values:{distance:'0.1200'}},
    {id:'b',values:{name:'Beta',distance:0.32,hide:'x'}},
    {id:'c',values:{name:'Gamma & 1',distance:0.15,hide:'x'}},
  ],view:{search:'',filters:[],sort:[{column_id:'distance',direction:'desc'}],page:{index:0,size:1}},
  capabilities:{export:true}
};}
const s=sample();
const csv=exportCsv(s);
assert(csv.startsWith('\ufeffCandidate,Wasserstein\r\n'));
assert(csv.indexOf('Beta')<csv.indexOf('Gamma') && csv.indexOf('Gamma')<csv.indexOf('Alpha'));
assert(csv.includes('"Alpha, ""1""",0.1200'));
assert(!csv.includes('Private') && !csv.includes(',x\r\n'));
assert.equal((csv.match(/\r\n/g)||[]).length,4); // all three rows despite page.size=1
const tex=exportTex(s,{caption:'A&B_#',label:'tab:test'});
assert(tex.includes('\\caption{A\\&B\\_\\#}'));
assert(tex.includes('Gamma \\& 1'));
assert(tex.includes('\\begin{tabular}{lr}'));
assert.equal((tex.match(/\\\\\n/g)||[]).length,4);
const svg=exportSvg(s,{title:'A < B'});
assert(svg.includes('A &lt; B') && svg.includes('Beta') && svg.includes('Alpha'));
assert(!svg.includes('Private'));
s.data_scope='window';s.rows=s.rows.slice(0,1);s.window={offset:0,total_filtered_rows:3};
for(const fn of [exportCsv,exportTex,exportSvg]) assert.throws(()=>fn(s),TableContractError);
console.log('PASS unified exports: CSV, TeX, SVG, escaping, all rows, precision, window rejection');

// Raw CSV export is explicitly separate from the displayed table export.
const {exportCsv: csvRaw} = await import('../src/pah_shared/static/table_exports.mjs');
const snapshotRaw = {schema_version:'1.0',source:{owner:'test',artifact_id:'raw',revision:'1'},
  columns:[{id:'score',title:'1',export_title:'qualified.score',kind:'number'}],
  rows:[{id:'row1',values:{score:0.123456789},display_values:{score:'0.12'}}],view:{}};
assert(csvRaw(snapshotRaw,{rawNumeric:true}).includes('qualified.score'));
assert(csvRaw(snapshotRaw,{rawNumeric:true}).includes('0.123456789'));
assert(csvRaw(snapshotRaw).includes('0.12'));
