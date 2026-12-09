import test from 'node:test';
import assert from 'node:assert/strict';
import {
  InteractiveGraphContractError,validateInteractiveGraphView,interactiveGraphLayout,
  interactiveGraphTrace,interactiveLayerOverview,interactiveGraphRows,mountInteractiveGraph,mountInteractiveGraphWorkbench,exportSuppliedGraphSVG,exportInteractiveGraphPNG
} from '../src/pah_shared/static/interactive_graph_view.mjs';

function example() {
  return {schema:'pah-shared.graph-view@1',view_id:'source-tree',source_revision:'sha256:original',
    graph_role:'source_structure',title:'<img src=x onerror=alert(1)>',
    nodes:[{id:'root',label:'<script>bad</script>',kind:'object',group:'0'},
      {id:'child',label:'child',kind:'leaf',group:'1'},
      {id:'other',label:'other',kind:'leaf',group:'1'}],
    edges:[{id:'child-edge',source:'root',target:'child',directed:true,traceable:true},
      {id:'association',source:'child',target:'other',directed:false,traceable:false,label:'non-ancestral display trace'}],
    display:{layout:'layers',coverage:{scope:'exhaustive',total_nodes:3,total_edges:2}},
    overlays:{nodes:{child:{status:'measured',metrics:[{name:'entropy',unit:'bits',estimator:'empirical',status:'measured',value:0.7,support:20}]}},edges:{}}
  };
}
function mutate(fn){const model=example();fn(model);return model;}
class FakeElement {
  constructor(name,document){this.name=name;this.ownerDocument=document;this.attrs={};this.children=[];this.listeners={};this.text='';this.parent=null;this.style={};}
  setAttribute(name,value){this.attrs[name]=String(value);}
  getAttribute(name){return this.attrs[name]??null;}
  removeAttribute(name){delete this.attrs[name];}
  appendChild(child){this.children.push(child);child.parent=this;return child;}
  replaceChildren(...children){this.children=children;for(const child of children)child.parent=this;}
  addEventListener(name,fn){(this.listeners[name]??=[]).push(fn);}
  fire(name,overrides={}){const event={key:undefined,button:0,pointerId:0,clientX:0,clientY:0,deltaY:-50,
    target:this,preventDefault(){this.defaultPrevented=true;},stopPropagation(){},...overrides};
    for(const fn of this.listeners[name]??[])fn(event);return event;}
  getBoundingClientRect(){return {left:0,top:0,width:1000,height:580};}
  setPointerCapture(){}
  closest(){return this.name==='g' && (this.attrs['data-node-id']||this.attrs['data-edge-id'])?this:null;}
  set textContent(value){this.text=String(value);this.children=[];}
  get textContent(){return this.text;}
}
const doc={createElementNS(_ns,name){return new FakeElement(name,doc);}};
function mount(view=example(),options={}){const root=new FakeElement('div',doc);
  return {root,viewer:mountInteractiveGraph(root,view,{document:doc,...options})};}
function gather(item,predicate,out=[]){if(predicate(item))out.push(item);for(const child of item.children??[])gather(child,predicate,out);return out;}
const byNode=(root,id)=>gather(root,n=>n.attrs?.['data-node-id']===id)[0];
const byEdge=(root,id)=>gather(root,n=>n.attrs?.['data-edge-id']===id)[0];

