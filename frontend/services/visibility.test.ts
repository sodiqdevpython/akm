// O'qish qamrovi: mijoz asos dunyosini qamrovga keltirish va o'zgarishlarni filtrlash (server bilan bir xil qoida).
import { describe, expect, it } from 'vitest';
import { buildWorld, CURRENT_CAMPAIGN_ID, KOSONSOY_ID, SAMPLE_ORG_ID } from './mock/world';
import { worldState } from './dbStore';
import { createSource } from './source';
import { isMyNotification, readScopeFor, redactOrg, scopeChange, scopeChanges, scopeDataState, scopeKey } from './visibility';
import type { Change } from './overlay';

const world = worldState(buildWorld(new Date('2026-07-10T09:00:00+05:00')));

describe('readScopeFor', () => {
  it("boshqaruvchi va rahbar — cheklovsiz; tuman AKM — faqat o'zi; viloyat AKM — o'zi + tumanlari", () => {
    expect(readScopeFor({ role: 'manager', orgId: 'org-nl' }, world.orgs)).toBeNull();
    expect(readScopeFor({ role: 'leader', orgId: 'org-nl' }, world.orgs)).toBeNull();
    expect(readScopeFor({ role: 'akm', orgId: KOSONSOY_ID }, world.orgs)).toEqual({ orgId: KOSONSOY_ID, orgIds: [KOSONSOY_ID] });
    const reg = readScopeFor({ role: 'akm', orgId: SAMPLE_ORG_ID }, world.orgs)!;
    const districts = Object.values(world.orgs).filter((o) => o.parentId === SAMPLE_ORG_ID && o.level === 'district').map((o) => o.id);
    expect(districts.length).toBeGreaterThan(5);
    expect(reg.orgIds.sort()).toEqual([SAMPLE_ORG_ID, ...districts].sort());
    expect(reg.orgIds).toContain(KOSONSOY_ID);
    expect(reg.orgIds.some((id) => id.startsWith('org-d-fa'))).toBe(false);
    expect(scopeKey(null)).toBe('*');
  });
});

describe('scopeDataState (mijoz asos dunyosi)', () => {
  const scope = readScopeFor({ role: 'akm', orgId: KOSONSOY_ID }, world.orgs)!;
  const s = scopeDataState(world, scope);

  it("tuman AKM: boshqa tashkilotlar hisobotlari va generator parametrlari yo'q", () => {
    const subs = Object.values(s.submissions);
    expect(subs.length).toBeGreaterThan(0);
    expect(subs.every((x) => x.orgId === KOSONSOY_ID)).toBe(true);
    expect(Object.keys(s.genOrgs)).toEqual([KOSONSOY_ID]);
    // oldingi davrlar ham (oldingi davr tekshiruvlari uchun)
    expect(new Set(subs.map((x) => x.campaignId)).size).toBe(Object.keys(world.campaigns).length);
  });

  it("boshqa tashkilot qiymatini hisoblab bo'lmaydi; o'ziniki hisoblanadi", () => {
    const src = createSource(s);
    const own = s.submissions[`sub-${CURRENT_CAMPAIGN_ID}-${KOSONSOY_ID}-J4`];
    expect(Object.keys(src.materialize(own).values).length).toBeGreaterThan(0);
    const foreign = world.submissions[`sub-${CURRENT_CAMPAIGN_ID}-${SAMPLE_ORG_ID}-J1`];
    expect(foreign).toBeTruthy();
    expect(src.materialize(foreign).values).toEqual({});
  });

  it("tashkilotlar ma'lumotnomasi: qamrovdan tashqaridagilar — profil tafsilotlarisiz", () => {
    const other = s.orgs[SAMPLE_ORG_ID];
    expect(other.name).toBe(world.orgs[SAMPLE_ORG_ID].name);
    expect(other.regionId).toBe('nm');
    expect(other.profile.director.phone).toBeUndefined();
    expect(other.profile.contacts.phones).toEqual([]);
    expect(other.profile.photos).toEqual([]);
    expect(world.orgs[SAMPLE_ORG_ID].profile.director.phone).toBeTruthy();
    expect(s.orgs[KOSONSOY_ID]).toBe(world.orgs[KOSONSOY_ID]);
    expect(Object.keys(s.orgs).length).toBe(Object.keys(world.orgs).length);
  });

  it("bildirishnoma va moderatsiya — faqat o'ziniki", () => {
    expect(s.notifications.length).toBeGreaterThan(0);
    expect(s.notifications.every((n) => isMyNotification(n, 'akm', KOSONSOY_ID))).toBe(true);
    expect(s.notifications.some((n) => n.orgId === SAMPLE_ORG_ID || n.userRole !== 'akm')).toBe(false);
    expect(s.moderation.map((m) => m.orgId)).toEqual([KOSONSOY_ID]);
  });

  it("cheklovsiz qamrovda holat o'zgarmaydi", () => {
    expect(scopeDataState(world, null)).toBe(world);
  });
});

describe('scopeChange', () => {
  const scope = { orgId: KOSONSOY_ID, orgIds: [KOSONSOY_ID] };

  it("o'chirilgan yozuv: egasi noma'lum bo'lsa — yuborilmaydi, ma'lum bo'lsa — qamrov bo'yicha", () => {
    const del = (kind: Change['kind'], id: string): Change => ({ kind, id, data: null });
    expect(scopeChange(del('notification', 'n-x'), scope)).toBeNull();
    expect(scopeChange(del('notification', 'n-x'), scope, () => ({ userRole: 'akm', orgId: KOSONSOY_ID }))).not.toBeNull();
    expect(scopeChange(del('notification', 'n-x'), scope, () => ({ userRole: 'akm', orgId: SAMPLE_ORG_ID }))).toBeNull();
    expect(scopeChange(del('submission', 's-x'), scope, () => ({ orgId: SAMPLE_ORG_ID }))).toBeNull();
    expect(scopeChange(del('template', 't-x'), scope)).not.toBeNull();
  });

  it("e'lon: boshqa tashkilotlarga berilgan muddat uzaytirishlari olib tashlanadi; tashkilot — tahrir qilinadi", () => {
    const c = world.campaigns[CURRENT_CAMPAIGN_ID];
    const ext = (orgId: string | null) => ({ orgId, deadline: '2030-01-01T00:00:00+05:00', reason: 'sabab', at: c.opensAt, by: 'x' });
    const ch = scopeChange({ kind: 'campaign', id: c.id, data: { ...c, extensions: [ext(null), ext(KOSONSOY_ID), ext(SAMPLE_ORG_ID)] } }, scope)!;
    expect((ch.data as typeof c).extensions.map((e) => e.orgId)).toEqual([null, KOSONSOY_ID]);
    const org = scopeChanges([{ kind: 'org', id: SAMPLE_ORG_ID, data: world.orgs[SAMPLE_ORG_ID] }], scope)[0];
    expect(org.data).toEqual(redactOrg(world.orgs[SAMPLE_ORG_ID]));
  });
});
