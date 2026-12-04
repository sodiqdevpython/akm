// Server dunyosi: asos (deterministik demo dunyo, bazadagi `meta.epoch` davriga nisbatan — mijozlar ham ayni shu
// davr bilan quradi) + bazadagi o'zgarishlar qatlami. Jarayon ichida keshlanadi (`loadedVersion`); har amaldan oldin
// faqat yangi o'zgarishlar (version > loadedVersion) o'qiladi.
//
// Amallar shu jarayondagi yagona do'kon (services/dbStore) ustida bajariladi — services/api.ts yadrolari o'zgarishsiz.

import { sql } from 'drizzle-orm';
import type { AppNotification, ModerationRequest, Role } from '@/types';
import { buildWorld, type SubmissionRecord } from '@/services/mock/world';
import { dbStore, disablePersistence, loadWorld, type DbState } from '@/services/dbStore';
import { applyChanges, type Change, type RecordKind } from '@/services/overlay';
import type { OwnerOf } from '@/services/visibility';
import { getDb, rows } from './db';

/* ───────────── jarayon ichidagi navbat (mutex) ───────────── */

let chain: Promise<unknown> = Promise.resolve();

/** Server dunyosi (yagona do'kon) bilan ishlash navbat bilan: amallar, sinxronlash qamrovi, natijalar */
export function exclusive<T>(fn: () => Promise<T>): Promise<T> {
  const run = chain.then(fn, fn);
  chain = run.catch(() => undefined);
  return run;
}

/** Bazadagi so'nggi holatdagi dunyo surati (o'zgarmas obyekt — navbatdan tashqarida o'qish xavfsiz) */
export function worldSnapshot(): Promise<{ state: DbState; version: number; epochMs: number }> {
  return exclusive(async () => {
    const version = await syncFromDb();
    return { state: dbStore.getState(), version, epochMs: cache!.epochMs };
  });
}

/* ───────────── yozuv egalari (o'chirilgan yozuvlar qamrovi uchun) ───────────── */

type Owner = { orgId?: string | null; userRole?: Role };
const owners = new Map<string, Owner>();

function ownerFrom(kind: RecordKind, data: unknown): Owner | undefined {
  if (!data || typeof data !== 'object') return undefined;
  if (kind === 'submission') return { orgId: (data as Partial<SubmissionRecord>).orgId };
  if (kind === 'moderation') return { orgId: (data as ModerationRequest).orgId };
  if (kind === 'notification') return { orgId: (data as AppNotification).orgId ?? null, userRole: (data as AppNotification).userRole };
  return undefined;
}

/** Yozuvlar egalarini eslab qoladi (keyin o'chirilsa ham — data: null — kimga tegishliligi ma'lum bo'lsin) */
export function rememberOwners(changes: { kind: RecordKind; id: string; data?: unknown }[]) {
  for (const c of changes) {
    const o = ownerFrom(c.kind, c.data);
    if (o) owners.set(`${c.kind}|${c.id}`, o);
  }
}

export const ownerOf: OwnerOf = (kind, id) => owners.get(`${kind}|${id}`);

interface WorldCache {
  epochMs: number;
  loadedVersion: number;
}

let cache: WorldCache | null = null;

export function loadedVersion(): number {
  return cache?.loadedVersion ?? 0;
}

export function setLoadedVersion(v: number) {
  if (cache) cache.loadedVersion = v;
}

export async function readMeta(): Promise<{ version: number; epochMs: number }> {
  const { db } = await getDb();
  const [m] = await rows<{ version: number | string; epoch_ms: number | string }>(
    db,
    sql`SELECT version::float8 AS version, (extract(epoch from epoch) * 1000)::float8 AS epoch_ms FROM meta WHERE id = 1`,
  );
  if (!m) throw new Error('meta qatori topilmadi');
  return { version: Number(m.version), epochMs: Number(m.epoch_ms) };
}

interface RecordRow {
  kind: RecordKind;
  id: string;
  data: unknown;
  version: number | string;
  seq: number | string;
  cv: number | string;
  cs: number | string;
}