test('validates domain-neutral source identity, mixed directed display links and detached copy',()=>{
  const input=example(),model=validateInteractiveGraphView(input);
  assert.equal(model.nodes[0].label,input.nodes[0].label);
  assert.equal(model.edges[1].directed,false);
  input.nodes[0].label='mutated';
  assert.equal(model.nodes[0].label,'<script>bad</script>');
  assert.equal(model.overlays.nodes.child.metrics[0].value,.7);
});
test('rejects invalid IDs, dangling links, unknown roles/coverage and missing explicit direction',()=>{
  for(const update of [
    x=>x.schema='pah-shared.graph@1', x=>x.view_id='', x=>x.source_revision='',
    x=>x.nodes[1].id='root',x=>x.edges[0].id=x.edges[1].id,
    x=>x.edges[0].target='missing',x=>delete x.edges[0].directed,
    x=>x.display.coverage.scope='silent',x=>x.display.coverage.total_nodes=2,
    x=>x.display.coverage.total_edges=4,x=>x.display.layout='unknown',
    x=>x.nodes[0].position={x:NaN,y:1},
    x=>{x.display.layout='recorded';},
    x=>{x.overlays.nodes.nope={status:'pending',metrics:[]};},
    x=>{x.overlays.nodes.child.metrics[0].value=NaN;},
    x=>{x.overlays.nodes.child.metrics[0].support=-1;},
    x=>{x.overlays.nodes.child.metrics[0].status='pending';},
    x=>{x.edges[1].traceable='yes';},
  ]) assert.throws(()=>validateInteractiveGraphView(mutate(update)),InteractiveGraphContractError);
});
test('partial input must declare sampled/filtered/page coverage with original counts',()=>{
  const m=mutate(x=>{x.nodes.pop();x.edges.pop();x.display.coverage={scope:'filtered',total_nodes:500,total_edges:1000};});
  assert.equal(validateInteractiveGraphView(m).display.coverage.total_nodes,500);
  m.display.coverage.scope='exhaustive';
  assert.throws(()=>validateInteractiveGraphView(m),InteractiveGraphContractError);
});
test('overlay zero is a measured value; unavailable is not zero',()=>{
  const m=mutate(x=>{x.overlays.nodes.child.metrics[0].value=0;x.overlays.nodes.root={status:'unavailable',metrics:[{name:'variance',value:null,status:'unavailable'}]};});
  assert.equal(validateInteractiveGraphView(m).overlays.nodes.child.metrics[0].value,0);
  assert.equal(validateInteractiveGraphView(m).overlays.nodes.root.metrics[0].value,null);
});
test('deterministic layering follows explicit group, not inferred ancestry',()=>{
  const first=interactiveGraphLayout(example()),second=interactiveGraphLayout(example());
  assert.deepEqual([...first],[...second]);
  assert.equal(first.get('child').y,first.get('other').y);
  assert.ok(first.get('root').y < first.get('child').y);
});
test('recorded and cyclic circular positions are presentation only',()=>{
  const m=mutate(x=>{x.display.layout='recorded';x.nodes.forEach((n,i)=>n.position={x:i*2,y:i});});
  assert.deepEqual(interactiveGraphLayout(m).get('other'),{x:4,y:2});
  const cycle=mutate(x=>{x.display.layout='circular';x.edges=[...x.edges,{id:'cycle',source:'other',target:'root',directed:true}];x.display.coverage.total_edges++;});
  assert.equal(interactiveGraphLayout(cycle).size,3);
});
test('recorded source traces follow only explicit directed traceable edges',()=>{
  const m=example();
  assert.deepEqual([...interactiveGraphTrace(m,'root').nodes].sort(),['child','root']);
  assert.deepEqual([...interactiveGraphTrace(m,'root').edges],['child-edge']);
  assert.deepEqual([...interactiveGraphTrace(m,'child',{context:true}).nodes].sort(),['child','root']);
  assert.deepEqual([...interactiveGraphTrace(m,'nope').nodes],[]);
});
test('layer overview preserves source totals and marks collapsed summaries',()=>{
  const m=example(),summary=interactiveLayerOverview(m);
  assert.equal(summary.coverage.scope,'collapsed');
  assert.equal(summary.coverage.total_nodes,3);
  assert.equal(summary.coverage.rendered_nodes,2);
  assert.equal(summary.edges.length,1);
  assert.equal(m.nodes[0].id,'root');
});
test('selection emits IDs plus view and source revision; inspector remains owner-controlled',()=>{
  const selections=[];const {viewer,root}=mount(example(),{onSelect:x=>selections.push(x)});
  assert.equal(viewer.select('node','child'),true);
  assert.deepEqual(selections[0],{view_id:'source-tree',source_revision:'sha256:original',graph_role:'source_structure',kind:'node',id:'child'});
  assert.equal(viewer.select('edge','association'),true);
  assert.equal(viewer.select('node','absent'),false);
  assert.equal(byEdge(root,'association').getAttribute('role'),'button');
  assert.equal(viewer.selection.id,'association');
});
test('DOM labels are text, not HTML, including owner-controlled source strings',()=>{
  const {root,viewer}=mount();
  assert.equal(root.children[0].getAttribute('role'),'group');
  assert.equal(byNode(root,'root').children[1].text,'<script>bad</script>');
  assert.ok(!gather(root,n=>n.name==='script').length);
  assert.equal(byNode(root,'child').getAttribute('data-overlay-status'),'measured');
  assert.match(root.children[0].getAttribute('aria-label'),/exhaustive view/);
  assert.equal(viewer.coverage.rendered_nodes,3);
});
test('explicit mixed direction arrows appear only for directed edges',()=>{
  const {root}=mount();
  assert.equal(gather(byEdge(root,'child-edge'),n=>n.name==='polygon').length,1);
  assert.equal(gather(byEdge(root,'association'),n=>n.name==='polygon').length,0);
});
test('keyboard node/edge activation and keyboard pan work',()=>{
  const events=[];const {viewer,root}=mount(example(),{onSelect:e=>events.push(e)});
  byNode(root,'root').fire('keydown',{key:'Enter'});
  assert.equal(events[0].kind,'node');
  byEdge(root,'association').fire('keydown',{key:' '});
  assert.equal(events[1].id,'association');
  const start=viewer.camera.x;
  root.children[0].fire('keydown',{key:'ArrowLeft'});
  assert.ok(viewer.camera.x>start);
});
test('fit, wheel, zoom and pointer panning are bounded and callback-driven',()=>{
  const frames=[];const {root,viewer}=mount(example(),{onViewportChange:x=>frames.push(x)});
  const zoom=viewer.camera.zoom;
  root.children[0].fire('wheel',{deltaY:-1});
  assert.ok(viewer.camera.zoom>zoom);
  assert.throws(()=>viewer.zoom(NaN),InteractiveGraphContractError);
  const x=viewer.camera.x;
  root.children[0].fire('pointerdown',{pointerId:3,clientX:10,clientY:10});
  root.children[0].fire('pointermove',{pointerId:3,clientX:30,clientY:10});
  assert.equal(viewer.camera.x,x+20);
  assert.ok(frames.length>=3);
});
test('clear selection when revision or view changes; no stale callbacks on update',()=>{
  const {viewer}=mount();viewer.select('node','root');
  const next=mutate(x=>{x.source_revision='sha256:changed';});
  viewer.update(next,{preserveSelection:true});
  assert.equal(viewer.selection,null);
  assert.equal(viewer.coverage.total_nodes,3);
});
test('same revision can preserve explicit valid selected ID, otherwise clears',()=>{
  const {viewer}=mount();viewer.select('node','child');
  viewer.update(example(),{preserveSelection:true});assert.equal(viewer.selection.id,'child');
  viewer.update(example());assert.equal(viewer.selection,null);
});
test('table selection bridge uses original node/edge IDs and source revisions',()=>{
  const rows=interactiveGraphRows(example());
  assert.equal(rows.nodes[1].overlay_status,'measured');
  assert.equal(rows.edges[1].directed,false);
  assert.equal(rows.source_revision,'sha256:original');
  assert.deepEqual(rows.nodes[1].metrics[0].value,0.7);
  const {viewer}=mount();assert.equal(viewer.select('node',rows.nodes[1].id),true);
});
test('oversized graphs automatically show labeled groups and provide paged drill-down',()=>{
  const m=example();m.nodes=[];m.edges=[];m.overlays={nodes:{},edges:{}};
  for(let i=0;i<520;i++)m.nodes.push({id:`n${i}`,label:`node ${i}`,group:'level-0',kind:'data'});
  m.display.coverage={scope:'exhaustive',total_nodes:520,total_edges:0};
  const {root,viewer}=mount(m);
  assert.equal(viewer.coverage.scope,'collapsed');
  assert.match(viewer.viewDescription,/Layer overview/);
  byNode(root,'summary:level-0').fire('click');
  assert.equal(viewer.coverage.scope,'page');
  assert.equal(viewer.coverage.rendered_nodes,12);
  viewer.nextPage();assert.equal(viewer.coverage.rendered_nodes,12);
  viewer.previousPage();assert.equal(viewer.coverage.rendered_nodes,12);
  viewer.context();assert.equal(viewer.coverage.scope,'collapsed');
});
test('dense graphs do not silently draw only part of the supplied edges',()=>{
  const m=example();m.edges=[];
  for(let i=0;i<1000;i++)m.edges.push({id:`e${i}`,source:'root',target:i%2?'child':'other',directed:i%2===1});
  m.display.coverage.total_edges=1000;
  const {viewer}=mount(m);assert.equal(viewer.coverage.scope,'collapsed');
  assert.equal(viewer.coverage.total_edges,1000);
});
test('external table selection may recenter a node without changing source objects',()=>{
  const {viewer}=mount();
  const before=viewer.camera.x;
  viewer.select('node','child',{recenter:true});
  assert.notEqual(viewer.camera.x,before);
  assert.equal(viewer.selection.id,'child');
});
test('destroy removes view and disallows update; no automatic fetch or storage',()=>{
  const {viewer,root}=mount();viewer.destroy();viewer.destroy();
  assert.equal(root.children.length,0);
  assert.throws(()=>viewer.update(example()),InteractiveGraphContractError);
});


