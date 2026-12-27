/** Pasport ko'rinishi va tahriri uchun sof yordamchilar (backend docs/passport-spec.md). */

import type { PassportField, PassportKind, PassportOrg, PassportValue } from '@/services/passports';

/** 12345.6 → «12 345,6» (ortiqcha nollarsiz) */
export function fmtValue(n: number): string {
  return n.toLocaleString('ru-RU', { maximumFractionDigits: 2 }).replace(/[\u00a0\u202f]/g, ' ');
}

/** Maydon — «Ha / Yo'q» (AKMda) yoki son (hududda: nechta AKM) */
export function isYesNo(field: PassportField, kind: PassportKind): boolean {
  return field.kind === 'flag' && kind === 'organization';
}

export function showValue(field: PassportField): string {
  if (field.value === null) return '—';
  if (typeof field.value === 'boolean') return field.value ? 'Ha' : "Yo'q";
  return fmtValue(field.value);
}

/** Tahrir maydonidagi boshlang'ich matn */
export function toText(value: PassportValue): string {
  if (value === null) return '';
  if (typeof value === 'boolean') return value ? 'ha' : 'yoq';
  return fmtValue(value);
}

/** Kiritilgan matn → qiymat; bo'sh — `null` (avtomatik qiymatga qaytadi). Yaroqsiz — `error` */
export function parseText(text: string, field: PassportField, kind: PassportKind): { value: PassportValue } | { error: string } {
  const raw = text.replace(/[\s\u00a0\u202f]/g, '').replace(',', '.');
  if (raw === '') return { value: null };
  if (isYesNo(field, kind)) return { value: raw === 'ha' };
  if (!/^\d+(\.\d+)?$/.test(raw)) return { error: 'Son kiriting' };
  const n = Number(raw);
  if (n > 1e12) return { error: 'Juda katta son' };
  if (field.kind !== 'decimal' && !Number.isInteger(n)) return { error: 'Butun son kiriting' };
  return { value: n };
}

/** Faqat haqiqatan o'zgargan maydonlar. `draft` — {kalit: matn}, tegilmagan maydon unda yo'q */
export function changesOf(draft: Record<string, string>, fields: PassportField[], kind: PassportKind): { values: Record<string, PassportValue>; errors: Record<string, string> } {
  const values: Record<string, PassportValue> = {};
  const errors: Record<string, string> = {};
  for (const field of fields) {
    const text = draft[field.key];
    if (text === undefined || text === toText(field.value)) continue;
    const parsed = parseText(text, field, kind);
    if ('error' in parsed) errors[field.key] = parsed.error;
    else if (parsed.value !== field.value) values[field.key] = parsed.value;
  }
  return { values, errors };
}

/** Qidiruv uchun: kichik harf, tutuq belgilarining har xil yozilishi bir xil («Qo'ng'irot» = «Qoʻngʻirot» = «qongirot») */
export function searchKey(text: string): string {
  return text.toLowerCase().replace(/[ʻʼ‘’`´']/g, '').replace(/\s+/g, ' ').trim();
}

/** Barcha AKMlar bo'yicha qidiruv: har bir so'z nom, sigla, tuman, viloyat yoki manzilda uchrasin; aniq sigla — birinchi */
export function searchOrgs(orgs: PassportOrg[], regionNames: Map<string, string>, query: string): PassportOrg[] {
  const words = searchKey(query).split(' ').filter(Boolean);
  if (!words.length) return [];
  const sigla = words.join('');
  return orgs
    .filter((o) => {
      const text = searchKey([o.name, o.shortName, o.sigla, o.districtName, regionNames.get(o.regionId), o.address].filter(Boolean).join(' '));
      return words.every((w) => text.includes(w));
    })
    .sort((a, b) => Number(b.sigla?.toLowerCase() === sigla) - Number(a.sigla?.toLowerCase() === sigla) || rank(a, words[0]) - rank(b, words[0]) || a.shortName.localeCompare(b.shortName, 'uz'));
}

const rank = (o: PassportOrg, word: string) => (searchKey(o.shortName).startsWith(word) ? 0 : searchKey(o.shortName).includes(word) ? 1 : 2);

/** Xaritadagi nuqtalar: bir xil koordinatali AKMlar bitta nuqtada (biri ikkinchisining ostida qolib ketmasin) */
export function groupByLocation(orgs: PassportOrg[]): { lat: number; lng: number; orgs: PassportOrg[] }[] {
  const groups = new Map<string, { lat: number; lng: number; orgs: PassportOrg[] }>();
  for (const org of orgs) {
    if (!org.location) continue;
    const key = `${org.location.lat},${org.location.lng}`;
    const group = groups.get(key);
    if (group) group.orgs.push(org);
    else groups.set(key, { ...org.location, orgs: [org] });
  }
  return [...groups.values()];
}

/**
 * «Xaritada ochish»: Google Maps'da aniq nuqta (koordinata hujjatdagi havoladan olingan). Havolaning o'zi emas: ularning bir
 * qismi joy nomi bo'yicha bo'sh sahifa, yo'nalish yoki Yandex/Apple xaritasini ochadi. Koordinata bo'lmasa — havola (faqat http(s)).
 */
export function mapLink(org: Pick<PassportOrg, 'mapUrl' | 'location'>): string | null {
  if (org.location) return `https://www.google.com/maps/search/?api=1&query=${org.location.lat},${org.location.lng}`;
  return org.mapUrl && /^https?:\/\//i.test(org.mapUrl) ? org.mapUrl : null;
}
