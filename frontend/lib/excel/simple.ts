import * as XLSX from 'xlsx';

/** Oddiy jadvalni .xlsx sifatida yuklab beradi */
export function exportRowsToExcel(name: string, headers: string[], rows: (string | number)[][]) {
  const ws = XLSX.utils.aoa_to_sheet([headers, ...rows]);
  ws['!cols'] = headers.map((h, i) => ({ wch: Math.min(60, Math.max(h.length, ...rows.slice(0, 200).map((r) => String(r[i] ?? '').length)) + 2) }));
  const wb = XLSX.utils.book_new();
  XLSX.utils.book_append_sheet(wb, ws, 'Jadval');
  XLSX.writeFile(wb, `${name}.xlsx`);
}
