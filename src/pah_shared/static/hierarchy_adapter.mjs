/** P5-17: offline, read-only hierarchy presentation; owner supplies the tree. */
export class HierarchyContractError extends Error {
  constructor(message) { super(message); this.name = 'HierarchyContractError'; }
}
const fail = message => { throw new HierarchyContractError(message); };
const object = value => value !== null && typeof value === 'object' && !Array.isArray(value);
function str(value, name, max, required=false) {
  if (typeof value !== 'string' || value.length > max || (required && !value)) fail(`${name} must be ${required ? 'a nonempty ' : 'a '}string at most ${max} characters`);
  return value;
}
/**
 * Flat input avoids recursive/unbounded user payloads. Input order is sibling order.
 * Parent links are explicit and validated; the adapter never infers hierarchy.
 */
export function validateHierarchyModel(input) {
  if (!object(input) || input.schema !== 'pah-shared.hierarchy@1') fail('Unsupported hierarchy schema');
  const title = str(input.title ?? '', 'title', 240);
  if (!Array.isArray(input.nodes) || input.nodes.length > 5000) fail('nodes must be an array with at most 5000 entries');
  const ids = new Set();
  const nodes = input.nodes.map((node, i) => {
    if (!object(node)) fail(`nodes[${i}] must be an object`);
    const id = str(node.id, `nodes[${i}].id`, 96, true);
    if (ids.has(id)) fail('Duplicate node ID');
    ids.add(id);
    const parent_id = node.parent_id === null || node.parent_id === undefined ? null : str(node.parent_id, `nodes[${i}].parent_id`, 96, true);
    const label = str(node.label ?? id, `nodes[${i}].label`, 240);
    const kind = str(node.kind ?? '', `nodes[${i}].kind`, 96);
    return {id, parent_id, label, kind};
  });
  const byId = new Map(nodes.map(node => [node.id,node]));
  for (const node of nodes) {
    if (node.parent_id !== null && !byId.has(node.parent_id)) fail(`Missing parent for ${node.id}`);
    if (node.parent_id === node.id) fail('Self-referential parent');
  }
  // Iterative parent-walk: detect cycles and bound depth before ever rendering.
  const depth = new Map();
  for (const node of nodes) {
    if (depth.has(node.id)) continue;
    const chain = [], active = new Set();
    let cur = node;
    while (cur !== null && !depth.has(cur.id)) {
      if (active.has(cur.id)) fail('Cyclic hierarchy');
      active.add(cur.id); chain.push(cur);
      cur = cur.parent_id === null ? null : byId.get(cur.parent_id);
    }
    let parentDepth = cur === null ? -1 : depth.get(cur.id);
    while (chain.length) {
      const item = chain.pop();
      parentDepth += 1;
      if (parentDepth > 64) fail('Hierarchy exceeds maximum depth 64');
      depth.set(item.id, parentDepth);
    }
  }
  const children = new Map(nodes.map(n=>[n.id, []]));
  const roots = [];
  for (const node of nodes) {
    if (node.parent_id === null) roots.push(node.id);
    else children.get(node.parent_id).push(node.id);
  }
  return {schema:'pah-shared.hierarchy@1',title,nodes,roots,children,depth};
}
/** Flatten preorder with a supplied hierarchy; source nodes are not mutated. */
export function hierarchyRows(input) {
  const model = validateHierarchyModel(input);
  const byId = new Map(model.nodes.map(n=>[n.id,n]));
  const result = [], stack = model.roots.slice().reverse();
  while (stack.length) {
    const id = stack.pop(), node = byId.get(id);
    result.push({...node,depth:model.depth.get(id)});
    const childIds = model.children.get(id);
    for (let i=childIds.length-1;i>=0;i--) stack.push(childIds[i]);
  }
  return result;
}
/** Accessible static DOM: no implicit navigation, expansion, event handlers or fetching. */
export function renderHierarchyDOM(input, {document: doc}={}) {
  const model = validateHierarchyModel(input);
  if (!doc || typeof doc.createElement !== 'function') fail('document.createElement is required');
  const el = name => doc.createElement(name);
  const section = el('section'); section.setAttribute('aria-label',model.title || 'Scientific hierarchy');
  if (model.title) {const heading=el('h3');heading.textContent=model.title;section.appendChild(heading);}
  const byId = new Map(model.nodes.map(n=>[n.id,n]));
  const rootList=el('ul');section.appendChild(rootList);
  // Iterative assembly (no deep recursive call stack).
  const stack = model.roots.slice().reverse().map(id=>({id,parent:rootList}));
  while (stack.length) {
    const {id,parent}=stack.pop(), node=byId.get(id);
    const li=el('li');li.setAttribute('data-node-id',id);
    const label=el('span');label.textContent=node.label;li.appendChild(label);
    if (node.kind) {const kind=el('small');kind.textContent=` (${node.kind})`;li.appendChild(kind);}
    parent.appendChild(li);
    const childIds=model.children.get(id);
    if (childIds.length) {
      const ul=el('ul');li.appendChild(ul);
      for(let i=childIds.length-1;i>=0;i--) stack.push({id:childIds[i],parent:ul});
    }
  }
  return section;
}
