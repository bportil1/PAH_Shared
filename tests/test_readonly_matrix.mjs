import test from 'node:test';
import assert from 'node:assert/strict';
import {mountReadonlyMatrix} from '../src/pah_shared/static/readonly_matrix.mjs';
class Element {
  constructor(name,doc){this.name=name;this.ownerDocument=doc;this.children=[];this.attrs={};this.dataset={};this.handlers={};}
  append(...children){this.children.push(...children);}
  replaceChildren(...children){this.children=children;}
  setAttribute(k,v){this.attrs[k]=v;}
  removeAttribute(k){delete this.attrs[k];}
  addEventListener(k,fn){this.handlers[k]=fn;}
  click(){this.handlers.click?.();}
}
const doc={createElement:name=>new Element(name,doc)};
test('owner-supplied values, distinct evidence identities and symmetric selection',()=>{
  const table=doc.createElement('table'),calls=[];
  const axes=[{id:'a/b',label:'long label '.repeat(100)},{id:'c',label:'C'},{id:'a',label:'A'}];
  const matrix=mountReadonlyMatrix(table,{rows:axes,columns:axes,describeCell:(a,b)=>({
    key:a.id===b.id?null:JSON.stringify([a.id,b.id].sort()),text:a.id===b.id?'—':'0.000',
    state:a.id===b.id?'unavailable':'measured',strength:0,title:`${a.label} ↔ ${b.label}`
  })},{onSelect:e=>calls.push(e)});
  const body=table.children[1],at=(r,c)=>body.children[r].children[c+1].children[0];
  assert.equal(body.children.length,3);assert.equal(table.children[0].children[0].children[1].title,axes[0].label);
  assert.equal(at(0,0).name,'span');assert.equal(at(0,1).textContent,'0.000');
  at(0,1).click();assert.equal(calls.length,1);assert.equal(calls[0].rowId,'a/b');
  assert.equal(at(0,1).attrs['aria-current'],'true');assert.equal(at(1,0).attrs['aria-current'],'true');
  matrix.select(JSON.stringify(['a','c']));assert.equal(calls.length,1);
  assert.equal(at(0,1).attrs['aria-current'],undefined);assert.equal(at(1,2).attrs['aria-current'],'true');
  matrix.clear();assert.equal(matrix.selection,null);assert.equal(at(1,2).attrs['aria-current'],undefined);
  matrix.destroy();assert.equal(table.children.length,0);
});
