// KPI formulalari (11-bo'lim) — bitta joyda: kod, nom, birlik, formula, tavsif.
// Nisbiy KPI'lar yig'ilgan son va maxrajdan qayta hisoblanadi (o'rtachaning o'rtachasi emas).

import type { CellValue, ValueGrid } from '@/types';
import { parsePeriod } from '@/lib/periods';

export type KpiData = Record<string /* shablon kodi */, ValueGrid>;

export interface KpiContext {
  data: KpiData;
  population?: number;
  /** hisobot intizomi uchun */
  submissions?: { expected: number; onTime: number };
  /** funksiya bo'lsa — dangasa: `quality` KPI birinchi o'qilganda bir marta hisoblanadi (qimmat baholashni chetlash uchun) */
  qualityIndex?: number | null | (() => number | null);
  /** hisobot davri — yilga bog'liq KPI'lar uchun (masalan, obuna dinamikasi) */
  period?: string;
}

export interface KpiDef {
  code: string;
  name: string;
  unit: string;
  formula: string;
  description: string;
  decimals: number;
  /** yuqori qiymat yaxshimi (trend rangi uchun) */
  higherIsBetter: boolean;
  compute: (c: KpiContext) => number | null;
}

const n = (v: CellValue | undefined): number | null => (typeof v === 'number' && Number.isFinite(v) ? v : null);
const cell = (c: KpiContext, t: string, r: string, col: string) => n(c.data[t]?.[r]?.[col]);
const sumCols = (c: KpiContext, t: string, r: string, prefix = '') => {
  const row = c.data[t]?.[r];
  if (!row) return null;
  let s = 0;
  let any = false;
  for (const [k, v] of Object.entries(row)) {
    if (prefix && !k.startsWith(prefix)) continue;
    const x = n(v);
    if (x !== null) {
      s += x;
      any = true;
    }
  }
  return any ? s : null;
};
const div = (a: number | null, b: number | null, k = 1) => (a === null || b === null || b === 0 ? null : (a / b) * k);

const SUBS_TYPES = ['mahalliy.gazeta', 'mahalliy.jurnal', 'mdh.gazeta', 'mdh.jurnal', 'xorijiy.gazeta', 'xorijiy.jurnal'];
const J5_LEAVES = ['1', '2.1', '2.2', '2.3', '3.1.1', '3.1.2', '3.2', '4', '5'];

