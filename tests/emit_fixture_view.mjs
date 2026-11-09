import { readFileSync } from 'node:fs';
import {fileURLToPath} from 'node:url';
import {dirname,resolve} from 'node:path';
import {selectView} from '../src/pah_shared/static/table_view.mjs';
const source=JSON.parse(readFileSync(resolve(dirname(fileURLToPath(import.meta.url)),'fixtures/table-view-v1.json'),'utf8'));
console.log(JSON.stringify({page:selectView(source),all:selectView(source,{scope:'all_matching'})}));
