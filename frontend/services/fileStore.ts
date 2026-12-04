// Fayl omborxonasi: profil suratlari va hisobot biriktirmalari IndexedDB'da saqlanadi.
// Do'kon (localStorage, ~5 MB) faqat havolani saqlaydi: `idb:<id>` (OrgPhoto.url, director.photoUrl, Attachment.dataUrl).
// Ko'rsatish uchun havola object URL'ga aylantiriladi (useFileUrl / resolveFileUrl).
// Backend'ga o'tganda shu modul fayl yuklash API'si bilan almashtiriladi.

import { useEffect, useState } from 'react';
import { FILE_REF_PREFIX, STORAGE_FULL_MESSAGE, fileRef, isFileRef, isQuotaError } from './fileRefs';

export { FILE_REF_PREFIX, STORAGE_FULL_MESSAGE, fileRef, isDataUrl, isFileRef, isQuotaError } from './fileRefs';

const FILE_ERROR_MESSAGE = "Faylni brauzer xotirasida saqlab bo'lmadi. Sahifani yangilab, qayta urinib ko'ring.";

const idOf = (ref: string) => (isFileRef(ref) ? ref.slice(FILE_REF_PREFIX.length) : ref);

/** Foydalanuvchiga ko'rsatiladigan (o'zbekcha) xato; `quota` — joy tugagan */
export class FileStoreError extends Error {
  readonly quota: boolean;
  constructor(message: string, quota = false) {
    super(message);
    this.name = 'FileStoreError';
    this.quota = quota;
  }
}

export function toFileStoreError(e: unknown): FileStoreError {
  if (e instanceof FileStoreError) return e;
  return isQuotaError(e) ? new FileStoreError(STORAGE_FULL_MESSAGE, true) : new FileStoreError(FILE_ERROR_MESSAGE);
}

/* ───────────── saqlash qatlami (IndexedDB; testlarda — xotira) ───────────── */

export interface FileRecord {
  id: string;
  blob: Blob;
  name: string;
  type: string;
  size: number;
  createdAt: number;
}

export interface FileBackend {
  put(rec: FileRecord): Promise<void>;
  get(id: string): Promise<FileRecord | undefined>;
  delete(id: string): Promise<void>;
  list(): Promise<{ id: string; createdAt: number }[]>;
  clear(): Promise<void>;
}

const DB_NAME = 'akm-monitoring-files';
const STORE = 'files';

function idbBackend(): FileBackend {
  let dbp: Promise<IDBDatabase> | null = null;
  const open = () =>
    (dbp ??= new Promise<IDBDatabase>((resolve, reject) => {
      const req = indexedDB.open(DB_NAME, 1);
      req.onupgradeneeded = () => {
        if (!req.result.objectStoreNames.contains(STORE)) req.result.createObjectStore(STORE, { keyPath: 'id' });
      };
      req.onsuccess = () => {
        const db = req.result;
        // boshqa vkladka bazani o'chirsa/yangilasa — ulanish yopiladi, keyingi so'rov qayta ochadi
        db.onversionchange = () => {
          db.close();
          dbp = null;
        };
        resolve(db);
      };
      req.onerror = () => {
        dbp = null;
        reject(req.error);
      };
      req.onblocked = () => reject(new Error('IndexedDB blocked'));
    }));
  const run = <T>(mode: IDBTransactionMode, fn: (s: IDBObjectStore) => IDBRequest<T> | void) =>
    open().then(
      (db) =>
        new Promise<T>((resolve, reject) => {
          const tx = db.transaction(STORE, mode);
          const req = fn(tx.objectStore(STORE));
          tx.oncomplete = () => resolve(req ? req.result : (undefined as T));
          tx.onabort = () => reject(tx.error ?? req?.error ?? new Error('IndexedDB transaction aborted'));
          tx.onerror = () => reject(tx.error ?? req?.error);
        }),
    );
  return {
    put: (rec) => run('readwrite', (s) => void s.put(rec)),
    get: (id) => run<FileRecord | undefined>('readonly', (s) => s.get(id) as IDBRequest<FileRecord | undefined>),
    delete: (id) => run('readwrite', (s) => void s.delete(id)),
    list: () =>
      run<FileRecord[]>('readonly', (s) => s.getAll() as IDBRequest<FileRecord[]>).then((all) => all.map((r) => ({ id: r.id, createdAt: r.createdAt }))),
    clear: async () => {
      if (dbp) (await dbp.catch(() => null))?.close();
      dbp = null;
      await new Promise<void>((resolve) => {
        const req = indexedDB.deleteDatabase(DB_NAME);
        req.onsuccess = req.onerror = req.onblocked = () => resolve();
      });
    },
  };
}

