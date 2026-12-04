// O'zgarishlar qatlami (overlay): asos dunyo ustidagi o'zgartirilgan yozuvlar. Server bazasida `records` jadvali,
// mijozga /api/commands va /api/sync javoblarida keladi. Bu modul ikki tomonda bir xil ishlaydi (React'siz):
//  • diffState — amaldan oldingi va keyingi holatni solishtirib, o'zgargan yozuvlar ro'yxati (havola bo'yicha — do'kon
//    o'zgarmas obyektlar bilan ishlaydi, shuning uchun 10 ming hisobotda ham ~1 ms);
//  • applyChanges — o'zgarishlarni holatga qo'llash (server haqiqati yutadi).
// Ro'yxatlar (bildirishnomalar, moderatsiya) eng yangisi boshida: yangi yozuvlar yaratilgan versiyasi (cv) va amal
// ichidagi tartibi (cs) bo'yicha boshiga qo'shiladi — har qanday mijoz/server bir xil tartibni oladi.

import type { AppNotification, ModerationRequest, ScoringSettings } from '@/types';
import type { DbState, Dirty, DirtyKind } from './dbStore';
import { compactSubmission, expandSubmission } from './dbStore';
import { registerTemplates } from './mock/values';
import type { SubmissionRecord } from './mock/world';

export type RecordKind = 'submission' | 'template' | 'campaign' | 'org' | 'genOrg' | 'settings' | 'notification' | 'moderation';

export const RECORD_KINDS: readonly RecordKind[] = ['submission', 'template', 'campaign', 'org', 'genOrg', 'settings', 'notification', 'moderation'];

export interface Change {
  kind: RecordKind;
  id: string;
  /** null — yozuv o'chirilgan */
  data: unknown;
  /** yozuv versiyasi (server bazasidagi global versiya) */
  version?: number;
  /** amal ichidagi tartib */
  seq?: number;
  /** ro'yxat yozuvi yaratilgan versiya va tartib (faqat yangi yozuvlar uchun ahamiyatli) */
  cv?: number;
  cs?: number;
}

/** Holatning ma'lumot qismi */
export type DataState = Pick<DbState, 'submissions' | 'templates' | 'campaigns' | 'orgs' | 'genOrgs' | 'settings' | 'notifications' | 'moderation'>;

export const DATA_KEYS = ['submissions', 'templates', 'campaigns', 'orgs', 'genOrgs', 'settings', 'notifications', 'moderation'] as const;

export function dataOf(s: DataState): DataState {
  return {
    submissions: s.submissions,
    templates: s.templates,
    campaigns: s.campaigns,
    orgs: s.orgs,
    genOrgs: s.genOrgs,
    settings: s.settings,
    notifications: s.notifications,
    moderation: s.moderation,
  };
}

const MAPS = [
  ['submission', 'submissions'],
  ['template', 'templates'],
  ['campaign', 'campaigns'],
  ['org', 'orgs'],
  ['genOrg', 'genOrgs'],
] as const;
const LISTS = [
  ['notification', 'notifications'],
  ['moderation', 'moderation'],
] as const;

type MapKey = (typeof MAPS)[number][1];
type ListKey = (typeof LISTS)[number][1];
const MAP_OF = Object.fromEntries(MAPS) as Record<string, MapKey>;
const LIST_OF = Object.fromEntries(LISTS) as Record<string, ListKey>;
const DIRTY_OF: Partial<Record<RecordKind, DirtyKind>> = { submission: 'submissions', template: 'templates', campaign: 'campaigns', org: 'orgs' };

function encode(kind: RecordKind, v: unknown): unknown {
  return kind === 'submission' ? compactSubmission(v as SubmissionRecord) : v;
}

function decode(kind: RecordKind, id: string, v: unknown): unknown {
  return kind === 'submission' ? expandSubmission(v as Partial<SubmissionRecord>, id) : v;
}

/**
 * Ikki holat orasidagi farq: o'zgargan/yangi yozuvlar (data — saqlash ko'rinishida, hisobotlar ixcham) va o'chirilganlar
 * (data: null). Ro'yxatlarda yangi yozuvlar `isNew` bilan (cv/cs keyin versiya bilan to'ldiriladi).
 */
