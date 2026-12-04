// O'qish qamrovi (kim nimani ko'radi) — server (sinxronlash, amal javoblari) va mijoz (asos dunyo) uchun bitta qoida.
// React'siz: lib/server ham, brauzer ham import qiladi.
//
//  • boshqaruvchi, rahbar — hammasi (qamrov yo'q: null);
//  • tuman AKM — hisobot qiymatlari faqat o'z tashkilotiniki (barcha davrlar — oldingi davr tekshiruvlari uchun);
//  • viloyat AKM (org.level === 'region') — o'zi + o'z hududidagi tuman (shahar) AKMlari (hudud sahifasi yig'indilari);
//  • hammaga ochiq: shablonlar, e'lonlar (boshqa tashkilotlarga berilgan alohida muddat uzaytirishlarisiz), sozlamalar,
//    hududlar, tashkilotlar ma'lumotnomasi (qamrovdan tashqaridagilar — faqat nom/daraja/hudud, profil tafsilotlarisiz);
//  • bildirishnomalar va moderatsiya so'rovlari — faqat o'ziniki.
// Qamrovdan tashqaridagi tashkilotlarning reyting/o'rtacha ko'rsatkichlari — serverda hisoblanadi (/api/akm/results).

import type { AppNotification, Campaign, ModerationRequest, Organization, Role } from '@/types';
import type { Change, DataState } from './overlay';
import type { SubmissionRecord } from './mock/world';

export interface ReadScope {
  /** AKM o'z tashkiloti (bildirishnoma va moderatsiya egasi) */
  orgId: string;
  /** hisobot yozuvlari va qiymatlari ko'rinadigan tashkilotlar (o'zi + viloyat AKM uchun tumanlari) */
  orgIds: string[];
}

/** Bildirishnoma shu foydalanuvchiga tegishlimi (rol bo'yicha; AKM uchun — umumiy yoki o'z tashkilotiga) */
export function isMyNotification(n: Pick<AppNotification, 'userRole' | 'orgId'>, role: Role | null, orgId: string | null | undefined): boolean {
  if (n.userRole !== role) return false;
  return role !== 'akm' || !n.orgId || n.orgId === orgId;
}

/** Foydalanuvchi qamrovi; null — cheklovsiz (boshqaruvchi, rahbar) */
export function readScopeFor(p: { role: Role | null; orgId: string | null | undefined }, orgs: Record<string, Organization>): ReadScope | null {
  if (p.role !== 'akm') return null;
  const own = p.orgId ?? '';
  const org = orgs[own];
  const orgIds = [own];
  if (org?.level === 'region') {
    for (const o of Object.values(orgs)) if (o.level === 'district' && o.parentId === org.id) orgIds.push(o.id);
  }
  return { orgId: own, orgIds: orgIds.filter(Boolean) };
}

/** Qamrovni solishtirish kaliti (o'zgarsa — mijoz to'liq qayta sinxronlanadi) */
export function scopeKey(s: ReadScope | null): string {
  return s ? `${s.orgId}:${[...s.orgIds].sort().join(',')}` : '*';
}

/**
 * Qamrovdan tashqaridagi tashkilot: faqat ma'lumotnoma maydonlari (nom, daraja, hudud, holat). Direktor, telefonlar,
 * manzil tafsiloti, suratlar, o'zgarishlar tarixi va h.k. yuborilmaydi.
 */
export function redactOrg(o: Organization): Organization {
  return {
    id: o.id,
    level: o.level,
    parentId: o.parentId,
    name: o.name,
    shortName: o.shortName,
    type: o.type,
    regionId: o.regionId,
    status: o.status,
    history: [],
    profile: {
      fullName: o.profile?.fullName ?? o.name,
      director: { fullName: '', position: '' },
      directorHistory: [],
      address: { region: o.profile?.address?.region ?? '', district: o.profile?.address?.district ?? '', street: '' },
      contacts: { phones: [] },
      workingHours: [],
      photos: [],
      building: {},
      social: {},
      mobilePoints: [],
    },
  };
}

