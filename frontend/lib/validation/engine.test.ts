import { describe, expect, it } from 'vitest';
import expected from '@/seed/expected-findings.json';
import { seedSamples, seedScoringSettings, seedTemplates } from '@/lib/seed';
import { campaignScore, templateScore, weightedScore } from '@/lib/scoring';
import type { CellValue, Finding, PeriodKey, ReportTemplate } from '@/types';
import { IncrementalValidator, validate, validateSet, type TemplateInput } from './engine';
import { isPair } from './values';
import { buildModel, cellKind } from './model';
import { precheckErrors, templatePrecheck } from './precheck';

const templates = seedTemplates();
const settings = seedScoringSettings();
const samples = seedSamples(templates);
const tpl = (code: string) => templates.find((t) => t.code === code)!;

function inputFor(code: string, period: PeriodKey = '2026-H1'): TemplateInput {
  const s = samples.find((x) => x.code === code && x.period === period)!;
  return { template: tpl(code), values: s.values, dynamicRows: s.dynamicRows, period };
}

const H1_CODES = ['J1', 'J2', 'J3', 'J4', 'J5', 'J6', 'J9', 'J10', 'IR'];
const h1Inputs = H1_CODES.map((c) => inputFor(c));
const findingsH1 = validateSet({
  inputs: h1Inputs,
  subPeriods: { J3: [inputFor('J3', '2026-Q2')] },
  settings,
});

type Row = { t: string; rule: string; sev: string; pen: number; where: string; got: unknown; exp: unknown };

function show(v: CellValue | null): unknown {
  if (isPair(v)) return `${v.a}/${v.b}`;
  return v;
}

function toRow(f: Finding): Row {
  return { t: f.templateCode, rule: f.ruleId, sev: f.severity, pen: f.penalty, where: f.where, got: show(f.actual), exp: show(f.expected) };
}

const sortRows = (rows: Row[]) => [...rows].sort((a, b) => `${a.t}|${a.rule}|${a.where}`.localeCompare(`${b.t}|${b.rule}|${b.where}`));

const fixtureH1 = (expected.findings as (Row & { msg: string })[]).filter((f) => f.rule !== 'COMPUTED');
const fixtureQ2 = (expected.findings as (Row & { msg: string })[]).filter((f) => f.rule === 'COMPUTED');

describe('seed importi', () => {
  // J7 (moddiy-texnik baza) 2026-11-22 da Buxoro 2025 9-oylik hisobotining 7-ilovasidan qo'shildi; J8 hali noma'lum
  it("10 ta shablon e'lon qilingan (J7 ham), J8 — bo'sh qoralama", () => {
    const published = templates.filter((t) => t.status === 'published').map((t) => t.code);
    expect(published).toEqual(['J1', 'J2', 'J3', 'J4', 'J5', 'J6', 'J7', 'J9', 'J10', 'IR']);
    expect(templates.filter((t) => t.status === 'draft').map((t) => t.code)).toEqual(['J8']);
  });

  it("Namangan namunasidagi 9 ta shakl vaznlari yig'indisi 100, J7 — 5", () => {
    const sum = templates.filter((t) => t.status === 'published' && t.code !== 'J7').reduce((s, t) => s + t.scoring.weight, 0);
    expect(sum).toBe(100);
    expect(templates.find((t) => t.code === 'J7')!.scoring.weight).toBe(5);
  });

  it('J7: tuzilma 7-ilova bilan bir xil, internet ustunlari faqat 1.1-qatorda', () => {
    const j7 = templates.find((t) => t.code === 'J7')!;
    const model = buildModel(j7);
    expect(model.rows.map((r) => r.code)).toEqual(['1', '1.1', '1.2', '2', '3', '4', '4.1', '4.2']);
    expect(model.leafColumns).toHaveLength(12);
    expect(cellKind(model, '1', 'texnika.kompyuter')).toBe('computed');
    expect(cellKind(model, '1.1', 'internet.mavjud')).toBe('input');
    expect(cellKind(model, '2', 'internet.mavjud')).toBe('disabled');
    expect(precheckErrors(templatePrecheck(j7))).toEqual([]);
  });

  it("IR: Excel'dagi takroriy qatorlar birlashtiriladi, bo'limlar I–VIII", () => {
    const ir = samples.find((s) => s.code === 'IR')!;
    expect(Object.keys(ir.dynamicRows!)).toEqual(['I', 'II', 'III', 'IV', 'V', 'VI', 'VII', 'VIII']);
    expect(ir.importNotes!.length).toBe(2); // 14.1 va 14.2 takrori
    expect(ir.values['16'].plan).toBe(9000);
    expect(ir.comments!.some((c) => c.cell === '16/plan')).toBe(true);
  });
});

