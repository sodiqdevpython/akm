// Baza sxemasi (Drizzle). Migratsiyalar: `npm run db:generate` (drizzle/ papkasi + lib/server/migrations.gen.ts).
import { sql } from 'drizzle-orm';
import { bigint, bigserial, boolean, index, integer, jsonb, pgTable, primaryKey, text, timestamp, uniqueIndex } from 'drizzle-orm/pg-core';

/**
 * O'zgartirilgan yozuvlar qatlami (asos — deterministik demo dunyo). Turi: submission, template, campaign, org, genOrg,
 * settings, notification, moderation. data = null — yozuv o'chirilgan (mijozlar ham o'chirishi uchun saqlanadi).
 */
export const records = pgTable(
  'records',
  {
    kind: text('kind').notNull(),
    id: text('id').notNull(),
    data: jsonb('data'),
    /** oxirgi o'zgarish versiyasi (meta.version bilan bir xil ketma-ketlik) */
    version: bigint('version', { mode: 'number' }).notNull(),
    /** amal ichidagi tartib */
    seq: integer('seq').notNull().default(0),
    /** birinchi yaratilgan versiya va tartib — ro'yxatlar (bildirishnomalar) tartibi uchun, yangilanishda o'zgarmaydi */
    createdVersion: bigint('created_version', { mode: 'number' }).notNull(),
    createdSeq: integer('created_seq').notNull().default(0),
    updatedAt: timestamp('updated_at', { withTimezone: true }).notNull().defaultNow(),
    updatedBy: text('updated_by'),
  },
  (t) => [primaryKey({ columns: [t.kind, t.id] }), index('records_version_idx').on(t.version)],
);

/** Global monoton ma'lumot versiyasi (optimistik bloklash) va asos dunyo davri (epoch) */
export const meta = pgTable('meta', {
  id: integer('id').primaryKey(),
  version: bigint('version', { mode: 'number' }).notNull().default(0),
  /** asos dunyo shu vaqtga nisbatan quriladi — server va barcha mijozlar bir xil dunyoni ko'radi */
  epoch: timestamp('epoch', { withTimezone: true }).notNull().defaultNow(),
});

export const auditLog = pgTable(
  'audit_log',
  {
    id: bigserial('id', { mode: 'number' }).primaryKey(),
    at: timestamp('at', { withTimezone: true }).notNull().defaultNow(),
    userId: text('user_id'),
    role: text('role'),
    orgId: text('org_id'),
    command: text('command').notNull(),
    /** amal urug'i (seed) — muvaffaqiyatli amal takror yuborilsa, qayta bajarilmaydi */
    commandId: text('command_id'),
    args: jsonb('args'),
    ok: boolean('ok').notNull(),
    error: text('error'),
    changed: jsonb('changed'),
    version: bigint('version', { mode: 'number' }),
  },
  (t) => [
    index('audit_log_at_idx').on(t.at),
    uniqueIndex('audit_log_command_ok_uq').on(t.commandId).where(sql`${t.ok} and ${t.commandId} is not null`),
  ],
);

export const sessions = pgTable(
  'sessions',
  {
    /** sha256(token) — bazada xom token saqlanmaydi */
    id: text('id').primaryKey(),
    userId: text('user_id').notNull(),
    role: text('role'),
    createdAt: timestamp('created_at', { withTimezone: true }).notNull().defaultNow(),
    lastSeenAt: timestamp('last_seen_at', { withTimezone: true }).notNull().defaultNow(),
    expiresAt: timestamp('expires_at', { withTimezone: true }).notNull(),
    ip: text('ip'),
    userAgent: text('user_agent'),
  },
  (t) => [index('sessions_user_idx').on(t.userId)],
);
