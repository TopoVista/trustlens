import React, { useState } from 'react';

const h = React.createElement;
const PAGE_SIZE = 25;
const label = (record, fallback) => typeof record?.label === 'string' && record.label.trim() ? record.label : fallback;
const id = (record) => typeof record?.id === 'string' && record.id.length ? record.id : null;

export function graphTableRows(nodes, edges) {
  const nodeById = new Map();
  for (const node of Array.isArray(nodes) ? nodes : []) {
    const key = id(node);
    if (key && !nodeById.has(key)) nodeById.set(key, node);
  }
  const edgeById = new Map();
  for (const edge of Array.isArray(edges) ? edges : []) {
    const key = id(edge);
    if (key && !edgeById.has(key) && nodeById.has(edge.source) && nodeById.has(edge.target)) edgeById.set(key, edge);
  }
  return { nodes: [...nodeById.values()], edges: [...edgeById.values()], nodeById };
}

function PagedRows({ title, columns, rows, cells }) {
  const [page, setPage] = useState(0);
  const last = Math.max(0, Math.ceil(rows.length / PAGE_SIZE) - 1);
  const current = Math.min(page, last);
  return h('section', { className: 'tl-graph-table-group' },
    h('h4', null, title),
    rows.length === 0 ? h('p', null, 'No matching records.') : h(React.Fragment, null,
      h('div', { className: 'tl-graph-table-scroll', tabIndex: 0, role: 'region', 'aria-label': title + ' table' },
        h('table', null,
          h('caption', { className: 'sr-only' }, title),
          h('thead', null, h('tr', null, columns.map(name => h('th', { key: name, scope: 'col' }, name)))),
          h('tbody', null, rows.slice(current * PAGE_SIZE, (current + 1) * PAGE_SIZE)
            .map(row => h('tr', { key: row.id }, cells(row).map((cell, i) => h('td', { key: columns[i] }, cell))))))),
      h('div', { className: 'tl-graph-table-pagination' },
        h('button', { type: 'button', disabled: current === 0, 'aria-label': 'Previous ' + title.toLowerCase() + ' page', onClick: () => setPage(current - 1) }, 'Previous'),
        h('span', { role: 'status' }, `${current * PAGE_SIZE + 1}–${Math.min((current + 1) * PAGE_SIZE, rows.length)} of ${rows.length}`),
        h('button', { type: 'button', disabled: current === last, 'aria-label': 'Next ' + title.toLowerCase() + ' page', onClick: () => setPage(current + 1) }, 'Next'))));
}

// Both manual list mode and the error fallback use the same visible records;
// never recover by querying another workspace or fabricate relationships.
export default function GraphDataTable({ nodes, edges, selectedNodeId, selectedEdgeId, onSelectNode, onSelectEdge, rendererUnavailable = false, onRetry }) {
  const rows = graphTableRows(nodes, edges);
  const nodeCell = node => onSelectNode
    ? h('button', { type: 'button', 'aria-pressed': selectedNodeId === node.id, onClick: () => onSelectNode(node.id) }, label(node, node.id))
    : label(node, node.id);
  const relationLabel = edge => typeof edge.relation === 'string' ? edge.relation.replaceAll('_', ' ') : 'Relationship';
  const edgeCell = edge => onSelectEdge
    ? h('button', { type: 'button', 'aria-pressed': selectedEdgeId === edge.id, onClick: () => onSelectEdge(edge.id) }, relationLabel(edge))
    : relationLabel(edge);
  const text = value => typeof value === 'string' && value.trim() ? value.replaceAll('_', ' ') : '—';

  return h('div', { className: 'tl-graph-table' },
    rendererUnavailable && h('div', { role: 'status', className: 'tl-graph-table-notice' },
      h('strong', null, 'Visual graph unavailable.'),
      h('p', null, 'Continue reviewing the available evidence records below. The workspace and timeline remain available.'),
      onRetry && h('button', { type: 'button', onClick: onRetry }, 'Try visual graph again')),
    h(PagedRows, { key: 'nodes', title: 'Nodes', columns: ['Record', 'Type', 'Status'], rows: rows.nodes,
      cells: node => [nodeCell(node), text(node.type), text(node.status)] }),
    h(PagedRows, { key: 'relations', title: 'Relationships', columns: ['Source', 'Relation', 'Target'], rows: rows.edges,
      cells: edge => [label(rows.nodeById.get(edge.source), edge.source), edgeCell(edge), label(rows.nodeById.get(edge.target), edge.target)] }));
}