describe('expected-findings.json — Nodirabegim AKM 2026-H1', () => {
  for (const code of ['J1', 'J2', 'J3', 'J4', 'J5', 'J6', 'J9', 'J10']) {
    it(`${code}: ball ${expected.scores[code as keyof typeof expected.scores]}`, () => {
      const score = templateScore(findingsH1[code], settings).total;
      expect(score).toBe(expected.scores[code as keyof typeof expected.scores]);
    });

    it(`${code}: topilmalar aynan mos`, () => {
      const got = sortRows(findingsH1[code].map(toRow));
      const want = sortRows(fixtureH1.filter((f) => f.t === code).map(({ t, rule, sev, pen, where, got, exp }) => ({ t, rule, sev, pen, where, got, exp })));
      expect(got).toEqual(want);
    });
  }

  it('xabarlar qoida matni bilan mos (J2, J5, J6)', () => {
    for (const f of fixtureH1.filter((x) => ['J2', 'J5', 'J6'].includes(x.t))) {
      const hit = findingsH1[f.t].find((g) => g.ruleId === f.rule && g.where === f.where)!;
      expect(hit.message).toBe(f.msg);
    }
  });

  it('J3-R03 xabari davrlarni ko\'rsatadi', () => {
    const f = findingsH1.J3.find((x) => x.ruleId === 'J3-R03')!;
    expect(f.message).toContain('yarim yillik 1 < 2-chorak 2');
  });

  it('2-chorak J3: jami juftligi formula bilan mos emas (ma\'lumot, 0 ball)', () => {
    const q2 = validate({ current: inputFor('J3', '2026-Q2'), settings }).findings;
    const rows = q2.map(toRow).map((r) => ({ ...r, where: `Q2 ${r.where}`, rule: r.rule.endsWith('-G-CALC') ? 'COMPUTED' : r.rule }));
    const want = fixtureQ2.map(({ t, rule, sev, pen, where, got, exp }) => ({ t, rule, sev, pen, where, got, exp }));
    expect(sortRows(rows)).toEqual(sortRows(want));
  });

  it('umumiy vaznli ball formulasi: 92.6', () => {
    const parts = Object.entries(expected.scores).map(([code, score]) => ({ code, score }));
    expect(weightedScore(parts, settings)).toBe(expected.overall);
    expect(campaignScore(parts, { lateDays: 0, returnCount: 0 }, settings).total).toBe(92.6);
  });

  it('kechikish (kuniga 2, maks 20) va qaytarilganlik (5) jarimalari', () => {
    const parts = [{ code: 'J1', score: 100 }];
    expect(campaignScore(parts, { lateDays: 3 }, settings).total).toBe(94);
    expect(campaignScore(parts, { lateDays: 40 }, settings).total).toBe(80);
    expect(campaignScore(parts, { returnCount: 2 }, settings).total).toBe(90);
  });
});

describe('IR — ish reja ijrosi (fixture bu shaklni baholamagan)', () => {
  // expected-findings.json IR uchun 100 ball beradi, lekin IR qoidalari namunada haqiqiy holatlarni topadi:
  //   IR-R03: 20.2 "Qayta a'zolari" — reja 2600, fakt 11 663 (4,5 barobar);
  //   IR-R02: namunada "Dalil" ustuni yo'q — fakti bor har bir tadbir uchun ogohlantirish.
  it('haqiqiy topilmalar', () => {
    const f = findingsH1.IR;
    expect(f.filter((x) => x.ruleId === 'IR-R03').map((x) => x.where)).toEqual(['20.2']);
    expect(f.filter((x) => x.ruleId === 'IR-R01')).toEqual([]);
    expect(f.filter((x) => x.ruleId === 'IR-R02').length).toBeGreaterThan(15);
    expect(templateScore(f, settings).total).toBe(84);
  });

  it('asoslash qabul qilinsa ogohlantirish bali qaytariladi', () => {
    const f = findingsH1.IR;
    const r03 = f.find((x) => x.ruleId === 'IR-R03')!;
    const just = [{ id: 'j1', findingKey: r03.key, ruleId: r03.ruleId, text: 'Reja xato kiritilgan', author: 'akm', createdAt: '', status: 'accepted' as const }];
    expect(templateScore(f, settings, just).total).toBe(85);
  });
});

