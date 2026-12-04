import type { PeriodKey, Periodicity } from '@/types';

export function parsePeriod(p: string): { year: number; kind: 'Q' | 'H' | 'Y'; n: number } {
  const m = /^(\d{4})-(Q|H|Y)(\d)?$/.exec(p);
  if (!m) throw new Error(`Noto'g'ri davr: ${p}`);
  return { year: Number(m[1]), kind: m[2] as 'Q' | 'H' | 'Y', n: m[3] ? Number(m[3]) : 0 };
}

/** "2026-yil 1-yarim yillik" */
export function periodTitle(p: string): string {
  const { year, kind, n } = parsePeriod(p);
  if (kind === 'Q') return `${year}-yil ${n}-chorak`;
  if (kind === 'H') return `${year}-yil ${n}-yarim yillik`;
  return `${year}-yil`;
}

/** Qisqa: "2026 H1", "2025 Q3" */
export function periodShort(p: string): string {
  const { year, kind, n } = parsePeriod(p);
  return kind === 'Y' ? `${year}` : `${year} ${kind}${n}`;
}

export function periodicityOf(p: string): Periodicity {
  const { kind } = parsePeriod(p);
  return kind === 'Q' ? 'quarter' : kind === 'H' ? 'half_year' : 'year';
}

/** Davr oxiridagi oxirgi chorak tartib raqami (solishtirish uchun): 2025-Q1 → 0 */
export function periodEndIndex(p: string): number {
  const { year, kind, n } = parsePeriod(p);
  const lastQ = kind === 'Q' ? n : kind === 'H' ? n * 2 : 4;
  return (year - 2000) * 4 + (lastQ - 1);
}

export function quarterKey(index: number): PeriodKey {
  const year = 2000 + Math.floor(index / 4);
  return `${year}-Q${((index % 4) + 1) as 1 | 2 | 3 | 4}`;
}

/** stock ko'rsatkichlar uchun oldingi holat: davr boshidan oldingi chorak oxiri */
export function previousStockPeriod(p: string): PeriodKey {
  const { kind } = parsePeriod(p);
  const span = kind === 'Q' ? 1 : kind === 'H' ? 2 : 4;
  return quarterKey(periodEndIndex(p) - span);
}

/** yig'ma davr ichidagi choraklar (H1 → Q1, Q2) */
export function subQuarters(p: string): PeriodKey[] {
  const { year, kind, n } = parsePeriod(p);
  if (kind === 'Q') return [];
  const qs = kind === 'H' ? (n === 1 ? [1, 2] : [3, 4]) : [1, 2, 3, 4];
  return qs.map((q) => `${year}-Q${q}` as PeriodKey);
}

export function suggestCampaignTitle(p: string): string {
  const { year, kind, n } = parsePeriod(p);
  if (kind === 'Q') return `${year}-yil ${n}-chorak hisoboti`;
  if (kind === 'H') return `${year}-yil ${n}-yarim yillik hisoboti`;
  return `${year}-yil yillik hisoboti`;
}

const SPAN = { Q: 1, H: 2, Y: 4 } as const;

/** Xronologik tartib: avval tugash choragi, so'ng uzunlik — bir chorakda tugaydigan davrlardan qisqasi oldin
 *  (2026-Q2 → 2026-H1). Yig'ma davr e'loni chorak e'lonidan keyin ochiladi, shuning uchun "oxirgi" = eng yangisi. */
export function comparePeriods(a: string, b: string): number {
  return periodEndIndex(a) - periodEndIndex(b) || SPAN[parsePeriod(a).kind] - SPAN[parsePeriod(b).kind];
}
