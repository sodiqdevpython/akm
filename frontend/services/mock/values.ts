// Mock hisobot qiymatlari generatori.
//
// Asos — seed'dagi Nodirabegim AKM real qiymatlari. Boshqa tashkilotlar uchun masshtab:
//   viloyat AKM ×0.6–1.4, tuman AKM ×0.05–0.25.
// Har bir chorak alohida "holat" sifatida yaratiladi:
//   stock (holatiga) — o'sish trendi bilan; flow (davr ichida) — chorak ulushi bilan.
// Yig'ma davr (H1, Y): flow = choraklar yig'indisi, stock = oxirgi chorak.
// Barcha chiziqli cheklovlar (Σ, "teng bo'lishi kerak") har chorakda bajariladi,
// shuning uchun yig'indida ham saqlanadi. Keyin tanlangan hisobotlarga real turdagi xatolar kiritiladi.

import type { Attachment, CellValue, Measure, PeriodKey, ReportTemplate, RowNode, ValueGrid } from '@/types';
import { getModel } from '@/lib/validation/engine';
import { cellMeasure, type TemplateModel } from '@/lib/validation/model';
import { isNumericType, isPair, num } from '@/lib/validation/values';
import { SAMPLE_ORG_KEY, seedSamples, type SampleSubmission } from '@/lib/seed';
import { allocate, between, intBetween, rngFor, shuffle } from './rng';

export interface GenOrg {
  id: string;
  key: string; // 'nodirabegim' — seed namunasi
  level: 'region' | 'district';
  factor: number;
  social: {
    website?: string;
    facebook?: string;
    instagram?: string;
    x?: string;
    telegramChannel?: string;
    telegramGroup?: string;
    whatsapp?: string;
    youtube?: string;
  };
}

export type ErrorKind =
  | 'sum_diff'
  | 'subset_over'
  | 'new_gt_total'
  | 'cumulative'
  | 'url'
  | 'missing_link'
  | 'rate_as_people'
  | 'cross_mismatch'
  | 'pages_lt_items'
  | 'composite'
  | 'no_evidence'
  | 'plan_overrun';

export const ERROR_KINDS_BY_TEMPLATE: Record<string, ErrorKind[]> = {
  J1: ['sum_diff', 'subset_over'],
  J2: ['new_gt_total', 'sum_diff'],
  J3: ['cumulative', 'sum_diff'],
  J4: ['pages_lt_items'],
  J5: ['url', 'missing_link'],
  J6: ['rate_as_people'],
  J9: ['cross_mismatch'],
  J10: ['composite'],
  IR: ['no_evidence', 'plan_overrun'],
};

export const ERROR_LABELS: Record<ErrorKind, string> = {
  sum_diff: 'Σ farqi',
  subset_over: '"shundan" > umumiy',
  new_gt_total: "yangi a'zolar > umumiy",
  cumulative: "yig'ma < chorak",
  url: 'havola formati',
  missing_link: "havola yo'q",
  rate_as_people: "kishi o'rniga stavka",
  cross_mismatch: 'jadvallararo farq',
  pages_lt_items: 'sahifa < nashr',
  composite: '"28/17" bitta katakda',
  no_evidence: "dalil yo'q",
  plan_overrun: 'fakt > 3×reja',
};

/* ───────────────────────── davrlar ───────────────────────── */

export function quartersOf(period: PeriodKey): { year: number; q: number }[] {
  const m = /^(\d{4})-(Q|H|Y)(\d)?$/.exec(period)!;
  const year = Number(m[1]);
  if (m[2] === 'Q') return [{ year, q: Number(m[3]) }];
  if (m[2] === 'H') return m[3] === '1' ? [1, 2].map((q) => ({ year, q })) : [3, 4].map((q) => ({ year, q }));
  return [1, 2, 3, 4].map((q) => ({ year, q }));
}

const FLOW_SHARE: Record<number, number> = { 1: 0.45, 2: 0.55, 3: 0.47, 4: 0.53 };
const growth = (year: number, q: number) => 1 - 0.012 * (5 - ((year - 2025) * 4 + (q - 1)));