test('large verified graphs have no fixed total count cap; renderer uses honest pages',()=>{
  const m=example();m.nodes=[];m.edges=[];m.overlays={nodes:{},edges:{}};
  for(let i=0;i<5101;i++)m.nodes.push({id:`n${i}`,label:`Node ${i}`,kind:'field',group:`group-${i%200}`});
  for(let i=0;i<15101;i++)m.edges.push({id:`e${i}`,source:`n${i%5101}`,target:`n${(i+1)%5101}`,kind:'link',directed:false});
  m.display.coverage={scope:'exhaustive',total_nodes:m.nodes.length,total_edges:m.edges.length};
  assert.equal(validateInteractiveGraphView(m).nodes.length,5101);
  const {viewer}=mount(m);
  assert.equal(viewer.coverage.scope,'collapsed');
  assert.equal(viewer.coverage.total_edges,15101);
  assert.ok(viewer.coverage.rendered_nodes<=72);
  assert.ok(viewer.coverage.page_count>1);
  const original=viewer.coverage.page_index;viewer.nextPage();
  assert.ok(viewer.coverage.page_index>original || viewer.coverage.edge_page_index>0);
  assert.equal(viewer.select('node','n5100',{recenter:true}),true);
  assert.equal(viewer.selection.id,'n5100');
  assert.equal(viewer.coverage.scope,'page');
});


