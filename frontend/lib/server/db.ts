// Baza ulanishi: DATABASE_URL bo'lsa — Neon (HTTP drayver; optimistik versiya bitta SQL bayonotida tekshiriladi,
// shuning uchun interaktiv tranzaksiya kerak emas), aks holda dev/test'da — PGlite (Postgres WASM, jarayon ichida).
// Ulanish jarayon bo'yicha bitta (globalThis — dev HMR va turli route bundle'lari bitta PGlite'ni ishlatsin).

import fs from 'node:fs';
import path from 'node:path';
import { sql, type SQL } from 'drizzle-orm';
import type { PgDatabase, PgQueryResultHKT } from 'drizzle-orm/pg-core';
import * as schema from './schema';
import { MIGRATIONS } from './migrations.gen';
import { backendEnabled } from './config';

export type Db = PgDatabase<PgQueryResultHKT, typeof schema>;

export interface DbHandle {
  db: Db;
  kind: 'neon' | 'pglite';
  close?: () => Promise<void>;
}

const g = globalThis as unknown as { __akmDb?: Promise<DbHandle> };

async function open(): Promise<DbHandle> {
  const url = process.env.DATABASE_URL;
  if (url) {
    const { neon } = await import('@neondatabase/serverless');
    const { drizzle } = await import('drizzle-orm/neon-http');
    const db = drizzle(neon(url), { schema }) as unknown as Db;
    await ensureSchema(db);
    return { db, kind: 'neon' };
  }
  if (!backendEnabled()) throw new Error('Backend o\'chiq: DATABASE_URL berilmagan');
  const { PGlite } = await import('@electric-sql/pglite');
  const { drizzle } = await import('drizzle-orm/pglite');
  const inMemory = process.env.NODE_ENV === 'test' || process.env.AKM_PGLITE === 'memory';
  let client: InstanceType<typeof PGlite>;
  if (inMemory) client = new PGlite();
  else {
    const dir = path.join(process.cwd(), '.data', 'pglite');
    fs.mkdirSync(dir, { recursive: true });
    client = new PGlite(dir);
  }
  const db = drizzle(client, { schema }) as unknown as Db;
  await ensureSchema(db);
  return { db, kind: 'pglite', close: () => client.close() };
}

export function getDb(): Promise<DbHandle> {
  const p = (g.__akmDb ??= open());
  // ulanish xatosi keshda qolib ketmasin — keyingi so'rov qayta urinsin
  p.catch(() => {
    if (g.__akmDb === p) g.__akmDb = undefined;
  });
  return p;
}

/** Testlar uchun: yangi (bo'sh, xotiradagi) baza */
export async function resetDbForTests(): Promise<DbHandle> {
  const old = g.__akmDb;
  g.__akmDb = undefined;
  if (old) await old.then((h) => h.close?.()).catch(() => {});
  return getDb();
}

/** Xom SQL natijasi qatorlari (drayverlar natija obyekti turlicha — ikkalasida ham `rows`) */
export async function rows<T>(db: Db, q: SQL): Promise<T[]> {
  const r = (await db.execute(q)) as unknown as { rows?: T[] } | T[];
  return Array.isArray(r) ? r : (r.rows ?? []);
}

/**
 * Sxemani ta'minlash: drizzle/ migratsiyalari (ilovaga ko'chirilgan nusxa) qo'llanadi — drizzle'ning
 * `drizzle.__drizzle_migrations` jadvali bilan mos (`drizzle-kit migrate` ham, ilova ham bir xil hisob yuritadi).
 * SQL idempotent (IF NOT EXISTS) — bir vaqtda ishga tushgan ikki nusxa bir-biriga xalal bermaydi.
 */
export async function ensureSchema(db: Db) {
  await db.execute(sql`CREATE SCHEMA IF NOT EXISTS drizzle`);
  await db.execute(sql`CREATE TABLE IF NOT EXISTS drizzle.__drizzle_migrations (id SERIAL PRIMARY KEY, hash text NOT NULL, created_at bigint)`);
  const [last] = await rows<{ created_at: string | number }>(db, sql`SELECT created_at FROM drizzle.__drizzle_migrations ORDER BY created_at DESC LIMIT 1`);
  for (const m of MIGRATIONS) {
    if (last && Number(last.created_at) >= m.when) continue;
    for (const stmt of m.statements) await db.execute(sql.raw(stmt));
    await db.execute(sql`INSERT INTO drizzle.__drizzle_migrations (hash, created_at) VALUES (${m.hash}, ${m.when})`);
  }
  await db.execute(sql`INSERT INTO meta (id, version, epoch) VALUES (1, 0, now()) ON CONFLICT (id) DO NOTHING`);
}
