// Backend mavjudligi: { backend: true, epoch } yoki { backend: false } (production'da DATABASE_URL yo'q — mijoz lokal rejimda).
import { backendEnabled } from '@/lib/server/config';
import { json } from '@/lib/server/http';

export async function GET() {
  if (!backendEnabled()) return json({ backend: false });
  try {
    const { readMeta } = await import('@/lib/server/world');
    const meta = await readMeta();
    return json({ backend: true, epoch: new Date(meta.epochMs).toISOString(), version: meta.version });
  } catch (e) {
    console.error('[health] baza bilan aloqa yo\'q:', e);
    return json({ backend: true, ok: false, error: "Ma'lumotlar bazasi bilan aloqa yo'q" }, 503);
  }
}
