/**
 * SU-02 — opt-in, offline interactive scientific graph view.
 *
 * Presentation/controller routines adapted from pyPIQUE's
 * src/pique_py/static/model_explorer.js (layout, layerOverview, camera fit/zoom,
 * source tracing, pointer navigation and bounded layer drill-down), with
 * keyboard/edge selection patterns from static/concluded_graph.js.
 * pyPIQUE: MIT license, copyright (c) 2019 Montana State University
 * Software Engineering Labs. See THIRD_PARTY_NOTICES_GRAPH.md.
 *
 * No pyPIQUE scientific interpretation, data loading, persistence or inference.
 * This does NOT alter the existing graph@1 or hierarchy@1 contracts.
 */
export class InteractiveGraphContractError extends Error {
  constructor(message) { super(message); this.name = 'InteractiveGraphContractError'; }
}
const fail = message => { throw new InteractiveGraphContractError(message); };
const record = value => value !== null && typeof value === 'object' && !Array.isArray(value);
const string = (value, name, max=240, required=true) => {
  // Source identities and labels may be arbitrarily long; only their type and
  // required/non-empty semantics are part of the presentation contract.
  if (typeof value !== 'string' || (required && !value)) fail(`${name}: expected ${required?'nonempty ':''}string`);
  return value;
};
const number = value => typeof value === 'number' && Number.isFinite(value);
// Rendering budgets bound *one DOM frame*, never the size of the source graph.
// Validated source graphs retain all nodes/edges in memory; large sources use
// faithful, explicitly labelled overview and paged drill-down presentations.
const limits = Object.freeze({renderNodes:450,renderEdges:850,overviewGroups:72});
const SVG_NS = 'http://www.w3.org/2000/svg';
function el(doc,name,attrs={},text=null) {
  const item = doc.createElementNS(SVG_NS,name);
  for (const [key,value] of Object.entries(attrs)) item.setAttribute(key,String(value));
  if (text !== null) item.textContent = text;
  return item;
}
const copy = value => value === undefined ? undefined : JSON.parse(JSON.stringify(value));
// Optional owner-authored presentation only. No arbitrary CSS, HTML, URLs or
// scientific inference. Legacy graph-view@1 payloads remain valid unchanged.
function presentation(value,name,kind){
  if(value===undefined)return undefined;
  if(!record(value))fail(`${name}: expected presentation object`);
  const result={};
  const texts=kind==='node'?['value_text','tooltip']:['annotation','default_annotation','tooltip'];
  for(const key of texts)if(value[key]!==undefined)result[key]=string(value[key],`${name}.${key}`,0,false);
  for(const key of (kind==='node'?['fill','stroke']:['stroke']))if(value[key]!==undefined){
    if(typeof value[key]!=='string'||!/^#[0-9a-f]{6}$/i.test(value[key]))fail(`${name}.${key}: expected six-digit hex color`);
    result[key]=value[key];
  }
  for(const key of (kind==='node'?['matched','muted']:['dashed']))if(value[key]!==undefined){
    if(typeof value[key]!=='boolean')fail(`${name}.${key}: expected boolean`);
    result[key]=value[key];
  }
  return result;
}
function orderedGroups(model,groups){
  const order=model.display.group_order;
  const keys=[...groups];
  if(!order)return keys.sort((a,b)=>a.localeCompare(b,undefined,{numeric:true}));
  const ranks=new Map(order.map((group,index)=>[group,index]));
  return keys.sort((a,b)=>ranks.get(a)-ranks.get(b));
}
function presentationAttrs(p){
  const attrs={};
  if(p?.stroke)attrs['data-presentation-stroke']=p.stroke;
  if(p?.fill)attrs['data-presentation-fill']=p.fill;
  if(p?.matched)attrs['data-presentation-matched']='true';
  if(p?.muted)attrs['data-presentation-muted']='true';
  if(p?.dashed)attrs['data-presentation-dashed']='true';
  const vars=[];
  if(p?.stroke)vars.push(`--pah-ig-object-stroke:${p.stroke}`);
  if(p?.fill)vars.push(`--pah-ig-object-fill:${p.fill}`);
  if(vars.length)attrs.style=vars.join(';');
  return attrs;
}

/** Validate a separate *presentation* view; IDs refer to owner-owned objects. */
export function validateInteractiveGraphView(input) {
  if (!record(input) || input.schema !== 'pah-shared.graph-view@1') fail('Unsupported interactive graph schema');
  const view_id = string(input.view_id,'view_id',128);
  const source_revision = string(input.source_revision,'source_revision',240);
  const graph_role = string(input.graph_role,'graph_role',96);
  const title = string(input.title ?? '', 'title',240,false);
  if (!Array.isArray(input.nodes)) fail('Node array missing');
  if (!Array.isArray(input.edges)) fail('Edge array missing');
  const ids = new Set(), edgeIds = new Set(), groups = new Set();
  const nodes=input.nodes.map((n,i)=>{
    if (!record(n)) fail(`nodes[${i}] must be an object`);
    const id=string(n.id,`nodes[${i}].id`,128);
    if (ids.has(id)) fail(`Duplicate node ID ${id}`);
    ids.add(id);
    const label=string(n.label ?? id,`nodes[${i}].label`,240,false);
    const kind=string(n.kind ?? '',`nodes[${i}].kind`,96,false);
    const group=string(n.group ?? kind ?? '',`nodes[${i}].group`,96,false);
    groups.add(group);
    let position=null;
    if (n.position !== undefined && n.position !== null) {
      if (!record(n.position) || !number(n.position.x) || !number(n.position.y)) fail(`nodes[${i}].position must have finite x/y`);
      position={x:n.position.x,y:n.position.y};
    }
    const style=presentation(n.presentation,`nodes[${i}].presentation`,'node');
    return {id,label,kind,group,position,...(style?{presentation:style}:{})};
  });
  const edges=input.edges.map((e,i)=>{
    if (!record(e)) fail(`edges[${i}] must be an object`);
    const id=string(e.id,`edges[${i}].id`,128);
    if(edgeIds.has(id)) fail(`Duplicate edge ID ${id}`);
    edgeIds.add(id);
    const source=string(e.source,`edges[${i}].source`,128),target=string(e.target,`edges[${i}].target`,128);
    if(!ids.has(source)||!ids.has(target)) fail(`Dangling edge ${id}`);
    if(typeof e.directed!=='boolean') fail(`edges[${i}].directed must be explicit boolean`);
    if(e.traceable!==undefined && typeof e.traceable!=='boolean') fail(`edges[${i}].traceable must be boolean`);
    return {id,source,target,directed:e.directed,traceable:e.traceable===true,
      label:string(e.label??'',`edges[${i}].label`,240,false),kind:string(e.kind??'',`edges[${i}].kind`,96,false),
      ...(e.presentation!==undefined?{presentation:presentation(e.presentation,`edges[${i}].presentation`,'edge')}:{})};
  });
  if(!record(input.display)) fail('display must be an object');
  const layout=input.display.layout;
  if(!['layers','recorded','circular'].includes(layout)) fail('display.layout must be layers, recorded, or circular');
  if(layout==='recorded' && nodes.some(n=>!n.position)) fail('Recorded layout requires all node positions');
  const group_order=input.display.group_order;
  if(group_order!==undefined && (!Array.isArray(group_order)||group_order.length!==groups.size||
      new Set(group_order).size!==groups.size||group_order.some(g=>!groups.has(g))))fail('display.group_order must list each supplied group exactly once');
  const coverage=input.display.coverage;
  if(!record(coverage)) fail('display.coverage is required');
  const scope=coverage.scope;
  if(!['exhaustive','sampled','filtered','collapsed','page'].includes(scope)) fail('Unknown coverage scope');
  const total_nodes=coverage.total_nodes,total_edges=coverage.total_edges;
  if(!Number.isSafeInteger(total_nodes)||total_nodes<nodes.length || !Number.isSafeInteger(total_edges)||total_edges<edges.length) fail('Invalid source coverage totals');
  if(scope==='exhaustive' && (total_nodes!==nodes.length || total_edges!==edges.length)) fail('Exhaustive scope must account for all nodes/edges');
  const seed=coverage.seed === undefined?null:coverage.seed;
  if(seed!==null && !(typeof seed==='string' || Number.isSafeInteger(seed))) fail('coverage.seed must be string or safe integer');
  const overlays=input.overlays ?? {nodes:{},edges:{}};
  if(!record(overlays) || !record(overlays.nodes??{}) || !record(overlays.edges??{})) fail('overlays must contain node and edge maps');
  const validateOverlays=(values,known,prefix)=>{
    const validated=Object.create(null);
    for(const [id,entry] of Object.entries(values??{})) {
      if(!known.has(id)) fail(`Unknown ${prefix} overlay ID ${id}`);
      if(!record(entry) || !Array.isArray(entry.metrics)) fail(`Invalid overlay ${prefix} ${id}`);
      const status=string(entry.status ?? 'unavailable',`overlay status ${id}`,48);
      if(!['measured','pending','unavailable','insufficient_support'].includes(status)) fail(`Invalid overlay status ${id}`);
      validated[id]={status,metrics:entry.metrics.map((m,index)=>{
        if(!record(m)) fail(`Invalid metric ${id}[${index}]`);
        const name=string(m.name,`metric name ${id}`,96),unit=string(m.unit??'',`metric unit ${id}`,48,false);
        const estimator=string(m.estimator??'',`metric estimator ${id}`,128,false);
        const metricStatus=string(m.status??status,`metric status ${id}`,48);
        if(!['measured','pending','unavailable','insufficient_support'].includes(metricStatus)) fail('Invalid metric status');
        if(!(m.value===null || number(m.value))) fail('Metric value must be finite number or null');
        if(metricStatus!=='measured' && m.value!==null) fail('Unavailable metric cannot have a numeric value');
        if(m.support!==undefined && m.support!==null && (!Number.isSafeInteger(m.support)||m.support<0)) fail('Invalid metric support');
        return {name,unit,estimator,status:metricStatus,value:m.value,support:m.support??null};
      })};
    }
    return validated;
  };
  // Cloned detached model: caller mutation never changes a mounted view.
  return {schema:'pah-shared.graph-view@1',view_id,source_revision,graph_role,title,nodes,edges,
    display:{layout,coverage:{scope,total_nodes,total_edges,seed},...(group_order!==undefined?{group_order:[...group_order]}:{})},
    overlays:{nodes:validateOverlays(overlays.nodes,ids,'node'),edges:validateOverlays(overlays.edges,edgeIds,'edge')}};
}

/** Adapted from pyPIQUE's layer layout; tiers are explicit *display groups*. */
export function interactiveGraphLayout(view) {
  return layoutValidated(validateInteractiveGraphView(view));
}
function layoutValidated(model) {
  if(model.display.layout==='recorded') return new Map(model.nodes.map(n=>[n.id,{...n.position}]));
  if(model.display.layout==='circular') {
    const count=Math.max(1,model.nodes.length);
    return new Map(model.nodes.slice().sort((a,b)=>a.id.localeCompare(b.id)).map((n,i)=>[
      n.id,{x:550+Math.cos(2*Math.PI*i/count)*Math.max(160,count*3),y:320+Math.sin(2*Math.PI*i/count)*Math.max(160,count*3)}]));
  }
  const groups = new Map();
  for(const node of model.nodes) {if(!groups.has(node.group)) groups.set(node.group,[]);groups.get(node.group).push(node);}
  const types=orderedGroups(model,groups.keys());
  const gapX=205, bandGap=185;
  let maxColumns=1;for(const items of groups.values())maxColumns=Math.max(maxColumns,items.length);
  const centerX=145+(maxColumns-1)*gapX/2;
  const positions=new Map();
  types.forEach((type,i)=>{
    const items=groups.get(type).slice().sort((a,b)=>a.id.localeCompare(b.id,undefined,{numeric:true}));
    const left=centerX-(items.length-1)*gapX/2;
    items.forEach((node,col)=>positions.set(node.id,{x:left+col*gapX,y:95+i*bandGap}));
  });
  return positions;
}

/** The graph-trace algorithm is ported from pyPIQUE's traceSources/traceInContext.
 * Only edges explicitly opted into provenance tracing are traversed. */
function traceValidated(model, selectedId, {context=false}={}) {
  const known=new Set(model.nodes.map(n=>n.id));
  if(!known.has(selectedId)) return {nodes:new Set(),edges:new Set()};
  const forward=new Map(),reverse=new Map();
  for(const edge of model.edges) {
    if(!edge.traceable || !edge.directed) continue;
    if(!forward.has(edge.source)) forward.set(edge.source,[]);
    forward.get(edge.source).push({neighbor:edge.target,edgeId:edge.id});
    if(!reverse.has(edge.target)) reverse.set(edge.target,[]);
    reverse.get(edge.target).push({neighbor:edge.source,edgeId:edge.id});
  }
  const nodes=new Set(),edges=new Set(),stack=[selectedId];
  while(stack.length){const id=stack.pop();if(nodes.has(id))continue;nodes.add(id);
    for(const item of forward.get(id)??[]){edges.add(item.edgeId);stack.push(item.neighbor);}}
  if(context){const seen=new Set(),ancestors=[selectedId];
    while(ancestors.length){const id=ancestors.pop();if(seen.has(id))continue;seen.add(id);
      for(const item of reverse.get(id)??[]){nodes.add(item.neighbor);edges.add(item.edgeId);ancestors.push(item.neighbor);}}}
  return {nodes,edges};
}
export function interactiveGraphTrace(input, selectedId, options={}) {
  return traceValidated(validateInteractiveGraphView(input),selectedId,options);
}

/** pyPIQUE's layerOverview, generalized: summaries are explicitly display-only. */
export function interactiveLayerOverview(input) {
  const model=validateInteractiveGraphView(input),groups=new Map();
  for(const node of model.nodes){if(!groups.has(node.group))groups.set(node.group,[]);groups.get(node.group).push(node);}
  const entries=model.display.group_order?orderedGroups(model,groups.keys()).map(group=>[group,groups.get(group)]):[...groups];
  const summary=entries.map(([group,items])=>({id:`summary:${group}`,label:`${group||'ungrouped'} · ${items.length} nodes`,kind:'display_summary',group,count:items.length}));
  const present=new Set(summary.map(n=>n.id)),byId=new Map(model.nodes.map(n=>[n.id,n]));
  const pairCounts=new Map();
  for(const edge of model.edges){const a=byId.get(edge.source).group,b=byId.get(edge.target).group;
    if(a===b)continue;
    const key=JSON.stringify([a,b,edge.directed]);pairCounts.set(key,(pairCounts.get(key)??0)+1);}
  return {nodes:summary,edges:[...pairCounts].map(([key,count],index)=>{const [a,b,directed]=JSON.parse(key);
    return {id:`summary-edge:${index}`,source:`summary:${a}`,target:`summary:${b}`,directed,traceable:false,kind:'display_summary',label:`${count} recorded edges`,count};}),
    coverage:{scope:'collapsed',total_nodes:model.display.coverage.total_nodes,total_edges:model.display.coverage.total_edges,
      rendered_nodes:summary.length,rendered_edges:pairCounts.size},summary_ids:present};
}

function bounds(positions) {
  if(!positions.size) return {left:0,right:1000,top:0,bottom:600};
  let left=Infinity,right=-Infinity,top=Infinity,bottom=-Infinity;
  for(const p of positions.values()) {left=Math.min(left,p.x);right=Math.max(right,p.x);top=Math.min(top,p.y);bottom=Math.max(bottom,p.y);}
  return {left:left-120,right:right+120,top:top-75,bottom:bottom+75};
}
function validDimensions(width,height) {
  if(!Number.isInteger(width)||!Number.isInteger(height)||width<320||width>4096||height<240||height>4096) fail('Invalid view dimensions');
}

// The same geometry is used for live frames and complete supplied-view exports.
// Only the live frame installs interactive handlers or selection/trace styling.
function syncEdgeAnnotation(element,edge,enabled,dimmed){
  if(edge.presentation?.annotation===undefined&&edge.presentation?.default_annotation===undefined)return;
  const annotation=Array.from(element.children).find(child=>child.getAttribute('class')==='pah-ig-edge-annotation');
  if(!annotation)return;
  const text=enabled?(dimmed?'':edge.presentation?.annotation):edge.presentation?.default_annotation;
  annotation.textContent=text??'';
  annotation.setAttribute('display',text?'inline':'none');
}
function graphEdgeElement(doc,edge,a,b,status,{active=false,dimmed=false,traced=false,edgeAnnotations=false}={}) {
  const path=el(doc,'g',{'data-edge-id':edge.id,'data-overlay-status':status,'data-trace-member':String(traced),role:'button',tabindex:'0',
    'aria-label':`Edge ${edge.label||edge.id}: ${edge.source} ${edge.directed?'to':'associated with'} ${edge.target}${edge.presentation?.tooltip?' · '+edge.presentation.tooltip:''}`,
    class:`pah-ig-edge${active?' is-selected':''}${dimmed?' is-dimmed':''}`,...presentationAttrs(edge.presentation)});
  const loop=edge.source===edge.target || (a.x===b.x&&a.y===b.y);
  const dx=b.x-a.x,dy=b.y-a.y,len=Math.hypot(dx,dy)||1;
  const ux=loop?0:dx/len,uy=loop?1:dy/len;
  // Directional endpoint and arrowhead reflect the actual drawn relation,
  // not a blanket down-arrow that would falsely reverse upward links.
  const start={x:a.x+ux*28,y:a.y+uy*28};
  const end=loop?{x:a.x,y:a.y-23}:{x:b.x-ux*28,y:b.y-uy*28};
  const d=loop
    ? `M ${a.x} ${a.y-23} C ${a.x-55} ${a.y-85}, ${a.x+55} ${a.y-85}, ${a.x} ${a.y-23}`
    : `M ${start.x} ${start.y} C ${start.x} ${(start.y+end.y)/2}, ${end.x} ${(start.y+end.y)/2}, ${end.x} ${end.y}`;
  path.appendChild(el(doc,'path',{d,fill:'none',class:'pah-ig-edge-line'}));
  if(edge.directed) {
    const bx=end.x-ux*10,by=end.y-uy*10;
    path.appendChild(el(doc,'polygon',{points:`${end.x},${end.y} ${bx-uy*5},${by+ux*5} ${bx+uy*5},${by-ux*5}`,class:'pah-ig-arrow-head'}));
  }
  if(edge.presentation?.annotation!==undefined||edge.presentation?.default_annotation!==undefined){
    path.appendChild(el(doc,'text',{x:a.x/2+b.x/2,y:loop?a.y-75:a.y/2+b.y/2-6,'text-anchor':'middle',class:'pah-ig-edge-annotation'}));
    syncEdgeAnnotation(path,edge,edgeAnnotations,dimmed);
  }
  path.appendChild(el(doc,'title',{},edge.presentation?.tooltip??(edge.label||edge.id)));
  return path;
}
function graphNodeElement(doc,node,p,status,{active=false,dimmed=false,traced=false}={}) {
  const button=el(doc,'g',{transform:`translate(${p.x} ${p.y})`,role:'button',tabindex:'0',
    'data-node-id':node.id,'data-overlay-status':status,'data-trace-member':String(traced),
    'aria-label':`Node ${node.label}; ${node.group}; analysis ${status}${node.presentation?.tooltip?' · '+node.presentation.tooltip:''}`,
    class:`pah-ig-node${active?' is-selected':''}${dimmed?' is-dimmed':''}`,...presentationAttrs(node.presentation)});
  button.appendChild(el(doc,'rect',{x:-82,y:-23,width:164,height:46,rx:8,class:'pah-ig-node-bg'}));
  button.appendChild(el(doc,'text',{'text-anchor':'middle',y:node.presentation?.value_text!==undefined?-4:5,class:'pah-ig-node-label'},
    node.label.length>25?node.label.slice(0,22)+'…':node.label));
  if(node.presentation?.value_text!==undefined)button.appendChild(el(doc,'text',{'text-anchor':'middle',y:14,class:'pah-ig-node-value'},node.presentation.value_text));
  button.appendChild(el(doc,'title',{},node.presentation?.tooltip??`${node.label} — ${node.id} (${node.kind||node.group})`));
  return button;
}

// Bounding-volume hierarchy over immutable presentation geometry. Leaf size is
// an indexing granularity, not a source or frame limit. Edge hulls deliberately
// overestimate the actual cubic path (including self loops and arrowheads).
const intersects=(a,b)=>a.left<=b.right&&a.right>=b.left&&a.top<=b.bottom&&a.bottom>=b.top;
function hull(a,b=a,pad=100){return {left:Math.min(a.x,b.x)-pad,right:Math.max(a.x,b.x)+pad,
  top:Math.min(a.y,b.y)-pad,bottom:Math.max(a.y,b.y)+pad};}
function spatialIndex(records){
  function build(items){
    if(!items.length)return null;
    const box={left:Infinity,right:-Infinity,top:Infinity,bottom:-Infinity};
    for(const {box:b} of items){box.left=Math.min(box.left,b.left);box.right=Math.max(box.right,b.right);
      box.top=Math.min(box.top,b.top);box.bottom=Math.max(box.bottom,b.bottom);}
    if(items.length<=32)return {box,items};
    const axis=box.right-box.left>=box.bottom-box.top?'left':'top';
    items.sort((a,b)=>a.box[axis]-b.box[axis]);const middle=Math.floor(items.length/2);
    return {box,children:[build(items.slice(0,middle)),build(items.slice(middle))]};
  }
  const root=build(records.slice());
  return area=>{const found=[];function visit(tree){if(!tree||!intersects(area,tree.box))return;
    if(tree.items){for(const item of tree.items)if(intersects(area,item.box))found.push(item);}
    else for(const child of tree.children)visit(child);}
    visit(root);return found;};
}
function viewportGeometry(model){
  const positions=layoutValidated(model),nodes=new Map(),edges=new Map();
  for(const node of model.nodes)nodes.set(node.id,{item:node,box:hull(positions.get(node.id))});
  for(const edge of model.edges)edges.set(edge.id,{item:edge,box:hull(positions.get(edge.source),positions.get(edge.target),110)});
  const area=bounds(positions);
  // Fail explicitly for numerically unrepresentable coordinates, not record counts.
  if(!Object.values(area).every(number)||!number(area.right-area.left)||!number(area.bottom-area.top))fail('Graph geometry cannot be represented in a viewport');
  return {positions,nodes,edges,area,queryNodes:spatialIndex([...nodes.values()]),queryEdges:spatialIndex([...edges.values()])};
}

/**
 * Mount an opt-in scientific viewer. No DOM is touched until explicit mount.
 * API intentionally resembles pyPIQUE's mount/update/fit/zoom/overview/context.
 * A view can be displayed without scientific observations or metrics.
 */
export function mountInteractiveGraph(container,input,{document=container?.ownerDocument,width=1000,height=580,
  onSelect=()=>{},onViewportChange=()=>{},renderMode='paged',renderBatchSize=100,viewportOverscan=80,edgeAnnotations=false}={}) {
  if(!container||typeof container.replaceChildren!=='function'||!document?.createElementNS) fail('DOM container required');
  if(typeof onSelect!=='function'||typeof onViewportChange!=='function') fail('Event callbacks must be functions');
  validDimensions(width,height);
  if(typeof edgeAnnotations!=='boolean')fail('edgeAnnotations must be boolean');
  if(!['paged','viewport'].includes(renderMode)||!Number.isSafeInteger(renderBatchSize)||renderBatchSize<=0||!number(viewportOverscan)||viewportOverscan<0)fail('Invalid progressive rendering options');
  let model=validateInteractiveGraphView(input),selected=null,dragging=null,destroyed=false;
  let manualOverview=false,groupFocus=null,groupPage=0,overviewPage=0,edgePage=0,focusOnly=false;
  const PAGE_SIZE=12;
  let camera={x:0,y:0,zoom:1};
  let lastCoverage=null, cameraLayer=null;
  let knownIds={nodes:new Set(model.nodes.map(n=>n.id)),edges:new Set(model.edges.map(e=>e.id))};
  let cachedTrace=null;
  let overviewCache=null;
  let geometry=renderMode==='viewport'?viewportGeometry(model):null,progressive=null,pendingFrame=null,generation=0;
  const inViewportMode=()=>renderMode==='viewport'&&!manualOverview&&groupFocus===null;
  function cancelFrame(){generation++;if(pendingFrame){pendingFrame.cancel();pendingFrame=null;}}
  function scheduleFrame(fn){
    // Use the current owner window so the same viewer works after detachment.
    const win=svg.ownerDocument.defaultView;
    if(win?.requestAnimationFrame&&win?.cancelAnimationFrame){const id=win.requestAnimationFrame(fn);return {cancel:()=>win.cancelAnimationFrame(id)};}
    const id=setTimeout(fn,0);return {cancel:()=>clearTimeout(id)};
  }
  function worldViewport(pad=0){return {left:(-camera.x-pad)/camera.zoom,right:(width-camera.x+pad)/camera.zoom,
    top:(-camera.y-pad)/camera.zoom,bottom:(height-camera.y+pad)/camera.zoom};}
  function selectionTrace(){
    if(selected?.kind==='node' && (!cachedTrace || cachedTrace.id!==selected.id || cachedTrace.context===focusOnly)) {
      cachedTrace={id:selected.id,context:!focusOnly,value:traceValidated(model,selected.id,{context:!focusOnly})};
    }
    return selected?.kind==='node'?cachedTrace.value:{nodes:new Set(),edges:new Set()};
  }
  const fullOverview=()=>overviewCache ?? (overviewCache=interactiveLayerOverview(model));
  function overviewPageView() {
    const overview=fullOverview(), count=Math.max(1,Math.ceil(overview.nodes.length/limits.overviewGroups));
    overviewPage=Math.min(overviewPage,count-1);
    const pageNodes=overview.nodes.slice(overviewPage*limits.overviewGroups,(overviewPage+1)*limits.overviewGroups);
    const keep=new Set(pageNodes.map(n=>n.id));
    // Edges between summary groups on the displayed page are only a presentation
    // subset. Every original edge remains part of the verified source graph.
    const allEdges=overview.edges.filter(e=>keep.has(e.source)&&keep.has(e.target));
    const edgePages=Math.max(1,Math.ceil(allEdges.length/limits.renderEdges));
    edgePage=Math.min(edgePage,edgePages-1);
    return {...overview,nodes:pageNodes,edges:allEdges.slice(edgePage*limits.renderEdges,(edgePage+1)*limits.renderEdges),
      coverage:{...overview.coverage,rendered_nodes:pageNodes.length,rendered_edges:Math.min(limits.renderEdges,allEdges.length-edgePage*limits.renderEdges),
        page_index:overviewPage,page_count:count,edge_page_index:edgePage,edge_page_count:edgePages},
      automaticOverview:true};
  }
  const svg=el(document,'svg',{viewBox:`0 0 ${width} ${height}`,role:'group',tabindex:'0',
    'aria-label':model.title || 'Interactive scientific graph',class:'pah-interactive-graph'});
  container.replaceChildren(svg);
  const ids=()=>knownIds;
  function notifyViewport() {if(destroyed)return;onViewportChange({view_id:model.view_id,source_revision:model.source_revision,camera:{...camera},coverage:copy(lastCoverage)});}
  function visibleGraph() {
    if(manualOverview && !selected) return overviewPageView();
    const nodes=model.nodes,edges=model.edges;
    let visibleNodes=nodes, visibleEdges=edges,scope=model.display.coverage.scope;
    if(groupFocus!==null) {
      const main=nodes.filter(n=>n.group===groupFocus).slice(groupPage*PAGE_SIZE,(groupPage+1)*PAGE_SIZE);
      const base=new Set(main.map(n=>n.id)),neighbor=[];
      for(const edge of edges){if(base.has(edge.source) && !base.has(edge.target)) neighbor.push(edge.target);
        if(base.has(edge.target) && !base.has(edge.source)) neighbor.push(edge.source);}
      const keep=new Set([...base,...[...new Set(neighbor)].sort().slice(0,72)]);
      // When source navigation chooses a specific edge, its two original
      // endpoints must remain visible even in a very high-degree neighborhood.
      if(selected?.kind==='edge') {
        const chosen=edges.find(e=>e.id===selected.id);
        if(chosen && (base.has(chosen.source)||base.has(chosen.target))) {
          keep.add(chosen.source);keep.add(chosen.target);
        }
      }
      visibleNodes=nodes.filter(n=>keep.has(n.id));
      visibleEdges=edges.filter(e=>keep.has(e.source)&&keep.has(e.target)&&(base.has(e.source)||base.has(e.target)));
      // Dense pages are split into labeled edge pages instead of bouncing back
      // to a one-node overview or silently discarding the tail.
      const edgePages=Math.max(1,Math.ceil(visibleEdges.length/limits.renderEdges));
      edgePage=Math.min(edgePage,edgePages-1);
      const originalEdgeCount=visibleEdges.length;
      visibleEdges=visibleEdges.slice(edgePage*limits.renderEdges,(edgePage+1)*limits.renderEdges);
      return {nodes:visibleNodes,edges:visibleEdges,coverage:{scope:'page',
        total_nodes:model.display.coverage.total_nodes,total_edges:model.display.coverage.total_edges,
        rendered_nodes:visibleNodes.length,rendered_edges:visibleEdges.length,
        page_index:groupPage,page_count:Math.max(1,Math.ceil(nodes.filter(n=>n.group===groupFocus).length/PAGE_SIZE)),
        edge_page_index:edgePage,edge_page_count:edgePages,eligible_edges:originalEdgeCount}};
    } else if(focusOnly && selected?.kind==='node') {
      const traced=interactiveGraphTrace(model,selected.id);
      visibleNodes=nodes.filter(n=>traced.nodes.has(n.id));visibleEdges=edges.filter(e=>traced.edges.has(e.id));scope='filtered';
    }
    if(visibleNodes.length>limits.renderNodes || visibleEdges.length>limits.renderEdges) {
      // A large graph is *not* truncated invisibly. Use a labelled layer overview,
      // then page into real nodes, as pyPIQUE's explorer does.
      return overviewPageView();
    }
    return {nodes:visibleNodes,edges:visibleEdges,
      coverage:{scope,total_nodes:model.display.coverage.total_nodes,total_edges:model.display.coverage.total_edges,
        rendered_nodes:visibleNodes.length,rendered_edges:visibleEdges.length}};
  }
  function positionsFor(current) {
    if(current.summary_ids){const groups=model.display.group_order?orderedGroups(model,new Set(current.nodes.map(n=>n.group))):[...new Set(current.nodes.map(n=>n.group))].sort();
      return new Map(current.nodes.map(n=>[n.id,{x:400,y:100+groups.indexOf(n.group)*155}]));}
    // Fast validated layout of the visible subset without requiring a new scientific object.
    if(model.display.layout==='recorded') return new Map(current.nodes.map(n=>[n.id,{...n.position}]));
    if(model.display.layout==='circular') {const ordered=current.nodes.slice().sort((a,b)=>a.id.localeCompare(b.id));
      return new Map(ordered.map((n,i)=>[n.id,{x:500+Math.cos(2*Math.PI*i/Math.max(1,ordered.length))*Math.max(160,ordered.length*3),
        y:290+Math.sin(2*Math.PI*i/Math.max(1,ordered.length))*Math.max(160,ordered.length*3)}]));}
    const groups=new Map();for(const n of current.nodes){if(!groups.has(n.group))groups.set(n.group,[]);groups.get(n.group).push(n);}
    const tiers=orderedGroups(model,groups.keys());
    const max=Math.max(1,...tiers.map(t=>groups.get(t).length));
    const center=145+(max-1)*205/2,positions=new Map();
    tiers.forEach((t,i)=>{const items=groups.get(t).slice().sort((a,b)=>a.id.localeCompare(b.id,undefined,{numeric:true}));
      const left=center-(items.length-1)*205/2;items.forEach((n,j)=>positions.set(n.id,{x:left+j*205,y:95+i*185}));});
    return positions;
  }
  function applyCamera(){
    if(destroyed)return;
    cameraLayer?.setAttribute('transform',`translate(${camera.x} ${camera.y}) scale(${camera.zoom})`);
  }
  function drawViewport(){
    cancelFrame();
    geometry??=viewportGeometry(model);
    if(!progressive){
      const group=el(document,'g');const edgeLayer=el(document,'g',{'data-layer':'edges'}),nodeLayer=el(document,'g',{'data-layer':'nodes'});
      group.appendChild(edgeLayer);group.appendChild(nodeLayer);svg.replaceChildren(group);cameraLayer=group;
      progressive={edgeLayer,nodeLayer,nodes:new Map(),edges:new Map()};
    }
    applyCamera();
    const frame=progressive,token=generation,trace=selectionTrace(),hasTrace=selected?.kind==='node';
    const area=worldViewport(viewportOverscan);
    const nodes=geometry.queryNodes(area).filter(r=>!focusOnly||!hasTrace||trace.nodes.has(r.item.id));
    const edges=geometry.queryEdges(area).filter(r=>!focusOnly||!hasTrace||trace.edges.has(r.item.id));
    const candidates={nodes,edges};
    // Retain unchanged visible objects and their DOM identities on navigation.
    // Culling never removes a record from the validated snapshot.
    const styleFor=(kind,id)=>({active:selected?.kind===(kind==='nodes'?'node':'edge')&&selected.id===id,
      dimmed:hasTrace&&!trace[kind].has(id),traced:hasTrace&&trace[kind].has(id),edgeAnnotations});
    for(const kind of ['nodes','edges']){
      const keep=new Set(candidates[kind].map(r=>r.item.id));
      for(const [id,element] of frame[kind]){
        if(!keep.has(id)){element.remove();frame[kind].delete(id);continue;}
        const {active,dimmed,traced}=styleFor(kind,id);
        const cls=`pah-ig-${kind==='nodes'?'node':'edge'}${active?' is-selected':''}${dimmed?' is-dimmed':''}`;
        if(element.getAttribute('class')!==cls)element.setAttribute('class',cls);
        if(kind==='edges')syncEdgeAnnotation(element,geometry.edges.get(id).item,edgeAnnotations,dimmed);
        element.setAttribute('data-trace-member',String(traced));
      }
    }
    const tasks=[];
    // Selected objects are scheduled first, then nodes and edges. Separate SVG
    // layers keep edge geometry below nodes regardless of insertion order.
    for(const kind of ['nodes','edges'])for(const {item} of candidates[kind])if(!frame[kind].has(item.id))tasks.push({kind,item});
    if(selected){const i=tasks.findIndex(t=>t.kind===`${selected.kind}s`&&t.item.id===selected.id);
      if(i>0)tasks.unshift(tasks.splice(i,1)[0]);}
    let cursor=0;
    function coverage(){
      const source=model.display.coverage;
      lastCoverage={scope:'viewport',source_scope:source.scope,source_seed:source.seed,total_nodes:source.total_nodes,total_edges:source.total_edges,
        supplied_nodes:model.nodes.length,supplied_edges:model.edges.length,rendered_nodes:frame.nodes.size,rendered_edges:frame.edges.size,
        target_nodes:nodes.length,target_edges:edges.length,rendering:cursor<tasks.length,overscan:viewportOverscan,trace_only:Boolean(focusOnly&&hasTrace)};
      svg.setAttribute('aria-busy',String(lastCoverage.rendering));
      svg.setAttribute('aria-label',`${model.title||'Scientific graph'}; viewport frame ${frame.nodes.size}/${nodes.length} candidate nodes and ${frame.edges.size}/${edges.length} candidate edges; source ${source.scope}, ${source.total_nodes} nodes and ${source.total_edges} edges`);
    }
    function advance(){
      if(destroyed||token!==generation)return;
      pendingFrame=null;
      const end=Math.min(tasks.length,cursor+renderBatchSize);
      for(;cursor<end;cursor++){
        const {kind,item}=tasks[cursor],singular=kind==='nodes'?'node':'edge';
        const style=styleFor(kind,item.id);
        const status=model.overlays[kind][item.id]?.status??'unavailable';
        const owner=svg.ownerDocument;
        const element=kind==='nodes'?graphNodeElement(owner,item,geometry.positions.get(item.id),status,style):
          graphEdgeElement(owner,item,geometry.positions.get(item.source),geometry.positions.get(item.target),status,style);
        const choose=()=>{if(!destroyed&&progressive===frame&&frame[kind].get(item.id)===element)select(singular,item.id);};
        element.addEventListener('click',event=>{event.stopPropagation?.();choose();});
        element.addEventListener('keydown',event=>{if(event.key==='Enter'||event.key===' '){event.preventDefault?.();choose();}});
        frame[kind].set(item.id,element);frame[kind==='nodes'?'nodeLayer':'edgeLayer'].appendChild(element);
      }
      coverage();if(cursor<tasks.length)pendingFrame=scheduleFrame(advance);
      notifyViewport();
    }
    // Report the actual mounted frame immediately; no future candidates are
    // counted as rendered. Each scheduled batch is independently cancellable.
    coverage();if(tasks.length)pendingFrame=scheduleFrame(advance);
  }
  function resetProgressive(){cancelFrame();progressive=null;svg.setAttribute('aria-busy','false');}
  function navigateCamera(){if(inViewportMode())drawViewport();else applyCamera();notifyViewport();}
  function draw(){
    if(destroyed)return;
    if(inViewportMode()){drawViewport();return;}
    resetProgressive();svg.replaceChildren();
    const current=visibleGraph(),positions=positionsFor(current);
    lastCoverage=current.coverage;
    svg.setAttribute('aria-label',`${model.title||'Scientific graph'}; ${current.coverage.scope} view showing ${current.coverage.rendered_nodes} nodes and ${current.coverage.rendered_edges} edges of ${current.coverage.total_nodes} nodes and ${current.coverage.total_edges} edges`);
    const group=el(document,'g',{transform:`translate(${camera.x} ${camera.y}) scale(${camera.zoom})`});
    svg.appendChild(group);cameraLayer=group;
    const trace=selectionTrace();
    const hasTrace=selected?.kind==='node' && !current.summary_ids;
    const byId=new Map(positions);
    const edgeLayer=el(document,'g',{'data-layer':'edges'});
    for(const edge of current.edges){const a=byId.get(edge.source),b=byId.get(edge.target);if(!a||!b)continue;
      const active=selected?.kind==='edge'&&selected.id===edge.id;
      const path=graphEdgeElement(document,edge,a,b,model.overlays.edges[edge.id]?.status??'unavailable',
        {active,dimmed:hasTrace&&!trace.edges.has(edge.id),traced:hasTrace&&trace.edges.has(edge.id),edgeAnnotations});
      const choose=()=>{if(current.summary_ids)return;select('edge',edge.id);};
      path.addEventListener('click',event=>{event.stopPropagation?.();choose();});
      path.addEventListener('keydown',event=>{if(event.key==='Enter'||event.key===' '){event.preventDefault?.();choose();}});
      edgeLayer.appendChild(path);
    }
    group.appendChild(edgeLayer);
    const nodeLayer=el(document,'g',{'data-layer':'nodes'});
    for(const node of current.nodes){const p=positions.get(node.id);if(!p)continue;
      const active=selected?.kind==='node' && selected.id===node.id;
      const status=model.overlays.nodes[node.id]?.status ?? 'unavailable';
      const button=graphNodeElement(document,node,p,status,{active,dimmed:hasTrace&&!trace.nodes.has(node.id),traced:hasTrace&&trace.nodes.has(node.id)});
      const choose=()=>{
        if(current.summary_ids){if(current.automaticOverview||manualOverview){groupFocus=node.group;groupPage=0;manualOverview=false;selected=null;fit();}return;}
        select('node',node.id);
      };
      button.addEventListener('click',event=>{event.stopPropagation?.();choose();});
      button.addEventListener('keydown',event=>{if(event.key==='Enter'||event.key===' '){event.preventDefault?.();choose();}});
      nodeLayer.appendChild(button);
    }
    group.appendChild(nodeLayer);
  }
  function fit(){if(destroyed)return;
    const viewport=inViewportMode();
    const area=viewport?(geometry??=viewportGeometry(model)).area:bounds(positionsFor(visibleGraph()));
    const w=Math.max(1,area.right-area.left),h=Math.max(1,area.bottom-area.top);
    const tall=height/h*.87;
    const zoom=viewport?Math.min(2,Math.min(width/w,height/h)*.94):w>width*3?Math.min(1.15,Math.max(.35,tall)):
      Math.min(2,Math.max(.04,Math.min(width/w,height/h)*.94));
    camera={zoom,x:width/2-(area.left+w/2)*zoom,y:height/2-(area.top+h/2)*zoom};draw();notifyViewport();}
  function zoom(factor,anchorX=width/2,anchorY=height/2){
    if(destroyed)return;
    if(!number(factor)||factor<=0||!number(anchorX)||!number(anchorY)) fail('Invalid zoom argument');
    const floor=inViewportMode()?Math.min(.025,Math.min(width/Math.max(1,geometry.area.right-geometry.area.left),height/Math.max(1,geometry.area.bottom-geometry.area.top))*.94):.025;
    const next=Math.max(floor,Math.min(6,camera.zoom*factor)),ratio=next/camera.zoom;
    camera.x=anchorX-(anchorX-camera.x)*ratio;camera.y=anchorY-(anchorY-camera.y)*ratio;
    camera.zoom=next;navigateCamera();}
  function select(kind,id,{recenter=false,emitSelection=true}={}){
    if(destroyed)return false;
    const known=ids();if(!['node','edge'].includes(kind)||!known[`${kind}s`].has(id))return false;
    manualOverview=false;focusOnly=false;
    // Direct selection from the linked-record navigator must expose a real node
    // even when the automatic overview is active. Never treat a summary as it.
    if(renderMode==='paged' && kind==='node' && (model.nodes.length>limits.renderNodes || model.edges.length>limits.renderEdges)) {
      const node=model.nodes.find(n=>n.id===id);
      groupFocus=node.group;
      const groupNodes=model.nodes.filter(n=>n.group===groupFocus);
      groupPage=Math.floor(groupNodes.findIndex(n=>n.id===id)/PAGE_SIZE);
      edgePage=0;
    } else if (renderMode==='paged' && kind==='edge' && (model.nodes.length>limits.renderNodes || model.edges.length>limits.renderEdges)) {
      const edge=model.edges.find(e=>e.id===id);
      const node=model.nodes.find(n=>n.id===edge.source);
      groupFocus=node?.group??null;
      const groupNodes=model.nodes.filter(n=>n.group===groupFocus);
      groupPage=Math.max(0,Math.floor(groupNodes.findIndex(n=>n.id===edge.source)/PAGE_SIZE));
      edgePage=0;
    } else {groupFocus=null;}
    selected={kind,id};
    if(kind==='edge' && groupFocus!==null) {
      const edge=model.edges.find(e=>e.id===id);
      const main=model.nodes.filter(n=>n.group===groupFocus).slice(groupPage*PAGE_SIZE,(groupPage+1)*PAGE_SIZE);
      const base=new Set(main.map(n=>n.id)),neighbor=new Set();
      for(const item of model.edges) {
        if(base.has(item.source))neighbor.add(item.target);
        if(base.has(item.target))neighbor.add(item.source);
      }
      const keep=new Set([...base,...[...neighbor].sort().filter(n=>!base.has(n)).slice(0,72),edge.source,edge.target]);
      const eligible=model.edges.filter(item=>keep.has(item.source)&&keep.has(item.target)&&
        (base.has(item.source)||base.has(item.target)));
      const edgeIndex=eligible.findIndex(item=>item.id===id);
      if(edgeIndex>=0)edgePage=Math.floor(edgeIndex/limits.renderEdges);
    }
    if(inViewportMode()){
      geometry??=viewportGeometry(model);
      const box=geometry[`${kind}s`].get(id).box;
      // Linked record selection reveals an offscreen object by default.
      if(recenter||!intersects(box,worldViewport())){
        const point=kind==='node'?geometry.positions.get(id):(()=>{const edge=geometry.edges.get(id).item;
          const a=geometry.positions.get(edge.source),b=geometry.positions.get(edge.target);
          return {x:a.x/2+b.x/2,y:a.y/2+b.y/2};})();
        camera.x=width/2-point.x*camera.zoom;camera.y=height/2-point.y*camera.zoom;
      }
    } else if(recenter){
      const current=visibleGraph(),positions=positionsFor(current);
      const point=kind==='node'?positions.get(id):(()=>{const edge=model.edges.find(e=>e.id===id);
        const a=positions.get(edge.source),b=positions.get(edge.target);
        return a&&b?{x:(a.x+b.x)/2,y:(a.y+b.y)/2}:null;})();
      if(point){camera.x=width/2-point.x*camera.zoom;camera.y=height/2-point.y*camera.zoom;}
    }
    draw();if(recenter||inViewportMode())notifyViewport();
    if(emitSelection)onSelect({view_id:model.view_id,source_revision:model.source_revision,graph_role:model.graph_role,kind,id});
    return true;
  }
  const svgPoint=event=>{
    // Fullscreen/detached stages may letterbox the fixed viewBox. Use the
    // real SVG transform rather than stretching coordinates to the CSS box.
    const matrix=svg.getScreenCTM?.();
    if(matrix && svg.createSVGPoint){const p=svg.createSVGPoint();p.x=event.clientX;p.y=event.clientY;
      const at=p.matrixTransform(matrix.inverse());if(number(at.x)&&number(at.y))return {x:at.x,y:at.y};}
    const rect=svg.getBoundingClientRect?.()??{left:0,top:0,width,height};
    return {x:(event.clientX-rect.left)*width/Math.max(1,rect.width),y:(event.clientY-rect.top)*height/Math.max(1,rect.height)};};
  svg.addEventListener('wheel',event=>{event.preventDefault?.();const at=svgPoint(event);zoom(event.deltaY<0?1.18:1/1.18,at.x,at.y);},{passive:false});
  svg.addEventListener('pointerdown',event=>{if(event.button!==0 || event.target?.closest?.('.pah-ig-node, .pah-ig-edge'))return;
    dragging={pointer:event.pointerId,last:svgPoint(event)};svg.setPointerCapture?.(event.pointerId);});
  svg.addEventListener('pointermove',event=>{if(!dragging||dragging.pointer!==event.pointerId)return;
    const next=svgPoint(event);camera.x+=next.x-dragging.last.x;camera.y+=next.y-dragging.last.y;dragging.last=next;navigateCamera();});
  ['pointerup','pointercancel','lostpointercapture'].forEach(name=>svg.addEventListener(name,()=>{dragging=null;}));
  svg.addEventListener('keydown',event=>{
    if(event.target!==svg)return;
    if(['ArrowUp','ArrowDown','ArrowLeft','ArrowRight'].includes(event.key)){
      event.preventDefault?.();camera.x+=event.key==='ArrowLeft'?45:event.key==='ArrowRight'?-45:0;
      camera.y+=event.key==='ArrowUp'?45:event.key==='ArrowDown'?-45:0;navigateCamera();}
  });
  fit();
  return {
    get svg(){return svg;},get selection(){return selected?{...selected}:null;},
    get coverage(){return copy(lastCoverage);},get camera(){return {...camera};},
    // All supplied validated records, not just the rendered frame or unseen owner data.
    get identity(){if(destroyed)fail('Viewer destroyed');return {view_id:model.view_id,source_revision:model.source_revision,graph_role:model.graph_role,title:model.title};},
    snapshot(){if(destroyed)fail('Viewer destroyed');return copy(model);},
    select,fit,zoom,
    get renderMode(){return renderMode;},
    get edgeAnnotationsVisible(){return edgeAnnotations;},
    setEdgeAnnotations(value){if(destroyed)return;if(typeof value!=='boolean')fail('edgeAnnotations must be boolean');
      if(value===edgeAnnotations)return;edgeAnnotations=value;draw();notifyViewport();},
    // Rebind scheduled work after a consumer moves the SVG to another window.
    refreshViewport(){if(!destroyed&&inViewportMode()){drawViewport();notifyViewport();}},
    setRenderMode(mode){if(destroyed)fail('Viewer destroyed');if(!['paged','viewport'].includes(mode))fail('Invalid render mode');
      if(mode===renderMode)return;
      if(mode==='viewport')geometry??=viewportGeometry(model);
      renderMode=mode;manualOverview=false;groupFocus=null;focusOnly=false;overviewPage=0;edgePage=0;fit();
      if(selected&&mode==='paged')select(selected.kind,selected.id,{recenter:true,emitSelection:false});},
    overview(){manualOverview=true;groupFocus=null;selected=null;focusOnly=false;overviewPage=0;edgePage=0;fit();},
    context(){manualOverview=false;groupFocus=null;focusOnly=false;overviewPage=0;edgePage=0;fit();},
    focusSources(value){focusOnly=Boolean(value);manualOverview=false;groupFocus=null;fit();},
    get focusOnly(){return focusOnly;},
    nextPage(){
      if(inViewportMode())return;
      if(groupFocus===null){const pages=Math.ceil(fullOverview().nodes.length/limits.overviewGroups);
        if(edgePage+1<(lastCoverage?.edge_page_count??1)){edgePage++;fit();}
        else if(overviewPage+1<pages){overviewPage++;edgePage=0;fit();}return;}
      if(edgePage+1<(lastCoverage?.edge_page_count??1)){edgePage++;fit();return;}
      const count=model.nodes.filter(n=>n.group===groupFocus).length;
      if((groupPage+1)*PAGE_SIZE<count){groupPage++;edgePage=0;fit();}
    },
    previousPage(){
      if(inViewportMode())return;
      if(groupFocus===null){if(edgePage>0){edgePage--;fit();}
        else if(overviewPage>0){overviewPage--;edgePage=0;fit();}return;}
      if(edgePage>0){edgePage--;fit();return;}
      if(groupPage>0){groupPage--;edgePage=0;fit();}
    },
    get viewDescription(){return groupFocus!==null?`Group ${groupFocus}, page ${groupPage+1} · source totals preserved`:
      lastCoverage?.scope==='collapsed'?'Layer overview (display summaries; original graph unchanged)':
        inViewportMode()?(focusOnly?'Progressive viewport · directed trace':'Progressive viewport'):focusOnly?'Recorded directed trace':'Graph in context';},
    update(next,{preserveSelection=false}={}){
      if(destroyed)fail('Viewer destroyed');
      const normalized=validateInteractiveGraphView(next),same=normalized.view_id===model.view_id&&normalized.source_revision===model.source_revision;
      const nextGeometry=renderMode==='viewport'?viewportGeometry(normalized):null;
      resetProgressive();geometry=nextGeometry;model=normalized;knownIds={nodes:new Set(model.nodes.map(n=>n.id)),edges:new Set(model.edges.map(e=>e.id))};
      cachedTrace=null;overviewCache=null;overviewPage=0;edgePage=0;manualOverview=false;groupFocus=null;focusOnly=false;
      if(!same || !preserveSelection || !(selected && ids()[`${selected.kind}s`].has(selected.id)))selected=null;
      svg.setAttribute('aria-label',model.title||'Interactive scientific graph');fit();
    },
    destroy(){if(destroyed)return;destroyed=true;cancelFrame();progressive=null;geometry=null;dragging=null;cameraLayer=null;container.replaceChildren();}
  };
}

/** Read-only, aligned table model for owner-side table components. Selection calls viewer.select(). */
export function interactiveGraphRows(input) {
  const model=validateInteractiveGraphView(input);
  return {nodes:model.nodes.map(n=>({id:n.id,label:n.label,kind:n.kind,group:n.group,overlay_status:model.overlays.nodes[n.id]?.status??'unavailable',metrics:copy(model.overlays.nodes[n.id]?.metrics??[])})),
    edges:model.edges.map(e=>({id:e.id,source:e.source,target:e.target,directed:e.directed,kind:e.kind,overlay_status:model.overlays.edges[e.id]?.status??'unavailable',metrics:copy(model.overlays.edges[e.id]?.metrics??[])})),
    view_id:model.view_id,source_revision:model.source_revision};
}

/** Export only the current SVG viewport, with its actual presentation coverage.
 * The validated snapshot is a separate export; no owner data is fetched here.
 */
export function exportInteractiveGraphSVG(viewer) {
  const svg=viewer.svg, doc=svg.ownerDocument, win=doc.defaultView;
  const snapshot=viewer.identity, coverage=viewer.coverage;
  const [, , width,height]=svg.getAttribute('viewBox').split(/\s+/).map(Number);
  const outer=el(doc,'svg',{viewBox:`0 0 ${width} ${height+48}`,width,height:height+48});
  outer.appendChild(el(doc,'title',{},snapshot.title||'Graph viewport'));
  outer.appendChild(el(doc,'desc',{},JSON.stringify({view_id:snapshot.view_id,source_revision:snapshot.source_revision,
    graph_role:snapshot.graph_role,coverage,camera:viewer.camera,selection:viewer.selection,
    export_scope:'current_viewport'})));
  const clone=svg.cloneNode(true);
  const originals=[svg,...svg.querySelectorAll('*')], copies=[clone,...clone.querySelectorAll('*')];
  // Resolve the live viewer's CSS (including owner theme variables) into a
  // fixed set of SVG presentation properties; no stylesheet URLs or scripts.
  const properties=['fill','fill-opacity','stroke','stroke-width','stroke-opacity','stroke-dasharray',
    'stroke-linecap','stroke-linejoin','opacity','display','font-family','font-size','font-weight','font-style','text-anchor'];
  originals.forEach((item,i)=>{
    const computed=win.getComputedStyle(item);
    for(const key of properties){const value=computed.getPropertyValue(key);
      if(value && !/url\s*\(/i.test(value))copies[i].style.setProperty(key,value);}
    copies[i].removeAttribute('tabindex');
  });
  clone.setAttribute('width',width);clone.setAttribute('height',height);
  clone.setAttribute('overflow','hidden');
  const bg=win.getComputedStyle(svg).backgroundColor;
  outer.appendChild(el(doc,'rect',{width,height:height+48,fill:'#ffffff'}));
  if(bg)outer.appendChild(el(doc,'rect',{width,height,fill:bg}));
  outer.appendChild(clone);
  outer.appendChild(el(doc,'text',{x:10,y:height+18,fill:'#193657','font-size':12,'font-family':'system-ui,sans-serif'},
    `Viewport · ${coverage.scope} · frame: ${coverage.rendered_nodes}/${coverage.total_nodes} nodes; ${coverage.rendered_edges}/${coverage.total_edges} edges`));
  outer.appendChild(el(doc,'text',{x:10,y:height+36,fill:'#193657','font-size':11,'font-family':'system-ui,sans-serif'},
    coverage.rendering?'Progressive frame incomplete at export time; see SVG description for target and source coverage.':
    'Current camera may clip the frame. See SVG description for revision, selection and coverage.'));
  return new win.XMLSerializer().serializeToString(outer);
}

// The full supplied-view export uses the shared geometry and a neutral,
// self-contained presentation. No CSS/network dependency or user CSS injection.
const exportStyle = `
.pah-ig-node-bg { fill:#fff; stroke:#91a7bf; stroke-width:1.6; }
.pah-ig-node-label { fill:#193657; font:12px system-ui,sans-serif; }
.pah-ig-edge-line { stroke:#748da8; stroke-width:2; }
.pah-ig-arrow-head { fill:#748da8; }
[data-overlay-status="insufficient_support"] .pah-ig-node-bg { stroke-dasharray:5 4; }
.pah-ig-node[data-presentation-fill] .pah-ig-node-bg { fill:var(--pah-ig-object-fill); }
.pah-ig-node[data-presentation-stroke] .pah-ig-node-bg { stroke:var(--pah-ig-object-stroke); }
.pah-ig-edge[data-presentation-stroke] .pah-ig-edge-line { stroke:var(--pah-ig-object-stroke); }
.pah-ig-edge[data-presentation-stroke] .pah-ig-arrow-head { fill:var(--pah-ig-object-stroke); }
.pah-ig-edge[data-presentation-dashed] .pah-ig-edge-line { stroke-dasharray:6 5; }
.pah-ig-edge-annotation,.pah-ig-node-value { fill:#193657;font:10px system-ui,sans-serif; }
`;
function requireNotAborted(signal){
  if(signal?.aborted){const error=new Error('Graph export cancelled');error.name='AbortError';throw error;}
}

/** Generate a vector overview of EVERY supplied record, independent of the
 * current camera, page, and trace. The source coverage may still be partial.
 * Layout and validation are synchronous; DOM generation yields between batches.
 * No data is fetched and no mounted graph state is mutated.
 */
export async function exportSuppliedGraphSVG(input,{
  document:doc=globalThis.document, width=1600,height=1000, batchSize=256,
  signal,onProgress=()=>{},yieldControl=()=>new Promise(resolve=>setTimeout(resolve,0)),edgeAnnotations=false
}={}) {
  if(!doc?.createElementNS || !doc.defaultView?.XMLSerializer)fail('SVG export requires a browser document');
  if(!Number.isSafeInteger(width)||width<=0||!Number.isSafeInteger(height)||height<=0||!Number.isSafeInteger(height+64))fail('Invalid SVG export dimensions');
  if(!Number.isSafeInteger(batchSize)||batchSize<=0||typeof onProgress!=='function'||typeof yieldControl!=='function')fail('Invalid export batching options');
  if(typeof edgeAnnotations!=='boolean')fail('edgeAnnotations must be boolean');
  requireNotAborted(signal);
  const serializer=new doc.defaultView.XMLSerializer();
  const model=validateInteractiveGraphView(input),positions=layoutValidated(model),area=bounds(positions);
  // Extra vertical room for self-loops. Very large finite recorded coordinates
  // can overflow SVG geometry: fail explicitly instead of emitting invalid XML.
  area.top-=20;
  const w=area.right-area.left,h=area.bottom-area.top;
  if(![area.left,area.top,w,h].every(number)||w<=0||h<=0)fail('Graph geometry cannot be represented in SVG');
  const outer=el(doc,'svg',{viewBox:`0 0 ${width} ${height+64}`,width,height:height+64});
  outer.appendChild(el(doc,'title',{},model.title||'Supplied graph'));
  outer.appendChild(el(doc,'desc',{},JSON.stringify({view_id:model.view_id,source_revision:model.source_revision,
    graph_role:model.graph_role,export_scope:'supplied_graph',coverage:model.display.coverage,
    supplied_nodes:model.nodes.length,supplied_edges:model.edges.length,layout:model.display.layout,
    presentation:'full_supplied_layout_with_owner_presentation',edge_annotations:edgeAnnotations,label_policy:'abbreviated node labels; owner annotations when supplied; metric values in supplied JSON'})));
  outer.appendChild(el(doc,'style',{},exportStyle));
  outer.appendChild(el(doc,'rect',{width,height:height+64,fill:'#ffffff'}));
  const inner=el(doc,'svg',{width,height,viewBox:`${area.left} ${area.top} ${w} ${h}`,overflow:'hidden'});
  inner.appendChild(el(doc,'rect',{x:area.left,y:area.top,width:w,height:h,fill:'#f5f8fc'}));
  outer.appendChild(inner);
  const edgeLayer=el(doc,'g',{'data-layer':'edges'}),nodeLayer=el(doc,'g',{'data-layer':'nodes'});
  inner.appendChild(edgeLayer);inner.appendChild(nodeLayer);
  const total=model.edges.length+model.nodes.length;
  let completed=0;
  const progress=()=>onProgress({completed,total});
  progress();
  async function appendBatches(items,layer,make){
    for(let i=0;i<items.length;i+=batchSize){
      requireNotAborted(signal);
      const end=Math.min(i+batchSize,items.length);
      for(let j=i;j<end;j++){
        const item=make(items[j]);item.removeAttribute('role');item.removeAttribute('tabindex');layer.appendChild(item);
      }
      completed+=end-i;progress();requireNotAborted(signal);
      if(completed<total){await yieldControl();requireNotAborted(signal);}
    }
  }
  await appendBatches(model.edges,edgeLayer,edge=>graphEdgeElement(doc,edge,positions.get(edge.source),positions.get(edge.target),model.overlays.edges[edge.id]?.status??'unavailable',{edgeAnnotations}));
  await appendBatches(model.nodes,nodeLayer,node=>graphNodeElement(doc,node,positions.get(node.id),model.overlays.nodes[node.id]?.status??'unavailable'));
  requireNotAborted(signal);
  const c=model.display.coverage;
  outer.appendChild(el(doc,'text',{x:10,y:height+18,fill:'#193657','font-size':12,'font-family':'system-ui,sans-serif'},
    `Supplied graph · ${c.scope} · ${model.nodes.length}/${c.total_nodes} nodes; ${model.edges.length}/${c.total_edges} edges`));
  outer.appendChild(el(doc,'text',{x:10,y:height+36,fill:'#193657','font-size':11,'font-family':'system-ui,sans-serif'},
    'All supplied records; not necessarily the entire owner source. Vector layout; zoom to inspect.'));
  outer.appendChild(el(doc,'text',{x:10,y:height+52,fill:'#193657','font-size':11,'font-family':'system-ui,sans-serif'},
    'Full labels and revision in SVG metadata; metric values in supplied JSON.'));
  return serializer.serializeToString(outer);
}

/** Rasterize the same styled viewport SVG, including its visible coverage note.
 * Pixel dimensions are explicit. Browser allocation/encoding failure is an
 * error, never silently downscaled or returned as a successful blank image.
 */
export async function exportInteractiveGraphPNG(viewer,{scale=1,signal}={}){
  if(!number(scale)||scale<=0)fail('Invalid PNG scale');
  requireNotAborted(signal);
  const doc=viewer.svg.ownerDocument,win=doc.defaultView;
  const [, ,w,h]=viewer.svg.getAttribute('viewBox').split(/\s+/).map(Number);
  const width=Math.round(w*scale),height=Math.round((h+48)*scale);
  if(!Number.isSafeInteger(width)||width<=0||!Number.isSafeInteger(height)||height<=0)fail('Invalid PNG pixel dimensions');
  const svg=exportInteractiveGraphSVG(viewer);
  const canvas=doc.createElement('canvas');canvas.width=width;canvas.height=height;
  const context=canvas.getContext('2d');
  if(canvas.width!==width||canvas.height!==height||!context)fail('Browser cannot allocate requested PNG dimensions');
  const url=win.URL.createObjectURL(new win.Blob([svg],{type:'image/svg+xml;charset=utf-8'}));
  try{
    const image=new win.Image();
    await new Promise((resolve,reject)=>{
      const cleanup=()=>{image.onload=null;image.onerror=null;signal?.removeEventListener('abort',abort);};
      const abort=()=>{cleanup();image.src='';try{requireNotAborted(signal);}catch(error){reject(error);}};
      image.onload=()=>{cleanup();resolve();};
      image.onerror=()=>{cleanup();reject(new Error('Browser could not decode graph SVG'));};
      signal?.addEventListener('abort',abort,{once:true});
      if(signal?.aborted){abort();return;}image.src=url;
    });
    requireNotAborted(signal);
    context.drawImage(image,0,0,width,height);
    // An oversized canvas can expose a context but fail to allocate backing
    // pixels. The opaque white footer makes a blank render detectable.
    if(context.getImageData(width-1,height-1,1,1).data[3]===0)fail('Browser returned an unrendered PNG canvas');
    const blob=await new Promise((resolve,reject)=>canvas.toBlob(value=>value&&value.size>0?resolve(value):reject(new Error('Browser could not encode graph PNG')),'image/png'));
    requireNotAborted(signal);return blob;
  }finally{win.URL.revokeObjectURL(url);canvas.width=0;canvas.height=0;}
}

/** Opt-in workbench. The old bare viewer API and DOM remain unchanged.
 * Move the SAME live workbench into a local blank popup, preserving callbacks,
 * camera, current page and selection. No new scientific application is launched.
 */
export function mountInteractiveGraphWorkbench(container,input,{
  allowExport=true,allowDetach=true,allowProgressiveRendering=false,showEdgeAnnotationControl=false,onError=()=>{},...options
}={}) {
  const doc=container?.ownerDocument, win=doc?.defaultView;
  if(!doc?.createElement || !win || typeof container.replaceChildren!=='function' || typeof onError!=='function')fail('Browser workbench requires a document and error callback');
  if((options.onSelect!==undefined && typeof options.onSelect!=='function') ||
    (options.onViewportChange!==undefined && typeof options.onViewportChange!=='function'))fail('Event callbacks must be functions');
  const make=(name,text)=>{const element=doc.createElement(name);if(text!==undefined)element.textContent=text;return element;};
  const shell=make('section');shell.className='pah-ig-workbench';
  const toolbar=make('div');toolbar.className='pah-ig-toolbar';toolbar.setAttribute('role','group');toolbar.setAttribute('aria-label','Graph controls');
  const status=make('div');status.className='pah-ig-status';status.setAttribute('role','status');
  const graph=make('div');graph.className='pah-ig-stage';
  shell.append(toolbar,status,graph);
  let popup=null,closed=false,viewer,fullscreenButton,detachButton,previousButton,nextButton,traceButton,progressiveButton,annotationButton;
  let lastFrame=null,errorText='',exportProgress='',exportController=null,cancelExportButton=null;
  const exportButtons=[];
  const report=error=>{errorText=error instanceof Error?error.message:String(error);refresh();onError(error);};
  function refresh(){
    if(!viewer || closed)return;
    const c=viewer.coverage, owner=shell.ownerDocument;
    const page=c.page_count?` · page ${c.page_index+1}/${c.page_count}`:'';
    const edges=c.edge_page_count>1?` · edge page ${c.edge_page_index+1}/${c.edge_page_count}`:'';
    const progress=c.scope==='viewport'?` · ${c.rendering?'Rendering':'Ready'} ${c.rendered_nodes+c.rendered_edges}/${c.target_nodes+c.target_edges} viewport candidates · source ${c.source_scope} (${c.supplied_nodes} nodes, ${c.supplied_edges} edges supplied)`:'';
    if(progressiveButton)progressiveButton.setAttribute('aria-pressed',String(viewer.renderMode==='viewport'));
    if(annotationButton)annotationButton.setAttribute('aria-pressed',String(viewer.edgeAnnotationsVisible));
    status.textContent=`${viewer.viewDescription} · ${c.scope} · frame ${c.rendered_nodes}/${c.total_nodes} nodes, ${c.rendered_edges}/${c.total_edges} edges${page}${edges}${progress} · ${Math.round(viewer.camera.zoom*100)}%${exportProgress?' · '+exportProgress:''}${errorText?' · '+errorText:''}`;
    for(const button of exportButtons)button.disabled=Boolean(exportController);
    if(cancelExportButton)cancelExportButton.disabled=!exportController;
    previousButton.disabled=!(c.page_index>0 || c.edge_page_index>0);
    nextButton.disabled=!((c.page_index??0)+1<(c.page_count??1)||(c.edge_page_index??0)+1<(c.edge_page_count??1));
    traceButton.disabled=viewer.selection?.kind!=='node';traceButton.setAttribute('aria-pressed',String(viewer.focusOnly));
    fullscreenButton.textContent=owner.fullscreenElement===shell?'Exit fullscreen':'Fullscreen';
    fullscreenButton.disabled=owner.fullscreenElement!==shell && (!owner.fullscreenEnabled || !shell.requestFullscreen);
    if(detachButton){detachButton.textContent=popup?'Return to page':'Open new window';detachButton.disabled=Boolean(owner.fullscreenElement)||Boolean(exportController);}
  }
  function action(label,fn){const button=make('button',label);button.type='button';
    button.addEventListener('click',()=>{errorText='';try{const result=fn();if(result?.then)result.then(refresh,report);else refresh();}catch(error){report(error);}});
    toolbar.appendChild(button);return button;}
  action('Zoom in',()=>viewer.zoom(1.2));action('Zoom out',()=>viewer.zoom(1/1.2));action('Fit',()=>viewer.fit());
  action('Overview',()=>viewer.overview());action('Context',()=>viewer.context());
  if(allowProgressiveRendering||options.renderMode==='viewport')progressiveButton=action('Progressive viewport',()=>viewer.setRenderMode(viewer.renderMode==='viewport'?'paged':'viewport'));
  if(showEdgeAnnotationControl)annotationButton=action('Edge annotations',()=>viewer.setEdgeAnnotations(!viewer.edgeAnnotationsVisible));
  traceButton=action('Trace sources',()=>viewer.focusSources(!viewer.focusOnly));
  previousButton=action('Previous page',()=>viewer.previousPage());nextButton=action('Next page',()=>viewer.nextPage());
  fullscreenButton=action('Fullscreen',()=>{const owner=shell.ownerDocument;
    return owner.fullscreenElement===shell?owner.exitFullscreen():shell.requestFullscreen();});
  function restore({close=true}={}){
    if(!popup)return;
    exportController?.abort();
    const old=popup;popup=null;
    try{old.document.removeEventListener('fullscreenchange',refresh);old.removeEventListener('pagehide',onPopupHide);}catch{/* window may have navigated */}
    if(!closed){container.appendChild(shell);viewer.refreshViewport();refresh();detachButton?.focus();}
    if(close&&!old.closed)old.close();
  }
  function onPopupHide(){restore({close:false});}
  function onOpenerFocus(){if(popup?.closed)restore({close:false});}
  function detach(){
    if(closed || !allowDetach || exportController)return false;
    if(shell.ownerDocument.fullscreenElement)fail('Exit fullscreen before moving the viewer');
    if(popup){restore();return true;}
    const css=new URL('./interactive_graph_view.css',import.meta.url);
    if(css.origin!==win.location.origin || !['http:','https:'].includes(css.protocol))fail('Detached viewer requires a locally served same-origin stylesheet');
    const opened=win.open('','_blank','popup,width=1100,height=800');
    if(!opened)fail('New window blocked by browser');
    popup=opened;
    try{
      const target=opened.document;target.title='Graph viewer';
      const link=target.createElement('link');link.rel='stylesheet';link.href=css.href;
      link.addEventListener('error',()=>{if(popup===opened){restore();report(new Error('Detached graph stylesheet failed to load'));}});
      target.head.appendChild(link);
      target.body.classList.add('pah-ig-detached-body');
      // Preserve explicit graph theme variables across document boundaries.
      const computed=win.getComputedStyle(shell);
      for(const key of ['bg','border','node-bg','text','link','selection']){
        const name=`--pah-ig-${key}`,value=computed.getPropertyValue(name);if(value)target.body.style.setProperty(name,value);
      }
      target.body.appendChild(shell);viewer.refreshViewport();
      target.addEventListener('fullscreenchange',refresh);opened.addEventListener('pagehide',onPopupHide);
      refresh();opened.focus();return true;
    }catch(error){restore();throw error;}
  }
  if(allowDetach)detachButton=action('Open new window',detach);
  function download(content,type,name){
    const owner=shell.ownerDocument, browser=owner.defaultView;
    const url=browser.URL.createObjectURL(new browser.Blob([content],{type}));
    const link=owner.createElement('a');link.href=url;link.download=name;
    owner.body.appendChild(link);try{link.click();}finally{link.remove();browser.setTimeout(()=>browser.URL.revokeObjectURL(url),1000);}
  }
  async function runExport(label,produce,type,name){
    if(closed||exportController)return;
    const controller=new AbortController();exportController=controller;exportProgress=label;refresh();
    try{
      const content=await produce(controller.signal,({completed,total})=>{exportProgress=`${label}: ${completed}/${total} records`;refresh();});
      requireNotAborted(controller.signal);
      if(!closed)download(content,type,name);
    }catch(error){if(error?.name!=='AbortError')throw error;if(!closed)errorText='Export cancelled';}
    finally{exportController=null;exportProgress='';refresh();}
  }
  if(allowExport){
    exportButtons.push(action('Export viewport SVG',()=>download(exportInteractiveGraphSVG(viewer),'image/svg+xml','graph-viewport.svg')));
    exportButtons.push(action('Export viewport PNG',()=>runExport('Generating viewport PNG',signal=>exportInteractiveGraphPNG(viewer,{signal}),'image/png','graph-viewport.png')));
    exportButtons.push(action('Export supplied graph SVG',()=>runExport('Generating supplied graph SVG',(signal,onProgress)=>exportSuppliedGraphSVG(viewer.snapshot(),{document:shell.ownerDocument,signal,onProgress,edgeAnnotations:viewer.edgeAnnotationsVisible}),'image/svg+xml','graph-supplied-view.svg')));
    exportButtons.push(action('Export supplied graph JSON',()=>download(JSON.stringify(viewer.snapshot(),null,2),'application/json','graph-supplied-view.json')));
    cancelExportButton=action('Cancel export',()=>exportController?.abort());
  }
  const {onViewportChange=()=>{},onSelect=()=>{},...mountOptions}=options;
  // Validate and mount before replacing existing consumer content.
  viewer=mountInteractiveGraph(graph,input,{...mountOptions,document:doc,onViewportChange:frame=>{
    lastFrame=frame;if(viewer){refresh();publishFrame();}
  },onSelect:event=>{refresh();publishFrame();onSelect(event);}});
  container.replaceChildren(shell);
  doc.addEventListener('fullscreenchange',refresh);
  const destroy=()=>{if(closed)return;closed=true;exportController?.abort();restore();doc.removeEventListener('fullscreenchange',refresh);
    win.removeEventListener('pagehide',destroy);win.removeEventListener('focus',onOpenerFocus);viewer.destroy();shell.remove();};
  win.addEventListener('pagehide',destroy);win.addEventListener('focus',onOpenerFocus);
  function publishFrame(){if(lastFrame&&!closed)onViewportChange({...lastFrame,coverage:viewer.coverage,camera:viewer.camera,selection:viewer.selection,edge_annotations:viewer.edgeAnnotationsVisible});}
  refresh();publishFrame();
  return {viewer,shell,detach,restore,destroy};
}
