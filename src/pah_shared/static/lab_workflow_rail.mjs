/** Host-independent Lab workflow sidebar. No lifecycle, networking or scientific state. */
const indicators = new Set(['complete', 'ready', 'blocked', 'missing_provider', 'missing_capability', 'ambiguous', 'stale']);
const str = value => value == null ? '' : String(value);
const mounted = new WeakMap();

/** Mount a rail into a caller-owned aside. IDs are optional consumer integration hooks.
 * Steps are display descriptors: {id,label,provider,status,indicator,complete,tooltip}.
 * Selection and collapse callbacks notify the owner; no operation is launched here.
 */
export function mountLabWorkflowRail(root, options = {}) {
  if (!root || typeof root.replaceChildren !== 'function') throw new TypeError('Lab rail root required');
  if (mounted.has(root)) throw new Error('Lab rail already mounted');
  const {heading = '', title = 'Research workflow', navigationLabel = 'Lab workflow',
    loadingText = 'Loading workflow…', refreshLabel = 'Refresh Status', ids = {},
    onSelect = null, onRefresh = null, onCollapse = null, collapsed = false} = options;
  const doc = root.ownerDocument;
  const el = (tag, cls, text, id) => {
    const node = doc.createElement(tag);
    if (cls) node.className = cls;
    if (text != null) node.textContent = str(text);
    if (id) node.id = id;
    return node;
  };
  const listeners = [];
  const listen = (node, type, fn) => { node.addEventListener(type, fn); listeners.push(() => node.removeEventListener(type, fn)); };
  const header = el('div', 'lab-rail-heading');
  const headingCopy = el('div');
  headingCopy.append(el('span', 'lab-kicker', heading), el('strong', '', title));
  const toggle = el('button', 'pane-toggle', '', ids.toggle);
  toggle.type = 'button';
  if (root.id) toggle.setAttribute('aria-controls', root.id);
  header.append(headingCopy, toggle);
  const summary = el('div', 'lab-workflow-summary', loadingText, ids.summary);
  summary.setAttribute('aria-live', 'polite');
  const nav = el('nav', 'lab-workflow-steps', null, ids.steps);
  nav.setAttribute('aria-label', navigationLabel);
  const footer = el('div', 'lab-rail-footer');
  const refresh = el('button', '', refreshLabel, ids.refresh);
  refresh.type = 'button';
  if (onRefresh) footer.appendChild(refresh);
  root.classList.add('lab-workflow-rail');
  root.replaceChildren(header, summary, nav, footer);
  let isCollapsed = false, destroyed = false;
  let stepButtons = new Map();
  const setCollapsed = value => {
    if (destroyed) return;
    isCollapsed = Boolean(value);
    root.classList.toggle('collapsed', isCollapsed);
    toggle.setAttribute('aria-expanded', String(!isCollapsed));
    toggle.textContent = isCollapsed ? '›' : '‹';
    toggle.title = isCollapsed ? 'Expand workflow rail' : 'Collapse workflow rail';
    toggle.setAttribute('aria-label', toggle.title);
  };
  const render = ({steps = [], selectedId = null, recommendedId = null} = {}) => {
    if (destroyed) throw new Error('Lab rail has been destroyed');
    if (!Array.isArray(steps)) throw new TypeError('Workflow steps must be an array');
    const seen = new Set();
    for (const step of steps) {
      if (!step || typeof step.id !== 'string' || !step.id.trim() || seen.has(step.id)) throw new TypeError('Workflow steps require unique nonempty IDs');
      seen.add(step.id);
    }
    const active = doc.activeElement;
    const focusedId = [...stepButtons].find(([, button]) => button === active)?.[0];
    const recommended = steps.find(step => step.id === recommendedId);
    const count = steps.filter(step => step.complete === true).length;
    summary.textContent = `${count}/${steps.length} complete${recommended ? ` · Next: ${str(recommended.label)}` : ''}`;
    const nodes = [], nextButtons = new Map();
    for (const [index, step] of steps.entries()) {
      const button = el('button', 'lab-step-button');
      button.type = 'button';
      button.dataset.stepId = step.id;
      button.classList.toggle('active', step.id === selectedId);
      if (step.id === selectedId) button.setAttribute('aria-current', 'step');
      const label = `${index + 1}. ${str(step.label)}`;
      button.title = step.tooltip == null ? `${label} — ${str(step.status)}` : str(step.tooltip);
      button.setAttribute('aria-label', button.title);
      const led = el('span', 'lab-step-led');
      if (indicators.has(step.indicator)) led.classList.add(step.indicator);
      led.setAttribute('aria-hidden', 'true');
      const copy = el('span', 'lab-step-copy');
      copy.append(el('strong', '', label), el('span', '', step.provider));
      button.append(led, copy, el('span', 'lab-step-state', step.status));
      nodes.push(button); nextButtons.set(step.id, button);
    }
    nav.replaceChildren(...nodes);
    stepButtons = nextButtons;
    if (focusedId && stepButtons.has(focusedId)) stepButtons.get(focusedId).focus({preventScroll:true});
  };
  // Delegation keeps listener count constant through refreshes.
  listen(nav, 'click', event => {
    const button = event.target.closest?.('.lab-step-button');
    const id = button?.dataset.stepId;
    if (button && stepButtons.get(id) === button) onSelect?.(id);
  });
  listen(toggle, 'click', () => { setCollapsed(!isCollapsed); onCollapse?.(isCollapsed); });
  if (onRefresh) listen(refresh, 'click', () => onRefresh());
  setCollapsed(collapsed);
  const controller = {render, setCollapsed, destroy() {
    if (destroyed) return;
    destroyed = true;
    listeners.forEach(remove => remove());
    stepButtons.clear(); root.replaceChildren(); root.classList.remove('collapsed', 'lab-workflow-rail');
    mounted.delete(root);
  }};
  mounted.set(root, controller);
  return controller;
}