test('long source identities remain exact in the validated view',()=>{
  const input=example();const id='source:'+'long'.repeat(100);
  input.nodes[0].id=id;input.nodes[0].label='Label '.repeat(80);
  input.edges[0].source=id;
  const view=validateInteractiveGraphView(input);
  assert.equal(view.nodes[0].id,id);
  assert.equal(view.nodes[0].label,input.nodes[0].label);
});


test('direct selection reveals late dense edges without discarding identities',()=>{
  const m=example();m.edges=[];
  for(let i=0;i<3000;i++)m.edges.push({id:`dense-${i}`,source:'root',target:'child',kind:'link',directed:false});
  m.display.coverage.total_edges=m.edges.length;
  const {viewer,root}=mount(m);
  assert.equal(viewer.select('edge','dense-2999',{recenter:true}),true);
  assert.equal(viewer.selection.id,'dense-2999');
  assert.ok(byEdge(root,'dense-2999'));
  assert.equal(viewer.coverage.scope,'page');
  assert.ok(viewer.coverage.edge_page_index>=1);
});

test('snapshot retains every supplied record and overlay without exposing mutable state',()=>{
  const m=example();m.overlays.nodes.child.metrics=Array.from({length:40},(_,i)=>({name:`metric ${i}`,value:i,status:'measured'}));
  const {viewer}=mount(m);viewer.overview();const snapshot=viewer.snapshot();
  assert.equal(snapshot.nodes.length,3);assert.equal(snapshot.edges.length,2);
  assert.equal(snapshot.overlays.nodes.child.metrics.length,40);
  snapshot.nodes[0].id='mutated';assert.equal(viewer.snapshot().nodes[0].id,'root');
  assert.equal(snapshot.display.coverage.scope,'exhaustive');
  viewer.update(mutate(x=>{x.source_revision='sha256:next';}));
  assert.equal(viewer.snapshot().source_revision,'sha256:next');viewer.destroy();
  assert.throws(()=>viewer.snapshot(),InteractiveGraphContractError);
});
test('node selection works for edge-dense graphs with few nodes',()=>{
  const m=example();m.edges=Array.from({length:1000},(_,i)=>({id:`e${i}`,source:'root',target:'child',directed:true}));
  m.display.coverage.total_edges=m.edges.length;
  const {root,viewer}=mount(m);assert.equal(viewer.coverage.scope,'collapsed');
  assert.equal(viewer.select('node','child'),true);assert.ok(byNode(root,'child'));assert.equal(viewer.coverage.scope,'page');
});
test('edge selection works for node-large graphs with few edges',()=>{
  const m=example();for(let i=0;i<500;i++)m.nodes.push({id:`node-${i}`,group:'1'});
  m.display.coverage.total_nodes=m.nodes.length;
  const {root,viewer}=mount(m);assert.equal(viewer.coverage.scope,'collapsed');
  assert.equal(viewer.select('edge','association'),true);assert.ok(byEdge(root,'association'));assert.equal(viewer.coverage.scope,'page');
});


