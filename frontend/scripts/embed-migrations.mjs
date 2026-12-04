// drizzle/ migratsiyalarini ilova ichiga nusxalaydi (lib/server/migrations.gen.ts): serverless muhitda (Vercel) fayl
// tizimidan o'qimasdan qo'llash uchun. Xesh va vaqt drizzle'niki bilan bir xil — `drizzle-kit migrate` bilan mos.
// Ishga tushirish: `npm run db:generate` (drizzle-kit generate dan keyin avtomatik).
import crypto from 'node:crypto';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const dir = path.join(root, 'drizzle');
const journal = JSON.parse(fs.readFileSync(path.join(dir, 'meta/_journal.json'), 'utf8'));
const entries = journal.entries.map((e) => {
  const query = fs.readFileSync(path.join(dir, `${e.tag}.sql`), 'utf8');
  return {
    tag: e.tag,
    when: e.when,
    hash: crypto.createHash('sha256').update(query).digest('hex'),
    statements: query.split('--> statement-breakpoint').map((s) => s.trim()).filter(Boolean),
  };
});
const out = `// AVTOMATIK YARATILGAN — tahrirlamang. Manba: drizzle/*.sql (scripts/embed-migrations.mjs).
export interface EmbeddedMigration {
  tag: string;
  when: number;
  hash: string;
  statements: string[];
}

export const MIGRATIONS: EmbeddedMigration[] = ${JSON.stringify(entries, null, 2)};
`;
fs.writeFileSync(path.join(root, 'lib/server/migrations.gen.ts'), out);
console.log(`migrations.gen.ts: ${entries.length} ta migratsiya`);
