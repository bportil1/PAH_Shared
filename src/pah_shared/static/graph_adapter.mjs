/** P5-17 — offline, read-only graph presentation. No graph inference or layout. */
export class GraphContractError extends Error {
  constructor(message) { super(message); this.name = 'GraphContractError'; }
}
const fail = message => { throw new GraphContractError(message); };
const object = value => value !== null && typeof value === 'object' && !Array.isArray(value);
const finite = value => typeof value === 'number' && Number.isFinite(value);
function bounded(value, name, max=240) {
  if (typeof value !== 'string' || value.length > max) fail(`${name} must be a string of at most ${max} characters`);
  return value;
}
/** Coordinates are owner-supplied display positions, not inferred scientific quantities. */
export function validateGraphModel(input) {
  if (!object(input) || input.schema !== 'pah-shared.graph@1') fail('Unsupported graph schema');
  const title = bounded(input.title ?? '', 'title');
  if (!Array.isArray(input.nodes) || input.nodes.length > 2000) fail('nodes must be an array of at most 2000 entries');
  if (!Array.isArray(input.edges) || input.edges.length > 10000) fail('edges must be an array of at most 10000 entries');
  const ids=new Set(), edgeIds=new Set();
  const nodes=input.nodes.map((n,i)=>{
    if (!object(n)) fail(`nodes[${i}] must be an object`);
    const id=bounded(n.id, `nodes[${i}].id`, 96);
    if (!id || ids.has(id)) fail('Node IDs must be unique and nonempty');
    ids.add(id);
    if (!finite(n.x) || !finite(n.y)) fail(`nodes[${i}] requires finite display x and y`);
    return {id,label:bounded(n.label ?? id,`nodes[${i}].label`),x:n.x,y:n.y};
  });
  const edges=input.edges.map((e,i)=>{
    if (!object(e)) fail(`edges[${i}] must be an object`);
    const id=bounded(e.id,`edges[${i}].id`,96);
    if (!id || edgeIds.has(id)) fail('Edge IDs must be unique and nonempty');
    edgeIds.add(id);
    const source=bounded(e.source,`edges[${i}].source`,96), target=bounded(e.target,`edges[${i}].target`,96);
    if (!ids.has(source) || !ids.has(target)) fail(`edges[${i}] refers to missing node`);
    if (e.directed !== undefined && typeof e.directed !== 'boolean') fail(`edges[${i}].directed must be boolean`);
    return {id,source,target,directed:e.directed === true,label:bounded(e.label ?? '',`edges[${i}].label`)};
  });
  return {schema:'pah-shared.graph@1',title,nodes,edges};
}
function limits(values) {
  if (!values.length) return [-1,1];
  // Avoid spreading untrusted arrays or overflowing a large-argument call.
  let min=Infinity,max=-Infinity;
  for(const v of values) {min=Math.min(min,v); max=Math.max(max,v);}
  if (min===max) { const span=Math.max(1,Math.abs(min)*0.05); return [min-span,max+span]; }
  const pad=(max-min)*0.075;
  return [min-pad,max+pad];
}
export function graphViewport(input) {
  const model=validateGraphModel(input);
  return {model,x:limits(model.nodes.map(n=>n.x)),y:limits(model.nodes.map(n=>n.y))};
}
const NS='http://www.w3.org/2000/svg';
function element(document,tag,attrs={},content=null) {
  const node=document.createElementNS(NS,tag);
  for (const [name,value] of Object.entries(attrs)) node.setAttribute(name,String(value));
  if (content!==null) node.textContent=content;
  return node;
}
/** Render presentation only; arrowheads reflect explicit owner-provided direction. */
export function renderGraphSVG(input,{document=globalThis.document,width=800,height=520}={}) {
  if (!document || typeof document.createElementNS !== 'function') throw new TypeError('SVG document is required');
  if (!Number.isInteger(width)||!Number.isInteger(height)||width<320||width>4096||height<240||height>4096) fail('Invalid SVG dimensions');
  const {model,x,y}=graphViewport(input);
  const margin=48, iw=width-2*margin, ih=height-2*margin;
  const px=v=>margin+(v-x[0])/(x[1]-x[0])*iw;
  const py=v=>margin+(v-y[0])/(y[1]-y[0])*ih;
  const svg=element(document,'svg',{xmlns:NS,viewBox:`0 0 ${width} ${height}`,role:'img','aria-label':model.title||'Scientific graph'});
  svg.appendChild(element(document,'title',{},model.title||'Scientific graph'));
  const coords=new Map(model.nodes.map(n=>[n.id,{x:px(n.x),y:py(n.y)}]));
  const edgeLayer=element(document,'g',{'data-layer':'edges'});
  for (const e of model.edges) {
    const from=coords.get(e.source),to=coords.get(e.target);
    const group=element(document,'g',{'data-edge-id':e.id});
    group.appendChild(element(document,'title',{},e.label||e.id));
    if (e.source===e.target || (from.x===to.x && from.y===to.y)) {
      // A self-loop or coincident-display edge must not produce NaN geometry.
      group.appendChild(element(document,'path',{d:`M ${from.x} ${from.y-12} C ${from.x-42} ${from.y-55}, ${from.x+42} ${from.y-55}, ${from.x} ${from.y-12}`,fill:'none',stroke:'currentColor','stroke-width':1.5}));
    } else {
      const dx=to.x-from.x,dy=to.y-from.y,len=Math.hypot(dx,dy);
      const ux=dx/len,uy=dy/len;
      const sx=from.x+ux*12,sy=from.y+uy*12,tx=to.x-ux*14,ty=to.y-uy*14;
      group.appendChild(element(document,'line',{x1:sx,y1:sy,x2:tx,y2:ty,stroke:'currentColor','stroke-width':1.5}));
      if (e.directed) {
        const baseX=tx-ux*8,baseY=ty-uy*8;
        group.appendChild(element(document,'polygon',{points:`${tx},${ty} ${baseX-uy*4},${baseY+ux*4} ${baseX+uy*4},${baseY-ux*4}`,fill:'currentColor'}));
      }
    }
    edgeLayer.appendChild(group);
  }
  svg.appendChild(edgeLayer);
  const nodeLayer=element(document,'g',{'data-layer':'nodes'});
  for (const n of model.nodes) {
    const pt=coords.get(n.id),group=element(document,'g',{'data-node-id':n.id});
    group.appendChild(element(document,'title',{},n.label));
    group.appendChild(element(document,'circle',{cx:pt.x,cy:pt.y,r:11,fill:'white',stroke:'currentColor','stroke-width':2}));
    group.appendChild(element(document,'text',{x:pt.x,y:pt.y+27,'font-size':12,'text-anchor':'middle'},n.label));
    nodeLayer.appendChild(group);
  }
  svg.appendChild(nodeLayer);
  return svg;
}