export const KPIS: KpiDef[] = [
  { code: 'fund', name: 'Umumiy fond', unit: 'nusxa', formula: 'J1:1/jami.nusxada', description: "Axborot-kutubxona fondi, davr oxiriga holatiga", decimals: 0, higherIsBetter: true, compute: (c) => cell(c, 'J1', '1', 'jami.nusxada') },
  { code: 'users', name: 'Foydalanuvchilar', unit: 'kishi', formula: 'J2:1/jami', description: "Umumiy ro'yxatdagi foydalanuvchilar", decimals: 0, higherIsBetter: true, compute: (c) => cell(c, 'J2', '1', 'jami') },
  { code: 'visits', name: 'Tashriflar', unit: 'marta', formula: 'J3:1/jami', description: 'Davr ichidagi tashriflar', decimals: 0, higherIsBetter: true, compute: (c) => cell(c, 'J3', '1', 'jami') },
  { code: 'loans', name: 'Berilgan resurslar', unit: 'nusxa', formula: 'J3:2/jami', description: 'Foydalanuvchilarga berilgan resurslar', decimals: 0, higherIsBetter: true, compute: (c) => cell(c, 'J3', '2', 'jami') },
  { code: 'pages', name: 'Raqamlashtirilgan sahifalar', unit: 'sahifa', formula: 'Σ J4:1.2/*', description: 'Davr ichida raqamlashtirilgan sahifalar', decimals: 0, higherIsBetter: true, compute: (c) => sumCols(c, 'J4', '1.2') },
  { code: 'digitized', name: 'Raqamlashtirilgan nashrlar', unit: 'nashr', formula: 'Σ J4:1.1/*', description: 'Elektron versiyaga aylantirilgan nashrlar', decimals: 0, higherIsBetter: true, compute: (c) => sumCols(c, 'J4', '1.1') },
  { code: 'events', name: 'Tadbirlar', unit: 'tadbir', formula: 'J3:6/jami', description: "Ma'naviy-ma'rifiy va ommaviy tadbirlar", decimals: 0, higherIsBetter: true, compute: (c) => cell(c, 'J3', '6', 'jami') },
  { code: 'staff', name: 'Xodimlar', unit: 'kishi', formula: 'J6:T/amaldagi.kishi', description: 'Amaldagi xodimlar soni', decimals: 0, higherIsBetter: true, compute: (c) => cell(c, 'J6', 'T', 'amaldagi.kishi') },
  { code: 'visits_per_user', name: 'Bir foydalanuvchiga tashriflar', unit: 'marta', formula: 'J3:1/jami ÷ J2:1/jami', description: 'Tashriflar / foydalanuvchilar', decimals: 2, higherIsBetter: true, compute: (c) => div(cell(c, 'J3', '1', 'jami'), cell(c, 'J2', '1', 'jami')) },
  { code: 'turnover', name: 'Fond aylanishi', unit: 'koeff.', formula: 'J3:2/jami ÷ J1:1/jami.nusxada', description: 'Berilgan resurslar / umumiy fond', decimals: 2, higherIsBetter: true, compute: (c) => div(cell(c, 'J3', '2', 'jami'), cell(c, 'J1', '1', 'jami.nusxada')) },
  { code: 'renewal', name: 'Fond yangilanishi', unit: '%', formula: 'J1:4/jami.nusxada ÷ J1:1/jami.nusxada × 100', description: 'Yangi olingan nashrlar ulushi', decimals: 2, higherIsBetter: true, compute: (c) => div(cell(c, 'J1', '4', 'jami.nusxada'), cell(c, 'J1', '1', 'jami.nusxada'), 100) },
  { code: 'remote_share', name: 'Masofaviy xizmatlar ulushi', unit: '%', formula: 'J3:2/masofa ÷ J3:2/jami × 100', description: 'Masofadan berilgan resurslar ulushi', decimals: 1, higherIsBetter: true, compute: (c) => div(cell(c, 'J3', '2', 'masofa'), cell(c, 'J3', '2', 'jami'), 100) },
  { code: 'online_share', name: "Onlayn a'zolik ulushi", unit: '%', formula: 'J2:1.3/jami ÷ J2:1/jami × 100', description: "Onlayn ro'yxatdan o'tganlar ulushi", decimals: 1, higherIsBetter: true, compute: (c) => div(cell(c, 'J2', '1.3', 'jami') ?? (cell(c, 'J2', '1', 'jami') !== null ? 0 : null), cell(c, 'J2', '1', 'jami'), 100) },
  { code: 'vacancy', name: 'Vakansiya darajasi', unit: '%', formula: 'J6:T/vakant ÷ J6:T/shtat × 100', description: "Bo'sh shtat birliklari ulushi", decimals: 1, higherIsBetter: false, compute: (c) => div(cell(c, 'J6', 'T', 'vakant'), cell(c, 'J6', 'T', 'shtat'), 100) },
  { code: 'specialists', name: 'Sohaviy kadrlar ulushi', unit: '%', formula: 'J6:T/(malumot.ak.*) ÷ J6:T/malumot.jami × 100', description: "Axborot-kutubxona ma'lumotli xodimlar ulushi", decimals: 1, higherIsBetter: true, compute: (c) => div(sumCols(c, 'J6', 'T', 'malumot.ak.'), cell(c, 'J6', 'T', 'malumot.jami'), 100) },
  { code: 'coverage', name: 'Aholi qamrovi', unit: '%', formula: 'J2:1/jami ÷ hudud aholisi × 100', description: "Foydalanuvchilar / aholi (tashkilot ma'lumotnomasidan)", decimals: 2, higherIsBetter: true, compute: (c) => div(cell(c, 'J2', '1', 'jami'), c.population ?? null, 100) },
  {
    code: 'subscriptions',
    name: 'Obuna dinamikasi',
    unit: '%',
    formula: 'J10 davr yili obunalari ÷ o\'tgan yil − 1',
    description: 'Davriy nashrlarga obuna soni o\'zgarishi (faqat to\'liq yil bo\'yicha: yil oxirida tugaydigan davrlar)',
    decimals: 1,
    higherIsBetter: true,
    compute: (c) => {
      // J10: "yYYYY" ustunlari — yil holatiga; joriy yil ustuni davr oxiriga holat (yil boshidan),
      // o'tgan yilniki — to'liq yil. Faqat davr yil oxirida tugasa (H2/Q4/Y) solishtirish mumkin.
      const years = subscriptionYears(c.period);
      if (!years) return null;
      const s = (y: string) => SUBS_TYPES.reduce<number | null>((a, k) => {
        const v = cell(c, 'J10', 'org', `${y}.${k}`);
        return v === null ? a : (a ?? 0) + v;
      }, null);
      const cur = s(years.cur);
      const prev = s(years.prev);
      return cur === null || !prev ? null : (cur / prev - 1) * 100;
    },
  },
  {
    code: 'social',
    name: 'Ijtimoiy tarmoq auditoriyasi',
    unit: 'obunachi',
    formula: 'Σ J5:*/subs',
    description: 'Barcha rasmiy sahifalar obunachilari',
    decimals: 0,
    higherIsBetter: true,
    compute: (c) => J5_LEAVES.reduce<number | null>((a, r) => {
      const v = cell(c, 'J5', r, 'subs');
      return v === null ? a : (a ?? 0) + v;
    }, null),
  },
  { code: 'discipline', name: 'Hisobot intizomi', unit: '%', formula: "o'z vaqtida yuborilgan ÷ jami kutilgan × 100", description: 'Muddatida yuborilgan hisobotlar ulushi', decimals: 1, higherIsBetter: true, compute: (c) => (c.submissions ? div(c.submissions.onTime, c.submissions.expected, 100) : null) },
  { code: 'quality', name: "O'rtacha sifat indeksi", unit: 'ball', formula: "0.3 × to'liqlik% + 0.5 × muvofiqlik + 0.2 × o'z vaqtida%", description: '7-bo\'lim', decimals: 1, higherIsBetter: true, compute: (c) => (typeof c.qualityIndex === 'function' ? c.qualityIndex() : c.qualityIndex ?? null) },
];

