// Konstruktor "Sinov" tabi uchun namunaviy ma'lumot: seed'dagi Nodirabegim AKM qiymatlari,
// bo'lmasa — daraxt yig'indilari saqlangan sintetik qiymatlar.

import type { ReportTemplate, ValueGrid } from '@/types';
import { seedSamples } from '@/lib/seed';
import { getModel } from '@/lib/validation/engine';
import { isNumericType } from '@/lib/validation';
import { rngFor } from '@/services/mock/rng';

let samples: ReturnType<typeof seedSamples> | null = null;

export function testValuesFor(t: ReportTemplate): { values: ValueGrid; source: 'seed' | 'synthetic'; dynamicRows?: ReturnType<typeof seedSamples>[number]['dynamicRows'] } {
  samples ??= seedSamples();
  const s = samples.find((x) => x.code === t.code && x.period === '2026-H1');
  if (s) return { values: structuredClone(s.values), source: 'seed', dynamicRows: s.dynamicRows };
  const model = getModel(t);
  const values: ValueGrid = {};
  const cols = model.leafColumns.filter((c) => !c.computed && isNumericType(c.valueType) && c.valueType !== 'pair');
  for (const r of model.rows) {
    if (!r.isLeaf || r.isAuto || r.isFormula) continue;
    for (const c of cols) {
      if (model.disabled.has(`${r.code}/${c.path}`)) continue;
      const v = Math.round(10 + 190 * rngFor(t.code, r.code, c.path)());
      (values[r.code] ??= {})[c.path] = c.decimals ? v / 10 : v;
    }
  }
  for (let i = model.rows.length - 1; i >= 0; i--) {
    const r = model.rows[i];
    if (!r.childCodes.length || r.isAuto || r.node.childrenRelation !== 'sum') continue;
    for (const c of cols) {
      let any = false;
      let sum = 0;
      for (const cc of r.childCodes) {
        const v = values[cc]?.[c.path];
        if (typeof v === 'number') {
          any = true;
          sum += v;
        }
      }
      if (any) (values[r.code] ??= {})[c.path] = Math.round(sum * 100) / 100;
    }
  }
  return { values, source: 'synthetic' };
}
