// Konstruktor: qator kodi yoki ustun yo'li o'zgarganda shablondagi barcha havolalarni yangilash
// (qoidalar, qator/ustun formulalari, yopiq kataklar, mustEqualRow, avto-qoida sozlamalari).
// Faqat shu shablonga tegishli havolalar o'zgaradi — boshqa shablonga (J9:…) havolalar tegilmaydi.

import type { ColumnNode, ReportTemplate, RowNode, Rule } from '@/types';

export type RowMap = Map<string, string>;
export type ColMap = Map<string, string>;

const ROW_RULES = new Set<Rule['type']>(['row_equals', 'row_sum', 'row_compare']);
const COL_RULES = new Set<Rule['type']>(['col_equals', 'col_sum', 'col_compare']);

const mapRow = (m: RowMap, code: string) => m.get(code) ?? code;

/** Ustun yo'li: aniq moslik yoki guruh ichidagi yo'l (prefiks) — "toifa.*" ham */
function mapCol(m: ColMap, path: string): string {
  for (const [from, to] of m) {
    if (path === from) return to;
    if (path.startsWith(`${from}.`)) return to + path.slice(from.length);
  }
  return path;
}

function mapList(v: string | string[] | undefined, f: (x: string) => string): string | string[] | undefined {
  if (v === undefined || v === '*') return v;
  return Array.isArray(v) ? v.map(f) : f(v);
}

/** "T:row/col" havolalari va oddiy ustun identifikatorlari bo'lgan ifoda */
const REF_RE = /(?:([A-Za-z][A-Za-z0-9_]*):)?([A-Za-z0-9_.*]+)\/([A-Za-z_*][A-Za-z0-9_.*]*)|([A-Za-z_][A-Za-z0-9_.]*)/g;

function rewriteExpr(expr: string | undefined, own: string, rows: RowMap, cols: ColMap, plainIsColumn: boolean): string | undefined {
  if (!expr) return expr;
  return expr.replace(REF_RE, (m, tpl: string | undefined, row: string | undefined, col: string | undefined, plain: string | undefined) => {
    if (row !== undefined && col !== undefined) {
      if (tpl && tpl !== own) return m;
      return `${tpl ? `${tpl}:` : ''}${mapRow(rows, row)}/${mapCol(cols, col)}`;
    }
    if (plain !== undefined && plainIsColumn) return mapCol(cols, plain);
    return m;
  });
}

/** Qator formulasi ("1 + 2 + 3") — tokenlar qator kodlari; bir vaqtda almashtiriladi */
function rewriteRowFormula(expr: string | undefined, rows: RowMap): string | undefined {
  if (!expr) return expr;
  return expr.replace(/[A-Za-z0-9_.]+/g, (t) => mapRow(rows, t));
}

/** Ustun formulasi: identifikator avval ota ustun ichida (nisbiy), keyin mutlaq yo'l sifatida */
function rewriteColFormula(expr: string | undefined, parent: string, cols: ColMap): string | undefined {
  if (!expr) return expr;
  return expr.replace(/[A-Za-z_][A-Za-z0-9_.]*/g, (id) => {
    if (parent) {
      const rel = `${parent}.${id}`;
      const mapped = mapCol(cols, rel);
      if (mapped !== rel) return mapped.startsWith(`${parent}.`) ? mapped.slice(parent.length + 1) : mapped;
    }
    return mapCol(cols, id);
  });
}

function rewriteRule(r: Rule, own: string, rows: RowMap, cols: ColMap): Rule {
  const next: Rule = { ...r };
  if (ROW_RULES.has(r.type)) {
    next.left = r.left && mapRow(rows, r.left);
    next.right = r.right && mapRow(rows, r.right);
    next.target = r.target && mapRow(rows, r.target);
    next.of = r.of?.map((x) => mapRow(rows, x));
  } else if (COL_RULES.has(r.type)) {
    next.left = r.left && mapCol(cols, r.left);
    next.right = r.right && mapCol(cols, r.right);
    next.target = r.target && mapCol(cols, r.target);
    next.of = r.of?.map((x) => mapCol(cols, x));
  } else {
    next.left = rewriteExpr(r.left, own, rows, cols, false);
    next.right = rewriteExpr(r.right, own, rows, cols, false);
  }
  next.rows = mapList(r.rows, (x) => mapRow(rows, x));
  next.columns = mapList(r.columns, (x) => mapCol(cols, x));
  next.cell = rewriteExpr(r.cell, own, rows, cols, false);
  next.if = rewriteExpr(r.if, own, rows, cols, true);
  next.then = rewriteExpr(r.then, own, rows, cols, true);
  return next;
}

