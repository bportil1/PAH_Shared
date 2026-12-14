import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { dirname, resolve } from 'node:path';
import { selectView, validateSnapshot, TableContractError } from '../src/pah_shared/static/table_view.mjs';
const here = dirname(fileURLToPath(import.meta.url));
const base = JSON.parse(readFileSync(resolve(here, 'fixtures/table-view-v1.json'), 'utf8'));
const fresh = () => structuredClone(base);
const ids = view => view.rows.map(r => r.id);
let runs = 0;
function check(name, test) { test(); runs++; console.log(`PASS ${name}`); }
check('stable filtered and sorted current page', () => {
  const v = selectView(fresh());
  assert.deepEqual(ids(v), ['r2', 'r4']);
  assert.deepEqual(v.columns.map(c => c.id), ['candidate', 'distance', 'samples']);
  assert.equal(v.total_filtered_rows, 3);
  assert.equal(v.rows[0].values.internal, undefined);
});
check('all filtered rows includes rows beyond current page', () => {
  const v = selectView(fresh(), { scope: 'all_matching' });
  assert.deepEqual(ids(v), ['r2', 'r4', 'r3']);
});
check('input unchanged', () => {
  const x = fresh(); const y = fresh();
  selectView(x); assert.deepEqual(x, y);
});
check('search respects visible columns', () => {
  const x = fresh(); x.view.search = 'secret'; x.view.filters = [];
  assert.deepEqual(ids(selectView(x, { scope: 'all_matching' })), []);
});
check('hidden column can filter but is never exported', () => {
  const x = fresh(); x.view.filters = [{column_id:'internal',op:'eq',value:'secret-a'}];
  const v = selectView(x, {scope:'all_matching'});
  assert.deepEqual(ids(v), ['r1']); assert.equal(v.rows[0].values.internal, undefined);
});
check('duplicate row rejected', () => {
  const x = fresh(); x.rows.push(structuredClone(x.rows[0]));
  assert.throws(() => validateSnapshot(x), TableContractError);
});
check('unknown column rejected', () => {
  const x = fresh(); x.rows[0].values.surprise = 15;
  assert.throws(() => selectView(x), TableContractError);
});
check('invalid numeric and typed string rejected', () => {
  const x = fresh(); x.rows[0].values.distance = Infinity;
  assert.throws(() => selectView(x), TableContractError);
  x.rows[0].values.distance = '0.15';
  assert.throws(() => selectView(x), TableContractError);
});
check('unsafe large integer rejected', () => {
  const x = fresh(); x.rows[0].values.samples = Number.MAX_SAFE_INTEGER+1;
  assert.throws(() => selectView(x), TableContractError);
});
check('window cannot claim all filtered rows', () => {
  const x = fresh(); x.data_scope = 'window'; x.rows = x.rows.slice(0, 2);
  x.window = {offset:0, total_filtered_rows:101};
  assert.equal(selectView(x).total_filtered_rows, 101);
  assert.throws(() => selectView(x,{scope:'all_matching'}), TableContractError);
});
check('invalid window offset rejected', () => {
  const x = fresh(); x.data_scope='window'; x.rows=x.rows.slice(0,2);
  x.window={offset:2,total_filtered_rows:101};
  assert.throws(() => validateSnapshot(x), TableContractError);
});
check('null last in descending sort', () => {
  const x = fresh(); x.view.filters = []; x.view.sort[0].direction='desc';
  assert.deepEqual(ids(selectView(x,{scope:'all_matching'})), ['r1','r4','r2','r3']);
});
check('missing cell treated as null', () => {
  const x = fresh(); x.view.filters=[]; delete x.rows[0].values.distance;
  const row=selectView(x,{scope:'all_matching'}).rows.find(r => r.id === 'r1');
  assert.equal(row.values.distance,null);
});
check('page bound enforced', () => {
  const x=fresh(); x.view.page.size=1001;
  assert.throws(()=>validateSnapshot(x),TableContractError);
});
console.log(`OK ${runs} offline table contract tests passed`);
check('long column title survives validation without relaxing IDs', () => {
  const x=fresh(), title='/report/'+ 'nested_population/'.repeat(80)+'measurement';
  x.columns[0].title=title;
  assert.equal(validateSnapshot(x).columns[0].title,title);
  x.columns[0].id='x'.repeat(257);assert.throws(()=>validateSnapshot(x),TableContractError);
});
