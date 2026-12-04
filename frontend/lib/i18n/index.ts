// i18n tuzilmasi: asosiy til — o'zbek (lotin). O'zbek (kirill) lug'ati bo'lmagan kalitlar uchun
// lotin matni avtomatik transliteratsiya qilinadi; rus tili — alohida lug'at, yo'q kalitlar lotinga qaytadi.

import { uzLatn } from './uz-latn';
import { ru } from './ru';

export type Lang = 'uz-Latn' | 'uz-Cyrl' | 'ru';
export type Dict = Record<keyof typeof uzLatn, string>;
export type TKey = keyof typeof uzLatn;

export const LANGS: { id: Lang; label: string; short: string }[] = [
  { id: 'uz-Latn', label: "O'zbekcha (lotin)", short: "O'z" },
  { id: 'uz-Cyrl', label: 'Ўзбекча (кирилл)', short: 'Ўз' },
  { id: 'ru', label: 'Русский', short: 'Ру' },
];

/** Interfeysda yoqilgan tillar. Kirill va rus tarjimalari tayyor bo'lguncha faqat lotin. */
export const ENABLED_LANGS = LANGS.filter((l) => l.id === 'uz-Latn');

/** Saqlangan til yoqilmagan bo'lsa — asosiy tilga qaytadi */
export function activeLang(lang: Lang | null | undefined): Lang {
  return ENABLED_LANGS.some((l) => l.id === lang) ? (lang as Lang) : 'uz-Latn';
}

const DICTS: Record<Lang, Partial<Dict>> = {
  'uz-Latn': uzLatn,
  'uz-Cyrl': {},
  ru,
};

export function translate(lang: Lang, key: TKey, vars?: Record<string, string | number>): string {
  let s = (DICTS[lang][key] as string | undefined) ?? uzLatn[key] ?? String(key);
  if (lang === 'uz-Cyrl' && !DICTS['uz-Cyrl'][key]) s = latinToCyrillic(s);
  if (vars) for (const [k, v] of Object.entries(vars)) s = s.replaceAll(`{${k}}`, String(v));
  return s;
}

/* ─────────── lotin → kirill (o'zbek) ─────────── */

const MULTI: [RegExp, string][] = [
  [/O['ʻ‘`]/g, 'Ў'],
  [/o['ʻ‘`]/g, 'ў'],
  [/G['ʻ‘`]/g, 'Ғ'],
  [/g['ʻ‘`]/g, 'ғ'],
  [/Sh/g, 'Ш'],
  [/SH/g, 'Ш'],
  [/sh/g, 'ш'],
  [/Ch/g, 'Ч'],
  [/CH/g, 'Ч'],
  [/ch/g, 'ч'],
  [/Yo/g, 'Ё'],
  [/yo/g, 'ё'],
  [/Yu/g, 'Ю'],
  [/yu/g, 'ю'],
  [/Ya/g, 'Я'],
  [/ya/g, 'я'],
  [/Ye/g, 'Е'],
  [/ye/g, 'е'],
  [/Ng/g, 'Нг'],
];

const SINGLE: Record<string, string> = {
  A: 'А', a: 'а', B: 'Б', b: 'б', D: 'Д', d: 'д', E: 'Э', e: 'е', F: 'Ф', f: 'ф', G: 'Г', g: 'г', H: 'Ҳ', h: 'ҳ',
  I: 'И', i: 'и', J: 'Ж', j: 'ж', K: 'К', k: 'к', L: 'Л', l: 'л', M: 'М', m: 'м', N: 'Н', n: 'н', O: 'О', o: 'о',
  P: 'П', p: 'п', Q: 'Қ', q: 'қ', R: 'Р', r: 'р', S: 'С', s: 'с', T: 'Т', t: 'т', U: 'У', u: 'у', V: 'В', v: 'в',
  X: 'Х', x: 'х', Y: 'Й', y: 'й', Z: 'З', z: 'з', "'": 'ъ', 'ʼ': 'ъ',
};

export function latinToCyrillic(src: string): string {
  // {placeholder} va URL'larni o'zgartirmaymiz
  return src
    .split(/(\{[^}]+\}|https?:\/\/\S+|\b[A-Z]{1,3}\d+[\w-]*\b)/g)
    .map((part, i) => {
      if (i % 2 === 1) return part;
      // so'z boshidagi "e" → "э" (lekin "ye" → "е")
      let s = part.replace(/(^|[^A-Za-z'ʻ‘`])E/g, '$1Э').replace(/(^|[^A-Za-z'ʻ‘`])e/g, '$1э');
      for (const [re, rep] of MULTI) s = s.replace(re, rep);
      return s.replace(/[A-Za-z'ʼ]/g, (ch) => SINGLE[ch] ?? ch);
    })
    .join('');
}
