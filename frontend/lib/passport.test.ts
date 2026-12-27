import { describe, expect, it } from 'vitest';
import type { PassportField, PassportOrg } from '@/services/passports';
import { changesOf, groupByLocation, mapLink, parseText, searchOrgs, showValue, toText } from './passport';

const field = (over: Partial<PassportField>): PassportField => ({
  key: 'seats',
  label: '',
  kind: 'int',
  unit: '',
  value: null,
  auto: null,
  source: null,
  filled: 0,
  total: 1,
  formula: null,
  editable: true,
  ...over,
});
const org = (over: Partial<PassportOrg>): PassportOrg => ({
  id: '1',
  name: '',
  shortName: '',
  type: 'Tuman AKM',
  level: 'district',
  sigla: null,
  regionId: 'nm',
  districtId: null,
  districtName: null,
  address: '',
  location: null,
  mapUrl: null,
  summary: { population: null, fund: null, users: null, computers: null, area: null },
  ...over,
});

describe('qiymatlar', () => {
  it("bo'sh, son va «Ha / Yo'q» ko'rinishi", () => {
    expect([null, 0, 14020.8, true, false].map((value) => showValue(field({ value })))).toEqual(['—', '0', '14 020,8', 'Ha', "Yo'q"]);
  });

  it("ko'rsatilgan matn o'zgarishsiz qaytib o'qiladi", () => {
    for (const value of [0, 1234567, 443.6, null]) expect(parseText(toText(value), field({ kind: 'decimal' }), 'region')).toEqual({ value });
    for (const value of [true, false]) expect(parseText(toText(value), field({ kind: 'flag' }), 'organization')).toEqual({ value });
  });

  it('yaroqsiz kiritma xato beradi', () => {
    for (const text of ['-5', 'abc', '1.2.3', '1e5']) expect(parseText(text, field({}), 'region')).toEqual({ error: 'Son kiriting' });
    expect(parseText('1,5', field({}), 'region')).toEqual({ error: 'Butun son kiriting' });
    expect(parseText('1,5', field({ kind: 'decimal' }), 'region')).toEqual({ value: 1.5 });
    // hududda «ha / yo'q» maydoni — son
    expect(parseText('3', field({ kind: 'flag' }), 'district')).toEqual({ value: 3 });
  });

  it("faqat o'zgargan maydonlar yuboriladi; bo'shatilgani — null", () => {
    const fields = [field({ key: 'a', value: 5 }), field({ key: 'b', value: 6 }), field({ key: 'c', value: 7 }), field({ key: 'd' })];
    expect(changesOf({ a: '5', b: '', c: ' 8 ', d: 'x' }, fields, 'region')).toEqual({ values: { b: null, c: 8 }, errors: { d: 'Son kiriting' } });
    expect(changesOf({ a: '5,0' }, fields, 'region')).toEqual({ values: {}, errors: {} });
  });
});

describe('qidiruv', () => {
  const regions = new Map([
    ['nm', 'Namangan viloyati'],
    ['qq', "Qoraqalpog'iston Respublikasi"],
  ]);
  const orgs = [
    org({ id: '1', shortName: "Qo'ng'irot TAKM", regionId: 'qq', sigla: 'XAA' }),
    org({ id: '2', shortName: 'Chust TAKM', sigla: 'XAB', address: "Namangan ko'chasi" }),
    org({ id: '3', shortName: 'Namangan TAKM', sigla: 'XAC' }),
  ];
  const find = (q: string) => searchOrgs(orgs, regions, q).map((o) => o.id);

  it("nom (tutuq belgisi qanday yozilsa ham), sigla va viloyat bo'yicha", () => {
    expect(find('qoʻngʻirot')).toEqual(['1']);
    expect(find('qongirot')).toEqual(['1']);
    expect(find('xab')).toEqual(['2']);
    expect(find('namangan')).toEqual(['3', '2']);
    expect(find('chust namangan')).toEqual(['2']);
    expect(find('  ')).toEqual([]);
  });
});

describe('xarita', () => {
  it('bir xil koordinata — bitta nuqta; koordinatasizi tushib qoladi', () => {
    const at = { lat: 41, lng: 71 };
    const groups = groupByLocation([org({ id: '1', location: at }), org({ id: '2', location: { ...at } }), org({ id: '3', location: { lat: 42, lng: 71 } }), org({ id: '4' })]);
    expect(groups.map((g) => g.orgs.map((o) => o.id))).toEqual([['1', '2'], ['3']]);
  });

  it("havola: aniq nuqta ustun, koordinata bo'lmasa — hujjatdagi http(s) havola", () => {
    const location = { lat: 41.5, lng: 71.25 };
    expect(mapLink({ mapUrl: 'https://maps.app.goo.gl/x', location })).toBe('https://www.google.com/maps/search/?api=1&query=41.5,71.25');
    expect(mapLink({ mapUrl: 'https://maps.app.goo.gl/x', location: null })).toBe('https://maps.app.goo.gl/x');
    expect(mapLink({ mapUrl: 'javascript:alert(1)', location: null })).toBeNull();
    expect(mapLink({ mapUrl: null, location: null })).toBeNull();
  });
});
