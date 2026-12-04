import type { CellValue, PairValue, ValueType } from '@/types';

/** Solishtirish aniqligi (6.1-bo'lim) */
export const EPS = 0.001;

export function isPair(v: unknown): v is PairValue {
  return typeof v === 'object' && v !== null && 'a' in v && 'b' in v;
}

/** null — kiritilmagan. Bo'sh satr ham kiritilmagan hisoblanadi. 0 va 'NA' — kiritilgan. */
export function isEmpty(v: CellValue | undefined): boolean {
  if (v === null || v === undefined) return true;
  if (typeof v === 'string') return v.trim() === '';
  if (isPair(v)) return v.a === null && v.b === null;
  return false;
}

export function isNA(v: CellValue | undefined): boolean {
  return v === 'NA';
}

/** Qoidalar uchun son: faqat haqiqiy son qaytadi (NA, matn, bo'sh → null) */
export function num(v: CellValue | undefined): number | null {
  if (typeof v === 'number' && Number.isFinite(v)) return v;
  return null;
}

export function approxEqual(a: number, b: number): boolean {
  return Math.abs(a - b) <= EPS;
}

export function isNumericType(t: ValueType | undefined): boolean {
  return t === undefined || t === 'int' || t === 'decimal' || t === 'pair';
}

const COMPOSITE_RE = /^\s*-?\d+(?:[.,]\d+)?\s*[/;|\\]\s*-?\d+(?:[.,]\d+)?\s*$/;

export function looksComposite(s: string): boolean {
  return COMPOSITE_RE.test(s);
}

export type ParseResult =
  | { ok: true; value: CellValue }
  | { ok: false; value: CellValue; error: string; hint?: string };

/**
 * Foydalanuvchi kiritgan matnni katak qiymatiga aylantiradi.
 * O'nli vergul ham, nuqta ham qabul qilinadi; minglik bo'shliqlar olib tashlanadi.
 * "—" yoki "-" → 'NA' (tatbiq etilmaydi).
 */
export function parseInput(raw: string, type: ValueType | undefined): ParseResult {
  const s = raw.replace(/ /g, ' ').trim();
  if (s === '') return { ok: true, value: null };
  if (s === '—' || s === '–' || s === '-' || s.toUpperCase() === 'NA') return { ok: true, value: 'NA' };

  if (type === 'text' || type === 'longtext' || type === 'url' || type === 'date' || type === 'enum' || type === 'file') {
    return { ok: true, value: s };
  }

  if (type === 'pair') {
    const m = s.match(/^\s*(\d[\d\s]*(?:[.,]\d+)?)?\s*\/\s*(\d[\d\s]*(?:[.,]\d+)?)?\s*$/);
    if (m) {
      return { ok: true, value: { a: m[1] ? toNumber(m[1]) : null, b: m[2] ? toNumber(m[2]) : null } };
    }
    const n = toNumberOrNull(s);
    if (n !== null) return { ok: true, value: { a: n, b: null } };
    return { ok: false, value: s, error: "Juftlik qiymati \"nomda / adabiyotlar\" ko'rinishida bo'lishi kerak" };
  }

  const n = toNumberOrNull(s);
  if (n !== null) return { ok: true, value: n };
  if (looksComposite(s)) {
    return {
      ok: false,
      value: s,
      error: "Bitta katakka ikki qiymat yozib bo'lmaydi",
      hint: "Gazeta va jurnalni (yoki ikki ko'rsatkichni) alohida kataklarga kiriting",
    };
  }
  return { ok: false, value: s, error: 'Son kiritilishi kerak' };
}

function toNumber(s: string): number {
  return Number(s.replace(/\s/g, '').replace(',', '.'));
}

export function toNumberOrNull(s: string): number | null {
  const cleaned = s.replace(/[\s ]/g, '').replace(',', '.');
  if (!/^-?\d+(?:\.\d+)?$/.test(cleaned)) return null;
  const n = Number(cleaned);
  return Number.isFinite(n) ? n : null;
}

/** 459756 → "459 756"; 5.5 → "5,5" */
export function formatNumber(n: number, decimals?: number): string {
  const fixed = decimals !== undefined ? n.toFixed(decimals) : String(Math.round(n * 1000) / 1000);
  const [int, frac] = fixed.split('.');
  const neg = int.startsWith('-');
  const digits = neg ? int.slice(1) : int;
  const grouped = digits.replace(/\B(?=(\d{3})+(?!\d))/g, ' ');
  const trimmedFrac = decimals === undefined ? frac : frac;
  return `${neg ? '−' : ''}${grouped}${trimmedFrac ? `,${trimmedFrac}` : ''}`;
}

export function formatValue(v: CellValue | undefined, decimals?: number): string {
  if (v === null || v === undefined) return '';
  if (v === 'NA') return '—';
  if (typeof v === 'number') return formatNumber(v, decimals);
  if (isPair(v)) return `${v.a === null ? '' : formatNumber(v.a)}/${v.b === null ? '' : formatNumber(v.b)}`;
  return String(v);
}

/** Tahrirlash rejimi uchun (minglik ajratgichsiz) */
export function valueToInput(v: CellValue | undefined): string {
  if (v === null || v === undefined) return '';
  if (v === 'NA') return '—';
  if (typeof v === 'number') return String(v).replace('.', ',');
  if (isPair(v)) return `${v.a ?? ''}/${v.b ?? ''}`;
  return String(v);
}

export function valuesEqual(a: CellValue | undefined, b: CellValue | undefined): boolean {
  if (isEmpty(a) && isEmpty(b)) return true;
  if (typeof a === 'number' && typeof b === 'number') return approxEqual(a, b);
  if (isPair(a) && isPair(b)) return a.a === b.a && a.b === b.b;
  return a === b;
}

export function pctChange(cur: number, prev: number): number | null {
  if (prev === 0) return null;
  return (cur - prev) / Math.abs(prev);
}