const TEMPLATE_DEFAULT_MEASURE: Record<string, Measure> = {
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

function measureOf(model: TemplateModel, row: string, col: string): Measure {
  return cellMeasure(model, row, col) ?? TEMPLATE_DEFAULT_MEASURE[model.code] ?? 'stock';
}

/* ───────────────────────── yordamchilar ───────────────────────── */

let SAMPLES: SampleSubmission[] | null = null;
function samples(): SampleSubmission[] {
  if (!SAMPLES) SAMPLES = seedSamples();
  return SAMPLES;
}
export function sampleFor(code: string, period: PeriodKey): SampleSubmission | undefined {
  return samples().find((s) => s.code === code && s.period === period);
}
function baseGrid(code: string): ValueGrid {
  return sampleFor(code, '2026-H1')?.values ?? {};
}

const g = (grid: ValueGrid, r: string, c: string): CellValue => grid[r]?.[c] ?? null;
const n0 = (v: CellValue) => num(v) ?? 0;
function set(grid: ValueGrid, r: string, c: string, v: CellValue) {
  (grid[r] ??= {})[c] = v;
}

function numericCols(model: TemplateModel) {
  return model.leafColumns.filter((c) => !c.computed && isNumericType(c.valueType) && !c.historical);
}

function roundTo(v: number, decimals = 0) {
  const p = 10 ** decimals;
  return Math.round(v * p) / p;
}

/** Σ-qatorlarni (validate) pastdan yuqoriga qayta hisoblaydi */
function recomputeSums(model: TemplateModel, grid: ValueGrid, cols = numericCols(model)) {
  for (let i = model.rows.length - 1; i >= 0; i--) {
    const r = model.rows[i];
    if (!r.childCodes.length || r.isAuto) continue;
    if ((r.node.childrenRelation ?? 'none') !== 'sum') continue;
    for (const c of cols) {
      let any = false;
      let s = 0;
      for (const cc of r.childCodes) {
        const v = num(g(grid, cc, c.path));
        if (v !== null) {
          any = true;
          s += v;
        }
      }
      if (any) set(grid, r.code, c.path, roundTo(s, c.decimals ?? 0));
    }
  }
}

function clampSubsets(model: TemplateModel, grid: ValueGrid) {
  for (const r of model.rows) {
    if (r.node.childrenRelation !== 'subset') continue;
    for (const c of numericCols(model)) {
      const p = num(g(grid, r.code, c.path));
      if (p === null) continue;
      for (const cc of r.childCodes) {
        const v = num(g(grid, cc, c.path));
        if (v !== null && v > p) set(grid, cc, c.path, Math.floor(p * 0.8));
      }
    }
  }
}

/** Seed qiymatini masshtablaydi (har bir katak uchun barqaror individual koeffitsient bilan) */
function scaleBase(model: TemplateModel, base: ValueGrid, org: GenOrg, year: number, q: number, rows?: Set<string>): ValueGrid {
  const out: ValueGrid = {};
  const spread = org.key === SAMPLE_ORG_KEY ? 0.02 : 0.2;
  for (const [row, cols] of Object.entries(base)) {
    if (rows && !rows.has(row)) continue;
    const r = model.rowByCode.get(row);
    if (!r || r.isAuto || r.isFormula) continue;
    for (const [col, v] of Object.entries(cols)) {
      const c = model.columnByPath.get(col);
      if (!c || c.computed) continue;
      if (!isNumericType(c.valueType)) continue;
      const cellK = rngFor(org.id, model.code, row, col)();
      const noise = rngFor(org.id, model.code, row, col, year, q)();
      const m = measureOf(model, row, col);
      const k =
        org.factor *
        (1 - spread + 2 * spread * cellK) *
        (m === 'flow' ? FLOW_SHARE[q] * (0.9 + 0.2 * noise) : growth(year, q) * (0.995 + 0.01 * noise));
      const dec = c.decimals ?? 0;
      if (v === 'NA') {
        set(out, row, col, 'NA');
      } else if (isPair(v)) {
        const a = v.a === null ? null : roundTo(v.a * k, 0);
        const b = v.b === null ? null : Math.max(roundTo(v.b * k, 0), a ?? 0);
        set(out, row, col, { a, b });
      } else if (typeof v === 'number') {
        set(out, row, col, roundTo(v * k, dec));
      }
    }
  }
  return out;
}

/* ───────────────────────── shablonlar bo'yicha ───────────────────────── */

type QuarterGen = (t: ReportTemplate, model: TemplateModel, org: GenOrg, year: number, q: number) => ValueGrid;

const genJ1: QuarterGen = (t, model, org, year, q) => {
  const base = baseGrid('J1');
  const grid = scaleBase(model, base, org, year, q);
  const cols = numericCols(model);
  recomputeSums(model, grid);
  // "Fan sohalari" = "Umumiy fond"
  for (const c of cols) {
    const v = g(grid, '2', c.path);
    if (v !== null) set(grid, '1', c.path, v);
  }
  // "Tillar bo'yicha" — umumiy fondni tillar ulushi bo'yicha taqsimlash
  const leaves = ['3.1.1', '3.1.2', '3.2', '3.3.1', '3.3.2', '3.3.3'];
  for (const c of cols) {
    const total = num(g(grid, '1', c.path));
    if (total === null) continue;
    const weights = leaves.map((l) => n0(g(base, l, c.path)));
    const parts = allocate(total, weights);
    leaves.forEach((l, i) => set(grid, l, c.path, parts[i] || weights[i] ? parts[i] : null));
  }
  recomputeSums(model, grid);
  clampSubsets(model, grid);
  return grid;
};

const genJ2: QuarterGen = (t, model, org, year, q) => {
  const base = baseGrid('J2');
  const Y = model.leafColumns.filter((c) => c.path.startsWith('yosh.') && !c.computed).map((c) => c.path);
  const T = model.leafColumns.filter((c) => c.path.startsWith('toifa.')).map((c) => c.path);
  const grid = scaleBase(model, base, org, year, q, new Set(['1.2', '1.3', '1.4', '2.1', '2.3', '2.4', '1.1.1']));
  const finishRow = (r: string, weightsFrom: string, caps?: Record<string, number>) => {
    const yv = Y.map((c) => num(g(grid, r, c)));
    if (yv.every((v) => v === null)) {
      if (g(base, r, 'jami') !== null) set(grid, r, 'jami', 0);
      return;
    }
    const total = yv.reduce<number>((s, v) => s + (v ?? 0), 0);
    set(grid, r, 'jami', total);
    const parts = allocate(
      total,
      T.map((c) => n0(g(base, weightsFrom, c))),
      caps ? T.map((c) => caps[c] ?? Infinity) : undefined,
    );
    T.forEach((c, i) => set(grid, r, c, parts[i]));
  };
  for (const r of ['1.2', '1.3', '1.4']) finishRow(r, r);
  for (const c of [...Y, ...T, 'jami']) {
    const s = ['1.2', '1.3', '1.4'].reduce<number | null>((acc, r) => {
      const v = num(g(grid, r, c));
      return v === null ? acc : (acc ?? 0) + v;
    }, null);
    set(grid, '1', c, s);
    set(grid, '1.1', c, s);
  }
  // jins: erkaklar ulushi ustun bo'yicha, ayollar — qoldiq
  for (const c of Y) {
    const total = n0(g(grid, '1', c));
    const share = n0(g(base, '1.1.1', c)) / Math.max(1, n0(g(base, '1', c))) || 0.47;
    set(grid, '1.1.1', c, Math.round(total * share));
  }
  const menTotal = Y.reduce((s, c) => s + n0(g(grid, '1.1.1', c)), 0);
  set(grid, '1.1.1', 'jami', menTotal);
  const menT = allocate(
    menTotal,
    T.map((c) => n0(g(grid, '1', c))),
    T.map((c) => n0(g(grid, '1', c))),
  );
  T.forEach((c, i) => set(grid, '1.1.1', c, menT[i]));
  for (const c of [...Y, ...T, 'jami']) set(grid, '1.1.2', c, n0(g(grid, '1', c)) - n0(g(grid, '1.1.1', c)));
  // yangi a'zolar: har bir yosh guruhida umumiy sonning 30% idan oshmaydi
  for (const c of Y) {
    const v = num(g(grid, '2.1', c));
    const cap = Math.floor(n0(g(grid, '1', c)) * 0.3);
    if (v !== null && v > cap) set(grid, '2.1', c, cap);
  }
  const caps = Object.fromEntries(T.map((c) => [c, Math.floor(n0(g(grid, '1', c)) * 0.35)]));
  finishRow('2.1', '2.1', caps);
  finishRow('2.3', '2.3');
  for (const c of [...Y, ...T, 'jami']) {
    const s = ['2.1', '2.2', '2.3'].reduce<number | null>((acc, r) => {
      const v = num(g(grid, r, c));
      return v === null ? acc : (acc ?? 0) + v;
    }, null);
    if (s !== null) set(grid, '2', c, s);
  }
  return grid;
};

const genJ3: QuarterGen = (t, model, org, year, q) => {
  const grid = scaleBase(model, baseGrid('J3'), org, year, q);
  recomputeSums(model, grid);
  clampSubsets(model, grid);
  for (const c of ['anana', 'kochma', 'masofa']) {
    const ex = num(g(grid, '4', c));
    const part = num(g(grid, '4.1', c));
    if (ex !== null && part !== null && part < ex) set(grid, '4.1', c, ex * 12);
  }
  return grid;
};

const genJ4: QuarterGen = (t, model, org, year, q) => {
  const grid = scaleBase(model, baseGrid('J4'), org, year, q);
  for (const c of ['kitob', 'gazeta', 'jurnal', 'boshqa']) {
    const items = num(g(grid, '1.1', c));
    const pages = num(g(grid, '1.2', c));
    if (items !== null && (pages === null || pages < items)) set(grid, '1.2', c, items * 40);
  }
  clampSubsets(model, grid);
  return grid;
};

const J5_ROWS: { row: string; key: keyof GenOrg['social']; base: [number, number] }[] = [
  { row: '1', key: 'website', base: [270, 2875] },
  { row: '2.1', key: 'facebook', base: [226, 3295] },
  { row: '2.2', key: 'instagram', base: [226, 1135] },
  { row: '2.3', key: 'x', base: [40, 180] },
  { row: '3.1.1', key: 'telegramChannel', base: [545, 7550] },
  { row: '3.1.2', key: 'telegramGroup', base: [120, 640] },
  { row: '3.2', key: 'whatsapp', base: [60, 300] },
  { row: '4', key: 'youtube', base: [40, 45] },
];

const genJ5: QuarterGen = (t, model, org, year, q) => {
  const grid: ValueGrid = {};
  for (const { row, key, base } of J5_ROWS) {
    const link = org.social[key];
    if (!link) continue;
    const k = org.factor * (0.7 + 0.6 * rngFor(org.id, 'J5', row)());
    const noise = rngFor(org.id, 'J5', row, year, q)();
    grid[row] = {
      link,
      posts: Math.round(base[0] * k * FLOW_SHARE[q] * (0.9 + 0.2 * noise)),
      subs: Math.max(5, Math.round(base[1] * k * growth(year, q) * (0.97 + 0.06 * noise))),
    };
  }
  return grid;
};

/** J6 — noldan: shtat, band stavka, vakant, kishi soni va uning jins/ma'lumot/yosh bo'yicha taqsimoti */
const J6_LEAVES: { row: string; base: number }[] = [
  { row: '1.1', base: 1 },
  { row: '1.2', base: 2 },
  { row: '1.3', base: 1 },
  { row: '1.4', base: 1 },
  { row: '1.5', base: 0.5 },
  { row: '1.6', base: 1 },
  { row: '2.1', base: 7 },
  { row: '2.2', base: 7 },
  { row: '2.3', base: 7 },
  { row: '2.4', base: 4 },
  { row: '2.5', base: 15 },
  { row: '3', base: 17 },
];

const genJ6: QuarterGen = (t, model, org, year) => {
  const grid: ValueGrid = {};
  const scale = org.level === 'region' ? org.factor : Math.max(0.12, org.factor * 1.6);
  for (const { row, base } of J6_LEAVES) {
    const rng = rngFor(org.id, 'J6', row, year);
    const isHead = row === '1.1';
    let shtat = isHead ? 1 : Math.round(base * scale * (0.8 + 0.4 * rng()) * 2) / 2;
    if (row.startsWith('1.') && !isHead) shtat = Math.min(shtat, base);
    if (shtat <= 0) {
      if (rng() < 0.5) grid[row] = { shtat: 0, 'amaldagi.kishi': 0, 'amaldagi.stavka': 0, vakant: 0 };
      continue;
    }
    const vakant = rng() < 0.25 ? Math.min(shtat, rng() < 0.5 ? 0.5 : 1) : 0;
    const stavka = shtat - vakant;
    const kishi = Math.max(stavka > 0 ? 1 : 0, Math.round(stavka));
    const erkak = Math.round(kishi * between(rng, 0.05, row === '3' ? 0.6 : 0.25));
    const edu = allocate(kishi, row === '3' ? [0, 0, 1, 5, 6] : [3, 5, 2, 1, 0.2]);
    const age = allocate(kishi, [2, 5, 2, 1].map((w) => w * between(rng, 0.6, 1.4)));
    const prof = Math.floor(kishi * between(rng, 0, 0.4));
    const sem = Math.floor(kishi * between(rng, 0, 0.3));
    grid[row] = {
      shtat,
      'amaldagi.kishi': kishi,
      'amaldagi.stavka': stavka,
      vakant,
      'jins.erkak': erkak,
      'jins.ayol': kishi - erkak,
      'malumot.ak.oliy': edu[0],
      'malumot.ak.ortamaxsus': edu[1],
      'malumot.boshqa.oliy': edu[2],
      'malumot.boshqa.ortamaxsus': edu[3],
      'malumot.boshqa.orta': edu[4],
      'yosh.y18_30': age[0],
      'yosh.y31_50': age[1],
      'yosh.y51_59': age[2],
      'yosh.y60': age[3],
      'malaka.professional': prof,
      'malaka.seminar': Math.min(sem, kishi - prof),
    };
  }
  recomputeSums(model, grid, model.leafColumns.filter((c) => !c.computed));
  return grid;
};

const genJ9: QuarterGen = (t, model, org, year, q) => {
  const j1 = quarterGrid(templateByCode('J1'), org, year, q);
  const base = baseGrid('J9').org;
  const rng = rngFor(org.id, 'J9');
  const k = org.factor * (0.8 + 0.4 * rng());
  const row: Record<string, CellValue> = {
    'fond.nomda': g(j1, '1', 'kitob.nomda'),
    'fond.nusxada': g(j1, '1', 'kitob.nusxada'),
    'fond.kiril': g(j1, '3.1.2', 'kitob.nusxada'),
    'fond.lotin': g(j1, '3.1.1', 'kitob.nusxada'),
  };
  for (const y of ['y2023', 'y2024', 'y2025']) {
    const yr = Number(y.slice(1));
    if (yr > year) continue;
    const share = yr === year ? q / 4 : 1;
    row[`${y}.mablag`] = roundTo(n0(base[`${y}.mablag`]) * k * share, 2);
    const nomda = Math.round(n0(base[`${y}.nomda`]) * k * share);
    row[`${y}.nomda`] = nomda;
    row[`${y}.nusxada`] = Math.max(nomda, Math.round(n0(base[`${y}.nusxada`]) * k * share));
  }
  if (year >= 2026) {
    const funded = rngFor(org.id, 'J9', 'funded', year)() < 0.55;
    const mablag = funded ? roundTo(between(rng, 5, 40) * k * (q / 4), 2) : 0;
    const nomda = funded ? Math.max(1, Math.round(mablag * between(rng, 3, 6))) : 0;
    row['y2026.mablag'] = mablag;
    row['y2026.nomda'] = nomda;
    row['y2026.nusxada'] = funded ? Math.round(nomda * between(rng, 2, 4)) : 0;
  }
  row['prognoz.mablag'] = roundTo(n0(base['prognoz.mablag']) * k * (0.6 + 0.8 * rngFor(org.id, 'J9', year, q)()), 2);
  row['prognoz.nomda'] = 0;
  row['prognoz.nusxada'] = 0;
  return { org: row };
};

const genJ10: QuarterGen = (t, model, org, year) => {
  const base = baseGrid('J10').org;
  const rng = rngFor(org.id, 'J10');
  const k = Math.max(0.15, org.factor * (0.8 + 0.4 * rng()));
  const row: Record<string, CellValue> = {};
  const years = ['y2023', 'y2024', 'y2025', 'y2026'];
  for (const y of years) {
    if (Number(y.slice(1)) > year) continue;
    for (const kind of ['mahalliy.gazeta', 'mahalliy.jurnal', 'mdh.gazeta', 'mdh.jurnal']) {
      const b = num(base[`${y}.${kind}`] ?? null);
      if (b === null) continue;
      row[`${y}.${kind}`] = Math.max(0, Math.round(b * k));
    }
    const gaz = n0(base[`${y}.mablag.gazeta`]) || n0(base[`${y}.mablag.jami`]) * 0.7;
    const jur = n0(base[`${y}.mablag.jurnal`]) || n0(base[`${y}.mablag.jami`]) * 0.3;
    row[`${y}.mablag.gazeta`] = roundTo(gaz * k, 2);
    row[`${y}.mablag.jurnal`] = roundTo(jur * k, 2);
  }
  row['yP.mahalliy.gazeta'] = Math.round(n0(row['y2026.mahalliy.gazeta'] ?? row['y2025.mahalliy.gazeta']) * 1.05);
  row['yP.mahalliy.jurnal'] = Math.round(n0(row['y2026.mahalliy.jurnal'] ?? row['y2025.mahalliy.jurnal']) * 1.05);
  return { org: row };
};

const GENERATORS: Record<string, QuarterGen> = { J1: genJ1, J2: genJ2, J3: genJ3, J4: genJ4, J5: genJ5, J6: genJ6, J9: genJ9, J10: genJ10 };

/* ───────────────────────── shablonlar reestri (generator uchun) ───────────────────────── */

let TEMPLATES: Map<string, ReportTemplate> = new Map();
export function registerTemplates(list: ReportTemplate[]) {
  TEMPLATES = new Map(list.filter((t) => t.status !== 'draft' || t.rows.length).map((t) => [t.code, t]));
  quarterCache.clear();
  periodCache.clear();
}
function templateByCode(code: string): ReportTemplate {
  const t = TEMPLATES.get(code);
  if (!t) throw new Error(`Shablon topilmadi: ${code}`);
  return t;
}

const quarterCache = new Map<string, ValueGrid>();

/** Demo anomaliyalari: ~4% tuman AKMlarida 2026-yil foydalanuvchi/tashrif ko'rsatkichlari keskin o'zgaradi (±40–50%) */
const ANOMALY_CODES = new Set(['J2', 'J3']);
function anomalyFactor(org: GenOrg, code: string, year: number): number {
  if (year < 2026 || !ANOMALY_CODES.has(code) || org.level !== 'district' || org.key === SAMPLE_ORG_KEY) return 1;
  const rng = rngFor(org.id, 'anomaly');
  if (rng() >= 0.04) return 1;
  return rng() < 0.5 ? 1.5 : 0.6;
}

export function quarterGrid(t: ReportTemplate, org: GenOrg, year: number, q: number): ValueGrid {
  const key = `${t.id}|${org.id}|${year}|${q}`;
  const hit = quarterCache.get(key);
  if (hit) return hit;
  const model = getModel(t);
  const gen = GENERATORS[t.code] ?? genGeneric;
  const jump = anomalyFactor(org, t.code, year);
  const grid = gen(t, model, jump === 1 ? org : { ...org, factor: org.factor * jump }, year, q);
  quarterCache.set(key, grid);
  return grid;
}

/** Konstruktorda yaratilgan yangi shablonlar uchun: kichik tasodifiy sonlar, daraxt yig'indilari saqlanadi */
const genGeneric: QuarterGen = (t, model, org, year, q) => {
  const grid: ValueGrid = {};
  const cols = numericCols(model);
  for (const r of model.rows) {
    if (!r.isLeaf || r.isAuto || r.isFormula) continue;
    for (const c of cols) {
      if (model.disabled.has(`${r.code}/${c.path}`)) continue;
      const rng = rngFor(org.id, t.code, r.code, c.path, year, q);
      set(grid, r.code, c.path, Math.round(between(rng, 5, 120) * Math.max(0.2, org.factor)));
    }
  }
  recomputeSums(model, grid);
  clampSubsets(model, grid);
  return grid;
};

/* ───────────────────────── davr qiymatlari ───────────────────────── */

function aggregateQuarters(model: TemplateModel, grids: ValueGrid[]): ValueGrid {
  if (grids.length === 1) return structuredClone(grids[0]);
  const out: ValueGrid = {};
  const last = grids[grids.length - 1];
  const rows = new Set(grids.flatMap((gr) => Object.keys(gr)));
  for (const r of rows) {
    const cols = new Set(grids.flatMap((gr) => Object.keys(gr[r] ?? {})));
    for (const c of cols) {
      const col = model.columnByPath.get(c);
      if (!col) continue;
      const m = measureOf(model, r, c);
      if (m === 'stock' || !isNumericType(col.valueType)) {
        const v = g(last, r, c);
        if (v !== null) set(out, r, c, isPair(v) ? { ...v } : v);
        continue;
      }
      let acc: CellValue = null;
      for (const gr of grids) {
        const v = g(gr, r, c);
        if (v === null) continue;
        if (isPair(v)) {
          const a: { a: number | null; b: number | null } = isPair(acc) ? acc : { a: null, b: null };
          acc = { a: v.a === null ? a.a : (a.a ?? 0) + v.a, b: v.b === null ? a.b : (a.b ?? 0) + v.b };
        } else if (typeof v === 'number') acc = roundTo(n0(acc) + v, col.decimals ?? 0);
      }
      if (acc !== null) set(out, r, c, acc);
    }
  }
  return out;
}

export interface PeriodValues {
  values: ValueGrid;
  dynamicRows?: Record<string, RowNode[]>;
  attachments?: Attachment[];
  comments?: SampleSubmission['comments'];
  importNotes?: string[];
}

export interface GenOptions {
  errors?: ErrorKind[];
  /** qoralama uchun to'ldirilganlik ulushi (0..1); 0 — bo'sh */
  fill?: number;
}

const periodCache = new Map<string, PeriodValues>();

export function periodValues(code: string, org: GenOrg, period: PeriodKey, opts: GenOptions = {}): PeriodValues {
  const key = `${code}|${org.id}|${period}|${(opts.errors ?? []).join(',')}|${opts.fill ?? 1}`;
  const hit = periodCache.get(key);
  if (hit) return structuredClone(hit);
  const res = computePeriodValues(code, org, period, opts);
  periodCache.set(key, res);
  return structuredClone(res);
}

function computePeriodValues(code: string, org: GenOrg, period: PeriodKey, opts: GenOptions): PeriodValues {
  const t = templateByCode(code);
  const model = getModel(t);

  // seed namunasi — o'zgarishsiz (fixture bilan mos bo'lishi uchun)
  if (org.key === SAMPLE_ORG_KEY) {
    const s = sampleFor(code, period);
    if (s) return { values: structuredClone(s.values), dynamicRows: s.dynamicRows, comments: s.comments, importNotes: s.importNotes };
  }

  let res: PeriodValues;
  if (code === 'IR') res = genIR(t, org, period);
  else {
    const qs = quartersOf(period);
    let grids = qs.map(({ year, q }) => quarterGrid(t, org, year, q));
    // Nodirabegim 2026-Q1 J3: yarim yillik − 2-chorak (seed'dagi ikki davrdan kelib chiqadi)
    if (org.key === SAMPLE_ORG_KEY && code === 'J3' && period === '2026-Q1') {
      grids = [derivedQ1(model)];
    }
    res = { values: aggregateQuarters(model, grids) };
  }

  for (const e of opts.errors ?? []) injectError(e, t, model, org, period, res);
  if (opts.fill !== undefined && opts.fill < 1) applyFill(model, res, opts.fill);
  return res;
}

function derivedQ1(model: TemplateModel): ValueGrid {
  const h1 = sampleFor('J3', '2026-H1')!.values;
  const q2 = sampleFor('J3', '2026-Q2')!.values;
  const out: ValueGrid = {};
  for (const [r, cols] of Object.entries(h1)) {
    for (const [c, v] of Object.entries(cols)) {
      if (model.columnByPath.get(c)?.computed) continue;
      const w = q2[r]?.[c] ?? null;
      if (typeof v === 'number') set(out, r, c, Math.max(0, v - n0(w)));
      else if (isPair(v)) {
        const wp = isPair(w) ? w : { a: 0, b: 0 };
        set(out, r, c, { a: v.a === null ? null : Math.max(0, v.a - (wp.a ?? 0)), b: v.b === null ? null : Math.max(0, v.b - (wp.b ?? 0)) });
      } else set(out, r, c, v);
    }
  }
  recomputeSums(model, out);
  return out;
}

/* ───────────────────────── Ish reja ijrosi ───────────────────────── */

function genIR(t: ReportTemplate, org: GenOrg, period: PeriodKey): PeriodValues {
  const s = sampleFor('IR', '2026-H1')!;
  const values: ValueGrid = {};
  const attachments: Attachment[] = [];
  const k = Math.max(0.12, org.factor);
  const progress = period.endsWith('H1') ? 0.5 : period.endsWith('Y') ? 1 : 0.25;
  for (const [row, cols] of Object.entries(s.values)) {
    const rng = rngFor(org.id, 'IR', row, period);
    const planBase = num(cols.plan ?? null);
    const plan = planBase === null ? null : Math.max(1, Math.round(planBase * (planBase > 20 ? k : 1)));
    const fact = plan === null ? null : Math.round(plan * progress * between(rng, 0.6, 1.5));
    values[row] = { ...cols, plan, fact: fact === 0 && rng() < 0.3 ? null : fact };
    if (fact && fact > 0) {
      attachments.push({
        id: `att-${org.id}-${row}`,
        name: `ijro_dalili_${row.replace(/\./g, '-')}.pdf`,
        size: intBetween(rng, 40_000, 900_000),
        mime: 'application/pdf',
        uploadedAt: '2026-07-01T10:00:00+05:00',
        uploadedBy: org.id,
        rowCode: row,
      });
    }
  }
  return { values, dynamicRows: structuredClone(s.dynamicRows), attachments, comments: [] };
}

/* ───────────────────────── xato kiritish ───────────────────────── */

function injectError(kind: ErrorKind, t: ReportTemplate, model: TemplateModel, org: GenOrg, period: PeriodKey, res: PeriodValues) {
  const v = res.values;
  const rng = rngFor(org.id, t.code, period, kind);
  const bump = intBetween(rng, 3, 60);
  switch (kind) {
    case 'sum_diff': {
      const target = t.code === 'J1' ? ['3.3', 'kitob.nusxada'] : t.code === 'J2' ? ['1.1', 'yosh.y16_30'] : ['2', 'anana'];
      const cur = num(g(v, target[0], target[1]));
      if (cur !== null) set(v, target[0], target[1], cur + (rng() < 0.5 ? -bump : bump));
      break;
    }
    case 'subset_over': {
      const p = num(g(v, '1', 'kitob.nusxada'));
      if (p !== null) set(v, '1.s1', 'kitob.nusxada', p + bump);
      break;
    }
    case 'new_gt_total': {
      const tot = num(g(v, '1', 'yosh.y6_15'));
      if (tot !== null) {
        set(v, '2', 'yosh.y6_15', tot + bump);
        set(v, '2.1', 'yosh.y6_15', tot + bump);
      }
      break;
    }
    case 'cumulative': {
      if (!/H|Y/.test(period)) break;
      const last = quartersOf(period).at(-1)!;
      const q = quarterGrid(t, org, last.year, last.q);
      const qv = num(g(q, '1', 'masofa'));
      if (qv !== null && qv > 1) set(v, '1', 'masofa', qv - intBetween(rng, 1, Math.max(1, Math.floor(qv / 3))));
      break;
    }
    case 'url': {
      const rows = Object.keys(v).filter((r) => typeof v[r].link === 'string');
      for (const r of shuffle(rng, rows).slice(0, intBetween(rng, 1, 3))) {
        set(v, r, 'link', String(v[r].link).replace(/^https?:\/\/(www\.)?/, ''));
      }
      break;
    }
    case 'missing_link': {
      const r = Object.keys(v).find((x) => typeof v[x].link === 'string');
      if (r) set(v, r, 'link', null);
      break;
    }
    case 'rate_as_people': {
      // Excel xatosi: jins/ma'lumot/yosh ustunlariga kishi o'rniga stavka yozilgan (…,5)
      const leaf = ['1.4', '2.5', '1.2'].find((r) => n0(g(v, r, 'amaldagi.kishi')) >= 1) ?? '1.4';
      const halve = (cols: string[]) => {
        const col = cols.find((c) => n0(g(v, leaf, c)) >= 1);
        if (col) set(v, leaf, col, n0(g(v, leaf, col)) - 0.5);
      };
      halve(['jins.erkak', 'jins.ayol']);
      halve(['malumot.boshqa.oliy', 'malumot.ak.oliy', 'malumot.ak.ortamaxsus', 'malumot.boshqa.ortamaxsus']);
      halve(['yosh.y31_50', 'yosh.y18_30', 'yosh.y51_59', 'yosh.y60']);
      recomputeSums(model, v, model.leafColumns.filter((c) => !c.computed));
      break;
    }
    case 'cross_mismatch': {
      const cur = num(g(v, 'org', 'fond.kiril'));
      if (cur !== null) set(v, 'org', 'fond.kiril', cur + bump * 10);
      break;
    }
    case 'pages_lt_items': {
      const items = num(g(v, '1.1', 'gazeta')) ?? num(g(v, '1.1', 'kitob'));
      const col = num(g(v, '1.1', 'gazeta')) !== null ? 'gazeta' : 'kitob';
      if (items !== null) set(v, '1.2', col, Math.max(0, items - intBetween(rng, 1, 5)));
      break;
    }
    case 'composite': {
      const a = num(g(v, 'org', 'y2025.mahalliy.gazeta')) ?? 28;
      const b = num(g(v, 'org', 'y2025.mahalliy.jurnal')) ?? 17;
      set(v, 'org', 'y2025.mahalliy.gazeta', `${a}/${b}`);
      set(v, 'org', 'y2025.mahalliy.jurnal', null);
      break;
    }
    case 'no_evidence': {
      const drop = new Set(shuffle(rng, (res.attachments ?? []).map((a) => a.id)).slice(0, intBetween(rng, 2, 6)));
      res.attachments = (res.attachments ?? []).filter((a) => !drop.has(a.id));
      break;
    }
    case 'plan_overrun': {
      const row = Object.keys(v).find((r) => n0(g(v, r, 'plan')) >= 2 && n0(g(v, r, 'fact')) > 0);
      if (row) set(v, row, 'fact', n0(g(v, row, 'plan')) * 4);
      break;
    }
  }
}

/**
 * Qoralama: AKM jadvalni yuqoridan pastga to'ldiradi — oxirgi bo'limlar hali bo'sh.
 * Bir qatorli shakllarda (J9, J10) oxirgi ustunlar bo'sh qoladi.
 */
function applyFill(model: TemplateModel, res: PeriodValues, fill: number) {
  if (fill <= 0) {
    res.values = {};
    res.attachments = [];
    return;
  }
  const top = model.rows.filter((r) => r.parentCode === null);
  if (top.length === 1 && top[0].isLeaf) {
    const row = res.values[top[0].code] ?? {};
    // tarixiy (oldingi yillar) ustunlari avtomatik to'ladi — qoralamada kamida bitta joriy ustun kiritilgan bo'ladi
    const keys = model.leafColumns.filter((c) => !c.historical).map((c) => c.path).filter((p) => p in row);
    for (const k of keys.slice(Math.max(1, Math.round(keys.length * fill)))) delete row[k];
    return;
  }
  const hasData = (code: string): boolean => {
    const v = res.values[code];
    if (v && Object.values(v).some((x) => x !== null && x !== '')) return true;
    return (model.rowByCode.get(code)?.childCodes ?? []).some(hasData);
  };
  let keep = Math.max(1, Math.round(top.length * fill));
  // qoralama bo'sh bo'lmasin: saqlanadigan bo'limlarda qiymat bo'lmasa — qiymati bor birinchi bo'limgacha
  if (!top.slice(0, keep).some((r) => hasData(r.code))) {
    const i = top.findIndex((r) => hasData(r.code));
    if (i >= 0) keep = i + 1;
  }
  const dropTop = top.slice(keep).map((r) => r.code);
  const dropped = new Set<string>();
  const collect = (code: string) => {
    dropped.add(code);
    for (const c of model.rowByCode.get(code)?.childCodes ?? []) collect(c);
  };
  dropTop.forEach(collect);
  for (const r of dropped) delete res.values[r];
  if (res.attachments) res.attachments = res.attachments.filter((a) => !a.rowCode || !dropped.has(a.rowCode));
}
