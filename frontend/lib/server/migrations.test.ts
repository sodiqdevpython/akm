// Ilova ichidagi migratsiyalar nusxasi drizzle/ papkasi bilan mos (aks holda: npm run db:generate)
import crypto from 'node:crypto';
import fs from 'node:fs';
import path from 'node:path';
import { describe, expect, it } from 'vitest';
import { MIGRATIONS } from './migrations.gen';

describe('migratsiyalar', () => {
  it('migrations.gen.ts drizzle/ bilan bir xil (xesh va vaqt)', () => {
    const dir = path.join(process.cwd(), 'drizzle');
    const journal = JSON.parse(fs.readFileSync(path.join(dir, 'meta/_journal.json'), 'utf8')) as { entries: { tag: string; when: number }[] };
    expect(MIGRATIONS.map((m) => m.tag)).toEqual(journal.entries.map((e) => e.tag));
    for (const e of journal.entries) {
      const sqlText = fs.readFileSync(path.join(dir, `${e.tag}.sql`), 'utf8');
      const m = MIGRATIONS.find((x) => x.tag === e.tag)!;
      expect(m.when).toBe(e.when);
      expect(m.hash).toBe(crypto.createHash('sha256').update(sqlText).digest('hex'));
    }
  });
});
