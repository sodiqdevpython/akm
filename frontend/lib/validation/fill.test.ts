import { describe, expect, it } from 'vitest';
import { seedSamples, seedScoringSettings, seedTemplates } from '@/lib/seed';
import { templateScore } from '@/lib/scoring';
import type { ValueGrid } from '@/types';
import { IncrementalValidator, getModel, validate } from './engine';
import { fillShare, fillStats } from './fill';

const templates = seedTemplates();
const settings = seedScoringSettings();
const samples = seedSamples(templates);
const tpl = (code: string) => templates.find((t) => t.code === code)!;
const sample = (code: string) => samples.find((s) => s.code === code && s.period === '2026-H1')!;

/** namunaning faqat birinchi to'ldirilgan qatori qoldirilgan nusxasi */
function onlyFirstRow(values: ValueGrid): ValueGrid {
  const [row, cols] = Object.entries(values).find(([, c]) => Object.values(c).some((v) => v !== null && v !== '')) ?? [];
  return row && cols ? { [row]: structuredClone(cols) } : {};
}

describe("bo'sh shakl (not_empty, bloklovchi)", () => {
  it("hech narsa kiritilmagan shakl — bloklovchi topilma va 0 ball", () => {
    const f = validate({ current: { template: tpl('J1'), values: {} }, settings }).findings;
    const empty = f.filter((x) => x.ruleType === 'not_empty');
    expect(empty).toHaveLength(1);
    expect(empty[0].severity).toBe('block');
    expect(empty[0].message).toMatch(/Shakl bo'sh/);
    // "katakka o'tish" birinchi kiritiladigan katakka olib boradi
    expect(empty[0].cells).toHaveLength(1);
    const s = templateScore(f, settings);
    expect(s.blockers).toBeGreaterThanOrEqual(1);
    expect(s.total).toBe(0);
    expect(s.deductions[0].ruleId).toBe('J1-G-EMPTY');
  });

  it("bitta ko'rsatkich (yoki «—») kiritilsa — bo'sh emas", () => {
    const m = getModel(tpl('J1'));
    const st = fillStats(m, {});
    const { row, col } = st.firstCell!;
    for (const v of [0, 'NA'] as const) {
      const f = validate({ current: { template: tpl('J1'), values: { [row]: { [col]: v } } }, settings }).findings;
      expect(f.some((x) => x.ruleType === 'not_empty')).toBe(false);
    }
  });

  it("bo'sh satr kiritilmagan hisoblanadi", () => {
    const m = getModel(tpl('J1'));
    const { row, col } = fillStats(m, {}).firstCell!;
    const f = validate({ current: { template: tpl('J1'), values: { [row]: { [col]: '  ' } } }, settings }).findings;
    expect(f.some((x) => x.ruleType === 'not_empty')).toBe(true);
  });

  it('inkremental tekshiruv: birinchi qiymat kiritilganda bloklovchi yo\'qoladi', () => {
    const v = new IncrementalValidator({ current: { template: tpl('J1'), values: {} }, settings });
    expect(v.findings.some((x) => x.ruleType === 'not_empty')).toBe(true);
    const { row, col } = fillStats(v.data.model, {}).firstCell!;
    expect(v.update({ [row]: { [col]: 5 } }).findings.some((x) => x.ruleType === 'not_empty')).toBe(false);
  });
});

describe("kam to'ldirilgan shakl (min_fill, ogohlantirish)", () => {
  const j1 = sample('J1');
  const sparse = onlyFirstRow(j1.values);

  it('namunaviy (to\'liq) J1 — ogohlantirish yo\'q', () => {
    const f = validate({ current: { template: tpl('J1'), values: j1.values, dynamicRows: j1.dynamicRows }, previous: { template: tpl('J1'), values: j1.values }, settings }).findings;
    expect(f.some((x) => x.ruleType === 'min_fill')).toBe(false);
  });

  it("oldingi davrda to'liq, hozir bitta qator — ogohlantirish (asoslash mumkin)", () => {
    const f = validate({ current: { template: tpl('J1'), values: sparse }, previous: { template: tpl('J1'), values: j1.values }, settings }).findings;
    const w = f.find((x) => x.ruleType === 'min_fill');
    expect(w?.severity).toBe('warning');
    expect(w?.where).toBe('*');
    expect(w?.message).toMatch(/kam to'ldirilgan/);
    expect(w?.message).toMatch(/oldingi davrda/);
    expect(templateScore(f, settings).total).toBeLessThan(100);
  });

  it("oldingi davr yo'q yoki u ham siyrak — ogohlantirish yo'q (tabiatan siyrak shakllar, masalan J5)", () => {
    const noPrev = validate({ current: { template: tpl('J1'), values: sparse }, settings }).findings;
    expect(noPrev.some((x) => x.ruleType === 'min_fill')).toBe(false);
    const samePrev = validate({ current: { template: tpl('J1'), values: sparse }, previous: { template: tpl('J1'), values: sparse }, settings }).findings;
    expect(samePrev.some((x) => x.ruleType === 'min_fill')).toBe(false);
  });

  it('fillStats: qatorlar va kataklar bo\'yicha hisob', () => {
    const m = getModel(tpl('J1'), j1.dynamicRows);
    const full = fillStats(m, j1.values);
    expect(full.rows).toBeGreaterThan(0);
    expect(full.filledRows).toBeLessThanOrEqual(full.rows);
    expect(full.filledCells).toBeLessThanOrEqual(full.cells);
    expect(fillShare(full)).toBeGreaterThan(0.5);
    expect(fillStats(m, {}).filledCells).toBe(0);
  });
});
