/**
 * Hisobotga biriktiriladigan faylni brauzerda oldindan tekshirish (server ham xuddi shuni qiladi —
 * backend/apps/submissions/files.py; bu faqat foydalanuvchiga tezroq javob berish uchun).
 *
 * Tur KENGAYTMADAN aniqlanadi, so'ng fayl boshi (magic bytes) shu turga mosligi tekshiriladi.
 * Bajariladigan fayllar (Windows PE «MZ», Linux ELF, macOS Mach-O, Java class, skriptlar «#!») har doim rad etiladi.
 */

export const MAX_FILE_BYTES = 10 * 1024 * 1024;

const ZIP = [[0x50, 0x4b, 0x03, 0x04]];
const OLE = [[0xd0, 0xcf, 0x11, 0xe0, 0xa1, 0xb1, 0x1a, 0xe1]];
const JPEG = [[0xff, 0xd8, 0xff]];

/** kengaytma → fayl boshi imzolari */
const ALLOWED: Record<string, number[][]> = {
  pdf: [[0x25, 0x50, 0x44, 0x46]], // %PDF
  jpg: JPEG,
  jpeg: JPEG,
  png: [[0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a]],
  doc: OLE,
  docx: ZIP,
  xls: OLE,
  xlsx: ZIP,
};

export const ALLOWED_EXTENSIONS = Object.keys(ALLOWED);
/** `<input accept>` uchun */
export const ACCEPT = ALLOWED_EXTENSIONS.map((e) => `.${e}`).join(',');

const EXECUTABLE: number[][] = [
  [0x4d, 0x5a], // MZ — .exe, .dll, .scr, .com
  [0x7f, 0x45, 0x4c, 0x46], // ELF
  [0xfe, 0xed, 0xfa, 0xce], // Mach-O
  [0xfe, 0xed, 0xfa, 0xcf],
  [0xce, 0xfa, 0xed, 0xfe],
  [0xcf, 0xfa, 0xed, 0xfe],
  [0xca, 0xfe, 0xba, 0xbe], // Mach-O universal / Java class
  [0x23, 0x21], // #! skript
];

const startsWith = (head: Uint8Array, sig: number[]) => sig.every((b, i) => head[i] === b);

/** Faylni tekshiradi. Xato bo'lsa — foydalanuvchiga ko'rsatiladigan matn, bo'lmasa `null`. */
export async function checkFile(file: File): Promise<string | null> {
  const ext = file.name.includes('.') ? file.name.split('.').pop()!.toLowerCase() : '';
  if (!(ext in ALLOWED)) return `«${file.name}»: bu turdagi fayl ruxsat etilmagan. Mumkin: ${ALLOWED_EXTENSIONS.join(', ')}`;
  if (file.size <= 0) return `«${file.name}»: fayl bo'sh`;
  if (file.size > MAX_FILE_BYTES) return `«${file.name}»: fayl hajmi 10 MB dan oshmasligi kerak`;
  let head = new Uint8Array(await file.slice(0, 64).arrayBuffer());
  if (EXECUTABLE.some((s) => startsWith(head, s))) return `«${file.name}»: bajariladigan fayl — biriktirib bo'lmaydi`;
  if (ext === 'pdf') {
    // BOM va bo'sh joylardan keyin «%PDF»
    let i = 0;
    while (i < head.length && [0xef, 0xbb, 0xbf, 0x20, 0x09, 0x0d, 0x0a].includes(head[i])) i++;
    head = head.slice(i);
  }
  if (!ALLOWED[ext].some((s) => startsWith(head, s))) return `«${file.name}»: fayl mazmuni «.${ext}» turiga mos emas`;
  return null;
}
