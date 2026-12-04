import type { ColumnNode, Measure, ReportTemplate, RowNode, ValueType } from '@/types';
import { isNumericType } from './values';

export interface LeafColumn {
  path: string; // "kitob.nomda"
  key: string;
  node: ColumnNode;
  /** ota ustunlar zanjiri (ildizdan) */
  ancestors: ColumnNode[];
  parentPath: string; // "kitob" yoki ""
  labels: string[]; // ["Kitob", "nomda"]
  valueType: ValueType | undefined;
  decimals?: number;
  unit?: string;
  measure?: Measure;
  computed?: string;
  historical: boolean;
  required: boolean;
  index: number;
}

export interface FlatRow {
  code: string;
  node: RowNode;
  depth: number;
  parentCode: string | null;
  childCodes: string[];
  isLeaf: boolean;
  measure?: Measure;
  valueType?: ValueType;
  /** tizim hisoblaydigan yig'indi qator (aggregateMode: auto + childrenRelation: sum) */
  isAuto: boolean;
  /** qator formulasi (J6 "T") */
  isFormula: boolean;
  dynamic: boolean;
  index: number;
}

export interface HeaderCell {
  label: string;
  path: string;
  colSpan: number;
  rowSpan: number;
  isLeaf: boolean;
  node: ColumnNode;
}

export interface TemplateModel {
  template: ReportTemplate;
  code: string;
  leafColumns: LeafColumn[];
  columnByPath: Map<string, LeafColumn>;
  rows: FlatRow[];
  rowByCode: Map<string, FlatRow>;
  headerRows: HeaderCell[][];
  disabled: Set<string>;
}

export function buildLeafColumns(columns: ColumnNode[]): LeafColumn[] {
  const out: LeafColumn[] = [];
  const walk = (nodes: ColumnNode[], ancestors: ColumnNode[], prefix: string) => {
    for (const node of nodes) {
      const path = prefix ? `${prefix}.${node.key}` : node.key;
      if (node.children && node.children.length) {
        walk(node.children, [...ancestors, node], path);
      } else {
        const chain = [...ancestors, node];
        out.push({
          path,
          key: node.key,
          node,
          ancestors,
          parentPath: prefix,
          labels: chain.map((c) => c.label),
          valueType: node.valueType ?? inheritFrom(ancestors, 'valueType'),
          decimals: node.decimals ?? inheritFrom(ancestors, 'decimals'),
          unit: node.unit ?? inheritFrom(ancestors, 'unit'),
          measure: node.measure ?? inheritFrom(ancestors, 'measure'),
          computed: node.computed,
          historical: Boolean(node.historical || ancestors.some((a) => a.historical)),
          required: Boolean(node.required || ancestors.some((a) => a.required)),
          index: out.length,
        });
      }
    }
  };
  walk(columns, [], '');
  return out;
}

function inheritFrom<K extends keyof ColumnNode>(ancestors: ColumnNode[], key: K): ColumnNode[K] | undefined {
  for (let i = ancestors.length - 1; i >= 0; i--) {
    const v = ancestors[i][key];
    if (v !== undefined) return v;
  }
  return undefined;
}

/** Shablon qatorlari + submission'dagi dinamik qatorlar */
export function mergeDynamicRows(rows: RowNode[], dynamicRows?: Record<string, RowNode[]>): RowNode[] {
  if (!dynamicRows || Object.keys(dynamicRows).length === 0) return rows;
  const walk = (nodes: RowNode[]): RowNode[] =>
    nodes.map((n) => {
      const extra = dynamicRows[n.code] ?? [];
      const kids = n.children ? walk(n.children) : [];
      const merged = [...kids, ...extra.map((e) => ({ ...e, dynamic: true }))];
      return merged.length ? { ...n, children: merged } : { ...n };
    });
  const top = walk(rows);
  const rootExtra = dynamicRows['__root__'] ?? [];
  return [...top, ...rootExtra.map((e) => ({ ...e, dynamic: true }))];
}

export function flattenRows(rows: RowNode[]): FlatRow[] {
  const out: FlatRow[] = [];
  const walk = (nodes: RowNode[], depth: number, parent: FlatRow | null) => {
    for (const node of nodes) {
      const hasKids = Boolean(node.children && node.children.length);
      const flat: FlatRow = {
        code: node.code,
        node,
        depth,
        parentCode: parent?.code ?? null,
        childCodes: (node.children ?? []).map((c) => c.code),
        isLeaf: !hasKids,
        measure: node.measure ?? parent?.measure,
        valueType: node.valueType,
        isAuto: hasKids && node.aggregateMode === 'auto' && (node.childrenRelation ?? 'sum') === 'sum',
        isFormula: Boolean(node.computed),
        dynamic: Boolean(node.dynamic || parent?.dynamic),
        index: out.length,
      };
      out.push(flat);
      if (hasKids) walk(node.children!, depth + 1, flat);
    }
  };
  walk(rows, 0, null);
  return out;
}

