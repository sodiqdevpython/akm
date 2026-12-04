// Hisobot shaklini amaldagi Excel ko'rinishida eksport/import qilish.
// Tuzilma: sarlavha → guruhlangan ko'p qatorli ustun sarlavhalari → harflar qatori
// (A — T/r, B — ko'rsatkich nomi, D — o'lchov birligi, 1…n — ma'lumot ustunlari) → qatorlar.

import * as XLSX from 'xlsx';
import type { CellValue, ReportTemplate, ValueGrid } from '@/types';
import { buildModel, cellKind, formatValue, isPair, parseInput, cellValueType, type TemplateModel } from '@/lib/validation';

export interface SheetMeta {
  title: string;
  subtitle?: string;
  orgName?: string;
  period?: string;
}

function cellOut(v: CellValue | undefined): string | number {
  if (v === null || v === undefined) return '';
  if (v === 'NA') return '—';
  if (typeof v === 'number') return v;
  if (isPair(v)) return `${v.a ?? ''}/${v.b ?? ''}`;
  return String(v);
}

export function buildSheet(template: ReportTemplate, values: ValueGrid | null, meta: SheetMeta, model: TemplateModel = buildModel(template)) {
  const leaf = model.leafColumns;
  const depth = model.headerRows.length;
  const width = 3 + leaf.length;
  const aoa: (string | number)[][] = [];
  const merges: XLSX.Range[] = [];

  aoa.push([meta.title]);
  merges.push({ s: { r: 0, c: 0 }, e: { r: 0, c: width - 1 } });
  aoa.push([[meta.orgName, meta.period, meta.subtitle].filter(Boolean).join(' · ')]);
  merges.push({ s: { r: 1, c: 0 }, e: { r: 1, c: width - 1 } });
  aoa.push([]);

  const top = aoa.length;
  for (let l = 0; l < depth; l++) aoa.push(new Array(width).fill(''));
  aoa[top][0] = 'T/r';
  aoa[top][1] = "Ko'rsatkich nomi";
  aoa[top][2] = "O'lchov birligi";
  for (let c = 0; c < 3; c++) if (depth > 1) merges.push({ s: { r: top, c }, e: { r: top + depth - 1, c } });

  // guruhlangan sarlavhalar
  model.headerRows.forEach((hr, level) => {
    let col = 3;
    // har bir darajada ustun o'rnini ota bo'yicha hisoblash
    for (const h of hr) {
      const startIdx = leaf.findIndex((lc) => lc.path === h.path || lc.path.startsWith(h.path + '.'));
      col = 3 + startIdx;
      aoa[top + level][col] = h.label;
      if (h.colSpan > 1 || h.rowSpan > 1) merges.push({ s: { r: top + level, c: col }, e: { r: top + level + h.rowSpan - 1, c: col + h.colSpan - 1 } });
    }
  });

  // harflar qatori
  aoa.push(['A', 'B', 'D', ...leaf.map((_, i) => i + 1)]);
  const lettersRow = aoa.length - 1;

  for (const r of model.rows) {
    const unit = r.node.unit ?? template.unit ?? '';
    const line: (string | number)[] = [r.code, `${'  '.repeat(r.depth)}${r.node.label}`, unit];
    for (const c of leaf) line.push(values ? cellOut(values[r.code]?.[c.path]) : '');
    aoa.push(line);
  }

  const ws = XLSX.utils.aoa_to_sheet(aoa);
  ws['!merges'] = merges;
  ws['!cols'] = [{ wch: 8 }, { wch: 48 }, { wch: 12 }, ...leaf.map((c) => ({ wch: Math.max(10, Math.min(18, c.labels.at(-1)!.length + 2)) }))];
  // Muzlatilgan panellar (freeze panes) SheetJS Community'da yozilmaydi (faqat Pro) — shu sabab qo'yilmaydi.
  return { ws, lettersRow };
}