export function diffState(a: DataState, b: DataState): (Change & { isNew?: boolean })[] {
  const out: (Change & { isNew?: boolean })[] = [];
  for (const [kind, key] of MAPS) {
    const A = a[key] as Record<string, unknown>;
    const B = b[key] as Record<string, unknown>;
    if (A === B) continue;
    for (const id of Object.keys(B)) if (A[id] !== B[id]) out.push({ kind, id, data: encode(kind, B[id]) });
    for (const id of Object.keys(A)) if (!(id in B)) out.push({ kind, id, data: null });
  }
  if (a.settings !== b.settings && b.settings) out.push({ kind: 'settings', id: 'settings', data: b.settings });
  for (const [kind, key] of LISTS) {
    const A = a[key] as { id: string }[];
    const B = b[key] as { id: string }[];
    if (A === B) continue;
    const before = new Map(A.map((x) => [x.id, x]));
    const seen = new Set<string>();
    for (const x of B) {
      if (seen.has(x.id)) continue;
      seen.add(x.id);
      const prev = before.get(x.id);
      if (prev !== x) out.push({ kind, id: x.id, data: x, isNew: prev === undefined });
    }
    for (const x of A) if (!seen.has(x.id)) out.push({ kind, id: x.id, data: null });
  }
  return out.map((c, i) => ({ ...c, seq: i }));
}

/**
 * O'zgarishlarni holatga qo'llaydi (o'zgarmas: faqat tegilgan qismlar yangi obyekt). Bir yozuv bir necha marta kelsa —
 * oxirgi ma'lumot, lekin birinchi (eng erta) yaratilish tartibi olinadi. `dirty` ham yangilanadi (asosdan farqli yozuvlar).
 */
export function applyChanges<T extends DataState & { dirty?: Dirty }>(state: T, changes: Change[]): T {
  if (!changes.length) return state;
  // takrorlarni birlashtirish
  const merged = new Map<string, Change>();
  for (const c of changes) {
    const k = `${c.kind}|${c.id}`;
    const prev = merged.get(k);
    if (!prev) {
      merged.set(k, c);
      continue;
    }
    const cv = prev.cv ?? c.cv;
    const cs = prev.cv !== undefined ? prev.cs : c.cs;
    merged.delete(k); // tartib — oxirgi o'zgarish bo'yicha
    merged.set(k, { ...c, cv, cs });
  }
  const next = { ...state };
  const maps: Partial<Record<MapKey, Record<string, unknown>>> = {};
  const dirty: Dirty | undefined = state.dirty ? { ...state.dirty } : undefined;
  const dirtyCopied = new Set<DirtyKind>();
  const listChanges: Record<ListKey, Change[]> = { notifications: [], moderation: [] };
  let templatesTouched = false;

  for (const c of merged.values()) {
    if (c.kind === 'settings') {
      if (c.data) {
        next.settings = c.data as ScoringSettings;
        if (dirty) dirty.settings = true;
      }
      continue;
    }
    const listKey = LIST_OF[c.kind];
    if (listKey) {
      listChanges[listKey].push(c);
      continue;
    }
    const key = MAP_OF[c.kind];
    if (!key) continue;
    const m = (maps[key] ??= { ...(state[key] as Record<string, unknown>) });
    if (c.data === null || c.data === undefined) delete m[c.id];
    else m[c.id] = decode(c.kind, c.id, c.data);
    if (c.kind === 'template') templatesTouched = true;
    const dk = DIRTY_OF[c.kind];
    if (dirty && dk) {
      if (!dirtyCopied.has(dk)) {
        dirty[dk] = { ...dirty[dk] };
        dirtyCopied.add(dk);
      }
      if (c.data === null || c.data === undefined) delete dirty[dk][c.id];
      else dirty[dk][c.id] = true;
    }
  }
  for (const [key, m] of Object.entries(maps)) (next as Record<string, unknown>)[key] = m;
  if (dirty) next.dirty = dirty;

  for (const [key, list] of Object.entries(listChanges) as [ListKey, Change[]][]) {
    if (!list.length) continue;
    const cur = state[key] as { id: string }[];
    const index = new Map(cur.map((x, i) => [x.id, i]));
    let arr: ({ id: string } | null)[] = cur.slice();
    const fresh: Change[] = [];
    for (const c of list) {
      const i = index.get(c.id);
      if (c.data === null || c.data === undefined) {
        if (i !== undefined) arr[i] = null;
      } else if (i !== undefined) arr[i] = c.data as { id: string };
      else fresh.push(c);
    }
    arr = arr.filter((x) => x !== null);
    // yangilari: eng yangi versiya boshida; bitta amal ichida — amaldagi tartib (cs o'sishi bo'yicha)
    fresh.sort((x, y) => (y.cv ?? y.version ?? 0) - (x.cv ?? x.version ?? 0) || (x.cs ?? x.seq ?? 0) - (y.cs ?? y.seq ?? 0));
    (next as Record<string, unknown>)[key] = [...fresh.map((c) => c.data as AppNotification | ModerationRequest), ...arr];
  }
  if (templatesTouched) registerTemplates(Object.values(next.templates));
  return next;
}