/** Versiyalari (after, upTo] oralig'idagi yozuvlar */
export async function selectChanges(after: number, upTo?: number): Promise<Change[]> {
  const { db } = await getDb();
  const upper = upTo === undefined ? sql`` : sql` AND version <= ${upTo}`;
  const list = await rows<RecordRow>(
    db,
    sql`SELECT kind, id, data, version::float8 AS version, seq, created_version::float8 AS cv, created_seq AS cs
        FROM records WHERE version > ${after}${upper} ORDER BY version, seq`,
  );
  return list.map((r) => ({ kind: r.kind, id: r.id, data: parseJson(r.data), version: Number(r.version), seq: Number(r.seq), cv: Number(r.cv), cs: Number(r.cs) }));
}

function parseJson(v: unknown): unknown {
  // drayverlar jsonb'ni odatda obyekt qilib beradi; ba'zilari — satr
  if (typeof v === 'string') {
    try {
      return JSON.parse(v);
    } catch {
      return v;
    }
  }
  return v ?? null;
}

/** Dunyoni bazadagi so'nggi holatga keltiradi (kerak bo'lsa asosdan qayta quradi) */
export async function syncFromDb(): Promise<number> {
  const meta = await readMeta();
  if (!cache || cache.epochMs !== meta.epochMs || meta.version < cache.loadedVersion) {
    // birinchi yuklash yoki baza qayta yaratilgan — toza asos dunyo
    const w = buildWorld(new Date(meta.epochMs));
    loadWorld(w, { hydrated: true });
    disablePersistence();
    owners.clear();
    rememberOwners(w.notifications.map((n) => ({ kind: 'notification' as const, id: n.id, data: n })));
    rememberOwners(w.moderation.map((m) => ({ kind: 'moderation' as const, id: m.id, data: m })));
    cache = { epochMs: meta.epochMs, loadedVersion: 0 };
  }
  if (meta.version === cache.loadedVersion) return meta.version;
  const changes = await selectChanges(cache.loadedVersion, meta.version);
  rememberOwners(changes);
  dbStore.setState((s) => applyChanges(s, changes));
  cache.loadedVersion = meta.version;
  return meta.version;
}

/** Testlar uchun: keshni tashlash (yangi baza bilan) */
export function __resetWorldForTests() {
  cache = null;
}

export interface AuditInfo {
  userId: string | null;
  role: string | null;
  orgId: string | null;
  command: string;
  commandId: string | null;
  args: unknown;
}

const MAX_AUDIT_ARGS = 32_000;

function auditArgs(args: unknown): string {
  const json = JSON.stringify(args ?? null);
  return json.length > MAX_AUDIT_ARGS ? JSON.stringify({ truncated: true, size: json.length, head: json.slice(0, 2000) }) : json;
}

function changedSummary(changes: { kind: string; id: string }[]) {
  const byKind: Record<string, number> = {};
  for (const c of changes) byKind[c.kind] = (byKind[c.kind] ?? 0) + 1;
  return { count: changes.length, byKind, ids: changes.slice(0, 100).map((c) => `${c.kind}:${c.id}`) };
}

/**
 * O'zgarishlarni bitta SQL bayonotida yozadi: meta.version optimistik oshiriladi (WHERE version = loaded), yozuvlar
 * yangi versiya bilan upsert qilinadi va audit qatori qo'shiladi. Boshqa nusxa avval yozgan bo'lsa — null (qayta urinish).
 * Bitta bayonot = atomar (tranzaksiyasiz drayverlarda ham: Neon HTTP).
 */