export function downloadWorkbook(sheets: { name: string; ws: XLSX.WorkSheet }[], fileName: string) {
  const wb = XLSX.utils.book_new();
  for (const s of sheets) XLSX.utils.book_append_sheet(wb, s.ws, s.name.slice(0, 31));
  XLSX.writeFile(wb, fileName.endsWith('.xlsx') ? fileName : `${fileName}.xlsx`);
}

export function exportReport(template: ReportTemplate, values: ValueGrid | null, meta: SheetMeta, fileName: string) {
  const { ws } = buildSheet(template, values, meta);
  downloadWorkbook([{ name: template.code, ws }], fileName);
}

/* ───────────────────────── import ───────────────────────── */

export interface ImportResult {
  patches: { row: string; col: string; value: CellValue }[];
  matchedRows: string[];
  unknownRows: string[];
  missingRows: string[];
  columnsMatched: number;
  columnsExpected: number;
  warnings: string[];
}

export async function parseReportFile(file: File, template: ReportTemplate, model: TemplateModel = buildModel(template)): Promise<ImportResult> {
  const buf = await file.arrayBuffer();
  const wb = XLSX.read(buf, { type: 'array' });
  const ws = wb.Sheets[wb.SheetNames.find((n) => n === template.code) ?? wb.SheetNames[0]];
  const aoa = XLSX.utils.sheet_to_json<(string | number | null)[]>(ws, { header: 1, blankrows: false, defval: null, raw: true });
  const warnings: string[] = [];
  // harflar qatorini topish: A | B | D | 1 | 2 …
  let lettersRow = aoa.findIndex((r) => String(r[0] ?? '').trim() === 'A' && String(r[1] ?? '').trim() === 'B');
  let firstData = 3;
  if (lettersRow < 0) {
    warnings.push('Harflar qatori (A, B, D, 1…) topilmadi — birinchi ustun qator kodi deb olindi');
    lettersRow = aoa.findIndex((r) => model.rowByCode.has(String(r[0] ?? '').trim())) - 1;
    firstData = 2;
  }
  const leaf = model.leafColumns;
  const numberCols = lettersRow >= 0 ? (aoa[lettersRow] ?? []).slice(firstData).filter((v) => v !== null && v !== '').length : leaf.length;
  if (numberCols !== leaf.length) warnings.push(`Ustunlar soni mos emas: faylda ${numberCols}, shaklda ${leaf.length}`);

  const patches: ImportResult['patches'] = [];
  const matched: string[] = [];
  const unknown: string[] = [];
  let skipped = 0;
  for (let i = lettersRow + 1; i < aoa.length; i++) {
    const r = aoa[i];
    if (!r) continue;
    const code = String(r[0] ?? '').trim().replace(/\.$/, '');
    if (!code) continue;
    const row = model.rowByCode.get(code);
    if (!row) {
      unknown.push(code);
      continue;
    }
    matched.push(code);
    leaf.forEach((c, j) => {
      const raw = r[firstData + j];
      if (raw === null || raw === undefined || raw === '') return;
      // hisoblanadigan, yopiq va o'tgan davr (qulflangan) kataklari import qilinmaydi
      if (cellKind(model, code, c.path) !== 'input') {
        skipped++;
        return;
      }
      const t = cellValueType(model, code, c.path);
      const v = typeof raw === 'number' ? raw : parseInput(String(raw), t).value;
      patches.push({ row: code, col: c.path, value: v });
    });
  }
  if (skipped) warnings.push(`${skipped} ta hisoblanadigan yoki yopiq katak qiymati o'tkazib yuborildi`);
  const missing = model.rows.filter((r) => !r.isAuto && !matched.includes(r.code)).map((r) => r.code);
  return {
    patches,
    matchedRows: matched,
    unknownRows: unknown,
    missingRows: missing,
    columnsMatched: Math.min(numberCols, leaf.length),
    columnsExpected: leaf.length,
    warnings,
  };
}

export function previewValue(v: CellValue) {
  return formatValue(v);
}
