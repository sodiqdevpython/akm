import { describe, expect, it } from 'vitest';
import { evaluate, orgCampaignResult } from '../evaluation';
import { createSource, type SourceState } from '../source';
import { buildWorld, CURRENT_CAMPAIGN_ID, KOSONSOY_ID, SAMPLE_ORG_ID } from './world';

const t0 = performance.now();
const world = buildWorld(new Date('2026-09-27T10:00:00+05:00'));
const buildMs = performance.now() - t0;

const state: SourceState = {
  templates: Object.fromEntries(world.templates.map((t) => [t.id, t])),
  campaigns: Object.fromEntries(world.campaigns.map((c) => [c.id, c])),
  submissions: Object.fromEntries(world.submissions.map((s) => [s.id, s])),
  orgs: Object.fromEntries(world.orgs.map((o) => [o.id, o])),
  genOrgs: world.genOrgs,
  settings: world.settings,
};
const src = createSource(state);

describe('mock dunyo', () => {
  it('14 hudud, 189 tuman/shahar, jami 203 monitoring obyekti', () => {
    expect(world.regions).toHaveLength(14);
    expect(world.orgs.filter((o) => o.level === 'region')).toHaveLength(14);
    expect(world.orgs.filter((o) => o.level === 'district')).toHaveLength(189);
    expect(world.orgs.filter((o) => o.level === 'district' && o.regionId === 'nm').map((o) => o.shortName.split(' ')[0])).toContain('Kosonsoy');
  });

  it("joriy e'lon: 203 × 9 hisobot, muddat +5 kun", () => {
    const cur = world.submissions.filter((s) => s.campaignId === CURRENT_CAMPAIGN_ID);
    expect(cur).toHaveLength(203 * 9);
    const c = world.campaigns.find((x) => x.id === CURRENT_CAMPAIGN_ID)!;
    expect(c.deadline.slice(0, 10)).toBe('2026-10-02');
  });

  it("tashkilotlar bo'yicha holatlar taqsimoti ~60/15/10/10/5", () => {
    const cur = world.submissions.filter((s) => s.campaignId === CURRENT_CAMPAIGN_ID);
    const byOrg = new Map<string, string[]>();
    for (const s of cur) byOrg.set(s.orgId, [...(byOrg.get(s.orgId) ?? []), s.status]);
    const group = (st: string[]) =>
      st.every((x) => x === 'not_started') ? 'not_started'
        : st.includes('returned') ? 'returned'
          : st.includes('draft') || st.includes('not_started') ? 'draft'
            : st.some((x) => x === 'submitted' || x === 'in_review') ? 'in_review' : 'accepted';
    const counts: Record<string, number> = {};
    for (const st of byOrg.values()) counts[group(st)] = (counts[group(st)] ?? 0) + 1;
    const share = (k: string) => (counts[k] ?? 0) / byOrg.size;
    expect(share('accepted')).toBeGreaterThan(0.45);
    expect(share('in_review')).toBeGreaterThan(0.08);
    expect(share('returned')).toBeGreaterThan(0.06);
    expect(share('draft')).toBeGreaterThan(0.06);
    expect(share('not_started')).toBeGreaterThan(0.02);
  });

  it('dunyo tez quriladi', () => {
    expect(buildMs).toBeLessThan(1500);
  });
});

describe('generator: xatosiz hisobotlar dvigateldan toza o\'tadi', () => {
  const clean = world.submissions.filter(
    (s) => s.gen && s.gen.errors.length === 0 && s.gen.fill === undefined && s.status !== 'missed' && s.orgId !== SAMPLE_ORG_ID,
  );
  const sample = clean.filter((_, i) => i % 7 === 0);

  it(`${sample.length} ta tanlangan hisobotda xato/ogohlantirish yo'q`, () => {
    const bad: string[] = [];
    for (const s of sample) {
      const ev = evaluate(src, s.id)!;
      const f = ev.findings.filter((x) => x.severity !== 'info');
      if (f.length) bad.push(`${s.id}: ${f.slice(0, 3).map((x) => `${x.ruleId}@${x.where}`).join(', ')}`);
    }
    expect(bad.slice(0, 15)).toEqual([]);
  });

  it("kiritilgan xatolar real qoidalar bilan ushlanadi", () => {
    const withErr = world.submissions.filter((s) => s.campaignId === CURRENT_CAMPAIGN_ID && s.gen && s.gen.errors.length && !s.gen.fill).slice(0, 80);
    let caught = 0;
    for (const s of withErr) {
      const ev = evaluate(src, s.id)!;
      if (ev.findings.some((f) => f.severity !== 'info')) caught++;
    }
    expect(caught / withErr.length).toBeGreaterThan(0.85);
  });
});

describe("to'ldirilganlik qoidalari seed ma'lumotlarini buzmaydi", () => {
  it("yuborilgan/qabul qilingan hisobotlarda bo'sh yoki kam to'ldirilgan topilma yo'q; qoralamalar bo'sh emas", () => {
    const bad: string[] = [];
    const cur = world.submissions.filter((s) => s.campaignId === CURRENT_CAMPAIGN_ID && s.status !== 'not_started' && s.status !== 'missed');
    for (const s of cur.filter((_, i) => i % 3 === 0)) {
      const ev = evaluate(src, s.id)!;
      const hit = ev.findings.filter((f) => f.ruleType === 'not_empty' || (f.ruleType === 'min_fill' && s.status !== 'draft'));
      if (hit.length) bad.push(`${s.id} (${s.status}): ${hit.map((f) => f.ruleId).join(', ')}`);
    }
    expect(bad).toEqual([]);
  });
});

describe('demo tashkilotlar', () => {
  it('Nodirabegim AKM 2026-H1: seed qiymatlari, fixture topilmalari', () => {
    const j2 = evaluate(src, `sub-${CURRENT_CAMPAIGN_ID}-${SAMPLE_ORG_ID}-J2`)!;
    expect(j2.score.total).toBe(97);
    const j3 = evaluate(src, `sub-${CURRENT_CAMPAIGN_ID}-${SAMPLE_ORG_ID}-J3`)!;
    expect(j3.findings.filter((f) => f.ruleId === 'J3-R03').map((f) => f.where)).toEqual(['9.1.4/masofa']);
    const j6 = evaluate(src, `sub-${CURRENT_CAMPAIGN_ID}-${SAMPLE_ORG_ID}-J6`)!;
    expect(j6.score.total).toBe(40);
    const j1 = evaluate(src, `sub-${CURRENT_CAMPAIGN_ID}-${SAMPLE_ORG_ID}-J1`)!;
    expect(j1.score.total).toBe(100);
  });

  it('Kosonsoy: qaytarilgan J5 da havola xatosi bor', () => {
    const j5 = evaluate(src, `sub-${CURRENT_CAMPAIGN_ID}-${KOSONSOY_ID}-J5`)!;
    expect(j5.findings.some((f) => f.ruleId === 'J5-R01')).toBe(true);
  });

  it("barcha 203 tashkilot uchun e'lon bali < 3 s", () => {
    const t = performance.now();
    const orgs = world.orgs.filter((o) => o.level !== 'national');
    const res = orgs.map((o) => orgCampaignResult(src, CURRENT_CAMPAIGN_ID, o.id));
    const ms = performance.now() - t;
    expect(res.filter(Boolean)).toHaveLength(203);
    expect(ms).toBeLessThan(3000);
    console.log(`203 tashkilot bahosi: ${ms.toFixed(0)} ms`);
  });
});