export async function commitChanges(loaded: number, changes: Change[], audit: AuditInfo): Promise<number | null> {
  const { db } = await getDb();
  const payload = JSON.stringify(changes.map((c) => ({ kind: c.kind, id: c.id, data: c.data ?? null, seq: c.seq ?? 0 })));
  const [r] = await rows<{ version: number | string }>(
    db,
    sql`WITH bump AS (
          UPDATE meta SET version = version + 1 WHERE id = 1 AND version = ${loaded} RETURNING version
        ), ins AS (
          INSERT INTO records (kind, id, data, version, seq, created_version, created_seq, updated_at, updated_by)
          SELECT c.kind, c.id, c.data, b.version, c.seq, b.version, c.seq, now(), ${audit.userId}
          FROM bump b, jsonb_to_recordset(${payload}::jsonb) AS c(kind text, id text, data jsonb, seq int)
          ON CONFLICT (kind, id) DO UPDATE SET data = EXCLUDED.data, version = EXCLUDED.version, seq = EXCLUDED.seq,
            updated_at = EXCLUDED.updated_at, updated_by = EXCLUDED.updated_by
          RETURNING 1
        ), aud AS (
          INSERT INTO audit_log (user_id, role, org_id, command, command_id, args, ok, changed, version)
          SELECT ${audit.userId}, ${audit.role}, ${audit.orgId}, ${audit.command}, ${audit.commandId}, ${auditArgs(audit.args)}::jsonb, true,
            ${JSON.stringify(changedSummary(changes))}::jsonb, b.version
          FROM bump b
          RETURNING 1
        )
        SELECT version::float8 AS version FROM bump`,
  );
  return r ? Number(r.version) : null;
}

/** Audit qatori (o'zgarishsiz muvaffaqiyatli, rad etilgan yoki xato bilan tugagan amallar) */
export async function writeAudit(audit: AuditInfo, ok: boolean, error: string | null, version: number | null = null) {
  const { db } = await getDb();
  await db.execute(
    sql`INSERT INTO audit_log (user_id, role, org_id, command, command_id, args, ok, error, version)
        VALUES (${audit.userId}, ${audit.role}, ${audit.orgId}, ${audit.command}, ${ok ? audit.commandId : null}, ${auditArgs(audit.args)}::jsonb, ${ok}, ${error}, ${version})`,
  );
}

/** Shu urug' (seed) bilan amal avval muvaffaqiyatli bajarilganmi (takroriy yuborish) */
export async function commandSeen(commandId: string): Promise<boolean> {
  const { db } = await getDb();
  const r = await rows<{ one: number }>(db, sql`SELECT 1 AS one FROM audit_log WHERE command_id = ${commandId} AND ok LIMIT 1`);
  return r.length > 0;
}

/**
 * Demo ma'lumotlarini tiklash (bitta SQL bayonoti — atomar, Neon HTTP'da ham): barcha o'zgarishlar qatlami o'chiriladi,
 * chaqiruvchidan boshqa sessiyalar yopiladi, audit jurnali saqlanadi (+ `admin.resetDemo` qatori), asos dunyo davri
 * `epoch = now()` va versiya +1 — mijozlar davr o'zgarganini ko'rib, dunyoni yangi davrdan qayta quradi.
 */
export async function resetDemo(audit: Omit<AuditInfo, 'command' | 'commandId' | 'args'>, keepSessionId: string): Promise<{ version: number; epochMs: number }> {
  const { db } = await getDb();
  const [r] = await rows<{ version: number | string; epoch_ms: number | string }>(
    db,
    sql`WITH m AS (
          UPDATE meta SET version = version + 1, epoch = now() WHERE id = 1
          RETURNING version, (extract(epoch from epoch) * 1000)::float8 AS epoch_ms
        ), del AS (
          DELETE FROM records RETURNING 1
        ), ses AS (
          DELETE FROM sessions WHERE id <> ${keepSessionId} RETURNING 1
        ), aud AS (
          INSERT INTO audit_log (user_id, role, org_id, command, ok, changed, version)
          SELECT ${audit.userId}, ${audit.role}, ${audit.orgId}, 'admin.resetDemo', true,
            jsonb_build_object('records', (SELECT count(*) FROM del), 'sessions', (SELECT count(*) FROM ses)), m.version
          FROM m
          RETURNING 1
        )
        SELECT version::float8 AS version, epoch_ms FROM m`,
  );
  if (!r) throw new Error('meta qatori topilmadi');
  return { version: Number(r.version), epochMs: Number(r.epoch_ms) };
}
