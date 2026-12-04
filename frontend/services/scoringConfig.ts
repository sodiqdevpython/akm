// Ball sozlamalarining yagona manbasi: global `ScoringSettings` (Qoidalar va ball sahifasi).
// Shablon vazni faqat `settings.templateWeights[kod]` dan olinadi — konstruktorda faqat o'qish uchun ko'rsatiladi.

import type { ScoringSettings } from '@/types';

/** Sozlamalarda vazn belgilanmagan shakl uchun standart vazn (lib/scoring bilan bir xil) */
export const DEFAULT_TEMPLATE_WEIGHT = 10;

export function templateWeight(settings: ScoringSettings, code: string): number {
  return settings.templateWeights[code] ?? DEFAULT_TEMPLATE_WEIGHT;
}

/** Sozlamalar sahifasidagi raqam maydoni: bo'sh/noto'g'ri → 0, manfiy → 0 */
export function nonNegative(v: string | number): number {
  const n = typeof v === 'number' ? v : v.trim() === '' ? 0 : Number(v);
  return Number.isFinite(n) && n > 0 ? n : 0;
}

export interface SettingsProblem {
  field: 'severity' | 'limits' | 'weights' | 'quality';
  message: string;
}

/**
 * Saqlashdan oldin tekshiruv: manfiy qiymatlar, sifat indeksi ulushlari yig'indisi 1 (±0.001),
 * e'lon qilingan shakllar vaznlari yig'indisi musbat.
 */
export function settingsProblems(s: ScoringSettings, publishedCodes: string[] = Object.keys(s.templateWeights)): SettingsProblem[] {
  const out: SettingsProblem[] = [];
  const neg = (v: number) => !Number.isFinite(v) || v < 0;
  if ((Object.keys(s.severity) as (keyof ScoringSettings['severity'])[]).some((k) => neg(s.severity[k].penalty))) {
    out.push({ field: 'severity', message: "Jiddiylik ayirmalari manfiy bo'lishi mumkin emas" });
  }
  const limits = [s.perRuleCap, s.emptyRequiredCell.penalty, s.emptyRequiredCell.cap, s.late.perDay, s.late.cap, s.late.graceDays, s.returnedForRevision.penalty];
  if (limits.some(neg)) out.push({ field: 'limits', message: "Cheklov va jarimalar manfiy bo'lishi mumkin emas" });
  const weights = Object.entries(s.templateWeights);
  if (weights.some(([, w]) => neg(w))) out.push({ field: 'weights', message: "Shakl vazni manfiy bo'lishi mumkin emas" });
  else if (publishedCodes.length && publishedCodes.reduce((a, c) => a + templateWeight(s, c), 0) <= 0) {
    out.push({ field: 'weights', message: "Shakllar vaznlari yig'indisi 0 dan katta bo'lishi kerak" });
  }
  const qi = [s.qualityIndex.completeness, s.qualityIndex.consistency, s.qualityIndex.timeliness];
  if (qi.some(neg)) out.push({ field: 'quality', message: "Sifat indeksi ulushlari manfiy bo'lishi mumkin emas" });
  else {
    const sum = qi.reduce((a, b) => a + b, 0);
    if (Math.abs(sum - 1) > 0.001) out.push({ field: 'quality', message: `Sifat indeksi ulushlari yig'indisi 1 bo'lishi kerak (hozir ${Math.round(sum * 1000) / 1000})` });
  }
  return out;
}
