// Tashkiliy piramida: tuman AKM → viloyat → respublika.
// Yig'ma qiymatlar qo'lda kiritilmaydi — qabul qilingan hisobotlarning samarali (hisoblangan)
// qiymatlaridan yig'iladi. stock va flow ko'rsatkichlar yig'iladi; nisbiy KPI'lar esa
// yig'ilgan son va maxrajdan qayta hisoblanadi (o'rtachaning o'rtachasi emas) — lib/kpi.

import type { CellValue, ValueGrid } from '@/types';
import { isNumericType, isPair, type TemplateModel } from '@/lib/validation';

export function aggregateGrids(model: TemplateModel, grids: ValueGrid[]): ValueGrid {
  const out: ValueGrid = {};
  const numericCols = new Set(model.leafColumns.filter((c) => isNumericType(c.valueType)).map((c) => c.path));
  for (const g of grids) {
    for (const [row, cols] of Object.entries(g)) {
      for (const [col, v] of Object.entries(cols)) {
        if (!numericCols.has(col)) continue;
        const cur: CellValue = out[row]?.[col] ?? null;
        let next: CellValue = cur;
        if (typeof v === 'number') next = (typeof cur === 'number' ? cur : 0) + v;
        else if (isPair(v)) {
          const c = isPair(cur) ? cur : { a: null, b: null };
          next = { a: v.a === null ? c.a : (c.a ?? 0) + v.a, b: v.b === null ? c.b : (c.b ?? 0) + v.b };
        } else continue;
        (out[row] ??= {})[col] = typeof next === 'number' ? Math.round(next * 1000) / 1000 : next;
      }
    }
  }
  return out;
}

export interface AggregateResult {
  values: ValueGrid;
  included: string[];
  missing: string[];
}

/** Shablon bo'yicha standart o'lchov (qator/ustunda ko'rsatilmagan bo'lsa) */
export const TEMPLATE_DEFAULT_MEASURE: Record<string, 'stock' | 'flow'> = {
  J1: 'stock',
  J2: 'stock',
  J3: 'flow',
  J4: 'flow',
  J5: 'flow',
  J6: 'stock',
  J9: 'stock',
  J10: 'stock',
  IR: 'flow',
};

/**
 * Choraklar yig'indisidan yig'ma davr (H1, Y) tuzish: flow — yig'iladi, stock — oxirgi chorak.
 * `grids` — xronologik tartibda.
 */
export function combinePeriods(model: TemplateModel, grids: ValueGrid[]): ValueGrid {
  if (grids.length <= 1) return grids[0] ?? {};
  const out: ValueGrid = {};
  const last = grids[grids.length - 1];
  const rows = new Set(grids.flatMap((g) => Object.keys(g)));
  for (const r of rows) {
    const cols = new Set(grids.flatMap((g) => Object.keys(g[r] ?? {})));
    for (const c of cols) {
      const m = model.columnByPath.get(c)?.measure ?? model.rowByCode.get(r)?.measure ?? TEMPLATE_DEFAULT_MEASURE[model.code] ?? 'stock';
      if (m === 'stock') {
        const v = last[r]?.[c];
        if (v !== undefined && v !== null) (out[r] ??= {})[c] = v;
        continue;
      }
      let s: number | null = null;
      for (const g of grids) {
        const v = g[r]?.[c];
        if (typeof v === 'number') s = (s ?? 0) + v;
      }
      if (s !== null) (out[r] ??= {})[c] = Math.round(s * 1000) / 1000;
    }
  }
  return out;
}
