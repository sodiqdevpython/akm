'use client';

import { useCallback } from 'react';
import { useSession } from '@/services/session';
import { activeLang, translate, type TKey } from './index';

export function useT() {
  const lang = activeLang(useSession((s) => s.lang));
  return useCallback((key: TKey, vars?: Record<string, string | number>) => translate(lang, key, vars), [lang]);
}