/** E'lon: boshqa tashkilotlarga berilgan alohida muddat uzaytirishlari (sabab matni bilan) olib tashlanadi */
export function redactCampaign(c: Campaign, scope: ReadScope): Campaign {
  if (!c.extensions?.some((e) => e.orgId !== null && !scope.orgIds.includes(e.orgId))) return c;
  return { ...c, extensions: c.extensions.filter((e) => e.orgId === null || scope.orgIds.includes(e.orgId)) };
}

/** Ro'yxat/hisobot yozuvining egasi (o'chirilgan yozuvlar uchun — ma'lumot null bo'lganda) */
export type OwnerOf = (kind: Change['kind'], id: string) => { orgId?: string | null; userRole?: Role } | undefined;

/**
 * O'zgarish shu qamrovda ko'rinadimi (va qanday ko'rinishda). null — yuborilmaydi.
 * O'chirilgan yozuv (data: null) egasi noma'lum bo'lsa — yuborilmaydi (id ham boshqa tashkilot haqida ma'lumot beradi).
 */
export function scopeChange(c: Change, scope: ReadScope, ownerOf?: OwnerOf): Change | null {
  const has = (orgId: string | null | undefined) => Boolean(orgId) && scope.orgIds.includes(orgId!);
  const deleted = c.data === null || c.data === undefined;
  switch (c.kind) {
    case 'submission': {
      const orgId = deleted ? ownerOf?.(c.kind, c.id)?.orgId : (c.data as Partial<SubmissionRecord>).orgId;
      return has(orgId) ? c : null;
    }
    case 'genOrg':
      return has(c.id) ? c : null;
    case 'org':
      return deleted || has(c.id) ? c : { ...c, data: redactOrg(c.data as Organization) };
    case 'notification': {
      const n = deleted ? ownerOf?.(c.kind, c.id) : (c.data as AppNotification);
      return n?.userRole && isMyNotification({ userRole: n.userRole, orgId: n.orgId ?? undefined }, 'akm', scope.orgId) ? c : null;
    }
    case 'moderation': {
      const orgId = deleted ? ownerOf?.(c.kind, c.id)?.orgId : (c.data as ModerationRequest).orgId;
      return orgId === scope.orgId ? c : null;
    }
    case 'campaign':
      return deleted ? c : { ...c, data: redactCampaign(c.data as Campaign, scope) };
    default:
      // shablonlar, sozlamalar — hammaga ochiq
      return c;
  }
}

export function scopeChanges(changes: Change[], scope: ReadScope | null, ownerOf?: OwnerOf): Change[] {
  if (!scope) return changes;
  const out: Change[] = [];
  for (const c of changes) {
    const v = scopeChange(c, scope, ownerOf);
    if (v) out.push(v);
  }
  return out;
}

/** Holatni qamrovga keltiradi (mijoz: asos dunyo). Qamrovdan tashqaridagi hisobotlar va generator parametrlari tashlanadi. */
export function scopeDataState<T extends DataState>(state: T, scope: ReadScope | null): T {
  if (!scope) return state;
  const ids = new Set(scope.orgIds);
  const submissions: Record<string, SubmissionRecord> = {};
  for (const [id, s] of Object.entries(state.submissions)) if (ids.has(s.orgId)) submissions[id] = s;
  const genOrgs: DataState['genOrgs'] = {};
  for (const [id, g] of Object.entries(state.genOrgs)) if (ids.has(id)) genOrgs[id] = g;
  const orgs: Record<string, Organization> = {};
  for (const [id, o] of Object.entries(state.orgs)) orgs[id] = ids.has(id) ? o : redactOrg(o);
  const campaigns: Record<string, Campaign> = {};
  for (const [id, c] of Object.entries(state.campaigns)) campaigns[id] = redactCampaign(c, scope);
  return {
    ...state,
    submissions,
    genOrgs,
    orgs,
    campaigns,
    notifications: state.notifications.filter((n) => isMyNotification(n, 'akm', scope.orgId)),
    moderation: state.moderation.filter((m) => m.orgId === scope.orgId),
  };
}
