// Katak manzili sintaksisi (qoidalarda va UI'da bir xil):
//   <SHABLON>:<qatorKodi>/<ustun.yo'li>   masalan  J1:3.1.2/kitob.nusxada
//   '*' — barcha qator yoki barcha barg ustunlar; 'toifa.*' — guruh ichidagi barglar.

export interface CellRef {
  template: string | null;
  row: string;
  col: string | null;
}

export function parseRef(ref: string, defaultTemplate: string | null = null): CellRef {
  const trimmed = ref.trim();
  let template = defaultTemplate;
  let rest = trimmed;
  const colon = trimmed.indexOf(':');
  if (colon > 0) {
    template = trimmed.slice(0, colon);
    rest = trimmed.slice(colon + 1);
  }
  const slash = rest.indexOf('/');
  if (slash < 0) return { template, row: rest, col: null };
  return { template, row: rest.slice(0, slash), col: rest.slice(slash + 1) };
}

export function formatRef(template: string | null, row: string, col?: string | null): string {
  const base = col ? `${row}/${col}` : row;
  return template ? `${template}:${base}` : base;
}

/** "rowCode/col.path" — submission ichidagi katak kaliti */
export function cellKey(row: string, col: string): string {
  return `${row}/${col}`;
}

export function splitCellKey(key: string): { row: string; col: string } {
  const i = key.indexOf('/');
  return { row: key.slice(0, i), col: key.slice(i + 1) };
}

/** Manzildan shablon prefiksini olib tashlaydi: "J2:2/yosh.y6_15" → "2/yosh.y6_15" */
export function stripTemplate(ref: string): string {
  const i = ref.indexOf(':');
  return i > 0 ? ref.slice(i + 1) : ref;
}

export function isWildcard(pattern: string): boolean {
  return pattern === '*' || pattern.endsWith('.*');
}
