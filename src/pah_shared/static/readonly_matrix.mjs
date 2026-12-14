/** Read-only, owner-supplied matrix presentation. No inference, sampling,
 * editing, or graph semantics. A selection key may identify multiple cells
 * (for example the mirrored entries of a symmetric scientific matrix). */
export function mountReadonlyMatrix(table, {rows, columns, describeCell, cornerLabel='Row / column'}, {onSelect=()=>{}}={}) {
  if (!table || typeof table.replaceChildren !== 'function' || typeof describeCell !== 'function')
    throw new TypeError('Read-only matrix requires a table and cell descriptor');
  const doc = table.ownerDocument;
  const buttons = new Map();
  let selected = null;
  function select(key) {
    for (const button of buttons.get(selected) ?? []) button.removeAttribute('aria-current');
    selected = buttons.has(key) ? key : null;
    for (const button of buttons.get(selected) ?? []) button.setAttribute('aria-current', 'true');
    return selected !== null;
  }
  function label(cell, name) {
    const span = doc.createElement('span'); span.className = 'pah-matrix-label';
    span.textContent = name; cell.title = name; cell.append(span);
  }
  function header(name, scope) {
    const cell = doc.createElement('th'); cell.scope = scope; label(cell, name); return cell;
  }
  const head = doc.createElement('thead'), headings = doc.createElement('tr');
  headings.append(header(cornerLabel, 'col'));
  for (const column of columns) headings.append(header(column.label, 'col'));
  head.append(headings);
  const body = doc.createElement('tbody');
  for (const row of rows) {
    const tr = doc.createElement('tr'); tr.append(header(row.label, 'row'));
    for (const column of columns) {
      const item = describeCell(row, column);
      const cell = doc.createElement('td');
      const interactive = typeof item.key === 'string';
      const control = doc.createElement(interactive ? 'button' : 'span');
      control.className = 'pah-matrix-value';
      control.textContent = item.text;
      control.title = item.title ?? '';
      if (interactive) {
        control.type = 'button';
        control.setAttribute('aria-label', item.title || item.text);
        if (!buttons.has(item.key)) buttons.set(item.key, []);
        buttons.get(item.key).push(control);
        control.addEventListener('click', () => {
          select(item.key); onSelect({key:item.key,rowId:row.id,columnId:column.id});
        });
      }
      cell.dataset.matrixState = item.state ?? 'measured';
      cell.dataset.matrixPalette = item.palette ?? 'blue';
      cell.dataset.strength = String(item.strength ?? 0);
      cell.append(control); tr.append(cell);
    }
    body.append(tr);
  }
  table.replaceChildren(head, body);
  return {select, clear:()=>select(null), get selection(){return selected;},
    destroy(){select(null); buttons.clear(); table.replaceChildren();}};
}
