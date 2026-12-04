import { describe, expect, it } from 'vitest';
import { seedSamples, seedTemplates } from '@/lib/seed';
import { prepare } from '@/lib/validation/engine';
import { computeKpis, subscriptionYears } from './index';

// 11-bo'lim jadvalidagi Nodirabegim AKM 2026-H1 qiymatlari
describe('KPI — Nodirabegim AKM 2026-H1', () => {
  const templates = seedTemplates();
  const data = Object.fromEntries(
    seedSamples(templates)
      .filter((s) => s.period === '2026-H1')
      .map((s) => [s.code, prepare({ template: templates.find((t) => t.code === s.code)!, values: s.values, dynamicRows: s.dynamicRows }).grid.values]),
  );
  const k = computeKpis({ data });

  it('bir foydalanuvchiga tashriflar 70 860 ÷ 12 953 = 5,47', () => expect(k.visits_per_user).toBeCloseTo(5.47, 2));
  it('fond aylanishi 266 837 ÷ 634 227 = 0,42', () => expect(k.turnover).toBeCloseTo(0.42, 2));
  it('fond yangilanishi 0,33%', () => expect(k.renewal).toBeCloseTo(0.33, 2));
  it('masofaviy xizmatlar ulushi 2,3%', () => expect(k.remote_share).toBeCloseTo(2.3, 1));
  it("onlayn a'zolik ulushi 0%", () => expect(k.online_share).toBe(0));
  it('raqamlashtirish: 1 574 nashr, 430 113 sahifa', () => {
    expect(k.digitized).toBe(1574);
    expect(k.pages).toBe(430113);
  });
  it('vakansiya darajasi 5,6%', () => expect(k.vacancy).toBeCloseTo(5.56, 1));
  it('sohaviy kadrlar ulushi 50,4%', () => expect(k.specialists).toBeCloseTo(50.4, 1));
  it('ijtimoiy tarmoq auditoriyasi 14 900', () => expect(k.social).toBe(14900));
});

describe("Obuna dinamikasi — faqat teng oraliqlar (Y7)", () => {
  const J10 = { org: { 'y2027.mahalliy.gazeta': 121, 'y2026.mahalliy.gazeta': 110, 'y2025.mahalliy.gazeta': 100 } };
  it('yil oxirida tugaydigan davr: yillar davrdan olinadi', () => {
    expect(computeKpis({ data: { J10 }, period: '2026-H2' }).subscriptions).toBeCloseTo(10, 10);
    expect(computeKpis({ data: { J10 }, period: '2027-Y' }).subscriptions).toBeCloseTo(10, 10);
    expect(computeKpis({ data: { J10 }, period: '2026-Q4' }).subscriptions).toBeCloseTo(10, 10);
    expect(subscriptionYears('2026-H2')).toEqual({ cur: 'y2026', prev: 'y2025' });
  });
  it("yil boshidan (H1) ↔ to'liq yil solishtirilmaydi — null", () => {
    expect(computeKpis({ data: { J10 }, period: '2026-H1' }).subscriptions).toBeNull();
    expect(computeKpis({ data: { J10 }, period: '2026-Q2' }).subscriptions).toBeNull();
    expect(computeKpis({ data: { J10 } }).subscriptions).toBeNull();
  });
});
