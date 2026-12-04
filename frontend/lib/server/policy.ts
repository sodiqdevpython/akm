// Ruxsatlar (RBAC) — har bir amal uchun aniq ro'yxat: qaysi rollar, argumentlar shakli va qamrov (scope) tekshiruvi.
// Ro'yxatda yo'q amal rad etiladi. Tekshiruv joriy server holati bo'yicha (masalan, hisobot qaysi tashkilotniki).
//
// Rollar:
//  • akm      — faqat o'z tashkilotining hisobotlari (to'ldirish, izoh, biriktirma, asoslash, yuborish) va profili
//               (muhim maydonlar moderatsiyaga ketadi; moderatsiyani chetlab o'tish mumkin emas);
//  • manager  — ko'rib chiqish, e'lonlar, shablonlar, sozlamalar, tashkilotlar va moderatsiya;
//  • leader   — faqat o'qish (o'z bildirishnomalarini o'qilgan deb belgilashdan tashqari).
// Hamma rollar: muddat eslatmalarini sinxronlash (deterministik, takrorlanmaydi).

import type { AppNotification, Role } from '@/types';
import { z } from '@/lib/zod';
import type { DbState } from '@/services/dbStore';
import { isMyNotification } from '@/services/api';
import { demoEnabled } from './config';

export interface Principal {
  userId: string;
  role: Role;
  orgId: string | null;
}

export type PolicyDecision = { ok: true; args: unknown[] } | { ok: false; status: 400 | 403; error: string };

type Scope = (p: Principal, args: unknown[], s: DbState) => string | null;

interface Rule {
  roles: Role[];
  args: z.ZodType<unknown[]>;
  scope?: Scope;
  demoOnly?: boolean;
}

export const FORBIDDEN = "Bu amal uchun ruxsat yo'q";

/* ───────────── argument sxemalari ───────────── */

const id = z.string().min(1).max(200);
const text = (max: number) => z.string().max(max);
const opt = <T extends z.ZodType>(t: T) => z.optional(z.nullable(t));
const obj = z.looseObject({});
const valueGrid = z.record(z.string().max(200), z.record(z.string().max(300), z.unknown()));
const dynRows = z.record(z.string().max(200), z.array(z.unknown()));
const isoDate = z.string().min(10).max(40);
const campaignDraft = z.looseObject({
  title: text(300),
  period: text(20),
  templateIds: z.array(z.looseObject({ templateId: id, version: z.number() })).max(100),
  audience: z.looseObject({ levels: z.array(z.enum(['national', 'region', 'district'])), regionIds: z.optional(z.array(id)), orgIds: z.optional(z.array(id)) }),
  opensAt: isoDate,
  deadline: isoDate,
  reminders: z.array(z.number()).max(20),
  latePolicy: obj,
});
const template = z.looseObject({ id, code: text(12), title: text(500), columns: z.array(z.unknown()), rows: z.array(z.unknown()), rules: z.array(z.unknown()) });
const finding = z.looseObject({ key: text(500), ruleId: text(200) });
/** AKM profil yo'li: faqat `profile.*` va moderatsiyadagi maydonlar; segmentlar — oddiy identifikatorlar */
const SAFE_SEGMENT = /^[A-Za-z0-9_]{1,60}$/;
const AKM_TOP_FIELDS = new Set(['name', 'shortName', 'type', 'parentId']);
const BAD_SEGMENTS = new Set(['__proto__', 'constructor', 'prototype']);

function validPath(path: string, akm: boolean): boolean {
  const parts = path.split('.');
  if (!parts.length || parts.length > 6 || parts.some((p) => !SAFE_SEGMENT.test(p) || BAD_SEGMENTS.has(p))) return false;
  if (!akm) return true;
  return parts[0] === 'profile' ? parts.length > 1 : parts.length === 1 && AKM_TOP_FIELDS.has(parts[0]);
}

/* ───────────── qamrov tekshiruvlari ───────────── */

const subOrg = (s: DbState, subId: unknown) => (typeof subId === 'string' ? s.submissions[subId]?.orgId : undefined);

/** AKM: hisobot (args[i]) o'z tashkilotiniki bo'lishi shart */
const ownSubmission =
  (i = 0): Scope =>
  (p, args, s) => {
    const org = subOrg(s, args[i]);
    if (!org) return 'Hisobot topilmadi';
    return p.role === 'akm' && org !== p.orgId ? 'Bu hisobot sizning tashkilotingizga tegishli emas' : null;
  };

