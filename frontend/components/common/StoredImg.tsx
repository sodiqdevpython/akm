'use client';

// Rasm: oddiy URL yoki brauzer omboridagi fayl havolasi (`idb:<id>`, services/fileStore).
// Havola object URL'ga aylanguncha (yoki fayl topilmasa) — fon rangidagi o'rinbosar.

import type { ImgHTMLAttributes } from 'react';
import { cn } from '@/lib/utils';
import { useFileUrl } from '@/services/fileStore';

/** Serverdagi fayl (`/api/…`, masalan tashkilot surati) brauzerdan backend proksisi orqali ochiladi: `/drf/…` */
function viaProxy(src: string | undefined): string | undefined {
  return src?.startsWith('/api/') ? `/drf/${src.slice('/api/'.length)}` : src;
}

export function StoredImg({ src, alt, className, ...rest }: Omit<ImgHTMLAttributes<HTMLImageElement>, 'src'> & { src?: string }) {
  const url = useFileUrl(viaProxy(src));
  if (!url) return <span role="img" aria-label={alt} className={cn('block bg-[var(--color-subtle)]', className)} />;
  // eslint-disable-next-line @next/next/no-img-element
  return <img src={url} alt={alt} className={className} {...rest} />;
}