/** Xotiradagi ombor — IndexedDB yo'q muhit (node testlari) uchun */
export function memoryFileBackend(): FileBackend {
  const m = new Map<string, FileRecord>();
  return {
    put: async (rec) => void m.set(rec.id, rec),
    get: async (id) => m.get(id),
    delete: async (id) => void m.delete(id),
    list: async () => [...m.values()].map((r) => ({ id: r.id, createdAt: r.createdAt })),
    clear: async () => m.clear(),
  };
}

let backend: FileBackend | null = null;
function store(): FileBackend {
  if (!backend) {
    if (typeof indexedDB === 'undefined') throw new FileStoreError(FILE_ERROR_MESSAGE);
    backend = idbBackend();
  }
  return backend;
}

/** Testlar uchun: omborni almashtirish */
export function setFileBackend(b: FileBackend | null) {
  backend = b;
  for (const url of urlCache.values()) revoke(url);
  urlCache.clear();
}

/* ───────────── API ───────────── */

let seq = 0;
const newId = () => `f-${Date.now().toString(36)}-${(seq++).toString(36)}-${Math.random().toString(36).slice(2, 7)}`;

/** Faylni saqlaydi va havolasini (`idb:<id>`) qaytaradi. Xato — FileStoreError (o'zbekcha matn) */
export async function putFile(blob: Blob, name = ''): Promise<string> {
  const id = newId();
  try {
    await store().put({ id, blob, name, type: blob.type, size: blob.size, createdAt: Date.now() });
  } catch (e) {
    throw toFileStoreError(e);
  }
  return fileRef(id);
}

export async function getFile(ref: string): Promise<FileRecord | undefined> {
  try {
    return await store().get(idOf(ref));
  } catch {
    return undefined;
  }
}

export async function deleteFile(ref: string): Promise<void> {
  const id = idOf(ref);
  const url = urlCache.get(id);
  if (url) {
    revoke(url);
    urlCache.delete(id);
  }
  try {
    await store().delete(id);
  } catch {
    // o'chirib bo'lmasa — keyingi ishga tushishda yig'ishtiriladi (collectGarbage)
  }
}

export async function listFiles(): Promise<{ id: string; createdAt: number }[]> {
  try {
    return await store().list();
  } catch {
    return [];
  }
}

/** Barcha fayllarni o'chirish (demo ma'lumotni tiklash) */
export async function clearFiles(): Promise<void> {
  for (const url of urlCache.values()) revoke(url);
  urlCache.clear();
  try {
    await store().clear();
  } catch {
    // IndexedDB yo'q — o'chiradigan narsa ham yo'q
  }
}

/* ───────────── ko'rsatish: havola → object URL ───────────── */

const urlCache = new Map<string, string>();
const inflight = new Map<string, Promise<string | undefined>>();
function revoke(url: string) {
  if (typeof URL !== 'undefined' && typeof URL.revokeObjectURL === 'function') URL.revokeObjectURL(url);
}

