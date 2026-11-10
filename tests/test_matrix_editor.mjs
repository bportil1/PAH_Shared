import assert from 'node:assert/strict';
import {parseMatrixTSV,formatMatrixTSV,mountMatrixEditor} from '../src/pah_shared/static/matrix_editor.mjs';
assert.deepEqual(parseMatrixTSV('a\tb\r\n1\t2'),[['a','b'],['1','2']]);
assert.deepEqual(parseMatrixTSV('"a\tb"\t"c\n d"'),[['a\tb','c\n d']]);
assert.equal(formatMatrixTSV([['a\tb','x"y']]),'"a\tb"\t"x""y"');
assert.throws(()=>parseMatrixTSV('a\tb\n1'),/inconsistent/);
assert.throws(()=>parseMatrixTSV('"abc'),/Unclosed/);
assert.throws(()=>mountMatrixEditor(null,{}),/element/);
console.log('matrix TSV and mounting interface passed');
