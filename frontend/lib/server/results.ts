// AKM uchun hudud natijalari (reyting, o'rtacha ball) — serverda, o'sha baholash kodi bilan (services/regionResults.ts).
// Kesh: (davr epoch, ma'lumot versiyasi, e'lon, hudud) — har bir o'zgarishdan keyin yangidan, lekin baholash keshi
// (services/evaluation) o'zgarmagan hisobotlarni qayta hisoblamaydi.

import { regionCampaignResults, type RegionCampaignResults } from '@/services/regionResults';
import { sourceFrom } from '@/services/dbStore';
import { worldSnapshot } from './world';

const MAX_CACHE = 200;
const cache = new Map<string, RegionCampaignResults | null>();

export async function regionResults(regionId: string, campaignIds: string[]): Promise<{ version: number; results: Record<string, RegionCampaignResults | null> }> {
  const { state, version, epochMs } = await worldSnapshot();
  // surat o'zgarmas — hisob sinxron (navbatdan tashqarida bo'lsa ham boshqa amal oraga kira olmaydi)
  let src: ReturnType<typeof sourceFrom> | null = null;
  const results: Record<string, RegionCampaignResults | null> = {};
  for (const id of campaignIds) {
    const key = `${epochMs}|${version}|${id}|${regionId}`;
    let r = cache.get(key);
    if (r === undefined) {
      src ??= sourceFrom(state);
      r = regionCampaignResults(src, state.orgs, id, regionId);
      cache.set(key, r);
      if (cache.size > MAX_CACHE) cache.delete(cache.keys().next().value!);
    }
    results[id] = r;
  }
  return { version, results };
}

export function __clearResultsCacheForTests() {
  cache.clear();
}
