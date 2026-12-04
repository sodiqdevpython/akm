// Amallarni serverda bajarish: sessiya → ruxsat (policy) → dunyoni bazadan yangilash → amal (jarayon ichida
// navbat bilan, mutex) → o'zgarishlar farqi → bitta atomar yozuv (optimistik versiya; to'qnashuvda 3 martagacha
// qayta urinish) → javob { ok, version, changes, result }. Har bir amal (rad etilgani ham) audit jurnaliga yoziladi.

import { dbStore, discardPending, type DbState } from '@/services/dbStore';
import { isCommand, runCommand } from '@/services/api';
import { SEED_RE } from '@/services/commandContext';
import { diffState, type Change } from '@/services/overlay';
import { registerTemplates } from '@/services/mock/values';
import { readScopeFor, scopeChanges } from '@/services/visibility';
import { checkPolicy, type Principal } from './policy';
import { commandSeen, commitChanges, exclusive, loadedVersion, ownerOf, rememberOwners, selectChanges, setLoadedVersion, syncFromDb, writeAudit, type AuditInfo } from './world';

export interface CommandRequest {
  name?: unknown;
  args?: unknown;
  /** argumentlardagi undefined o'rinlari (JSON'da null bo'lib ketadi) */
  undef?: unknown;
  seed?: unknown;
  baseVersion?: unknown;
}

export type CommandResult =
  | { status: 200; body: { ok: true; version: number; changes: Change[]; result: unknown; duplicate?: boolean } }
  | { status: 400 | 403 | 409 | 500; body: { ok: false; error: string; code: string } };

export const CONFLICT_MESSAGE = "Ma'lumotlar bir vaqtda boshqa foydalanuvchi tomonidan o'zgartirildi — qayta urinib ko'ring";
const MAX_ATTEMPTS = 3;

/* ───────────── testlar uchun: yozishdan oldin (boshqa nusxa yozishini taqlid qilish) ───────────── */

let beforeCommit: (() => Promise<void>) | null = null;
export function __setBeforeCommitHook(fn: (() => Promise<void>) | null) {
  beforeCommit = fn;
}

function fail(status: 400 | 403 | 409 | 500, code: string, error: string): CommandResult {
  return { status, body: { ok: false, error, code } };
}

function restore(before: DbState) {
  discardPending();
  dbStore.setState(before, true);
  registerTemplates(Object.values(before.templates));
}

function isUniqueViolation(e: unknown): boolean {
  const err = e as { code?: string; cause?: { code?: string } } | null;
  return err?.code === '23505' || err?.cause?.code === '23505';
}

async function changesSince(base: number | undefined, upTo: number): Promise<Change[]> {
  if (base === undefined || base >= upTo) return [];
  return selectChanges(base, upTo);
}

/** Javobdagi o'zgarishlar foydalanuvchining o'qish qamrovida (AKM boshqa tashkilotlar yozuvlarini olmaydi) */
function visible(principal: Principal, changes: Change[]): Change[] {
  return scopeChanges(changes, readScopeFor(principal, dbStore.getState().orgs), ownerOf);
}

/** Amal argumentlari: JSON'da undefined → null bo'lgan o'rinlar tiklanadi */
function restoreArgs(args: unknown[], undef: unknown): unknown[] {
  if (!Array.isArray(undef)) return args;
  const out = [...args];
  for (const i of undef) if (Number.isInteger(i) && i >= 0 && i < out.length && out[i] === null) out[i] = undefined;
  return out;
}

export async function executeCommand(principal: Principal, req: CommandRequest): Promise<CommandResult> {
  const name = typeof req.name === 'string' ? req.name.slice(0, 100) : '';
  const seed = typeof req.seed === 'string' && SEED_RE.test(req.seed) ? req.seed : null;
  const rawArgs = Array.isArray(req.args) ? restoreArgs(req.args, req.undef) : null;
  const base = typeof req.baseVersion === 'number' && Number.isInteger(req.baseVersion) && req.baseVersion >= 0 ? req.baseVersion : undefined;
  const audit: AuditInfo = { userId: principal.userId, role: principal.role, orgId: principal.orgId, command: name || '(nomsiz)', commandId: seed, args: rawArgs ?? req.args };

  if (!name || !isCommand(name)) {
    await writeAudit(audit, false, "Noma'lum amal");
    return fail(400, 'unknown_command', "Noma'lum amal");
  }
  if (!seed || !rawArgs) {
    await writeAudit(audit, false, "Noto'g'ri so'rov");
    return fail(400, 'bad_request', "Noto'g'ri so'rov");
  }

  return exclusive(async () => {
    for (let attempt = 0; attempt < MAX_ATTEMPTS; attempt++) {
      await syncFromDb();
      const before = dbStore.getState();
      const decision = checkPolicy(principal, name, rawArgs, before);
      if (!decision.ok) {
        await writeAudit(audit, false, decision.error);
        return fail(decision.status, decision.status === 403 ? 'forbidden' : 'bad_request', decision.error);
      }
      // takroriy yuborish (javob yo'qolgan) — qayta bajarilmaydi
      if (attempt === 0 && (await commandSeen(seed))) {
        const v = loadedVersion();
        return { status: 200, body: { ok: true, duplicate: true, version: v, changes: visible(principal, await changesSince(base, v)), result: null } };
      }

      let result: unknown;
      try {
        result = runCommand(name, decision.args, { seed, actor: { userId: principal.userId, role: principal.role } });
      } catch (e) {
        restore(before);
        const message = e instanceof Error ? e.message : String(e);
        await writeAudit(audit, false, message);
        return fail(400, 'rejected', message);
      }
      const diff = diffState(before, dbStore.getState());
      const prev = loadedVersion();
      if (!diff.length) {
        await writeAudit(audit, true, null, prev);
        return { status: 200, body: { ok: true, version: prev, changes: visible(principal, await changesSince(base, prev)), result } };
      }

      let version: number | null;
      try {
        if (beforeCommit) await beforeCommit();
        version = await commitChanges(prev, diff, audit);
      } catch (e) {
        restore(before);
        if (isUniqueViolation(e)) {
          // shu urug'li amal parallel ravishda allaqachon yozilgan
          await syncFromDb();
          const v = loadedVersion();
          return { status: 200, body: { ok: true, duplicate: true, version: v, changes: visible(principal, await changesSince(base, v)), result: null } };
        }
        console.error('[commands] yozishda xato:', e);
        await writeAudit(audit, false, 'Bazaga yozib bo\'lmadi').catch(() => {});
        return fail(500, 'db_error', "Ma'lumotlarni saqlab bo'lmadi — birozdan keyin qayta urinib ko'ring");
      }
      if (version === null) {
        // boshqa nusxa (serverless instansiya) avval yozdi — yangilab, qayta bajaramiz
        restore(before);
        continue;
      }
      setLoadedVersion(version);
      const own: Change[] = diff.map(({ isNew, ...c }) => ({ ...c, version, ...(isNew && { cv: version, cs: c.seq }) }));
      rememberOwners(own);
      const older = await changesSince(base, prev);
      return { status: 200, body: { ok: true, version, changes: visible(principal, [...older, ...own]), result } };
    }
    await writeAudit(audit, false, 'Versiya to\'qnashuvi');
    return fail(409, 'conflict', CONFLICT_MESSAGE);
  });
}
