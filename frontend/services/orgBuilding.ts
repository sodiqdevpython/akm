/**
 * Tashkilotga biriktirilgan bino ma'lumotlari (backend `docs/org-building-spec.md`): «Bino» shakli qiymatlari —
 * savolnoma importidan yoki qabul qilingan «Bino» hisobotidan — va import qilingan savolnomalar jadvali.
 * Faqat o'qiladi; o'zgarishi — «Bino» hisoboti orqali (yangi hisobot shu ma'lumot bilan oldindan to'ldiriladi).
 *
 * DRF rejimida — `GET /api/organizations/{id}/building`; lokal (demo) rejimda ma'lumot yo'q (`null`).
 */

import type { ValueGrid } from "@/types";
import * as drf from "./drf";

export interface OrgFormData {
  values: ValueGrid;
  /** `import` — savolnomadan, `report` — qabul qilingan hisobotdan */
  source: "import" | "report";
  /** manba nomi: savolnoma fayli yoki «Hisobot yuborish» nomi */
  note: string;
  submissionId: string | null;
  updatedAt: string | null;
}

export interface OrgQuestionnaire {
  source: string;
  updatedAt: string | null;
  sections: { title: string; rows: [string, string][] }[];
}

export interface OrgBuilding {
  forms: Record<string, OrgFormData>;
  questionnaires: OrgQuestionnaire[];
}

export async function fetchOrgBuilding(
  orgId: string,
): Promise<OrgBuilding | null> {
  if (!drf.DRF_ENABLED) return null;
  return (await drf.fetchOrgBuilding(orgId)) as unknown as OrgBuilding;
}
