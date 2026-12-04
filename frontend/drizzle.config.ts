import { defineConfig } from 'drizzle-kit';

// `npm run db:generate` — sxemadan SQL migratsiya (drizzle/) + ilova ichidagi nusxa (lib/server/migrations.gen.ts).
// `npm run db:migrate` — DATABASE_URL (Neon) bazasiga qo'llash. Ilova o'zi ham birinchi so'rovda qo'llaydi (ensureSchema).
export default defineConfig({
  schema: './lib/server/schema.ts',
  out: './drizzle',
  dialect: 'postgresql',
  dbCredentials: { url: process.env.DATABASE_URL ?? '' },
});
