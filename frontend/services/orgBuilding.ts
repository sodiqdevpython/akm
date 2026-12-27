/**
 * Tashkilotga biriktirilgan bino ma'lumotlari (backend `docs/org-building-spec.md`): «Bino» shakli qiymatlari —
 * savolnoma importidan, qabul qilingan «Bino» hisobotidan yoki qo'lda tahrirdan — va savolnomalar jadvali
 * («Qo'shimcha maydonlar» ham shu yerda). Yangi «Bino» hisoboti shu ma'lumot bilan oldindan to'ldiriladi.
 *
 * DRF rejimida — `GET` / `PATCH /api/organizations/{id}/building` (tahrir — boshqaruvchi yoki AKMning o'zi, tasdiqlab); lokal (demo) rejimda ma'lumot yo'q (`null`).
 */

import type { ValueGrid } from "@/types";
import * as drf from "./drf";

export interface OrgFormData {
  values: ValueGrid;
  /** `import` — savolnomadan, `report` — qabul qilingan hisobotdan, `manual` — qo'lda tahrirlangan */
  source: "import" | "report" | "manual";
  /** manba nomi: savolnoma fayli, «Hisobot yuborish» nomi yoki tahrirlagan kishi */
  note: string;
  submissionId: string | null;
  updatedAt: string | null;
  version: number;
}

export interface OrgQuestionnaire {
  id: string;
  version: number;
  source: string;
  /** qo'lda qo'shilgan «Qo'shimcha maydonlar» */
  manual: boolean;
  editedBy: string | null;
  editedAt: string | null;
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

/** Yozuv to'liq almashtiriladi; `version` — o'qilgan versiya (yozuv yo'q bo'lsa 0), `id: null` — «Qo'shimcha maydonlar» */
export interface OrgBuildingPatch {
  form?: { code: string; version: number; values: ValueGrid };
  questionnaire?: {
    id: string | null;
    version: number;
    sections: OrgQuestionnaire["sections"];
  };
  /** AKM uchun majburiy: ma'lumotlar to'g'riligini tasdiqladi */
  confirmed?: true;
}

export async function saveOrgBuilding(
  orgId: string,
  patch: OrgBuildingPatch,
): Promise<OrgBuilding> {
  return (await drf.updateOrgBuilding(orgId, patch)) as unknown as OrgBuilding;
}