test('opt-in workbench exposes controls and retains owner callback and bare viewer lifecycle',()=>{
  const listeners=new Map();
  const browser={addEventListener(){},removeEventListener(){},location:{origin:'http://127.0.0.1'}};
  const document={defaultView:browser,fullscreenEnabled:false,
    createElement(name){const item=new FakeElement(name,this);
      item.append=(...children)=>children.forEach(child=>item.appendChild(child));
      item.remove=()=>{if(item.parent)item.parent.children=item.parent.children.filter(child=>child!==item);};
      return item;},
    createElementNS(_ns,name){return new FakeElement(name,this);},
    addEventListener(name,fn){listeners.set(name,fn);},removeEventListener(name){listeners.delete(name);}};
  const root=document.createElement('div'),frames=[],events=[];
  const workbench=mountInteractiveGraphWorkbench(root,example(),{allowExport:false,allowDetach:false,
    onSelect:e=>events.push(e),onViewportChange:e=>frames.push(e)});
  const button=label=>gather(root,item=>item.name==='button' && item.textContent===label)[0];
  assert.equal(frames.length,1);assert.ok(button('Fullscreen').disabled);
  assert.equal(button('Open new window'),undefined);assert.equal(button('Export viewport SVG'),undefined);
  assert.ok(button('Previous page').disabled);assert.ok(button('Next page').disabled);
  const zoom=workbench.viewer.camera.zoom;button('Zoom out').fire('click');assert.ok(workbench.viewer.camera.zoom<zoom);
  workbench.viewer.select('node','child');assert.equal(events[0].id,'child');assert.equal(button('Trace sources').disabled,false);
  button('Trace sources').fire('click');assert.equal(button('Trace sources').getAttribute('aria-pressed'),'true');
  button('Overview').fire('click');assert.ok(button('Trace sources').disabled);
  workbench.destroy();assert.equal(root.children.length,0);assert.equal(listeners.size,0);
});

