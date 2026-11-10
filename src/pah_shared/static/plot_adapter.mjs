/** P5-17 — neutral, offline, read-only 2D scientific plot adapter.
 * Model validation and SVG rendering do not change the source dataset.
 */
export class PlotContractError extends Error { constructor(message) { super(message); this.name = 'PlotContractError'; } }
const fail = message => { throw new PlotContractError(message); };
const record = value => value !== null && typeof value === 'object' && !Array.isArray(value);
const finite = value => typeof value === 'number' && Number.isFinite(value);
function shortString(value, name, limit = 240) {
  if (typeof value !== 'string' || value.length > limit) fail(`${name} must be a string (max ${limit})`);
  return value;
}
function axis(value, name) {
  if (!record(value)) fail(`${name} must be an object`);
  const label = shortString(value.label ?? '', `${name}.label`);
  const domain = value.domain ?? null;
  if (domain !== null && (!Array.isArray(domain) || domain.length !== 2 ||
      !domain.every(finite) || domain[0] >= domain[1])) fail(`${name}.domain must be [min, max] with min < max`);
  return {label, domain: domain === null ? null : [...domain]};
}
/** All values remain the owner's coordinates; no units, aggregation, or resampling are inferred. */
export function validatePlotModel(input) {
  if (!record(input) || input.schema !== 'pah-shared.plot@1') fail('Unsupported plot schema');
  const title = shortString(input.title ?? '', 'title');
  if (!record(input.axes)) fail('axes must be an object');
  const axes = {x: axis(input.axes.x, 'axes.x'), y: axis(input.axes.y, 'axes.y')};
  if (!Array.isArray(input.series) || input.series.length < 1 || input.series.length > 32) fail('series count must be 1..32');
  let pointCount = 0;
  const ids = new Set();
  const series = input.series.map((s, i) => {
    if (!record(s)) fail(`series[${i}] must be an object`);
    const id = shortString(s.id, `series[${i}].id`, 96);
    if (!id || ids.has(id)) fail('series IDs must be unique and nonempty');
    ids.add(id);
    const label = shortString(s.label ?? id, `series[${i}].label`);
    if (s.kind !== 'line' && s.kind !== 'scatter') fail('series.kind must be line or scatter');
    if (!Array.isArray(s.points) || s.points.length > 10000) fail('Each series permits at most 10000 points');
    pointCount += s.points.length;
    if (pointCount > 50000) fail('Plot permits at most 50000 points');
    const points = s.points.map((p, j) => {
      // A null point means an intentional discontinuity; never interpolate over it.
      if (p === null) return null;
      if (!record(p) || !finite(p.x) || !finite(p.y)) fail(`series[${i}].points[${j}] requires finite x and y`);
      return {x:p.x, y:p.y};
    });
    return {id, label, kind:s.kind, points};
  });
  return {schema:'pah-shared.plot@1',title,axes,series};
}
function domain(values, declared) {
  if (declared) return [...declared];
  if (!values.length) return [-1,1];
  const lo=Math.min(...values), hi=Math.max(...values);
  if (lo !== hi) return [lo,hi];
  const delta = Math.max(1, Math.abs(lo)*0.05);
  return [lo-delta,hi+delta];
}
/** Returns a safe, data-only viewport. Owners decide whether it is scientifically appropriate. */
export function plotViewport(input) {
  const model=validatePlotModel(input);
  const points=model.series.flatMap(s=>s.points.filter(p=>p!==null));
  const x=domain(points.map(p=>p.x),model.axes.x.domain);
  const y=domain(points.map(p=>p.y),model.axes.y.domain);
  return {model,x,y,pointCount:points.length};
}
const NS='http://www.w3.org/2000/svg';
function svgNode(document, tag, attributes={}, text=null) {
  const node=document.createElementNS(NS,tag);
  for (const [name,value] of Object.entries(attributes)) node.setAttribute(name,String(value));
  if (text!==null) node.textContent=text;
  return node;
}
/** Pure DOM/SVG output: no HTML injection, network access, backend, or scientific transformations. */
export function renderPlotSVG(input,{document=globalThis.document,width=800,height=480}={}) {
  if (!document || typeof document.createElementNS!=='function') throw new TypeError('A document with SVG support is required');
  if (!Number.isInteger(width)||!Number.isInteger(height)||width<320||width>4096||height<240||height>4096) fail('Invalid SVG dimensions');
  const {model,x,y}=plotViewport(input);
  const pad={left:74,right:22,top:50,bottom:64};
  const innerW=width-pad.left-pad.right,innerH=height-pad.top-pad.bottom;
  const px=v=>pad.left+(v-x[0])/(x[1]-x[0])*innerW;
  const py=v=>pad.top+innerH-(v-y[0])/(y[1]-y[0])*innerH;
  const svg=svgNode(document,'svg',{xmlns:NS,viewBox:`0 0 ${width} ${height}`,role:'img','aria-label':model.title||'Scientific plot'});
  svg.appendChild(svgNode(document,'title',{},model.title||'Scientific plot'));
  svg.appendChild(svgNode(document,'rect',{x:0,y:0,width,height,fill:'white'}));
  svg.appendChild(svgNode(document,'path',{d:`M ${pad.left} ${pad.top} V ${pad.top+innerH} H ${pad.left+innerW}`,fill:'none',stroke:'currentColor','stroke-width':1.5}));
  for(let i=0;i<=4;i++){
    const xVal=x[0]+(x[1]-x[0])*i/4,yVal=y[0]+(y[1]-y[0])*i/4;
    svg.appendChild(svgNode(document,'text',{x:px(xVal),y:height-43,'font-size':12,'text-anchor':'middle'},Number(xVal.toPrecision(5)).toString()));
    svg.appendChild(svgNode(document,'text',{x:pad.left-8,y:py(yVal)+4,'font-size':12,'text-anchor':'end'},Number(yVal.toPrecision(5)).toString()));
  }
  svg.appendChild(svgNode(document,'text',{x:pad.left+innerW/2,y:height-12,'text-anchor':'middle','font-size':14},model.axes.x.label));
  svg.appendChild(svgNode(document,'text',{transform:`translate(18 ${pad.top+innerH/2}) rotate(-90)`,'text-anchor':'middle','font-size':14},model.axes.y.label));
  const palette=['#27659b','#be5e23','#36845e','#824fac','#b23c64','#697b27','#9b6a16','#367e85'];
  model.series.forEach((series,i)=>{
    const color=palette[i%palette.length];
    const g=svgNode(document,'g',{'data-series-id':series.id});
    g.appendChild(svgNode(document,'title',{},series.label));
    if(series.kind==='line'){
      let segment=[];
      const flush=()=>{if(segment.length>1)g.appendChild(svgNode(document,'polyline',{points:segment.join(' '),fill:'none',stroke:color,'stroke-width':2}));segment=[];};
      for(const point of series.points){
        if(point===null){flush();continue;}
        segment.push(`${px(point.x)},${py(point.y)}`);
      }
      flush();
    }
    for(const point of series.points){
      if(point===null)continue;
      // Do not silently render coordinates outside an explicitly declared viewport.
      if(point.x<x[0]||point.x>x[1]||point.y<y[0]||point.y>y[1]) continue;
      g.appendChild(svgNode(document,'circle',{cx:px(point.x),cy:py(point.y),r:series.kind==='scatter'?3.5:2,fill:color}));
    }
    svg.appendChild(g);
  });
  return svg;
}