const ownSubmissions: Scope = (p, args, s) => {
  for (const sid of args[0] as string[]) {
    const org = subOrg(s, sid);
    if (!org) return 'Hisobot topilmadi';
    if (p.role === 'akm' && org !== p.orgId) return 'Bu hisobot sizning tashkilotingizga tegishli emas';
  }
  return null;
};

const myNotifications =
  (ids: (args: unknown[]) => string[]): Scope =>
  (p, args, s) => {
    const byId = new Map<string, AppNotification>(s.notifications.map((n) => [n.id, n]));
    for (const nid of ids(args)) {
      const n = byId.get(nid);
      if (n && !isMyNotification(n, p.role, p.orgId)) return 'Bu bildirishnoma sizga tegishli emas';
    }
    return null;
  };

/* ───────────── amallar jadvali ───────────── */

const M: Role[] = ['manager'];
const A: Role[] = ['akm'];
const ALL: Role[] = ['akm', 'manager', 'leader'];

export const POLICY: Record<string, Rule> = {
  // Hisobotlar (AKM — o'z tashkiloti)
  'reportsApi.saveValues': { roles: A, args: z.tuple([id, valueGrid, opt(dynRows)]), scope: ownSubmission() },
  'reportsApi.addComment': {
    roles: A,
    args: z.tuple([id, z.looseObject({ cell: text(300), text: text(4000), kind: z.enum(['akm', 'na_reason']) })]),
    scope: ownSubmission(),
  },
  'reportsApi.resolveComment': { roles: ['akm', 'manager'], args: z.tuple([id, id]), scope: ownSubmission() },
  'reportsApi.addAttachment': {
    roles: A,
    args: z.tuple([
      id,
      // fayl o'zi brauzer IndexedDB'sida — bazaga faqat havola (data URL emas)
      z.looseObject({ name: text(300), size: z.number().nonnegative(), mime: text(200), dataUrl: opt(z.string().max(300).refine((v) => !v.startsWith('data:'), 'data URL qabul qilinmaydi')) }),
      opt(text(200)),
    ]),
    scope: ownSubmission(),
  },
  'reportsApi.removeAttachment': { roles: A, args: z.tuple([id, id]), scope: ownSubmission() },
  'reportsApi.justify': { roles: A, args: z.tuple([id, finding, text(4000)]), scope: ownSubmission() },
  'reportsApi.submit': { roles: A, args: z.tuple([z.array(id).min(1).max(50)]), scope: ownSubmissions },

  // Ko'rib chiqish (boshqaruvchi)
  'reviewApi.startReview': { roles: M, args: z.tuple([id]) },
  'reviewApi.decideJustification': { roles: M, args: z.tuple([id, id, z.boolean(), opt(text(4000))]) },
  'reviewApi.accept': { roles: M, args: z.tuple([id, opt(text(4000))]) },
  'reviewApi.bulkAccept': { roles: M, args: z.tuple([z.array(id).max(20_000)]) },
  'reviewApi.return': { roles: M, args: z.tuple([id, text(4000), z.array(z.object({ cell: text(300), text: text(4000) })).max(500)]) },
  'reviewApi.commentCell': { roles: M, args: z.tuple([id, text(300), text(4000)]) },

  // E'lonlar
  'campaignsApi.create': { roles: M, args: z.tuple([campaignDraft, z.boolean()]) },
  'campaignsApi.update': { roles: M, args: z.tuple([id, campaignDraft]) },
  'campaignsApi.remove': { roles: M, args: z.tuple([id]) },
  'campaignsApi.publish': { roles: M, args: z.tuple([id]) },
  'campaignsApi.extend': { roles: M, args: z.tuple([id, z.nullable(id), isoDate, text(2000)]) },
  'campaignsApi.close': { roles: M, args: z.tuple([id, opt(z.object({ includeExtended: z.optional(z.boolean()) }))]) },
  'campaignsApi.remind': { roles: M, args: z.tuple([id, z.array(id).max(5000)]) },
  'campaignsApi.simulateResponses': { roles: M, args: z.tuple([id, opt(z.number().min(0).max(1))]), demoOnly: true },

  // Shablonlar (konstruktor)
  'templatesApi.create': { roles: M, args: z.tuple([z.looseObject({ code: text(12), title: text(500) })]) },
  'templatesApi.save': { roles: M, args: z.tuple([template]) },
  'templatesApi.publish': { roles: M, args: z.tuple([id]) },
  'templatesApi.newVersion': { roles: M, args: z.tuple([id]) },
  'templatesApi.duplicate': { roles: M, args: z.tuple([id, text(12), text(500)]) },
  'templatesApi.archive': { roles: M, args: z.tuple([id]) },
  'templatesApi.remove': { roles: M, args: z.tuple([id]) },

  // Tashkilotlar
  'orgsApi.updateProfile': {
    roles: ['akm', 'manager'],
    args: z.tuple([id, z.record(z.string().max(200), z.unknown()), opt(z.object({ bypassModeration: z.optional(z.boolean()) }))]),
    scope: (p, args) => {
      const [orgId, patch, opts] = args as [string, Record<string, unknown>, { bypassModeration?: boolean } | undefined];
      const akm = p.role === 'akm';
      if (akm && orgId !== p.orgId) return 'Faqat o\'z tashkilotingiz profilini tahrirlash mumkin';
      if (akm && opts?.bypassModeration) return 'Moderatsiyani chetlab o\'tish faqat boshqaruvchiga ruxsat etilgan';
      for (const path of Object.keys(patch)) if (!validPath(path, akm)) return `Bu maydonni o'zgartirib bo'lmaydi: ${path}`;
      return null;
    },
  },
  'orgsApi.decideModeration': { roles: M, args: z.tuple([id, z.boolean(), opt(text(2000))]) },
  'orgsApi.create': {
    roles: M,
    args: z.tuple([z.object({ name: text(500), shortName: text(200), type: text(100), level: z.enum(['region', 'district']), parentId: z.nullable(id), regionId: id })]),
  },
  'orgsApi.setStatus': { roles: M, args: z.tuple([id, z.enum(['active', 'archived'])]) },
  'orgsApi.move': { roles: M, args: z.tuple([id, id]) },

  // Sozlamalar
  'settingsApi.update': { roles: M, args: z.tuple([z.looseObject({ base: z.number(), severity: obj, templateWeights: z.record(z.string(), z.number()), qualityIndex: obj, late: obj })]) },

  // Bildirishnomalar — faqat o'zinikilar
  'notificationsApi.markRead': { roles: ALL, args: z.tuple([id]), scope: myNotifications((a) => [a[0] as string]) },
  'notificationsApi.markAllRead': { roles: ALL, args: z.tuple([z.array(id).max(20_000)]), scope: myNotifications((a) => a[0] as string[]) },

  // Tizim
  'system.syncDeadlineReminders': { roles: ALL, args: z.tuple([]) },
};