/** Oddiy URL o'zgarishsiz qaytadi; `idb:` havola — object URL (topilmasa undefined) */
export function resolveFileUrl(src: string | undefined): Promise<string | undefined> {
  if (!src || !isFileRef(src)) return Promise.resolve(src);
  const id = idOf(src);
  const hit = urlCache.get(id);
  if (hit) return Promise.resolve(hit);
  let p = inflight.get(id);
  if (!p) {
    p = getFile(src)
      .then((rec) => {
        if (!rec) return undefined;
        const url = URL.createObjectURL(rec.blob);
        urlCache.set(id, url);
        return url;
      })
      .finally(() => inflight.delete(id));
    inflight.set(id, p);
  }
  return p;
}

/** Hook: rasm/fayl manbasini ko'rsatiladigan URL'ga aylantiradi (oddiy URL — darhol) */
export function useFileUrl(src: string | undefined): string | undefined {
  const sync = !src || !isFileRef(src) ? src : urlCache.get(idOf(src));
  const [resolved, setResolved] = useState<{ src: string; url: string | undefined } | null>(null);
  useEffect(() => {
    if (!src || !isFileRef(src) || urlCache.has(idOf(src))) return;
    let alive = true;
    void resolveFileUrl(src).then((url) => {
      if (alive) setResolved({ src, url });
    });
    return () => {
      alive = false;
    };
  }, [src]);
  if (sync !== undefined) return sync;
  return resolved && resolved.src === src ? resolved.url : undefined;
}

/* ───────────── yordamchilar ───────────── */

export function dataUrlToBlob(dataUrl: string): Blob {
  const comma = dataUrl.indexOf(',');
  const meta = dataUrl.slice(5, comma);
  const body = dataUrl.slice(comma + 1);
  const type = meta.split(';')[0] || 'application/octet-stream';
  if (meta.endsWith(';base64')) {
    const bin = atob(body);
    const bytes = new Uint8Array(bin.length);
    for (let i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
    return new Blob([bytes], { type });
  }
  return new Blob([decodeURIComponent(body)], { type });
}

/**
 * Rasmni brauzerda kichraytiradi: uzun tomoni ≤ maxDim, JPEG (sifat ~0.85). Kichik JPEG/WebP o'zgarishsiz qoladi.
 * Shaffof fon oq bilan to'ldiriladi (JPEG'da alfa yo'q). Dekodlab bo'lmasa — asl fayl qaytadi.
 */
export async function downscaleImage(file: Blob, maxDim = 1600, quality = 0.85): Promise<Blob> {
  if (typeof createImageBitmap !== 'function' || typeof document === 'undefined') return file;
  let bmp: ImageBitmap;
  try {
    bmp = await createImageBitmap(file);
  } catch {
    return file;
  }
  try {
    const scale = Math.min(1, maxDim / Math.max(bmp.width, bmp.height));
    if (scale === 1 && /^image\/(jpeg|webp)$/.test(file.type) && file.size <= 600 * 1024) return file;
    const w = Math.max(1, Math.round(bmp.width * scale));
    const h = Math.max(1, Math.round(bmp.height * scale));
    const canvas = document.createElement('canvas');
    canvas.width = w;
    canvas.height = h;
    const ctx = canvas.getContext('2d');
    if (!ctx) return file;
    ctx.fillStyle = '#fff';
    ctx.fillRect(0, 0, w, h);
    ctx.drawImage(bmp, 0, 0, w, h);
    const out = await new Promise<Blob | null>((res) => canvas.toBlob(res, 'image/jpeg', quality));
    return out && out.size < file.size ? out : file;
  } finally {
    bmp.close();
  }
}

/** Rasmni kichraytirib omborga yozadi — havolani qaytaradi */
export async function storeImage(file: Blob, name = ''): Promise<string> {
  return putFile(await downscaleImage(file), name);
}

/** Faylni yuklab olish (havola yoki oddiy URL) */
export async function downloadFile(src: string, name: string): Promise<void> {
  const url = await resolveFileUrl(src);
  if (!url) throw new FileStoreError("Fayl brauzer xotirasida topilmadi");
  const a = document.createElement('a');
  a.href = url;
  a.download = name;
  a.rel = 'noopener';
  document.body.appendChild(a);
  a.click();
  a.remove();
}
