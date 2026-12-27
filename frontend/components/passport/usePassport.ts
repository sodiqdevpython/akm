'use client';

import { useCallback, useEffect, useMemo, useState } from 'react';
import { toast } from 'sonner';
import { useUnsavedChangesGuard } from '@/components/constructor/ConfirmDialog';
import { changesOf } from '@/lib/passport';
import { DrfError } from '@/services/drf';
import { useSession } from '@/services/session';
import { fetchPassport, fetchRegions, savePassport, type Passport, type PassportKind, type PassportRegions } from '@/services/passports';

/** Oxirgi javoblar: orqaga qaytilganda sahifa darhol chiqadi, yangisi fonda olinadi. Kalitda foydalanuvchi ham bor */
const cache = new Map<string, unknown>();

function useRemote<T>(path: string, load: () => Promise<T>) {
  const userId = useSession((s) => s.userId);
  const key = `${userId}:${path}`;
  const [state, setState] = useState<{ key: string; data?: T; error?: string } | null>(null);
  const [turn, setTurn] = useState(0);
  useEffect(() => {
    let alive = true;
    load()
      .then((data) => {
        cache.set(key, data);
        if (alive) setState({ key, data });
      })
      .catch((e: unknown) => {
        if (alive) setState((s) => ({ key, data: s?.key === key ? s.data : undefined, error: e instanceof Error ? e.message : "Ma'lumot yuklanmadi" }));
      });
    return () => {
      alive = false;
    };
  }, [key, load, turn]);
  const current = state?.key === key ? state : null;
  const data = current?.data ?? (cache.get(key) as T | undefined);
  return {
    data,
    error: data ? undefined : current?.error,
    reload: useCallback(() => setTurn((n) => n + 1), []),
    replace: useCallback(
      (next: T) => {
        cache.set(key, next);
        setState({ key, data: next });
      },
      [key],
    ),
  };
}

export const useRegionCards = () => useRemote<PassportRegions>('regions', fetchRegions);

export function usePassport(kind: PassportKind, id: string) {
  const load = useCallback(() => fetchPassport(kind, id), [kind, id]);
  return useRemote<Passport>(`${kind}:${id}`, load);
}

export type PassportEditor = ReturnType<typeof usePassportEditor>;

/**
 * Tahrir holati: faqat o'zgartirilgan maydonlar matni; saqlashda serverga ham faqat shular ketadi.
 * `confirm` — AKM: saqlashdan oldin to'g'rilikni tasdiqlaydi.
 */
export function usePassportEditor(passport: Passport | undefined, canEdit: boolean, onSaved: (next: Passport) => void, onConflict: () => void, confirm?: () => Promise<boolean>) {
  const target = passport ? `${passport.kind}:${passport.id}` : '';
  const [state, setState] = useState<{ target: string; draft: Record<string, string>; focus?: string } | null>(null);
  const [busy, setBusy] = useState(false);
  const editing = Boolean(canEdit && state && state.target === target);
  const draft = useMemo(() => (editing && state ? state.draft : {}), [editing, state]);
  const { values, errors } = useMemo(() => {
    if (!passport) return { values: {}, errors: {} };
    const fields = new Map(passport.blocks.flatMap((b) => b.fields).map((f) => [f.key, f]));
    return changesOf(draft, [...fields.values()], passport.kind);
  }, [draft, passport]);
  const count = Object.keys(values).length;
  const invalid = Object.keys(errors).length;
  const { dialog, confirmLeave } = useUnsavedChangesGuard(count + invalid > 0);

  const save = async () => {
    if (!passport || invalid) return;
    if (!count) return setState(null);
    if (confirm && !(await confirm())) return;
    setBusy(true);
    try {
      onSaved(await savePassport(passport.kind, passport.id, passport.version, values, Boolean(confirm)));
      setState(null);
      toast.success(confirm ? 'Saqlandi va tasdiqlandi' : 'Saqlandi');
    } catch (e) {
      if (e instanceof DrfError && e.code === 'conflict') {
        // faqat o'zgargan maydonlar yuboriladi — yangi versiya olinadi, kiritilgani ekranda qoladi
        onConflict();
        toast.error("Pasportni boshqa foydalanuvchi ham o'zgartirgan — yangi holati yuklandi. Tekshirib, qayta saqlang", { duration: 8000 });
      } else toast.error(e instanceof Error ? e.message : "Saqlab bo'lmadi", { duration: 8000 });
    } finally {
      setBusy(false);
    }
  };

  return {
    canEdit,
    editing,
    busy,
    draft,
    errors,
    count,
    invalid,
    /** tahrir ochilganda fokus tushadigan maydon */
    focus: editing ? state?.focus : undefined,
    dialog,
    confirmLeave,
    start: (focus?: string) => setState({ target, draft: {}, focus }),
    cancel: () => setState(null),
    set: (key: string, text: string) => setState((s) => (s ? { ...s, draft: { ...s.draft, [key]: text } } : s)),
    save,
  };
}
