// Audit tuzatishlari uchun regressiya testlari.

import { describe, expect, it } from 'vitest';
import { seedSamples, seedScoringSettings, seedTemplates } from '@/lib/seed';
import { lateDays, templateScore } from '@/lib/scoring';
import { remapReferences } from '@/lib/templates/refactor';
import { IncrementalValidator, validate, type TemplateInput } from './engine';
import { evalExpr } from './expr';

const templates = seedTemplates();
const settings = seedScoringSettings();
const samples = seedSamples(templates);
const tpl = (code: string) => templates.find((t) => t.code === code)!;
const inputFor = (code: string): TemplateInput => {
  const s = samples.find((x) => x.code === code && x.period === '2026-H1')!;
  return { template: tpl(code), values: s.values, dynamicRows: s.dynamicRows, period: '2026-H1' };
};

describe('ifodalar', () => {
  it("noma'lum shartning inkori ham noma'lum (shart bajarilmagan)", () => {
    expect(evalExpr('!(x > 0)', () => null)).toBeNull();
    expect(evalExpr('!(x > 0)', () => 5)).toBe(false);
  });
});

describe('inkremental tekshiruv', () => {
  it("0.001 dan kichik o'zgarish ham qoidani qayta ishga tushiradi (butun son qoidasi)", () => {
    const cur = inputFor('J6');
    const v = new IncrementalValidator({ current: cur, settings });
    const values = structuredClone(cur.values);
    values['1.1'] = { ...values['1.1'], 'amaldagi.kishi': 1.0005 };
    const { findings } = v.update(values);
    const full = validate({ current: { ...cur, values }, settings }).findings;
    expect(findings.map((f) => f.key).sort()).toEqual(full.map((f) => f.key).sort());
  });
});

describe('ball', () => {
  it("majburiy katak qoidasi 0 jarimaga o'zgartirilsa — to'liqlik savati ayirmaydi", () => {
    const f = { ruleId: 'X-G-REQ', ruleType: 'required', severity: 'error', penalty: 0, key: 'k', message: '' } as never;
    expect(templateScore([f, f], settings).emptyRequired.count).toBe(0);
    const g = { ...(f as object), penalty: 3 } as never;
    expect(templateScore([g, g], settings).emptyRequired.count).toBe(2);
  });

  it('kechikish Asia/Tashkent kalendar kunlarida', () => {
    expect(lateDays('2026-10-03T17:59:00+05:00', '2026-10-03T18:00:00+05:00')).toBe(0);
    expect(lateDays('2026-10-03T23:00:00+05:00', '2026-10-03T18:00:00+05:00')).toBe(1);
    // 5-oktabr 02:00 Toshkent = 4-oktabr 21:00 UTC — baribir 2 kun
    expect(lateDays('2026-10-05T02:00:00+05:00', '2026-10-03T18:00:00+05:00')).toBe(2);
  });
});

describe('konstruktor: havolalarni yangilash', () => {
  it('ustun guruhi kaliti o\'zgarsa — qoidalar va formulalar ham yangilanadi', () => {
    const t = tpl('J2');
    const renamed = { ...t, columns: t.columns.map((c) => (c.key === 'toifa' ? { ...c, key: 'cat' } : c)) };
    const out = remapReferences(renamed, new Map(), new Map([['toifa', 'cat']]));
    const colSum = out.rules.find((r) => r.type === 'col_sum')!;
    expect(colSum.of).toEqual(['cat.*']);
    expect(JSON.stringify(out.rules)).not.toContain('toifa');
  });

  it("qator kodlari bir vaqtda almashtiriladi (qayta raqamlash), boshqa shablon havolalari tegilmaydi", () => {
    const t = tpl('J1');
    const out = remapReferences(t, new Map([['1', '2'], ['2', '1']]), new Map());
    const r01 = out.rules.find((r) => r.id === 'J1-R01')!;
    expect([r01.left, r01.right]).toEqual(['1', '2']);
    const r03 = out.rules.find((r) => r.id === 'J1-R03')!;
    expect(r03.left).toBe('J9:org/fond.nomda');
    expect(r03.right).toBe('J1:2/kitob.nomda');
  });

  it('natijaviy shablon tekshiruvi — nomi o\'zgargan ustun bilan ham xuddi shunday topilmalar', () => {
    const t = tpl('J2');
    const before = validate({ current: inputFor('J2'), settings }).findings.length;
    const renamed = remapReferences({ ...t, columns: t.columns.map((c) => (c.key === 'toifa' ? { ...c, key: 'cat' } : c)) }, new Map(), new Map([['toifa', 'cat']]));
    const values = Object.fromEntries(
      Object.entries(inputFor('J2').values).map(([r, cols]) => [r, Object.fromEntries(Object.entries(cols).map(([c, v]) => [c.startsWith('toifa.') ? `cat.${c.slice(6)}` : c, v]))]),
    );
    const after = validate({ current: { template: renamed, values, period: '2026-H1' }, settings }).findings.length;
    expect(after).toBe(before);
  });
});