// A fake serializer exposes the generated SVG tree for structural assertions.
// Real XML serialization, image decoding, and downloads are browser gates.
function exportDocument(){
  const doc={defaultView:{XMLSerializer:class{serializeToString(root){return root;}}},
    createElementNS(_ns,name){return new FakeElement(name,doc);}};
  return doc;
}
test('supplied SVG includes every record, original identity, mixed direction, scope and full labels',async()=>{
  const input=example();input.nodes[0].label='Long source label <script> literal text & value';
  input.display.coverage={scope:'sampled',total_nodes:700,total_edges:900,seed:7};
  const {viewer}=mount(input);viewer.overview();const frame=viewer.coverage,camera=viewer.camera;
  const progress=[];let yields=0;
  const root=await exportSuppliedGraphSVG(viewer.snapshot(),{document:exportDocument(),batchSize:2,
    onProgress:p=>progress.push(p),yieldControl:async()=>{yields++;}});
  const metadata=JSON.parse(gather(root,n=>n.name==='desc')[0].textContent);
  assert.equal(metadata.export_scope,'supplied_graph');assert.equal(metadata.coverage.scope,'sampled');
  assert.equal(metadata.coverage.total_nodes,700);assert.equal(metadata.coverage.seed,7);
  assert.equal(metadata.source_revision,input.source_revision);assert.equal(metadata.supplied_nodes,3);assert.equal(metadata.supplied_edges,2);
  assert.deepEqual(gather(root,n=>n.attrs['data-node-id']).map(n=>n.attrs['data-node-id']),['root','child','other']);
  assert.equal(gather(root,n=>n.attrs['data-edge-id']).length,2);assert.equal(gather(root,n=>n.name==='polygon').length,1);
  assert.equal(gather(root,n=>n.name==='script').length,0);
  assert.equal(gather(root,n=>n.attrs.role||n.attrs.tabindex).length,0);
  assert.match(gather(byNode(root,'root'),n=>n.name==='title')[0].textContent,/Long source label <script>/);
  assert.equal(byNode(root,'child').attrs['data-overlay-status'],'measured');
  assert.deepEqual(progress.map(p=>p.completed),[0,2,4,5]);assert.equal(yields,2);
  assert.deepEqual(viewer.coverage,frame);assert.deepEqual(viewer.camera,camera);
});
test('supplied SVG retains all large graph records and freezes validated source during batches',async()=>{
  const input=example();input.nodes=Array.from({length:5101},(_,i)=>({id:`n${i}`,group:`group-${i%200}`}));
  input.edges=Array.from({length:15101},(_,i)=>({id:`e${i}`,source:`n${i%5101}`,target:`n${(i+1)%5101}`,directed:false}));
  input.overlays={};input.display.coverage={scope:'exhaustive',total_nodes:5101,total_edges:15101};
  let yields=0,last;
  const root=await exportSuppliedGraphSVG(input,{document:exportDocument(),batchSize:257,
    yieldControl:async()=>{if(++yields===1){input.nodes.pop();input.edges.pop();input.source_revision='changed';}},onProgress:p=>last=p});
  assert.deepEqual(last,{completed:20202,total:20202});assert.ok(yields>50);
  assert.equal(gather(root,n=>n.attrs['data-node-id']).length,5101);
  assert.equal(gather(root,n=>n.attrs['data-edge-id']).length,15101);
  assert.ok(byEdge(root,'e15100'));assert.ok(byNode(root,'n5100'));
  assert.equal(JSON.parse(gather(root,n=>n.name==='desc')[0].textContent).source_revision,'sha256:original');
});
test('supplied export rejects invalid options and cancels without returning partial SVG',async()=>{
  const document=exportDocument(),controller=new AbortController();let yields=0;
  await assert.rejects(exportSuppliedGraphSVG(example(),{document,batchSize:0}),InteractiveGraphContractError);
  await assert.rejects(exportSuppliedGraphSVG(example(),{document,width:0}),InteractiveGraphContractError);
  await assert.rejects(exportSuppliedGraphSVG(example(),{document,signal:controller.signal,batchSize:1,
    yieldControl:async()=>{yields++;controller.abort();}}),{name:'AbortError'});
  assert.equal(yields,1);
  await assert.rejects(exportSuppliedGraphSVG(example(),{document,signal:controller.signal}),{name:'AbortError'});
  await assert.rejects(exportInteractiveGraphPNG(null,{scale:0}),InteractiveGraphContractError);
  await assert.rejects(exportInteractiveGraphPNG(null,{signal:controller.signal}),{name:'AbortError'});
});
test('empty supplied graph has explicit zero coverage and recorded geometry is preserved',async()=>{
  const document=exportDocument(),input=example();input.nodes=[];input.edges=[];input.overlays={};
  input.display.coverage={scope:'exhaustive',total_nodes:0,total_edges:0};
  const empty=await exportSuppliedGraphSVG(input,{document});
  assert.equal(JSON.parse(gather(empty,n=>n.name==='desc')[0].textContent).supplied_nodes,0);
  const recorded=example();recorded.display.layout='recorded';recorded.nodes.forEach((n,i)=>n.position={x:-100+i*500,y:100-i*90});
  const svg=await exportSuppliedGraphSVG(recorded,{document});
  assert.equal(byNode(svg,'root').attrs.transform,'translate(-100 100)');
  assert.equal(byNode(svg,'other').attrs.transform,'translate(900 -80)');
});
test('pan and zoom preserve mounted frame DOM and focusable identities',()=>{
  const {viewer,root}=mount();const node=byNode(root,'child'),edge=byEdge(root,'association'),group=root.children[0].children[0];
  const start=group.attrs.transform;viewer.zoom(1.2);
  assert.notEqual(group.attrs.transform,start);assert.equal(byNode(root,'child'),node);assert.equal(byEdge(root,'association'),edge);
  root.children[0].fire('keydown',{key:'ArrowLeft'});assert.equal(byNode(root,'child'),node);
  root.children[0].fire('pointerdown',{pointerId:2});root.children[0].fire('pointermove',{pointerId:2,clientX:20});
  assert.equal(byNode(root,'child'),node);
  viewer.overview();assert.notEqual(root.children[0].children[0],group);
});

