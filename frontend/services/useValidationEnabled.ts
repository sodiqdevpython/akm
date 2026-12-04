'use client';

// Komponentlar uchun: jadval tekshiruvi yoqilganmi (services/validationSwitch.ts — Django admin'dagi belgi)
import { useSyncExternalStore } from 'react';
import { subscribeValidation, validationEnabled } from './validationSwitch';

export function useValidationEnabled(): boolean {
  return useSyncExternalStore(subscribeValidation, validationEnabled, () => true);
}