describe('dvigatel semantikasi', () => {
  const j1 = (): ReportTemplate => tpl('J1');

  it("Σ farqi topiladi va avtomatik tuzatish taklif qilinadi", () => {
    const values = structuredClone(inputFor('J1').values);
    values['3.3']['kitob.nusxada'] = 383693 - 54;
    const f = validate({ current: { template: j1(), values }, settings }).findings;
    const sum = f.find((x) => x.ruleId === 'J1-AUTO-SUM-3.3')!;
    expect(sum.where).toBe('3.3/kitob.nusxada');
    expect(sum.diff).toBe(-54);
    expect(sum.autoFix?.patches[0].value).toBe(383693);
  });

  it('"shundan" > umumiy — xato', () => {
    const values = structuredClone(inputFor('J1').values);
    values['1.s1']['kitob.nusxada'] = 500000;
    const f = validate({ current: { template: j1(), values }, settings }).findings;
    expect(f.some((x) => x.ruleId === 'J1-AUTO-SUB-1' && x.where === '1.s1/kitob.nusxada')).toBe(true);
  });

  it("bo'sh, 0 va NA farqlanadi", () => {
    const values = structuredClone(inputFor('J2').values);
    values['2']['yosh.y6_15'] = 'NA';
    let f = validate({ current: { template: tpl('J2'), values }, settings }).findings;
    expect(f.some((x) => x.ruleId === 'J2-R05')).toBe(false); // NA — qoida ishlamaydi
    values['2']['yosh.y6_15'] = null;
    f = validate({ current: { template: tpl('J2'), values }, settings }).findings;
    expect(f.some((x) => x.ruleId === 'J2-R05')).toBe(false); // bo'sh — qoida ishlamaydi
    values['2']['yosh.y6_15'] = 0;
    f = validate({ current: { template: tpl('J2'), values }, settings }).findings;
    expect(f.some((x) => x.ruleId === 'J2-R05')).toBe(false); // 0 ≤ 366
    expect(f.some((x) => x.ruleId === 'J2-AUTO-SUM-2')).toBe(true); // 0 ≠ 406 (2.1)
  });

  it('"28/17" oddiy katakka — bloklovchi xato', () => {
    const values = structuredClone(inputFor('J10').values);
    values.org['y2025.mahalliy.gazeta'] = '28/17';
    const f = validate({ current: { template: tpl('J10'), values }, settings }).findings;
    const b = f.filter((x) => x.severity === 'block');
    expect(b.map((x) => x.ruleId)).toEqual(['J10-R02']);
    expect(templateScore(f, settings).blockers).toBe(1);
    expect(templateScore(f, settings).total).toBe(100); // bloklovchi ball ayirmaydi
  });

  it('period_change: stock ±10%', () => {
    const cur = inputFor('J1');
    const prevValues = structuredClone(cur.values);
    prevValues['1']['kitob.nusxada'] = 459756 - 100000;
    const f = validate({ current: cur, previous: { template: j1(), values: prevValues }, settings }).findings;
    expect(f.find((x) => x.ruleId === 'J1-R05')?.severity).toBe('warning');
  });

  it("conditional_required: post bor, havola yo'q", () => {
    const values = structuredClone(inputFor('J5').values);
    values['2.3'] = { posts: 5, subs: 10 };
    const f = validate({ current: { template: tpl('J5'), values }, settings }).findings;
    expect(f.some((x) => x.ruleId === 'J5-R02' && x.where === '2.3/link')).toBe(true);
  });

  it('per-rule cap 15 va majburiy kataklar (1, maks 10)', () => {
    const t = structuredClone(tpl('J4'));
    t.columns[0].required = true; // kitob majburiy
    // bitta majburiy bo'lmagan katak — shakl bo'sh emas (bo'sh shakl 0 ball, alohida test)
    const f = validate({ current: { template: t, values: { '2': { gazeta: 1 } } }, settings }).findings;
    const s = templateScore(f, settings);
    expect(s.emptyRequired.count).toBeGreaterThan(10);
    expect(s.emptyRequired.penalty).toBe(10);
    expect(s.total).toBe(90);
  });

  it('inkremental: faqat ta\'sirlangan qoidalar qayta bajariladi va natija to\'liq tekshiruvga teng', () => {
    const cur = inputFor('J2');
    const v = new IncrementalValidator({ current: cur, settings });
    const values = structuredClone(cur.values);
    values['2']['yosh.y6_15'] = 300;
    values['2.1']['yosh.y6_15'] = 300;
    const { findings, rerun } = v.update(values);
    const full = validate({ current: { ...cur, values }, settings }).findings;
    expect(findings.map((f) => f.key).sort()).toEqual(full.map((f) => f.key).sort());
    expect(findings.some((f) => f.ruleId === 'J2-R05')).toBe(false);
    expect(rerun).toBeGreaterThan(0);
    expect(rerun).toBeLessThan(v.ruleCount);
  });

  it('tekshiruv tezligi: barcha shablonlar < 50 ms', () => {
    const t0 = performance.now();
    validateSet({ inputs: h1Inputs, subPeriods: { J3: [inputFor('J3', '2026-Q2')] }, settings });
    expect(performance.now() - t0).toBeLessThan(50);
  });
});

