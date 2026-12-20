/**
 * «Bino va jihozlar»ni tahrirlash uchun sof yordamchilar (backend docs/org-building-spec.md 4.2): savolnoma bo'limlari
 * (maydon nomi va qiymati — matn) va «Bino» shakli kataklari (son, ro'yxat, matn — shakl ustunining turi bo'yicha).
 */

import type { CellValue, ValueGrid, ValueType } from "@/types";
import { isEmpty, parseInput } from "@/lib/validation/values";

export interface BuildingSection {
  title: string;
  rows: [string, string][];
}

/** Bo'sh qatorlar (nomi ham, qiymati ham yo'q) va nomsiz bo'sh bo'limlar olib tashlanadi — server ham shunday qiladi */
export function cleanSections(sections: BuildingSection[]): BuildingSection[] {
  return sections
    .map((s) => ({
      title: s.title.trim(),
      rows: s.rows
        .map(([label, value]): [string, string] => [label.trim(), value.trim()])
        .filter(([label, value]) => label !== "" || value !== ""),
    }))
    .filter((s) => s.title !== "" || s.rows.length > 0);
}

/** Qiymati yozilgan, lekin nomi yo'q qator (saqlab bo'lmaydi) */
export function isNameless(label: string, value: string): boolean {
  return label.trim() === "" && value.trim() !== "";
}

export interface CellDraft {
  row: string;
  col: string;
  type: ValueType | undefined;
  raw: string;
}

/**
 * Kiritilgan matnlarni shakl qiymatlariga aylantiradi. Jadvalda ko'rinmagan kataklar (`base` dagi) o'zgarishsiz qoladi,
 * bo'shatilgan katak olib tashlanadi. Xato kalitlari — «qator/ustun».
 */
export function applyCells(
  base: ValueGrid,
  cells: CellDraft[],
): { values: ValueGrid; errors: Record<string, string> } {
  const values: ValueGrid = structuredClone(base);
  const errors: Record<string, string> = {};
  for (const { row, col, type, raw } of cells) {
    const parsed = parseInput(raw, type);
    if (!parsed.ok) {
      errors[`${row}/${col}`] = parsed.error;
      continue;
    }
    const value: CellValue = parsed.value;
    if (isEmpty(value)) {
      if (values[row]) delete values[row][col];
      if (values[row] && Object.keys(values[row]).length === 0)
        delete values[row];
    } else {
      values[row] = { ...values[row], [col]: value };
    }
  }
  return { values, errors };
}