export const KPI_BY_CODE = Object.fromEntries(KPIS.map((k) => [k.code, k])) as Record<string, KpiDef>;

export function computeKpis(ctx: KpiContext): Record<string, number | null> {
  const lazyQuality = typeof ctx.qualityIndex === 'function';
  const out: Record<string, number | null> = {};
  for (const k of KPIS) {
    if (lazyQuality && k.code === 'quality') {
      let cached: { v: number | null } | null = null;
      // sanab chiqiladigan getter: Object.entries / spread ham qiymatni oladi (kerak bo'lganda hisoblanadi)
      Object.defineProperty(out, k.code, {
        enumerable: true,
        configurable: true,
        get: () => (cached ??= { v: k.compute(ctx) }).v,
      });
    } else out[k.code] = k.compute(ctx);
  }
  return out;
}

/**
 * Obuna dinamikasi uchun solishtiriladigan yillar. J10 da joriy yil ustuni "davr holatiga" (yil boshidan),
 * o'tgan yil — to'liq yil; shuning uchun faqat yil oxirida tugaydigan davr (Q4/H2/Y) teng oraliqni beradi.
 * Aks holda null — KPI "—" ko'rinadi.
 */
export function subscriptionYears(period: string | undefined): { cur: string; prev: string } | null {
  if (!period) return null;
  let p: ReturnType<typeof parsePeriod>;
  try {
    p = parsePeriod(period);
  } catch {
    return null;
  }
  const endQ = p.kind === 'Q' ? p.n : p.kind === 'H' ? p.n * 2 : 4;
  if (endQ !== 4) return null;
  return { cur: `y${p.year}`, prev: `y${p.year - 1}` };
}

/* ───────────── o'zgarish (delta) ───────────── */

export type DeltaUnit = '%' | 'p.p.' | 'ball';

/** KPI o'zgarishi qaysi birlikda ko'rsatiladi: foizli KPI — foiz punkti, ball — ball, qolganlari — nisbiy % */
export function deltaUnitOf(code: string): DeltaUnit {
  const k = KPI_BY_CODE[code];
  if (!k) return '%';
  if (k.unit === '%') return 'p.p.';
  if (k.unit === 'ball') return 'ball';
  return '%';
}

/**
 * Ikki qiymat orasidagi o'zgarish: 'p.p.'/'ball' — ayirma (a − b), '%' — nisbiy (a − b) / |b| × 100.
 * b = 0 yoki qiymat yo'q bo'lsa — null.
 */
export function deltaOf(a: number | null | undefined, b: number | null | undefined, unit: DeltaUnit = '%'): number | null {
  if (a === null || a === undefined || b === null || b === undefined || !Number.isFinite(a) || !Number.isFinite(b)) return null;
  if (unit !== '%') return a - b;
  if (b === 0) return null;
  return ((a - b) / Math.abs(b)) * 100;
}

/** KPI kodi bo'yicha o'zgarish va uning birligi */
export function kpiDelta(code: string, a: number | null | undefined, b: number | null | undefined): { value: number | null; unit: DeltaUnit } {
  const unit = deltaUnitOf(code);
  return { value: deltaOf(a, b, unit), unit };
}
