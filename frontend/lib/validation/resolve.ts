// Kiritilgan qiymatlardan "samarali" qiymatlar jadvalini quradi:
//   1) auto-yig'indi qatorlar (bolalardan pastdan yuqoriga),
//   2) formula qatorlar (J6 "T" = 1 + 2 + 3),
//   3) hisoblanadigan ustunlar (J1 "jami.nomda" = kitob.nomda + …).
// Import qilingan (Excel) qiymat hisoblangandan farq qilsa — `mismatches` ga yoziladi.

import type { CellValue, ValueGrid } from '@/types';
import { evalExpr, resolveColumnIdent, type ExprValue } from './expr';
import type { TemplateModel } from './model';
import { isEmpty, isNumericType, isPair, valuesEqual } from './values';

export interface ComputedMismatch {
  row: string;
  col: string;
  stored: CellValue;
  computed: CellValue;
}

export interface ResolvedGrid {
  values: ValueGrid;
  mismatches: ComputedMismatch[];
}

function round(v: number): number {
  return Math.round(v * 1e6) / 1e6;
}

function normalize(v: ExprValue): CellValue {
  if (v === null || typeof v === 'boolean') return null;
  if (typeof v === 'number') return Number.isFinite(v) ? round(v) : null;
  if (isPair(v)) return { a: v.a === null ? null : round(v.a), b: v.b === null ? null : round(v.b) };
  return null;
}

function sumValues(vals: (CellValue | undefined)[]): CellValue {
  let acc: ExprValue = null;
  for (const v of vals) {
    if (v === null || v === undefined || v === 'NA' || typeof v === 'string') continue;
    if (acc === null) {
      acc = isPair(v) ? { ...v } : v;
      continue;
    }
    if (isPair(acc) && isPair(v)) {
      acc = {
        a: acc.a === null && v.a === null ? null : (acc.a ?? 0) + (v.a ?? 0),
        b: acc.b === null && v.b === null ? null : (acc.b ?? 0) + (v.b ?? 0),
      };
    } else if (typeof acc === 'number' && typeof v === 'number') {
      acc = acc + v;
    }
  }
  return normalize(acc);
}

export function cloneGrid(g: ValueGrid): ValueGrid {
  const out: ValueGrid = {};
  for (const [r, cols] of Object.entries(g)) {
    out[r] = {};
    for (const [c, v] of Object.entries(cols)) out[r][c] = isPair(v) ? { ...v } : v;
  }
  return out;
}

export function getValue(g: ValueGrid, row: string, col: string): CellValue {
  return g[row]?.[col] ?? null;
}

export function resolveGrid(model: TemplateModel, raw: ValueGrid): ResolvedGrid {
  const values = cloneGrid(raw);
  const mismatches: ComputedMismatch[] = [];
  const set = (row: string, col: string, computed: CellValue) => {
    const stored = raw[row]?.[col] ?? null;
    if (computed === null) return; // hisoblab bo'lmadi — kiritilgan (import) qiymat qoladi
    if (!isEmpty(stored) && stored !== 'NA' && !valuesEqual(stored, computed)) {
      mismatches.push({ row, col, stored, computed });
    }
    (values[row] ??= {})[col] = computed;
  };

  const baseCols = model.leafColumns.filter((c) => !c.computed && isNumericType(c.valueType));

  // 1) auto-yig'indi qatorlar — teskari tartibda (bolalar otadan oldin hisoblanadi)
  for (let i = model.rows.length - 1; i >= 0; i--) {
    const r = model.rows[i];
    if (!r.isAuto) continue;
    for (const c of baseCols) {
      set(r.code, c.path, sumValues(r.childCodes.map((cc) => values[cc]?.[c.path])));
    }
  }

  // 2) formula qatorlar
  for (const r of model.rows) {
    if (!r.node.computed) continue;
    const terms = parseRowFormula(r.node.computed);
    for (const c of baseCols) {
      let acc: CellValue = null;
      for (const { sign, code } of terms) {
        const v = values[code]?.[c.path] ?? null;
        const signed = sign < 0 ? (typeof v === 'number' ? -v : isPair(v) ? { a: v.a === null ? null : -v.a, b: v.b === null ? null : -v.b } : v) : v;
        acc = sumValues([acc, signed]);
      }
      set(r.code, c.path, acc);
    }
  }

  // 3) hisoblanadigan ustunlar
  const computedCols = model.leafColumns.filter((c) => c.computed);
  if (computedCols.length) {
    const exists = (p: string) => model.columnByPath.has(p);
    for (const r of model.rows) {
      for (const c of computedCols) {
        if (model.disabled.has(`${r.code}/${c.path}`)) continue;
        const v = evalExpr(c.computed!, (id) => {
          const path = resolveColumnIdent(id, c.parentPath, exists);
          return path ? values[r.code]?.[path] : null;
        });
        set(r.code, c.path, normalize(v));
      }
    }
  }

  return { values, mismatches };
}

export function parseRowFormula(src: string): { sign: 1 | -1; code: string }[] {
  const out: { sign: 1 | -1; code: string }[] = [];
  let sign: 1 | -1 = 1;
  for (const tok of src.split(/\s*([+-])\s*/)) {
    const t = tok.trim();
    if (!t) continue;
    if (t === '+') sign = 1;
    else if (t === '-') sign = -1;
    else {
      out.push({ sign, code: t });
      sign = 1;
    }
  }
  return out;
}