export function buildHeaderRows(columns: ColumnNode[]): HeaderCell[][] {
  const depthOf = (n: ColumnNode): number => (n.children?.length ? 1 + Math.max(...n.children.map(depthOf)) : 1);
  const maxDepth = Math.max(1, ...columns.map(depthOf));
  const leafCount = (n: ColumnNode): number => (n.children?.length ? n.children.reduce((s, c) => s + leafCount(c), 0) : 1);
  const rows: HeaderCell[][] = Array.from({ length: maxDepth }, () => []);
  const walk = (nodes: ColumnNode[], level: number, prefix: string) => {
    for (const n of nodes) {
      const path = prefix ? `${prefix}.${n.key}` : n.key;
      const isLeaf = !n.children?.length;
      rows[level].push({
        label: n.label,
        path,
        colSpan: leafCount(n),
        rowSpan: isLeaf ? maxDepth - level : 1,
        isLeaf,
        node: n,
      });
      if (!isLeaf) walk(n.children!, level + 1, path);
    }
  };
  walk(columns, 0, '');
  return rows;
}

export function buildModel(template: ReportTemplate, dynamicRows?: Record<string, RowNode[]>): TemplateModel {
  const leafColumns = buildLeafColumns(template.columns);
  const rows = flattenRows(mergeDynamicRows(template.rows, dynamicRows));
  const columnByPath = new Map(leafColumns.map((c) => [c.path, c]));
  const rowByCode = new Map(rows.map((r) => [r.code, r]));
  return {
    template,
    code: template.code,
    leafColumns,
    columnByPath,
    rows,
    rowByCode,
    headerRows: buildHeaderRows(template.columns),
    disabled: new Set(template.disabledCells ?? []),
  };
}

/** Katakning qiymat turi: qator turi (masalan juftlik) ustun turidan ustun turadi */
export function cellValueType(model: TemplateModel, row: string, col: string): ValueType | undefined {
  const r = model.rowByCode.get(row);
  const c = model.columnByPath.get(col);
  if (r?.valueType && isNumericType(c?.valueType)) return r.valueType;
  return c?.valueType;
}

export function cellMeasure(model: TemplateModel, row: string, col: string): Measure | undefined {
  return model.columnByPath.get(col)?.measure ?? model.rowByCode.get(row)?.measure;
}

export type CellKind = 'input' | 'computed' | 'disabled' | 'historical';

export function cellKind(model: TemplateModel, row: string, col: string): CellKind {
  const r = model.rowByCode.get(row);
  const c = model.columnByPath.get(col);
  if (!r || !c) return 'disabled';
  if (model.disabled.has(`${row}/${col}`)) return 'disabled';
  const numeric = isNumericType(cellValueType(model, row, col));
  if ((r.isAuto || r.isFormula) && !numeric) return 'disabled';
  if (c.computed) return 'computed';
  if (r.isAuto || r.isFormula) return 'computed';
  if (c.historical) return 'historical';
  return 'input';
}

/** Ustun naqshini barg ustunlarga yoyadi: "*", "toifa.*", "jins" (guruh), "jins.jami" */
export function matchColumns(model: TemplateModel, pattern: string | string[] | undefined): LeafColumn[] {
  if (pattern === undefined) return model.leafColumns;
  const patterns = Array.isArray(pattern) ? pattern : [pattern];
  const out: LeafColumn[] = [];
  const seen = new Set<string>();
  for (const p of patterns) {
    for (const c of expandColumnPattern(model, p)) {
      if (!seen.has(c.path)) {
        seen.add(c.path);
        out.push(c);
      }
    }
  }
  return out.sort((a, b) => a.index - b.index);
}

export function expandColumnPattern(model: TemplateModel, p: string): LeafColumn[] {
  if (p === '*') return model.leafColumns;
  if (p.endsWith('.*')) {
    const prefix = p.slice(0, -2);
    return model.leafColumns.filter((c) => c.path.startsWith(prefix + '.'));
  }
  const exact = model.columnByPath.get(p);
  if (exact) return [exact];
  return model.leafColumns.filter((c) => c.path.startsWith(p + '.'));
}

/**
 * Qator naqshi. "*" — barcha qatorlar, tizim avtomatik yig'adigan (auto) qatorlardan tashqari:
 * ular faqat bolalar hosilasi, tekshirish takroriy topilmalar beradi.
 */
export function matchRows(model: TemplateModel, pattern: string | string[] | undefined, opts: { leafOnly?: boolean } = {}): FlatRow[] {
  const base = opts.leafOnly ? model.rows.filter((r) => r.isLeaf) : model.rows;
  if (pattern === undefined || pattern === '*') return base.filter((r) => !r.isAuto);
  const patterns = Array.isArray(pattern) ? pattern : [pattern];
  return patterns.map((p) => model.rowByCode.get(p)).filter((r): r is FlatRow => Boolean(r));
}

/** Ota qatorning barcha avlodlari */
export function descendants(model: TemplateModel, code: string): FlatRow[] {
  const r = model.rowByCode.get(code);
  if (!r) return [];
  const out: FlatRow[] = [];
  for (const c of r.childCodes) {
    const child = model.rowByCode.get(c);
    if (child) out.push(child, ...descendants(model, c));
  }
  return out;
}

export function rowLabel(model: TemplateModel, code: string): string {
  return model.rowByCode.get(code)?.node.label ?? code;
}

export function columnLabel(model: TemplateModel, path: string): string {
  const c = model.columnByPath.get(path);
  return c ? c.labels.join(' › ') : path;
}
