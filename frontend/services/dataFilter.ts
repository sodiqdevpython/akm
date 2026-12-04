'use client';

// Umumiy ma'lumotlar filtri (Rahbar paneli, statistika, eksport): qaysi hisobotlar asosida hisoblanadi.
// Standart — faqat qabul qilinganlar (rasmiy raqamlar); tanlov shu brauzerda saqlanadi va barcha sahifalarda bir xil.

import { useEffect } from 'react';
import { create } from 'zustand';
import { createJSONStorage, persist } from 'zustand/middleware';

export const DEFAULT_ACCEPTED_ONLY = true;

interface DataFilterState {
  acceptedOnly: boolean;
  setAcceptedOnly: (v: boolean) => void;
}

const useDataFilterStore = create<DataFilterState>()(
  persist(
    (set) => ({
      acceptedOnly: DEFAULT_ACCEPTED_ONLY,
      setAcceptedOnly: (acceptedOnly) => set({ acceptedOnly }),
    }),
    {
      name: 'akm-data-filter',
      storage: createJSONStorage(() => localStorage),
      // SSR bilan gidratatsiya mos kelishi uchun — birinchi effektda o'qiladi
      skipHydration: true,
      partialize: (s) => ({ acceptedOnly: s.acceptedOnly }),
    },
  ),
);

let rehydrated = false;

/** [faqat qabul qilinganlar, o'rnatish] — barcha tahlil sahifalarida umumiy */
export function useDataFilter(): [boolean, (v: boolean) => void] {
  const acceptedOnly = useDataFilterStore((s) => s.acceptedOnly);
  const set = useDataFilterStore((s) => s.setAcceptedOnly);
  useEffect(() => {
    if (rehydrated) return;
    rehydrated = true;
    void useDataFilterStore.persist.rehydrate();
  }, []);
  return [acceptedOnly, set];
}

/** Eksport sarlavhasi uchun filtr nomi */
export function dataFilterLabel(acceptedOnly: boolean): string {
  return acceptedOnly ? 'Faqat qabul qilingan hisobotlar' : "Barcha yuborilgan hisobotlar (ko'rib chiqilayotganlar ham)";
}
