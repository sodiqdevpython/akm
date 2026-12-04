// Shaklning to'ldirilganligi: kiritiladigan (input) kataklar va ko'rsatkich qatorlari bo'yicha.
// "NA" (tatbiq etilmaydi) va 0 — kiritilgan qiymat; bo'sh satr va null — kiritilmagan.

import type { ValueGrid } from '@/types';
import { cellKind, type TemplateModel } from './model';
import { isEmpty } from './values';

export interface FillStats {
  /** kamida bitta kiritiladigan katagi bor qatorlar */
  rows: number;
  /** kamida bitta katagi to'ldirilgan qatorlar */
  filledRows: number;
  /** kiritiladigan kataklar */
  cells: number;
  /** to'ldirilgan kiritiladigan kataklar */
  filledCells: number;
  /** birinchi kiritiladigan katak (bo'sh shaklda "katakka o'tish" uchun) */
  firstCell: { row: string; col: string } | null;
}

/**
 * Qatorlar bo'yicha hisob katak bo'yicha hisobdan barqarorroq: ko'p shakllarda ustunlarning
 * katta qismi tabiiy ravishda bo'sh (masalan, "Boshqalar" yoki faqat Telegram kanali bor tashkilot).
 */
export function fillStats(model: TemplateModel, raw: ValueGrid): FillStats {
  const out: FillStats = { rows: 0, filledRows: 0, cells: 0, filledCells: 0, firstCell: null };
  for (const r of model.rows) {
    let rowInputs = 0;
    let rowFilled = 0;
    for (const c of model.leafColumns) {
      if (cellKind(model, r.code, c.path) !== 'input') continue;
      rowInputs++;
      out.firstCell ??= { row: r.code, col: c.path };
      if (!isEmpty(raw[r.code]?.[c.path])) rowFilled++;
    }
    if (!rowInputs) continue;
    out.rows++;
    out.cells += rowInputs;
    out.filledCells += rowFilled;
    if (rowFilled) out.filledRows++;
  }
  return out;
}

/** Qatorlar bo'yicha to'ldirilganlik ulushi (0..1); kiritiladigan qatori yo'q shakl — 1 */
export function fillShare(s: FillStats): number {
  return s.rows ? s.filledRows / s.rows : 1;
}
