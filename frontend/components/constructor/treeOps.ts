// Qator va ustun daraxtlari ustida sof amallar (konstruktor).
// Qator — kodi bo'yicha, ustun — to'liq yo'li ("kitob.nomda") bo'yicha topiladi.

import type { ColumnNode, RowNode } from '@/types';

type Node = RowNode | ColumnNode;

export interface Located<T> {
  list: T[];
  index: number;
  parent: T | null;
  node: T;
}

export type Finder<T> = (nodes: T[]) => Located<T> | null;

export function byRowCode(code: string): Finder<RowNode> {
  const walk = (nodes: RowNode[], parent: RowNode | null): Located<RowNode> | null => {
    for (let i = 0; i < nodes.length; i++) {
      if (nodes[i].code === code) return { list: nodes, index: i, parent, node: nodes[i] };
      if (nodes[i].children?.length) {
        const r = walk(nodes[i].children!, nodes[i]);
        if (r) return r;
      }
    }
    return null;
  };
  return (nodes) => walk(nodes, null);
}

export function byColPath(path: string): Finder<ColumnNode> {
  const keys = path.split('.');
  return (nodes) => {
    let list = nodes;
    let parent: ColumnNode | null = null;
    for (let k = 0; k < keys.length; k++) {
      const i = list.findIndex((c) => c.key === keys[k]);
      if (i < 0) return null;
      if (k === keys.length - 1) return { list, index: i, parent, node: list[i] };
      parent = list[i];
      list = list[i].children ?? [];
    }
    return null;
  };
}

const clone = <T,>(x: T): T => structuredClone(x);
const kids = <T extends Node>(n: T): T[] => ((n.children as T[] | undefined) ?? ((n as { children?: T[] }).children = [] as T[]));

export function updateNode<T extends Node>(nodes: T[], find: Finder<T>, fn: (n: T) => void): T[] {
  const next = clone(nodes);
  const loc = find(next);
  if (loc) fn(loc.node);
  return next;
}

export function removeNode<T extends Node>(nodes: T[], find: Finder<T>): T[] {
  const next = clone(nodes);
  const loc = find(next);
  if (loc) {
    loc.list.splice(loc.index, 1);
    if (loc.parent && !loc.parent.children?.length) delete loc.parent.children;
  }
  return next;
}

export function addChild<T extends Node>(nodes: T[], find: Finder<T> | null, node: T): T[] {
  const next = clone(nodes);
  if (!find) {
    next.push(node);
    return next;
  }
  const loc = find(next);
  if (loc) kids(loc.node).push(node);
  return next;
}

export function addSibling<T extends Node>(nodes: T[], find: Finder<T>, node: T): T[] {
  const next = clone(nodes);
  const loc = find(next);
  if (loc) loc.list.splice(loc.index + 1, 0, node);
  else next.push(node);
  return next;
}

/** Tab: oldingi aka-ukaning bolasi bo'ladi */
export function indent<T extends Node>(nodes: T[], find: Finder<T>): T[] {
  const next = clone(nodes);
  const loc = find(next);
  if (!loc || loc.index === 0) return nodes;
  const prev = loc.list[loc.index - 1];
  loc.list.splice(loc.index, 1);
  kids(prev).push(loc.node);
  return next;
}

/** Shift+Tab: ota bilan bir darajaga, otadan keyin chiqadi */
export function outdent<T extends Node>(nodes: T[], find: Finder<T>, findParent: Finder<T>): T[] {
  const next = clone(nodes);
  const loc = find(next);
  if (!loc?.parent) return nodes;
  const ploc = findParent(next);
  if (!ploc) return nodes;
  loc.list.splice(loc.index, 1);
  if (!loc.parent.children?.length) delete loc.parent.children;
  ploc.list.splice(ploc.index + 1, 0, loc.node);
  return next;
}

export function moveWithin<T extends Node>(nodes: T[], find: Finder<T>, toIndex: number): T[] {
  const next = clone(nodes);
  const loc = find(next);
  if (!loc) return nodes;
  const [n] = loc.list.splice(loc.index, 1);
  loc.list.splice(Math.max(0, Math.min(loc.list.length, toIndex)), 0, n);
  return next;
}

/** Qator kodlarini joylashuv bo'yicha raqamlash: 1, 1.1, 1.1.1 (harfli kodlar — "T" — saqlanadi) */
export function renumber(rows: RowNode[]): { rows: RowNode[]; map: Record<string, string> } {
  const map: Record<string, string> = {};
  const walk = (nodes: RowNode[], prefix: string): RowNode[] =>
    nodes.map((n, i) => {
      const keep = /^[A-Z]+$/.test(n.code) && !n.children?.length;
      const code = keep ? n.code : prefix ? `${prefix}.${i + 1}` : `${i + 1}`;
      map[n.code] = code;
      return { ...n, code, children: n.children ? walk(n.children, code) : undefined };
    });
  // havolalar (mustEqualRow, formulalar, qoidalar) — refactor.remapReferences orqali yangilanadi
  return { rows: walk(rows, ''), map };
}

export function allRowCodes(rows: RowNode[]): string[] {
  const out: string[] = [];
  const walk = (nodes: RowNode[]) => nodes.forEach((n) => (out.push(n.code), n.children && walk(n.children)));
  walk(rows);
  return out;
}

export function nextRowCode(rows: RowNode[], parentCode: string | null): string {
  const codes = new Set(allRowCodes(rows));
  const siblings = parentCode ? byRowCode(parentCode)(rows)?.node.children ?? [] : rows;
  let n = siblings.length + 1;
  const make = () => (parentCode ? `${parentCode}.${n}` : `${n}`);
  while (codes.has(make())) n++;
  return make();
}

export function uniqueKey(siblings: { key: string }[], base = 'ustun'): string {
  const keys = new Set(siblings.map((s) => s.key));
  let i = siblings.length + 1;
  while (keys.has(`${base}${i}`)) i++;
  return `${base}${i}`;
}

export function colChildren(cols: ColumnNode[], parentPath: string | null): ColumnNode[] {
  if (!parentPath) return cols;
  return byColPath(parentPath)(cols)?.node.children ?? [];
}