/** Amalga ruxsat: rol, argumentlar shakli, qamrov. Muvaffaqiyatda — tekshirilgan argumentlar. */
export function checkPolicy(p: Principal, name: string, args: unknown[], state: DbState): PolicyDecision {
  const rule = Object.prototype.hasOwnProperty.call(POLICY, name) ? POLICY[name] : undefined;
  if (!rule) return { ok: false, status: 400, error: "Noma'lum amal" };
  if (!rule.roles.includes(p.role)) return { ok: false, status: 403, error: FORBIDDEN };
  if (rule.demoOnly && !demoEnabled()) return { ok: false, status: 403, error: 'Demo amallari o\'chirilgan' };
  // oxiridagi undefined'lar tushirib qoldiriladi (tuple ixtiyoriy elementlari bilan mos)
  const trimmed = [...args];
  while (trimmed.length && trimmed[trimmed.length - 1] === undefined) trimmed.pop();
  const parsed = rule.args.safeParse(trimmed);
  if (!parsed.success) {
    const i = parsed.error.issues[0];
    return { ok: false, status: 400, error: `Noto'g'ri ma'lumot (${i?.path.join('.') || 'args'}): ${i?.message ?? ''}` };
  }
  const scopeError = rule.scope?.(p, trimmed, state);
  if (scopeError) return { ok: false, status: 403, error: scopeError };
  // asl argumentlar (zod looseObject ortiqcha maydonlarni saqlaydi, lekin nusxa oladi — aslini uzatamiz)
  return { ok: true, args: trimmed };
}