// Exercise the PNG pipeline with controlled browser primitives; actual PNG
// pixels and native downloads are separately covered by the browser fixture.
function rasterFixture({decodeError=false,emptyCanvas=false,encodeError=false}={}){
  let revoked=0,draws=0,canvas,encoding;
  function make(name,doc){
    const n=new FakeElement(name,doc);n.style={setProperty(){}};
    n.querySelectorAll=()=>gather(n,()=>true).slice(1);
    n.cloneNode=()=>{const copy=make(name,doc);copy.attrs={...n.attrs};copy.text=n.text;
      n.children.forEach(child=>copy.appendChild(child.cloneNode(true)));return copy;};
    return n;
  }
  const win={XMLSerializer:class{serializeToString(){return '<svg/>'; }},Blob,
    URL:{createObjectURL(){return 'blob:test';},revokeObjectURL(url){assert.equal(url,'blob:test');revoked++;}},
    getComputedStyle(){return {backgroundColor:'#fff',getPropertyValue(){return '';}};},
    Image:class{set src(value){if(value)queueMicrotask(()=>decodeError?this.onerror?.():this.onload?.());}}};
  const doc={defaultView:win,createElementNS(_ns,name){return make(name,doc);},createElement(name){assert.equal(name,'canvas');
    canvas={width:0,height:0,getContext(){return {drawImage(_image,x,y,w,h){draws++;assert.deepEqual([x,y,w,h],[0,0,canvas.width,canvas.height]);},
      getImageData(){return {data:[255,255,255,emptyCanvas?0:255]};}};},
      toBlob(callback,type){encoding=[canvas.width,canvas.height,type];callback(encodeError?null:new Blob(['mock'],{type}));}};return canvas;}};
  const root=make('div',doc),viewer=mountInteractiveGraph(root,example(),{document:doc});
  return {viewer,get state(){return {revoked,draws,encoding,width:canvas?.width,height:canvas?.height};}};
}
test('PNG pipeline preserves requested dimensions, releases URL and canvas on success',async()=>{
  const f=rasterFixture(),blob=await exportInteractiveGraphPNG(f.viewer,{scale:2});
  assert.equal(blob.type,'image/png');assert.deepEqual(f.state,{revoked:1,draws:1,encoding:[2000,1256,'image/png'],width:0,height:0});
});
test('PNG pipeline reports decoding, blank canvas, encoding and cancellation instead of exporting partial data',async()=>{
  for(const [options,message] of [[{decodeError:true},/decode/],[{emptyCanvas:true},/unrendered/],[{encodeError:true},/encode/]]){
    const f=rasterFixture(options);await assert.rejects(exportInteractiveGraphPNG(f.viewer),message);
    assert.equal(f.state.revoked,1);assert.equal(f.state.width,0);assert.equal(f.state.height,0);
  }
  const f=rasterFixture(),controller=new AbortController();
  const promise=exportInteractiveGraphPNG(f.viewer,{signal:controller.signal});controller.abort();
  await assert.rejects(promise,{name:'AbortError'});assert.equal(f.state.revoked,1);assert.equal(f.state.draws,0);
});
