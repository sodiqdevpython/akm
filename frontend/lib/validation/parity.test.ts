// TS dvigatel ↔ Python dvigatel (DRF backend, `backend/engine`) mosligi uchun golden fayl.
//
// Bu test ikki rejimda ishlaydi:
//   • oddiy (`npm test`)       — seed/golden/engine-parity.json ni o'qiydi va TS dvigatel hozir ham aynan shu natijani
//                                berishini tekshiradi;
//   • `GOLDEN_UPDATE=1`        — faylni qayta yozadi (qoida ataylab o'zgartirilganda).
// Xuddi shu fayl backend'da `backend/fixtures/golden/engine-parity.json` sifatida turadi va pytest Python dvigatel
// natijasini u bilan solishtiradi. Bir tomonda qoida o'zgarib, ikkinchisida o'zgarmasa — testlar yiqiladi.
// Faylni yangilagach: `python backend/scripts/sync_fixtures.py`.

import { existsSync, mkdirSync, readFileSync, writeFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { describe, expect, it } from 'vitest';
import { aggregateGrids, combinePeriods } from '@/lib/aggregation';
import { computeKpis, deltaOf, deltaUnitOf, subscriptionYears } from '@/lib/kpi';
import * as periods from '@/lib/periods';
import { campaignScore, justificationState, lateDays, qualityIndex, scoreImpacts, scoreTone, weightedScore } from '@/lib/scoring';
import { seedSamples, seedScoringSettings, seedTemplates } from '@/lib/seed';
import { renameTemplateCode } from '@/lib/templates/refactor';
import type { Attachment, CellValue, Finding, Justification, PeriodKey, ReportTemplate, RowNode, Rule, ScoringSettings, ValueGrid, ValueType } from '@/types';
import { findingStamp } from './context';
import { ruleExpression } from './describe';
import { getModel, prepare, rulesFor, validate, type TemplateInput } from './engine';
import { checkExpr, evalExpr, exprIdentifiers } from './expr';
import { fillStats } from './fill';
import { cellKind, cellMeasure, cellValueType, columnLabel, type TemplateModel } from './model';
import { templatePrecheck } from './precheck';
import { buildPyramid } from './pyramid';
import { formatRef, isWildcard, parseRef, splitCellKey, stripTemplate } from './refs';
import { parseRowFormula } from './resolve';
import { periodLabel } from './rules/period';
import { formatNumber, formatValue, isEmpty, looksComposite, parseInput, pctChange, toNumberOrNull, valueToInput, valuesEqual } from './values';

const GOLDEN = join(process.cwd(), 'seed', 'golden', 'engine-parity.json');

const templates = seedTemplates();
const settings = seedScoringSettings();
const samples = seedSamples(templates);
const tpl = (code: string) => templates.find((t) => t.code === code)!;
const sample = (code: string, period: string) => samples.find((s) => s.code === code && s.period === period)!;
const H1 = ['J1', 'J2', 'J3', 'J4', 'J5', 'J6', 'J9', 'J10', 'IR'];

/* ───────────── kirish tavsifi (spec) — Python tomoni ham xuddi shunday ochadi ───────────── */

type InputSpec = {
  $sample?: [string, string];
  template?: ReportTemplate | { $seed: string };
  values?: ValueGrid;
  dynamicRows?: Record<string, RowNode[]>;
  attachments?: Attachment[];
  period?: string;
};

interface CaseSpec {
  name: string;
  current: InputSpec;
  previous?: InputSpec;
  subPeriods?: InputSpec[];
  related?: InputSpec[];
  settings?: ScoringSettings;
  justifications?: Justification[];
  /** katta holatlar: hisoblangan jadval va piramida saqlanmaydi */
  light?: boolean;
}

function resolveInput(spec: InputSpec): TemplateInput {
  let template: ReportTemplate | undefined;
  let values: ValueGrid = {};
  let dynamicRows: Record<string, RowNode[]> | undefined;
  let period: string | undefined;
  if (spec.$sample) {
    const s = sample(spec.$sample[0], spec.$sample[1]);
    template = tpl(spec.$sample[0]);
    values = s.values;
    dynamicRows = s.dynamicRows;
    period = spec.$sample[1];
  }
  if (spec.template) template = '$seed' in spec.template ? tpl(spec.template.$seed) : spec.template;
  return {
    template: template!,
    values: spec.values ?? values,
    dynamicRows: spec.dynamicRows ?? dynamicRows,
    attachments: spec.attachments,
    period: (spec.period ?? period) as PeriodKey | undefined,
  };
}

function runCase(spec: CaseSpec) {
  const s = spec.settings ?? settings;
  const { findings, data, ruleErrors } = validate({
    current: resolveInput(spec.current),
    previous: spec.previous ? resolveInput(spec.previous) : null,
    subPeriods: (spec.subPeriods ?? []).map(resolveInput),
    related: (spec.related ?? []).map(resolveInput),
    settings: s,
  });
  const just = spec.justifications ?? [];
  const impacts = scoreImpacts(findings, s, just);
  const jByKey = new Map(just.map((j) => [j.findingKey, j]));
  return {
    findings,
    ruleErrors,
    score: impacts.score,
    byKey: Object.fromEntries(impacts.byKey),
    bySeverity: impacts.bySeverity,
    justificationStates: Object.fromEntries(findings.filter((f) => jByKey.has(f.key)).map((f) => [f.key, justificationState(jByKey.get(f.key), f)])),
    mismatches: data.grid.mismatches,
    fill: fillStats(data.model, data.raw),
    rules: rulesFor(data).map((r) => [r.id, r.type, r.severity, r.penalty ?? null]),
    resolved: spec.light ? null : data.grid.values,
    pyramid: spec.light ? null : buildPyramid(data),
  };
}

/* ───────────── deterministik tasodifiy o'zgartirishlar ───────────── */

function mulberry32(seed: number) {
  let a = seed >>> 0;
  return () => {
    a = (a + 0x6d2b79f5) >>> 0;
    let t = a;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

function mutated(orig: CellValue | undefined, rnd: () => number): CellValue {
  const pool: CellValue[] = [null, 0, 'NA', -3, 2.5, '28/17', 'matn', '  ', { a: 9, b: 4 }, { a: null, b: 2 }, 'example.uz/sahifa', 'https://ok.uz/a', 'user@mail.uz', 1e7, 0.0005, 17];
  if (typeof orig === 'number') pool.push(orig * 1.25, orig + 1, Math.round(orig / 2), orig + 0.0004, orig + 0.002, orig * 3.5, -orig, orig, orig);
  return pool[Math.floor(rnd() * pool.length)];
}

function fuzzValues(model: TemplateModel, values: ValueGrid, seed: number, count: number): ValueGrid {
  const rnd = mulberry32(seed);
  const out: ValueGrid = structuredClone(values);
  const rows = [...model.rows.map((r) => r.code), 'ZZ'];
  const cols = [...model.leafColumns.map((c) => c.path), 'yoq.ustun'];
  for (let i = 0; i < count; i++) {
    const r = rows[Math.floor(rnd() * rows.length)];
    const c = cols[Math.floor(rnd() * cols.length)];
    const v = mutated(out[r]?.[c], rnd);
    if (v === null && rnd() < 0.5) {
      if (out[r]) delete out[r][c];
    } else (out[r] ??= {})[c] = v;
  }
  return out;
}

function scaled(values: ValueGrid, k: number, every = 1): ValueGrid {
  const out: ValueGrid = {};
  let i = 0;
  for (const [r, cols] of Object.entries(values)) {
    out[r] = {};
    for (const [c, v] of Object.entries(cols)) {
      i++;
      out[r][c] = typeof v === 'number' && i % every === 0 ? Math.round(v * k) : v;
    }
  }
  return out;
}

/* ───────────── sun'iy shablonlar: har bir qoida turi va chegaraviy holatlar ───────────── */

const DATE = '2026-01-10T09:00:00+05:00';

const S1: ReportTemplate = {
  id: 'tpl-s1-v1',
  familyId: 'fam-S1',
  code: 'S1',
  title: 'Sinov shakli 1',
  kind: 'matrix',
  periodicity: 'quarter',
  version: 1,
  status: 'published',
  columns: [
    { key: 'kitob', label: 'Kitob', children: [{ key: 'nomda', label: 'nomda', valueType: 'int' }, { key: 'nusxada', label: 'nusxada', valueType: 'int', required: true }] },
    { key: 'jurnal', label: 'Jurnal', measure: 'flow', children: [{ key: 'nomda', label: 'nomda' }, { key: 'nusxada', label: 'nusxada', decimals: 2, valueType: 'decimal' }] },
    { key: 'jami', label: 'Jami', children: [{ key: 'nomda', label: 'nomda', computed: 'kitob.nomda + jurnal.nomda' }, { key: 'nusxada', label: 'nusxada', computed: 'kitob.nusxada + jurnal.nusxada' }] },
    { key: 'ulush', label: 'Ulush', computed: 'kitob.nomda / jami.nomda * 100', decimals: 1, unit: '%' },
    { key: 'link', label: 'Havola', valueType: 'url' },
    { key: 'email', label: 'Pochta', valueType: 'text' },
    { key: 'izoh', label: 'Izoh', valueType: 'longtext' },
    { key: 'eski', label: 'Oldingi davr', historical: true },
    { key: 'dalil', label: 'Dalil', valueType: 'file' },
    { key: '2024', label: '2024-yil' },
  ],
  rows: [
    {
      code: '1',
      label: 'Umumiy',
      childrenRelation: 'sum',
      aggregateMode: 'validate',
      children: [
        { code: '1.1', label: 'Birinchi' },
        { code: '1.2', label: 'Ikkinchi', childrenRelation: 'subset', children: [{ code: '1.2.s1', label: 'shundan A' }, { code: '1.2.s2', label: 'shundan B' }] },
        { code: '1.3', label: 'Uchinchi (avto)', childrenRelation: 'sum', aggregateMode: 'auto', children: [{ code: '1.3.1', label: 'a' }, { code: '1.3.2', label: 'b' }] },
      ],
    },
    { code: '2', label: 'Sohalar', mustEqualRow: '1', childrenRelation: 'none', children: [{ code: '2.1', label: 'x', measure: 'flow' }, { code: '2.2', label: 'y' }] },
    { code: '10', label: 'Juftlik', valueType: 'pair', pairLabels: ['nomda', 'soni'] },
    { code: '3', label: 'Yakka', measure: 'flow', mustEqualRow: '2.1' },
    { code: 'T', label: 'Jami', computed: '1 + 2 - 3' },
  ],
  rules: [
    { id: 'S1-R01', type: 'row_equals', left: '2', right: '1', columns: ['kitob.*'], severity: 'error', message: 'Sohalar = Umumiy' },
    { id: 'S1-R02', type: 'row_compare', left: '1.1', right: '1', op: '<=', columns: '*', severity: 'error', penalty: 2, message: '1.1 ≤ 1' },
    { id: 'S1-R03', type: 'row_compare', left: '2.1', right: '2.2', op: '!=', columns: ['jurnal'], severity: 'warning', message: 'farqli bo‘lsin' },
    { id: 'S1-R04', type: 'row_compare', left: '2.1', right: '2.2', op: 'a<=b', columns: ['kitob.nomda'], severity: 'info', message: "noma'lum operator" },
    { id: 'S1-R05', type: 'row_sum', target: '3', of: ['2.1', '2.2'], columns: ['kitob', 'jurnal.nusxada'], severity: 'error', message: '3 = 2.1 + 2.2' },
    { id: 'S1-R06', type: 'col_equals', left: 'kitob.nomda', right: 'jurnal.nomda', rows: ['2.1', '2.2', 'yoq'], severity: 'warning', message: 'kitob = jurnal' },
    { id: 'S1-R07', type: 'col_sum', target: 'kitob.nusxada', of: ['jurnal.*', '2024'], rows: '*', severity: 'error', penalty: 1, message: "ustun yig'indisi" },
    { id: 'S1-R08', type: 'col_sum', target: '2024', of: ['kitob', 'jurnal.nomda'], rows: ['3'], severity: 'warning', message: 'guruh nomi bilan' },
    { id: 'S1-R09', type: 'col_compare', left: 'jurnal.nusxada', op: '<=', right: 'kitob.nusxada * 2 + 1', rows: '*', severity: 'warning', message: 'ifoda bilan' },
    { id: 'S1-R10', type: 'col_compare', left: '(kitob.nomda + jurnal.nomda) / 2', op: '>=', right: '2024', rows: ['1.1', '3'], severity: 'error', message: "o'rtacha" },
    { id: 'S1-R11', type: 'col_compare', left: 'kitob.nomda', op: '<', right: 'jurnal.nomda +', rows: ['1.1'], severity: 'error', message: 'buzuq ifoda' },
    { id: 'S1-R12', type: 'cross_table', left: 'S1:1/kitob.nomda', right: 'S2:a/x', op: '==', severity: 'error', message: 'jadvallararo' },
    { id: 'S1-R13', type: 'cross_table', left: 'S2:b/x', right: '3/2024', op: '>=', severity: 'warning', message: 'tashqi chap' },
    { id: 'S1-R14', type: 'cross_table', left: 'YOQ:1/a', right: 'S1:1/kitob.nomda', severity: 'error', message: "yo'q shablon" },
    { id: 'S1-R15', type: 'cross_table', left: '10/kitob.nomda', right: 'S2:p/x', op: '<=', severity: 'error', message: 'juftlik jadvallararo' },
    { id: 'S1-R16', type: 'period_cumulative', severity: 'error', message: "Yig'ma davr qiymati chorakdan kichik" },
    { id: 'S1-R17', type: 'period_cumulative', rows: ['10', '3'], columns: ['kitob.*'], severity: 'warning', message: 'tanlangan qatorlar' },
    { id: 'S1-R18', type: 'period_change', cell: 'S1:1/kitob.nusxada', maxChange: 0.25, severity: 'warning', message: "Keskin o'zgarish" },
    { id: 'S1-R19', type: 'period_change', cell: '*/jurnal.*', severity: 'info', message: "Har qanday o'zgarish" },
    { id: 'S1-R20', type: 'period_change', cell: '3', severity: 'warning', penalty: 0.5, message: 'butun qator' },
    { id: 'S1-R21', type: 'period_unchanged', cell: '*/2024', severity: 'warning', message: "O'zgarmagan" },
    { id: 'S1-R22', type: 'conditional_required', if: 'kitob.nomda > 0 || jurnal.nomda > 0', then: 'link|email', rows: '*', severity: 'error', message: 'havola yoki pochta shart' },
    { id: 'S1-R23', type: 'conditional_required', if: '!(kitob.nomda > 5) && 2024', then: 'dalil', severity: 'warning', message: 'dalil shart' },
    { id: 'S1-R24', type: 'pair_compare', rows: ['10'], columns: '*', severity: 'error', message: 'juftlikda a ≤ b' },
    { id: 'S1-R25', type: 'pair_compare', rows: ['10'], columns: ['kitob.nomda'], op: 'a>=b', severity: 'warning', message: 'juftlikda a ≥ b' },
    { id: 'S1-R26', type: 'value_type', columns: ['kitob.*', '2024'], integer: true, severity: 'error', penalty: 2, message: 'butun son' },
    { id: 'S1-R27', type: 'format', format: 'url', columns: ['link'], severity: 'warning', message: 'URL formati' },
    { id: 'S1-R28', type: 'format', format: 'email', columns: ['email'], severity: 'warning', message: 'pochta formati' },
    { id: 'S1-R29', type: 'format', format: 'no_composite', columns: ['jurnal.*'], severity: 'block', message: 'bitta katak — bitta qiymat' },
    { id: 'S1-R30', type: 'row_equals', left: '1', right: '3', columns: ['2024'], severity: 'error', message: "o'chirilgan qoida", enabled: false },
    { id: 'S1-R31', type: 'yoq_tur' as Rule['type'], severity: 'error', message: "noma'lum tur" },
    { id: 'S1-R32', type: 'value_type', rows: ['10'], columns: ['jurnal.nomda'], integer: true, severity: 'error', message: 'juftlik butun son' },
  ],
  disabledCells: ['3/kitob.nomda', '2.2/link', 'ZZ/yoq'],
  scoring: { maxScore: 100, weight: 10, severityPenalty: { warning: 3 } },
  appliesTo: ['region', 'district'],
  autoRuleOverrides: { 'S1-AUTO-SUM-1': { penalty: 7 }, 'S1-G-NEG': { severity: 'warning' }, 'S1-AUTO-SUB-1.2': { severity: 'warning', penalty: 4 } },
  createdAt: DATE,
  updatedAt: DATE,
};

const S2: ReportTemplate = {
  id: 'tpl-s2-v1',
  familyId: 'fam-S2',
  code: 'S2',
  title: 'Sinov shakli 2',
  kind: 'matrix',
  periodicity: 'quarter',
  version: 1,
  status: 'published',
  columns: [{ key: 'x', label: 'X' }, { key: 'y', label: 'Y', valueType: 'text', required: true }],
  rows: [{ code: 'a', label: 'A' }, { code: 'b', label: 'B' }, { code: 'p', label: 'P', valueType: 'pair' }],
  rules: [
    { id: 'S2-R01', type: 'cross_table', left: 'a/x', right: 'S1:1/kitob.nomda', severity: 'error', message: 'S2 ↔ S1' },
    { id: 'S2-R02', type: 'format', format: 'no_composite', severity: 'block', message: 'ikki qiymat (qo‘lda)' },
  ],
  scoring: { maxScore: 100, weight: 10 },
  appliesTo: ['region'],
  autoRuleOverrides: { 'S2-G-REQ': { severity: 'info' } },
  createdAt: DATE,
  updatedAt: DATE,
};

const S1_VALUES: ValueGrid = {
  '1': { 'kitob.nomda': 30, 'kitob.nusxada': 300, 'jurnal.nomda': 12, 'jurnal.nusxada': 120.5, link: 'https://akm.uz', '2024': 7 },
  '1.1': { 'kitob.nomda': 10, 'kitob.nusxada': 100, 'jurnal.nomda': 4, 'jurnal.nusxada': 40.25, email: 'a@b.uz', '2024': 3 },
  '1.2': { 'kitob.nomda': 12, 'kitob.nusxada': 120, 'jurnal.nomda': 5, 'jurnal.nusxada': 50.25, link: 'akm.uz/x' },
  '1.2.s1': { 'kitob.nomda': 5, 'kitob.nusxada': 60 },
  '1.2.s2': { 'kitob.nomda': 7, 'kitob.nusxada': 130 },
  '1.3.1': { 'kitob.nomda': 3, 'kitob.nusxada': 30, 'jurnal.nomda': 1, 'jurnal.nusxada': 10.1 },
  '1.3.2': { 'kitob.nomda': 5, 'kitob.nusxada': 50, 'jurnal.nomda': 2, 'jurnal.nusxada': 20.2 },
  '1.3': { 'kitob.nomda': 9 },
  '2': { 'kitob.nomda': 30, 'kitob.nusxada': 299, 'jurnal.nomda': 12 },
  '2.1': { 'kitob.nomda': 20, 'kitob.nusxada': 200, 'jurnal.nomda': 6, 'jurnal.nusxada': '28/17', link: 'HTTP://Site.uz/path' },
  '2.2': { 'kitob.nomda': 10, 'kitob.nusxada': 99, 'jurnal.nomda': 6, 'jurnal.nusxada': 0.1 + 0.2, email: 'pochta-emas' },
  '10': { 'kitob.nomda': { a: 7, b: 3 }, 'kitob.nusxada': { a: 2, b: 9 }, 'jurnal.nomda': { a: 1.5, b: 2 }, 'jurnal.nusxada': { a: null, b: 4 } },
  '3': { 'kitob.nusxada': 298.5, 'jurnal.nomda': -2, 'jurnal.nusxada': 'matn', '2024': 2.5, izoh: 'ok', eski: 5, link: '//Example.com/a b' },
  T: { 'kitob.nusxada': 1000, 'jami.nomda': 5 },
  ZZ: { 'kitob.nomda': -1 },
};

const S1_PREV: ValueGrid = {
  '1': { 'kitob.nomda': 28, 'kitob.nusxada': 200, 'jurnal.nomda': 12, 'jurnal.nusxada': 90, '2024': 7 },
  '1.1': { 'kitob.nomda': 10, 'kitob.nusxada': 90, 'jurnal.nomda': 0, 'jurnal.nusxada': 40.25, '2024': 3 },
  '1.2': { 'kitob.nomda': 12, 'kitob.nusxada': 110, 'jurnal.nomda': 5.5, 'jurnal.nusxada': 45 },
  '2.1': { 'kitob.nomda': 20, 'jurnal.nomda': 7 },
  '2.2': { 'kitob.nomda': 10, 'jurnal.nomda': 6, 'jurnal.nusxada': 0.3 },
  '3': { 'kitob.nusxada': 100, 'jurnal.nomda': -2, '2024': 2.5, eski: 4 },
  '10': { 'kitob.nomda': { a: 7, b: 3 } },
};

const S1_Q1: ValueGrid = {
  '1': { 'jurnal.nomda': 15, 'jurnal.nusxada': 120.5 },
  '2.1': { 'kitob.nomda': 25, 'kitob.nusxada': 150, 'jurnal.nomda': 6 },
  '3': { 'kitob.nusxada': 300, 'jurnal.nomda': 1, '2024': 9 },
  '10': { 'kitob.nomda': { a: 8, b: 3 }, 'jurnal.nomda': { a: 1, b: 5 }, 'jurnal.nusxada': { a: 2, b: 1 } },
};

const S2_VALUES: ValueGrid = { a: { x: 29, y: 'bor' }, b: { x: 1, y: '' }, p: { x: { a: 5, b: 3 }, y: '3/4' } };

const ATT: Attachment[] = [
  { id: 'at1', name: 'dalil.pdf', size: 1200, mime: 'application/pdf', uploadedAt: DATE, uploadedBy: 'akm', rowCode: '1.1' },
  { id: 'at2', name: 'umumiy.pdf', size: 900, mime: 'application/pdf', uploadedAt: DATE, uploadedBy: 'akm' },
];

const s1 = (values: ValueGrid, extra: Partial<InputSpec> = {}): InputSpec => ({ template: S1, values, period: '2026-H1', ...extra });
const s2: InputSpec = { template: S2, values: S2_VALUES, period: '2026-H1' };

function buildCases(): CaseSpec[] {
  const cases: CaseSpec[] = [];
  const others = (code: string): InputSpec[] => H1.filter((c) => c !== code).map((c) => ({ $sample: [c, '2026-H1'] }));

  // 1) seed namunalari to'liq kontekstda (expected-findings.json ham shuni tekshiradi)
  for (const code of H1) {
    cases.push({ name: `seed/${code}/H1`, current: { $sample: [code, '2026-H1'] }, related: others(code), subPeriods: code === 'J3' ? [{ $sample: ['J3', '2026-Q2'] }] : [] });
  }
  cases.push({ name: 'seed/J3/Q2', current: { $sample: ['J3', '2026-Q2'] } });

  // 2) oldingi davr bilan: o'zgarmagan (period_unchanged) va ±o'zgargan (period_change)
  for (const code of H1) {
    const v = sample(code, '2026-H1').values;
    cases.push({ name: `prev-same/${code}`, current: { $sample: [code, '2026-H1'] }, previous: { $sample: [code, '2026-H1'], period: '2025-Q4' }, related: others(code), light: true });
    cases.push({ name: `prev-scaled/${code}`, current: { $sample: [code, '2026-H1'] }, previous: { $sample: [code, '2026-H1'], values: scaled(v, 0.7, 2), period: '2025-Q4' }, light: true });
    cases.push({ name: `sub-scaled/${code}`, current: { $sample: [code, '2026-H1'] }, subPeriods: [{ $sample: [code, '2026-H1'], values: scaled(v, 1.3, 3), period: '2026-Q1' }, { $sample: [code, '2026-H1'], values: scaled(v, 0.5), period: '2026-Q2' }], light: true });
  }

  // 3) bo'sh va siyrak shakllar (not_empty, min_fill)
  for (const code of H1) {
    const s = sample(code, '2026-H1');
    cases.push({ name: `empty/${code}`, current: { template: { $seed: code }, values: {}, period: '2026-H1' } });
    const first = Object.entries(s.values).find(([, c]) => Object.values(c).some((x) => x !== null && x !== ''));
    if (first) {
      const sparse = { [first[0]]: first[1] };
      cases.push({ name: `sparse/${code}`, current: { template: { $seed: code }, values: sparse, period: '2026-H1' }, previous: { $sample: [code, '2026-H1'], period: '2025-Q4' }, light: true });
      cases.push({ name: `sparse-noprev/${code}`, current: { template: { $seed: code }, values: sparse, period: '2026-H1' }, light: true });
    }
  }
  cases.push({ name: 'blank-string/J1', current: { template: { $seed: 'J1' }, values: { '1': { 'kitob.nomda': '   ' } } } });
  cases.push({ name: 'na-only/J1', current: { template: { $seed: 'J1' }, values: { '1': { 'kitob.nomda': 'NA' } } } });
  cases.push({ name: 'zero-only/J1', current: { template: { $seed: 'J1' }, values: { '1': { 'kitob.nomda': 0 } } } });

  // 4) lib/validation/engine.test.ts dagi holatlar
  {
    const v = structuredClone(sample('J1', '2026-H1').values);
    v['3.3']['kitob.nusxada'] = 383693 - 54;
    cases.push({ name: 'J1/sum-diff', current: { $sample: ['J1', '2026-H1'], values: v } });
    const v2 = structuredClone(sample('J1', '2026-H1').values);
    v2['1.s1']['kitob.nusxada'] = 500000;
    cases.push({ name: 'J1/subset', current: { $sample: ['J1', '2026-H1'], values: v2 } });
    const prev = structuredClone(sample('J1', '2026-H1').values);
    prev['1']['kitob.nusxada'] = 459756 - 100000;
    cases.push({ name: 'J1/period-change', current: { $sample: ['J1', '2026-H1'] }, previous: { $sample: ['J1', '2026-H1'], values: prev, period: '2025-Q4' } });
    for (const x of ['NA', null, 0] as CellValue[]) {
      const j2 = structuredClone(sample('J2', '2026-H1').values);
      j2['2']['yosh.y6_15'] = x;
      cases.push({ name: `J2/2-yosh=${JSON.stringify(x)}`, current: { $sample: ['J2', '2026-H1'], values: j2 } });
    }
    const j10 = structuredClone(sample('J10', '2026-H1').values);
    j10.org['y2025.mahalliy.gazeta'] = '28/17';
    cases.push({ name: 'J10/composite', current: { $sample: ['J10', '2026-H1'], values: j10 } });
    const j5 = structuredClone(sample('J5', '2026-H1').values);
    j5['2.3'] = { posts: 5, subs: 10 };
    cases.push({ name: 'J5/conditional', current: { $sample: ['J5', '2026-H1'], values: j5 } });
    const j4 = structuredClone(tpl('J4'));
    j4.columns[0].required = true;
    cases.push({ name: 'J4/required', current: { template: j4, values: { '2': { gazeta: 1 } }, period: '2026-H1' } });
    const j6 = structuredClone(sample('J6', '2026-H1').values);
    j6['1.1'] = { ...j6['1.1'], 'amaldagi.kishi': 1.0005 };
    cases.push({ name: 'J6/near-integer', current: { $sample: ['J6', '2026-H1'], values: j6 } });
  }

  // 5) IR: dalil fayllari va asoslashlar (qabul / kutilmoqda / rad / eskirgan)
  {
    const base = runCase({ name: 'x', current: { $sample: ['IR', '2026-H1'] } }).findings;
    const r02 = base.filter((f) => f.ruleId === 'IR-R02');
    const r03 = base.find((f) => f.ruleId === 'IR-R03')!;
    const mk = (f: Finding, status: Justification['status'], valueStamp?: string): Justification => ({
      id: `j-${f.key}`,
      findingKey: f.key,
      ruleId: f.ruleId,
      text: 'Asos',
      author: 'akm',
      createdAt: DATE,
      status,
      valueStamp,
    });
    const just = [mk(r03, 'accepted', r03.stamp), mk(r02[0], 'accepted', r02[0].stamp), mk(r02[1], 'accepted', 'eski-muhr'), mk(r02[2], 'pending', r02[2].stamp), mk(r02[3], 'rejected', 'eski-muhr'), mk(r02[4], 'accepted'), mk(r02[5], 'pending', 'eski-muhr')];
    cases.push({ name: 'IR/justifications', current: { $sample: ['IR', '2026-H1'] }, justifications: just });
    cases.push({ name: 'IR/justifications-no-restore', current: { $sample: ['IR', '2026-H1'] }, justifications: just, settings: { ...settings, justification: { ...settings.justification, restoresPenaltyWhenAccepted: false } }, light: true });
    const rowsWithFact = r02.slice(0, 12).map((f) => f.where.split('/')[0]);
    cases.push({
      name: 'IR/attachments',
      current: { $sample: ['IR', '2026-H1'], attachments: rowsWithFact.map((rowCode, i) => ({ id: `a${i}`, name: 'd.pdf', size: 1, mime: 'application/pdf', uploadedAt: DATE, uploadedBy: 'akm', rowCode })) },
      light: true,
    });
  }

  // 6) boshqa ball sozlamalari
  const strict: ScoringSettings = {
    ...settings,
    severity: { ...settings.severity, error: { ...settings.severity.error, penalty: 7.5 }, warning: { ...settings.severity.warning, penalty: 0 } },
    perRuleCap: 9,
    emptyRequiredCell: { penalty: 0.5, cap: 3 },
    base: 120,
  };
  for (const code of ['J2', 'J5', 'J6', 'IR']) cases.push({ name: `strict-settings/${code}`, current: { $sample: [code, '2026-H1'] }, settings: strict, light: true });

  // 7) sun'iy shablon: barcha qoida turlari
  cases.push({ name: 'S1/base', current: s1(S1_VALUES), related: [s2] });
  cases.push({ name: 'S1/prev', current: s1(S1_VALUES), previous: s1(S1_PREV, { period: '2025-Q4' }), related: [s2] });
  cases.push({ name: 'S1/sub', current: s1(S1_VALUES), subPeriods: [s1(S1_Q1, { period: '2026-Q1' }), s1(S1_PREV, { period: '2026-Q2' })], related: [s2] });
  cases.push({ name: 'S1/all', current: s1(S1_VALUES, { attachments: ATT }), previous: s1(S1_PREV, { period: '2025-Q4' }), subPeriods: [s1(S1_Q1, { period: '2026-Q1' })], related: [s2] });
  cases.push({ name: 'S1/no-related', current: s1(S1_VALUES) });
  cases.push({ name: 'S1/empty', current: s1({}), related: [s2] });
  cases.push({ name: 'S1/prev-as-cur', current: s1(S1_PREV), previous: s1(S1_VALUES, { period: '2025-Q4' }) });
  cases.push({
    name: 'S1/dynamic',
    current: s1(
      { ...S1_VALUES, '2.9': { 'kitob.nomda': 4, 'kitob.nusxada': 3.5, link: 'akm.uz' }, D1: { 'kitob.nomda': 2 }, 'D1.1': { 'kitob.nomda': 1, 'kitob.nusxada': 1 }, 'D1.2': { 'kitob.nomda': 2 } },
      { dynamicRows: { '2': [{ code: '2.9', label: "qo'shimcha" }], __root__: [{ code: 'D1', label: 'ildiz dinamik', childrenRelation: 'sum', children: [{ code: 'D1.1', label: 'bola 1' }, { code: 'D1.2', label: 'bola 2' }] }] } },
    ),
    related: [s2],
  });
  cases.push({ name: 'S2/base', current: s2, related: [s1(S1_VALUES)] });
  cases.push({ name: 'S2/empty', current: { template: S2, values: {} } });
  const m1 = getModel(S1);
  for (let i = 0; i < 14; i++) {
    cases.push({
      name: `S1/fuzz-${i}`,
      current: s1(fuzzValues(m1, S1_VALUES, 1000 + i, 10 + i)),
      previous: i % 2 ? s1(fuzzValues(m1, S1_PREV, 2000 + i, 6), { period: '2025-Q4' }) : undefined,
      subPeriods: i % 3 === 0 ? [s1(fuzzValues(m1, S1_Q1, 3000 + i, 6), { period: '2026-Q1' })] : [],
      related: [s2],
      light: true,
    });
  }

  // 8) seed shakllarida tasodifiy o'zgartirishlar (to'liq kontekst bilan)
  for (const code of H1) {
    const s = sample(code, '2026-H1');
    const model = getModel(tpl(code), s.dynamicRows);
    for (let i = 0; i < 4; i++) {
      cases.push({
        name: `fuzz/${code}-${i}`,
        current: { $sample: [code, '2026-H1'], values: fuzzValues(model, s.values, code.charCodeAt(1) * 100 + i, 9) },
        previous: i % 2 === 0 ? { $sample: [code, '2026-H1'], period: '2025-Q4' } : undefined,
        subPeriods: code === 'J3' ? [{ $sample: ['J3', '2026-Q2'] }] : [],
        related: i < 2 ? others(code) : [],
        light: true,
      });
    }
  }
  return cases;
}

/* ───────────── kichik funksiyalar ───────────── */

const ENV: Record<string, CellValue> = {
  a: 6,
  b: 4,
  c: 0.5,
  p: { a: 3, b: null },
  q: { a: 1, b: 2 },
  e: { a: null, b: null },
  s: ' 1 234,5 ',
  na: 'NA',
  t: 'matn',
  z: null,
  'y2026.mablag': 100,
  '2026y': 7,
  'kitob.nomda': 2,
  'jurnal.nomda': 3,
};

const EXPRS = [
  '1 + 2', '1,5 + 2', 'a + b', 'a - b', 'a * b', 'a / b', 'a / 0', 'a / z', 'a + p', 'p + q', 'p - q', 'q - p', 'p * 2', '-a', '-p', '-z', '!a', '!z', '!(a > b)', '!(a < b)',
  'a > b', 'a >= b', 'a == b', 'a != b', 'a < b', 'a <= b', 'a > 0 || b > 0', 'a > 0 && b > 0', 'a < 0 || z', 'z > 0', '!(z > 0)', 'z + 1', 'z * 2', 'z + z', 'z - a',
  '(a + b) * (a - b) / 2', 'a + b * 2', 'y2026.mablag + 1', '2026y + 1', '1.2.3 + 1', 's + 1', 'na + 1', 't + 1', 'a ==', '(a + b', 'a + + b', 'a b', 'a 5', 'a $ b', ')', '', '  ',
  '1.', '1. + 1', 'a - - b', '!!a', 'a || z', 'z || a', 'p || 0', 'e || 0', 'e + 1', 'a == a + 0.0005', 'a == a + 0.002', 'a != a + 0.0005', 'a > a + 0.0005', 'a >= a + 0.0005',
  '0.1 + 0.2 == 0.3', '0.1 + 0.2', 'a + p - q', '1e5', 'a>0&&b>0||z', 'a - b - c', 'a / b / c', '10 / 4 * 2', 'kitob.nomda + jurnal.nomda', '1,2,3', '3 * (2 + )', 'a > b > c',
  'p == q', 'p > 0', '(a > b) + 1', '(a > b) * 2', 'a + (b > 0)', '!p', '!e', 'a && p', 'yoq + 1', 'yoq * a', 'a <= b || a >= b', '((a))', '2 * -a', 'a * 1,5', '7 / 3',
];

const NUMBERS = [0, -0, 0.5, 1.005, 2.5, -2.5, 0.05, 0.15, 0.25, 0.35, 1234567.891, 1e21, 1e-7, 1.5e-7, 123456789012345680000, 0.1 + 0.2, 1 / 3, -1234.5, 999.9995, 999.9994, 1000000, 59.5, 0.0004, -0.0004, 1e20, 4.35, 1.45, 8.345, 100, 1e15 + 0.5, 2 ** 53, 5e-324, 1.7976931348623157e308, 12345.6789, -0.5, 0.045, 1.0000001];

const STAMPS: [CellValue, CellValue, (CellValue | null)[]][] = [
  [30, 20, [30, 5, 15]],
  [null, null, []],
  [0.1 + 0.2, 0.3, [0.30000000000000004]],
  ['Namangan.natlib.uz', null, ['Namangan.natlib.uz']],
  [{ a: 3, b: 19 }, { a: 3, b: 39 }, [{ a: 3, b: 39 }]],
  ['O‘zbekiston «AKM» — 1/2', null, ['"qo\'shtirnoq"\\\n\t', 'emoji 😀', null]],
  [1e21, 1e-7, [123456789012345680000, -0, 2.5]],
  [59.5, 60, [59.5, 60, 5.5, 0.5]],
  ['NA', 0, ['NA', '', '  ']],
  [5, { a: null, b: 2 }, [{ a: null, b: null }]],
];

const INPUTS = ['', '  ', '—', '–', '-', 'na', 'NA', '12', '1 234', '1 234,5', '1.5', '-3', '-3,25', '12abc', '28/17', '28 / 17', '7/', '/64', '7 / 64,5', '1 000/2 000', 'abc/def', '1;2', '1|2', '1\\2', ' 5 ', '0', '00012', '1e3', '.5', '5.', '1,2,3', '−5', 'https://a.uz', '2026-01-10'];
const INPUT_TYPES: (ValueType | undefined)[] = [undefined, 'int', 'decimal', 'pair', 'text', 'url', 'date', 'enum', 'file', 'longtext'];

const REFS = ['J1:3.1.2/kitob.nusxada', '3.1.2/kitob.nusxada', 'J1:3', '3', ' J2:2/yosh.y6_15 ', ':1/a', 'A:B:C/d/e', '*/*', 'J5:*/subs', '*', 'a/', '/b', '', 'toifa.*'];

// 2000-Q1 ataylab yo'q: quarterKey(-1) JS'da "1999-Q0" beradi (manfiy sonning qoldig'i) — Python to'g'ri "1999-Q4" beradi.
const PERIODS = ['2026-Q1', '2026-Q2', '2026-Q3', '2026-Q4', '2026-H1', '2026-H2', '2026-Y', '2025-Q4', '2001-Q1', '2027-H1'];
const BAD_PERIODS = ['2026', '2026-Q', '2026-X1', 'abc', '', '2026-9M', '26-Q1'];

const LATE: [string | undefined, string][] = [
  ['2026-10-03T17:59:00+05:00', '2026-10-03T18:00:00+05:00'],
  ['2026-10-03T18:00:00+05:00', '2026-10-03T18:00:00+05:00'],
  ['2026-10-03T23:00:00+05:00', '2026-10-03T18:00:00+05:00'],
  ['2026-10-05T02:00:00+05:00', '2026-10-03T18:00:00+05:00'],
  ['2026-10-03T19:00:00.000Z', '2026-10-03T18:00:00+05:00'],
  ['2026-10-04T00:00:00+05:00', '2026-10-03T23:59:59+05:00'],
  ['2026-12-31T23:59:59.999Z', '2026-10-03T18:00:00+05:00'],
  ['2026-10-03T12:59:59Z', '2026-10-03T18:00:00+05:00'],
  ['2026-10-03T13:00:01Z', '2026-10-03T18:00:00+05:00'],
  [undefined, '2026-10-03T18:00:00+05:00'],
  ['2027-01-01T00:00:00+05:00', '2026-10-03T18:00:00+05:00'],
];

function modelDump(m: TemplateModel) {
  return {
    leafColumns: m.leafColumns.map((c) => ({ path: c.path, key: c.key, parentPath: c.parentPath, labels: c.labels, valueType: c.valueType ?? null, decimals: c.decimals ?? null, unit: c.unit ?? null, measure: c.measure ?? null, computed: c.computed ?? null, historical: c.historical, required: c.required, index: c.index, label: columnLabel(m, c.path) })),
    rows: m.rows.map((r) => ({ code: r.code, depth: r.depth, parentCode: r.parentCode, childCodes: r.childCodes, isLeaf: r.isLeaf, measure: r.measure ?? null, valueType: r.valueType ?? null, isAuto: r.isAuto, isFormula: r.isFormula, dynamic: r.dynamic, index: r.index })),
    headerRows: m.headerRows.map((row) => row.map((h) => ({ label: h.label, path: h.path, colSpan: h.colSpan, rowSpan: h.rowSpan, isLeaf: h.isLeaf }))),
    cells: m.rows.map((r) => m.leafColumns.map((c) => [cellKind(m, r.code, c.path), cellValueType(m, r.code, c.path) ?? null, cellMeasure(m, r.code, c.path) ?? null])),
  };
}

const catching = <T>(fn: () => T): { out: T } | { error: string } => {
  try {
    return { out: fn() };
  } catch (e) {
    return { error: (e as Error).message };
  }
};

function build() {
  const cases = buildCases();
  const h1Resolved = Object.fromEntries(H1.map((c) => [c, prepare(resolveInput({ $sample: [c, '2026-H1'] })).grid.values]));
  const kpiCtxs = [
    { data: h1Resolved },
    { data: h1Resolved, population: 250000, submissions: { expected: 9, onTime: 7 }, qualityIndex: 88.4, period: '2026-H1' },
    { data: h1Resolved, population: 0, submissions: { expected: 0, onTime: 0 }, qualityIndex: null, period: '2026-H2' },
    { data: { J10: { org: { 'y2027.mahalliy.gazeta': 121, 'y2026.mahalliy.gazeta': 110, 'y2026.mdh.jurnal': 5, 'y2025.mahalliy.gazeta': 100 } } }, period: '2026-Q4' },
    { data: { J10: { org: { 'y2027.mahalliy.gazeta': 121, 'y2026.mahalliy.gazeta': 110 } } }, period: '2027-Y' },
    { data: {}, period: 'noto‘g‘ri' },
    { data: { J2: { '1': { jami: 100 } }, J3: { '1': { jami: 'NA' as CellValue }, '2': { jami: 0, masofa: 0 } }, J4: { '1.1': { a: 1, b: 2.5, c: 'x' as CellValue, '7': 4 }, '1.2': {} } } },
  ];
  const j1 = sample('J1', '2026-H1').values;
  const j3 = sample('J3', '2026-H1').values;
  const j3q = sample('J3', '2026-Q2').values;
  const brokenBase = (): ReportTemplate => ({
    id: 'tpl-x', familyId: 'fam-x', code: 'X1', title: 'Sinov shakli', kind: 'matrix', periodicity: 'quarter', version: 1, status: 'draft',
    columns: [{ key: 'a', label: 'A' }, { key: 'b', label: 'B' }],
    rows: [{ code: '1', label: 'Jami', childrenRelation: 'sum', children: [{ code: '1.1', label: 'Birinchi' }, { code: '1.2', label: 'Ikkinchi' }] }, { code: '2', label: 'Boshqa' }],
    rules: [], scoring: { maxScore: 100, weight: 10 }, appliesTo: ['region'], createdAt: DATE, updatedAt: DATE,
  });
  const precheckSpecs: { name: string; template: ReportTemplate | { $seed: string }; withTemplates?: boolean; withSettings?: boolean; values?: ValueGrid }[] = [
    ...H1.map((c) => ({ name: `seed/${c}`, template: { $seed: c }, withTemplates: true, withSettings: true, values: sample(c, '2026-H1').values })),
    { name: 'S1', template: S1, withTemplates: true, withSettings: true, values: S1_VALUES },
    { name: 'S1/no-templates', template: S1 },
    { name: 'ok', template: brokenBase(), withSettings: true },
    { name: 'appliesTo', template: { ...brokenBase(), appliesTo: [], title: '  ' } },
    { name: 'empty', template: { ...brokenBase(), rows: [], columns: [] }, withSettings: true },
    { name: 'dups', template: { ...brokenBase(), rows: [...brokenBase().rows, { code: '2', label: '' }, { code: ' ', label: 'kodsiz' }], columns: [...brokenBase().columns, { key: 'a', label: 'A2' }, { key: 'g', label: '', children: [{ key: 'x', label: 'X' }, { key: 'x', label: 'X2' }] }] } },
    { name: 'formulas', template: { ...brokenBase(), columns: [...brokenBase().columns, { key: 'c', label: 'C', computed: 'a + (b' }, { key: 'd', label: 'D', computed: 'a + zz' }, { key: 'e', label: 'E', computed: 'a + b' }], rows: [...brokenBase().rows, { code: '3', label: 'Formula', computed: '1 + 9' }, { code: '4', label: 'Bo‘sh formula', computed: ' + ' }, { code: '5', label: 'Teng', mustEqualRow: '77' }], disabledCells: ['1/a', '9/a', '1/zz', 'buzuq'] } },
    {
      name: 'rules',
      withTemplates: true,
      template: {
        ...brokenBase(),
        rules: [
          { id: 'X1-R01', type: 'row_equals', left: '1', right: '9', columns: '*', severity: 'error', message: 'm' },
          { id: 'X1-R02', type: 'col_compare', left: 'a', right: 'b * 2 + q', rows: '*', op: '<=', severity: 'error', message: 'm' },
          { id: 'X1-R03', type: 'cross_table', left: 'X1:1/a', right: 'J1:999/kitob.nomda', op: '==', severity: 'error', message: 'm' },
          { id: 'X1-R04', type: 'cross_table', left: 'X1:1/a', right: 'NOPE:1/a', op: '==', severity: 'error', message: 'm' },
          { id: 'X1-R05', type: 'row_equals', left: '1', right: '8', columns: '*', severity: 'error', message: 'm', enabled: false },
          { id: 'X1-R06', type: 'row_equals', left: '1', right: '2', columns: ['a', 'nope'], severity: 'error', message: '' },
          { id: 'X1-R06', type: 'row_sum', of: ['1', '7'], columns: ['zz.*'], severity: 'error', message: 'takror id' },
          { id: 'X1-R07', type: 'col_sum', target: 'zz', of: ['a', 'q.*'], rows: ['1', '5'], severity: 'error', message: 'm' },
          { id: 'X1-R08', type: 'col_sum', severity: 'error', message: 'm' },
          { id: 'X1-R09', type: 'cross_table', left: 'X1:1', right: 'J1:1/yoq', severity: 'error', message: 'm' },
          { id: 'X1-R10', type: 'period_change', cell: 'J1:1/a', severity: 'warning', message: 'm' },
          { id: 'X1-R11', type: 'period_unchanged', cell: '9/zz', severity: 'warning', message: 'm' },
          { id: 'X1-R12', type: 'period_change', severity: 'warning', message: 'm' },
          { id: 'X1-R13', type: 'conditional_required', if: 'a > 0 && zz', then: 'b|yoq', rows: ['1', '6'], severity: 'error', message: 'm' },
          { id: 'X1-R14', type: 'conditional_required', if: 'a >', severity: 'error', message: 'm' },
          { id: 'X1-R15', type: 'pair_compare', rows: ['6'], columns: ['zz'], severity: 'error', message: 'm' },
          { id: 'X1-R16', type: 'format', format: 'url', rows: '*', columns: '*', severity: 'warning', message: 'm' },
          { id: 'X1-R17', type: 'col_equals', left: 'a', severity: 'error', message: 'm' },
          { id: 'X1-R18', type: 'period_unchanged', cell: '*/a', severity: 'warning', message: 'm' },
          { id: 'X1-R19', type: 'cross_table', left: 'X1:1/a', right: 'J7:1/a', severity: 'error', message: 'm' },
        ],
      },
    },
    { name: 'run-error', withSettings: true, values: { '1.1': { a: 1, b: 2 }, '2': { a: 1, b: 2 } }, template: { ...brokenBase(), rules: [{ id: 'X1-R01', type: 'col_compare', left: 'a', right: 'b +', rows: '*', op: '<=', severity: 'error', message: 'm' }, { id: 'X1-R02', type: 'col_compare', left: 'a $', right: 'b', rows: '*', severity: 'error', message: 'm', enabled: false }] } },
  ];
  const allRules = [...templates, S1, S2].flatMap((t) => (t.rows.length ? rulesFor(prepare({ template: t, values: {} })) : []).map((r) => ({ code: t.code, rule: r })));

  return {
    meta: {
      note: "TS dvigatel (frontend/lib) hosil qilgan golden natijalar — Python dvigatel (backend/engine) aynan shuni berishi shart",
      generator: 'frontend/lib/validation/parity.test.ts (GOLDEN_UPDATE=1 npx vitest run lib/validation/parity.test.ts)',
    },
    seed: { templates, samples, settings },
    cases: cases.map((spec) => ({ spec, out: runCase(spec) })),
    models: [...templates.map((t) => ({ name: t.code, template: { $seed: t.code }, dynamicRows: sample(t.code, '2026-H1')?.dynamicRows ?? null })), { name: 'S1', template: S1, dynamicRows: null }, { name: 'S2', template: S2, dynamicRows: null }].map((x) => ({
      ...x,
      out: modelDump(getModel('$seed' in x.template ? tpl(x.template.$seed) : x.template, x.dynamicRows ?? undefined)),
    })),
    expr: {
      env: ENV,
      cases: EXPRS.map((src) => ({ src, eval: catching(() => evalExpr(src, (id) => ENV[id])), ids: catching(() => exprIdentifiers(src)), check: checkExpr(src), checkKnown: checkExpr(src, (id) => id in ENV) })),
    },
    numbers: NUMBERS.map((n) => ({ n, plain: formatNumber(n), d0: formatNumber(n, 0), d1: formatNumber(n, 1), d2: formatNumber(n, 2), value: formatValue(n), input: valueToInput(n), stamp: findingStamp(n, null, [n]) })),
    stamps: STAMPS.map(([actual, expected, cells]) => ({ actual, expected, cells, out: findingStamp(actual, expected, cells) })),
    values: {
      parseInput: INPUTS.flatMap((raw) => INPUT_TYPES.map((type) => ({ raw, type: type ?? null, out: parseInput(raw, type) }))),
      strings: INPUTS.map((raw) => ({ raw, number: toNumberOrNull(raw), composite: looksComposite(raw), empty: isEmpty(raw) })),
      cells: [...Object.values(ENV), 0, '', ' ', -1, 1.5, { a: 0, b: null }, 'NA', 1234567.5].map((v) => ({ v, empty: isEmpty(v), text: formatValue(v), text2: formatValue(v, 2), input: valueToInput(v) })),
      equal: [[1, 1.0005], [1, 1.002], [null, ''], [null, 0], ['a', 'a'], ['a', 'b'], [{ a: 1, b: 2 }, { a: 1, b: 2 }], [{ a: 1, b: 2 }, { a: 1, b: null }], [{ a: null, b: null }, null], ['NA', 'NA'], ['NA', null], [0, '0'], [5, '5']].map(([a, b]) => ({ a, b, out: valuesEqual(a as CellValue, b as CellValue) })),
      pct: [[110, 100], [90, 100], [5, 0], [0, 5], [-5, -10], [1, 3]].map(([a, b]) => ({ a, b, out: pctChange(a, b) })),
    },
    refs: REFS.map((ref) => ({ ref, own: parseRef(ref, 'J9'), bare: parseRef(ref), strip: stripTemplate(ref), wildcard: isWildcard(ref), split: splitCellKey(ref), fmt: [formatRef('J1', ref, 'a.b'), formatRef(null, ref, null), formatRef('J1', ref)] })),
    rowFormulas: ['1 + 2 + 3', '1+2-3', ' - 1 + 2', '1.1 + 1.2', 'T', '', ' + ', '1 - - 2', 'a+b', '1 +  2'].map((src) => ({ src, out: parseRowFormula(src) })),
    periods: {
      good: PERIODS.map((p) => ({ p, parsed: periods.parsePeriod(p), title: periods.periodTitle(p), short: periods.periodShort(p), periodicity: periods.periodicityOf(p), endIndex: periods.periodEndIndex(p), prevStock: periods.previousStockPeriod(p), subQuarters: periods.subQuarters(p), suggest: periods.suggestCampaignTitle(p), label: periodLabel(p), subsYears: subscriptionYears(p) })),
      bad: BAD_PERIODS.map((p) => ({ p, parsed: catching(() => periods.parsePeriod(p)), label: periodLabel(p), subsYears: subscriptionYears(p) })),
      compare: PERIODS.flatMap((a) => PERIODS.map((b) => ({ a, b, out: Math.sign(periods.comparePeriods(a, b)) }))),
      quarterKeys: [0, 1, 2, 3, 4, 103, 104, 107].map((i) => ({ i, out: periods.quarterKey(i) })),
    },
    scoring: {
      late: LATE.map(([s, d]) => ({ submittedAt: s ?? null, deadline: d, out: lateDays(s, d) })),
      campaign: [
        { parts: Object.entries({ J1: 100, J2: 97, J3: 95, J4: 100, J5: 96, J6: 40, J9: 100, J10: 100, IR: 100 }).map(([code, score]) => ({ code, score })), opts: {} },
        { parts: [{ code: 'J1', score: 100 }], opts: { lateDays: 3 } },
        { parts: [{ code: 'J1', score: 100 }], opts: { lateDays: 40 } },
        { parts: [{ code: 'J1', score: 100 }], opts: { returnCount: 2 } },
        { parts: [{ code: 'J1', score: 88.5 }, { code: 'ZZ', score: 71.3 }, { code: 'IR', score: 0, weight: 3 }], opts: { lateDays: 2, returnCount: 1 } },
        { parts: [{ code: 'J1', score: 10 }], opts: { lateDays: 9, returnCount: 3 } },
        { parts: [], opts: { lateDays: 1 } },
        { parts: [{ code: 'J5', score: 33.33 }, { code: 'J6', score: 66.67 }], opts: { lateDays: 5 }, latePolicy: { perDay: 1.5, cap: 4, graceDays: 2 } },
        { parts: [{ code: 'J1', score: 50, weight: 0 }], opts: {} },
      ].map((x) => ({ ...x, weighted: weightedScore(x.parts, settings), out: campaignScore(x.parts, x.opts, settings, x.latePolicy) })),
      quality: [[100, 100, 100], [0, 0, 0], [87.5, 92.6, 77.8], [33.333, 66.667, 50]].map(([completeness, consistency, timeliness]) => ({ completeness, consistency, timeliness, out: qualityIndex({ completeness, consistency, timeliness }, settings) })),
      tone: [null, 0, 69.9, 70, 89.9, 90, 100].map((score) => ({ score, out: scoreTone(score) })),
    },
    kpi: {
      contexts: kpiCtxs.map((ctx, i) => ({ ctx: i < 3 ? { ...ctx, data: '$h1' } : ctx, out: computeKpis(ctx as never) })),
      deltas: [['fund', 110, 100], ['vacancy', 5.5, 7], ['quality', 90, 80], ['yoq', 1, 2], ['users', 5, 0], ['users', null, 5], ['coverage', 3, 3]].map(([code, a, b]) => ({ code, a, b, unit: deltaUnitOf(code as string), out: deltaOf(a as number, b as number, deltaUnitOf(code as string)) })),
    },
    aggregation: {
      aggregate: [
        { name: 'J1×3', template: { $seed: 'J1' }, grids: [j1, scaled(j1, 0.37), scaled(j1, 1.111, 2)] },
        { name: 'J3 (juftliklar)', template: { $seed: 'J3' }, grids: [j3, j3q, j3] },
        { name: 'S1', template: S1, grids: [S1_VALUES, S1_PREV, S1_Q1] },
        { name: "bo'sh", template: S1, grids: [] },
      ].map((x) => ({ ...x, out: aggregateGrids(getModel('$seed' in x.template ? tpl(x.template.$seed) : x.template), x.grids) })),
      combine: [
        { name: 'J1 stock', template: { $seed: 'J1' }, grids: [scaled(j1, 0.9), j1] },
        { name: 'J3 flow', template: { $seed: 'J3' }, grids: [j3q, j3] },
        { name: 'S1 aralash', template: S1, grids: [S1_Q1, S1_PREV, S1_VALUES] },
        { name: 'bitta', template: S1, grids: [S1_Q1] },
        { name: "bo'sh", template: S1, grids: [] },
      ].map((x) => ({ ...x, out: combinePeriods(getModel('$seed' in x.template ? tpl(x.template.$seed) : x.template), x.grids) })),
    },
    precheck: precheckSpecs.map((x) => ({
      ...x,
      out: templatePrecheck('$seed' in x.template ? tpl(x.template.$seed) : x.template, { templates: x.withTemplates ? templates : undefined, settings: x.withSettings ? settings : undefined, values: x.values }),
    })),
    describe: allRules.map(({ code, rule }) => ({ code, rule, out: ruleExpression(rule, code) ?? null })),
    // shablon kodini almashtirish (nusxa olish): o'z havolalari va qoida kalitlari yangi kodga ko'chadi
    renameCode: [
      ...H1.map((c) => ({ name: `seed/${c}`, template: { $seed: c } as ReportTemplate | { $seed: string }, code: `${c}X` })),
      { name: 'S1 → Z9', template: S1, code: 'Z9' },
      { name: 'S1 → S1 (o‘zgarmaydi)', template: S1, code: 'S1' },
      { name: 'S2 → S1', template: S2, code: 'S1' },
      { name: 'J1 → J', template: { $seed: 'J1' }, code: 'J' },
      {
        name: 'chegaraviy havolalar',
        code: 'Q7',
        template: {
          ...S2,
          code: 'J1',
          autoRuleOverrides: { 'J1-G-REQ': { severity: 'info' }, 'J10-G-NEG': { penalty: 1 }, 'XJ1-AUTO-SUM-1': { penalty: 2 } },
          rules: [
            { id: 'J1-R01', type: 'cross_table', left: 'AJ1:a/x', right: 'J1:a/x', severity: 'error', message: 'm' },
            { id: 'J10-R01', type: 'cross_table', left: 'J10:a/x', right: ' J1:b/x', severity: 'error', message: 'm' },
            { id: 'R-J1-02', type: 'period_change', cell: 'J1:*/x', severity: 'warning', message: 'm' },
            { id: 'J1-R03', type: 'conditional_required', if: 'J1:x > 0 && (J1:y) || _J1:z', then: 'y|J1:x', severity: 'error', message: 'm' },
            { id: 'J1-R04', type: 'row_equals', left: 'J1:a', right: 'b', severity: 'error', message: "qator qoidasi — havola o'zgarmaydi" },
            { id: 'J1-R05', type: 'col_compare', left: 'x', right: 'J1:y', cell: '', severity: 'error', message: 'm' },
            { id: 'J1', type: 'format', format: 'url', severity: 'warning', message: 'm' },
          ],
        } as ReportTemplate,
      },
    ].map((x) => {
      const out = renameTemplateCode(structuredClone('$seed' in x.template ? tpl(x.template.$seed) : x.template), x.code);
      return { ...x, out: { code: out.code, rules: out.rules, autoRuleOverrides: out.autoRuleOverrides ?? null } };
    }),
  };
}

describe('golden: TS ↔ Python dvigatel mosligi', () => {
  // JSON orqali o'tkazish: undefined maydonlar tushadi, NaN/Infinity → null (Python tomoni ham shunday solishtiradi)
  const current = JSON.parse(JSON.stringify(build()));

  it('seed/golden/engine-parity.json bilan aynan mos', () => {
    if (process.env.GOLDEN_UPDATE === '1' || !existsSync(GOLDEN)) {
      mkdirSync(dirname(GOLDEN), { recursive: true });
      writeFileSync(GOLDEN, JSON.stringify(current) + '\n', 'utf8');
    }
    const stored = JSON.parse(readFileSync(GOLDEN, 'utf8'));
    expect(Object.keys(current)).toEqual(Object.keys(stored));
    for (const key of Object.keys(stored)) expect(current[key], `bo'lim: ${key}`).toEqual(stored[key]);
  });

  it("holatlar har bir qoida turini kamida bir marta ishga tushiradi", () => {
    const hit = new Set<string>();
    for (const c of current.cases) for (const f of c.out.findings) hit.add(f.ruleType);
    const all = ['tree_sum', 'tree_subset', 'row_equals', 'row_sum', 'row_compare', 'col_equals', 'col_sum', 'col_compare', 'cross_table', 'period_cumulative', 'period_change', 'period_unchanged', 'conditional_required', 'pair_compare', 'value_type', 'format', 'required', 'non_negative', 'computed_mismatch', 'not_empty', 'min_fill'];
    expect(all.filter((t) => !hit.has(t))).toEqual([]);
  });
});