describe('J7 — moddiy-texnik baza (Buxoro 2025 9-oylik, 7-ilova)', () => {
  // Buxoro viloyat AKM bloki (1-qator va 4-qator — tizim hisoblaydi)
  const buxoro = {
    '1.1': { 'texnika.kompyuter': 57, 'texnika.printer': 15, 'texnika.skaner': 6, 'texnika.boshqa': 32, 'mebel.stol': 177, 'mebel.stul': 449, 'mebel.shkaf': 34, 'mebel.stelaj': 206, 'mebel.boshqa': 43, 'internet.mavjud': '+' },
    '2': { 'texnika.kompyuter': 37, 'texnika.printer': 10, 'texnika.skaner': 4, 'texnika.boshqa': 16, 'mebel.stol': 49, 'mebel.stul': 50, 'mebel.boshqa': 18 },
    '3': { 'texnika.kompyuter': 20, 'texnika.printer': 5, 'texnika.skaner': 2, 'texnika.boshqa': 16, 'mebel.stol': 128, 'mebel.stul': 399, 'mebel.stelaj': 206, 'mebel.boshqa': 25 },
    '4.1': { 'texnika.kompyuter': 57, 'texnika.printer': 13, 'texnika.skaner': 3, 'texnika.boshqa': 32, 'mebel.stol': 177, 'mebel.stul': 449, 'mebel.shkaf': 34, 'mebel.stelaj': 206, 'mebel.boshqa': 43 },
    '4.2': { 'texnika.printer': 2, 'texnika.skaner': 3 },
  };
  const run = (values: Record<string, Record<string, CellValue>>) => validate({ current: { template: tpl('J7'), values }, settings }).findings;

  it('real Buxoro qiymatlari — topilmasiz', () => {
    expect(run(buxoro).filter((x) => x.severity !== 'info')).toEqual([]);
  });

  it('yaroqli + yaroqsiz balansdagi jamiga teng bo\'lmasa — xato', () => {
    const f = run({ ...buxoro, '4.2': { 'texnika.printer': 5, 'texnika.skaner': 3 } });
    expect(f.some((x) => x.ruleId === 'J7-AUTO-EQ-4' && x.severity === 'error')).toBe(true);
  });

  it('xodimlar + foydalanuvchilar uchun ≠ jami — ogohlantirish', () => {
    const f = run({ ...buxoro, '3': { ...buxoro['3'], 'texnika.kompyuter': 25 } });
    expect(f.some((x) => x.ruleId === 'J7-R01' && x.severity === 'warning')).toBe(true);
  });

  it('kasr son — xato', () => {
    const f = run({ ...buxoro, '1.1': { ...buxoro['1.1'], 'texnika.kompyuter': 57.5 } });
    expect(f.some((x) => x.ruleId === 'J7-R02')).toBe(true);
  });
});