function rewriteRows(nodes: RowNode[], rows: RowMap): RowNode[] {
  return nodes.map((n) => ({
    ...n,
    mustEqualRow: n.mustEqualRow ? mapRow(rows, n.mustEqualRow) : undefined,
    computed: rewriteRowFormula(n.computed, rows),
    children: n.children ? rewriteRows(n.children, rows) : undefined,
  }));
}

function rewriteCols(nodes: ColumnNode[], cols: ColMap, parent = ''): ColumnNode[] {
  return nodes.map((n) => {
    const path = parent ? `${parent}.${n.key}` : n.key;
    return { ...n, computed: rewriteColFormula(n.computed, parent, cols), children: n.children ? rewriteCols(n.children, cols, path) : undefined };
  });
}

/**
 * Havolalarni yangilaydi. `rows`/`cols` — eski → yangi xarita (ustunlar uchun kichik daraxt ildizi yetarli).
 * Tuzilmaning o'zi (kod/kalit) chaqiruvchi tomonidan allaqachon o'zgartirilgan bo'lishi kerak.
 */
export function remapReferences(t: ReportTemplate, rows: RowMap, cols: ColMap): ReportTemplate {
  const changedRows = [...rows].filter(([a, b]) => a !== b);
  const changedCols = [...cols].filter(([a, b]) => a !== b);
  if (!changedRows.length && !changedCols.length) return t;
  const rm: RowMap = new Map(changedRows);
  const cm: ColMap = new Map(changedCols);
  const own = t.code;
  const overrides = t.autoRuleOverrides
    ? Object.fromEntries(
        Object.entries(t.autoRuleOverrides).map(([id, v]) => {
          const m = id.match(/^(.*-AUTO-(?:SUM|SUB|EQ)-)(.+)$/);
          return [m ? m[1] + mapRow(rm, m[2]) : id, v];
        }),
      )
    : undefined;
  return {
    ...t,
    rows: rewriteRows(t.rows, rm),
    columns: rewriteCols(t.columns, cm),
    rules: t.rules.map((r) => rewriteRule(r, own, rm, cm)),
    disabledCells: t.disabledCells?.map((c) => {
      const i = c.indexOf('/');
      return `${mapRow(rm, c.slice(0, i))}/${mapCol(cm, c.slice(i + 1))}`;
    }),
    autoRuleOverrides: overrides,
  };
}

/** Ustun yo'llari (barglar ham) */
export function allColPaths(nodes: ColumnNode[], parent = ''): string[] {
  return nodes.flatMap((n) => {
    const p = parent ? `${parent}.${n.key}` : n.key;
    return [p, ...(n.children ? allColPaths(n.children, p) : [])];
  });
}

/** Bir ota ostida takroriy kalit bormi */
export function hasDuplicateKeys(nodes: ColumnNode[]): boolean {
  const keys = nodes.map((n) => n.key);
  if (new Set(keys).size !== keys.length) return true;
  return nodes.some((n) => (n.children ? hasDuplicateKeys(n.children) : false));
}

/**
 * Shablon kodi o'zgarsa (qoralamada yoki nusxa olinganda) — o'z havolalari ("J1:…"),
 * "J1-…" bilan boshlanadigan qoida identifikatorlari va avto-qoida sozlamalari kalitlari ham yangilanadi.
 * Boshqa shablonga havolalar ("J9:…") tegilmaydi.
 */
export function renameTemplateCode(t: ReportTemplate, code: string): ReportTemplate {
  const old = t.code;
  if (!old || old === code) return { ...t, code };
  const re = new RegExp(`(^|[^A-Za-z0-9_])${old}:`, 'g');
  const fix = (v?: string) => (v ? v.replace(re, `$1${code}:`) : v);
  const fixId = (id: string) => (id.startsWith(`${old}-`) ? code + id.slice(old.length) : id);
  return {
    ...t,
    code,
    rules: t.rules.map((r) => ({
      ...r,
      id: fixId(r.id),
      ...(r.type === 'cross_table' || r.cell || r.if || r.then ? { left: fix(r.left), right: fix(r.right), cell: fix(r.cell), if: fix(r.if), then: fix(r.then) } : {}),
    })),
    autoRuleOverrides: t.autoRuleOverrides ? Object.fromEntries(Object.entries(t.autoRuleOverrides).map(([k, v]) => [fixId(k), v])) : undefined,
  };
}
