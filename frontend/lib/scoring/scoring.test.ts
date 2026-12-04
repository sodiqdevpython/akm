import { describe, expect, it } from 'vitest';
import { seedScoringSettings, seedTemplates } from '@/lib/seed';
import { validate } from '@/lib/validation/engine';
import type { Finding, Justification } from '@/types';
import { justificationState, scoreImpacts, templateScore } from '.';

const settings = seedScoringSettings();
const templates = seedTemplates();
const tpl = (code: string) => templates.find((t) => t.code === code)!;

const warn = (i: number, extra: Partial<Finding> = {}): Finding => ({
  key: `R-W@${i}/a`,
  ruleId: 'R-W',
  ruleType: 'period_change',
  templateCode: 'J1',
  severity: 'warning',
  penalty: 2,
  cells: [`J1:${i}/a`],
  where: `${i}/a`,
  expected: 100,
  actual: 150,
  diff: 50,
  message: "O'zgarish katta",
  stamp: 'v1',
  ...extra,
});

const err = (i: number): Finding => ({ ...warn(i), key: `R-E@${i}/a`, ruleId: 'R-E', ruleType: 'tree_sum', severity: 'error', penalty: 5, stamp: undefined });

const just = (f: Finding, status: Justification['status'], valueStamp?: string): Justification => ({
  id: `j-${f.key}`,
  findingKey: f.key,
  ruleId: f.ruleId,
  text: 'Fond hisobdan chiqarildi',
  author: 'AKM',
  createdAt: '2026-09-01T10:00:00+05:00',
  status,
  valueStamp,
});

describe('asoslash izohi va qiymat o\'zgarishi (eskirish)', () => {
  it('qabul qilingan izoh shu qiymat uchun — ball qaytariladi', () => {
    const f = warn(1);
    const s = templateScore([f], settings, [just(f, 'accepted', 'v1')]);
    expect(s.total).toBe(100);
    expect(justificationState(just(f, 'accepted', 'v1'), f)).toBe('accepted');
  });

  it("qiymat o'zgargach izoh eskiradi — ball qaytarilmaydi", () => {
    const changed = warn(1, { actual: 170, stamp: 'v2' });
    const j = just(changed, 'accepted', 'v1');
    expect(justificationState(j, changed)).toBe('stale');
    expect(templateScore([changed], settings, [j]).total).toBe(98);
    // kutilayotgan izoh ham eskiradi
    expect(justificationState(just(changed, 'pending', 'v1'), changed)).toBe('stale');
    // rad etilgan izoh — rad etilganligicha
    expect(justificationState(just(changed, 'rejected', 'v1'), changed)).toBe('rejected');
  });

  it("muhrsiz eski izohlar (yoki muhrsiz topilma) amalda deb hisoblanadi", () => {
    const f = warn(1);
    expect(templateScore([f], settings, [just(f, 'accepted')]).total).toBe(100);
    const legacy = warn(1, { stamp: undefined });
    expect(templateScore([legacy], settings, [just(legacy, 'accepted', 'v1')]).total).toBe(100);
  });

  it("dvigatel muhri: qiymat o'zgarsa topilma kaliti o'sha, muhr boshqa", () => {
    // J1: 3.1 = 3.1.1 + 3.1.2 (tree_sum)
    const col = 'kitob.nusxada';
    const run = (child: number) =>
      validate({ current: { template: tpl('J1'), values: { '3.1': { [col]: 10 }, '3.1.1': { [col]: child }, '3.1.2': { [col]: 1 } } }, settings }).findings.find(
        (f) => f.ruleId === 'J1-AUTO-SUM-3.1',
      )!;
    const a = run(3);
    const b = run(4);
    const same = run(3);
    expect(a.key).toBe(b.key);
    expect(typeof a.stamp).toBe('string');
    expect(b.stamp).not.toBe(a.stamp);
    expect(same.stamp).toBe(a.stamp);
  });
});

describe("panel uchun ayirmalar ballga mos (qoida bo'yicha maks −15)", () => {
  it("bitta qoidaning 10 ta xatosi: har biri −5, jami −15; sarlavha = 100 − ball", () => {
    const findings = Array.from({ length: 10 }, (_, i) => err(i));
    const imp = scoreImpacts(findings, settings);
    expect(imp.score.total).toBe(85);
    expect(imp.bySeverity.error).toBe(15);
    const one = imp.byKey.get(findings[0].key)!;
    expect(one.penalty).toBe(5);
    expect(one.capped).toBe(true);
    expect(one.cap).toBe(settings.perRuleCap);
    expect(one.ruleTotal).toBe(15);
  });

  it("bo'sh majburiy kataklar: har biri −1 (jarima 5 emas), jami maks −10", () => {
    const req = (i: number): Finding => ({ ...err(i), key: `G-REQ@${i}/a`, ruleId: 'J1-G-REQ', ruleType: 'required', penalty: 5 });
    const findings = [...Array.from({ length: 14 }, (_, i) => req(i)), warn(1), warn(2)];
    const imp = scoreImpacts(findings, settings);
    expect(imp.byKey.get(findings[0].key)!.penalty).toBe(settings.emptyRequiredCell.penalty);
    expect(imp.byKey.get(findings[0].key)!.capped).toBe(true);
    expect(imp.bySeverity.error).toBe(10);
    expect(imp.bySeverity.warning).toBe(4);
    const sum = Object.values(imp.bySeverity).reduce((a, b) => a + b, 0);
    expect(sum).toBe(imp.score.base - imp.score.total);
  });

  it('qabul qilingan (eskirmagan) izohli ogohlantirish — ayirma qaytarilgan', () => {
    const f = warn(1);
    const imp = scoreImpacts([f, warn(2)], settings, [just(f, 'accepted', 'v1')]);
    expect(imp.byKey.get(f.key)!.restored).toBe(true);
    expect(imp.bySeverity.warning).toBe(2);
  });

  it("bo'sh shakl: −100, cheklov qo'llanmaydi", () => {
    const f = validate({ current: { template: tpl('J1'), values: {} }, settings }).findings;
    const imp = scoreImpacts(f, settings);
    expect(imp.score.total).toBe(0);
    expect(imp.bySeverity.block).toBe(100);
  });
});
