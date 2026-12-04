'use client';

// Tasdiqlash oynasi (window.confirm o'rniga) va saqlanmagan o'zgarishlar bilan chiqib ketishdan himoya.

import { useCallback, useEffect, useRef, useState, type ReactNode } from 'react';
import { useRouter } from 'next/navigation';
import { AlertTriangle } from 'lucide-react';
import { cn } from '@/lib/utils';
import { Button } from '@/components/ui/button';
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from '@/components/ui/dialog';
import { registerNavGuard } from '@/components/shell/navGuard';

export function ConfirmDialog({
  open,
  onOpenChange,
  title,
  description,
  children,
  confirmLabel = 'Tasdiqlash',
  cancelLabel = 'Bekor qilish',
  destructive,
  onConfirm,
}: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  title: string;
  description?: ReactNode;
  children?: ReactNode;
  confirmLabel?: string;
  cancelLabel?: string;
  destructive?: boolean;
  onConfirm: () => void;
}) {
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="sm:max-w-[460px]">
        <DialogHeader>
          <div className="flex items-start gap-3">
            <span
              className={cn(
                'flex size-9 shrink-0 items-center justify-center rounded-full [&_svg]:size-[18px]',
                destructive ? 'bg-[var(--tone-rose-bg)] text-[var(--tone-rose-fg)]' : 'bg-[var(--tone-amber-bg)] text-[var(--tone-amber-fg)]',
              )}
            >
              <AlertTriangle />
            </span>
            <div className="min-w-0 space-y-1.5 pt-1">
              <DialogTitle>{title}</DialogTitle>
              {description && <DialogDescription>{description}</DialogDescription>}
            </div>
          </div>
        </DialogHeader>
        {children}
        <DialogFooter>
          <Button variant="outline" onClick={() => onOpenChange(false)}>
            {cancelLabel}
          </Button>
          <Button
            variant={destructive ? 'destructive' : 'default'}
            onClick={() => {
              onOpenChange(false);
              onConfirm();
            }}
          >
            {confirmLabel}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

/**
 * Saqlanmagan o'zgarishlar bo'lsa sahifadan chiqishni ushlaydi:
 *  - brauzer yopilishi / yangilanishi — `beforeunload`;
 *  - ilova ichidagi havolalar (yon panel, sarlavha, bildirishnomalar va h.k.) — window darajasida capture bosqichida
 *    `<a href>` bosilishi ushlanadi va tasdiqlash oynasi ko'rsatiladi;
 *  - sahifaning o'z tugmalari — `confirmLeave(() => router.push(...))`;
 *  - qobiqdagi dasturiy o'tishlar (⌘K palitra, bildirishnomalar, rol/foydalanuvchi almashtirish, chiqish) —
 *    hook o'zini `registerNavGuard` orqali ro'yxatga oladi, qobiq esa `guardedPush`/`runGuarded` ishlatadi.
 * Cheklov: brauzerning «Orqaga» tugmasi ushlanmaydi — Next.js App Router'da navigatsiyani bloklash API'si yo'q.
 */
export function useUnsavedChangesGuard(dirty: boolean) {
  const router = useRouter();
  const [pending, setPending] = useState<null | (() => void)>(null);
  const dirtyRef = useRef(dirty);
  /** foydalanuvchi «Chiqish»ni tasdiqladi — o'zgarishlar ataylab tashlab ketildi */
  const discardedRef = useRef(false);
  useEffect(() => {
    dirtyRef.current = dirty;
  }, [dirty]);

  useEffect(() => {
    if (!dirty) return;
    const onUnload = (e: BeforeUnloadEvent) => {
      // tasdiqlangan chiqish (masalan, demo ma'lumotlarini tiklash → to'liq qayta yuklash) qayta so'ralmaydi
      if (!dirtyRef.current) return;
      e.preventDefault();
      e.returnValue = '';
    };
    window.addEventListener('beforeunload', onUnload);
    return () => window.removeEventListener('beforeunload', onUnload);
  }, [dirty]);

  useEffect(() => {
    const onClick = (e: MouseEvent) => {
      if (!dirtyRef.current || e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;
      const a = (e.target as Element | null)?.closest?.('a[href]') as HTMLAnchorElement | null;
      if (!a || (a.target && a.target !== '_self') || a.hasAttribute('download')) return;
      const url = new URL(a.href, window.location.href);
      if (url.origin !== window.location.origin) return;
      if (url.pathname === window.location.pathname && url.search === window.location.search) return;
      // window capture — React/Next Link ishlovchilaridan oldin: o'tish to'xtatiladi, tasdiqdan keyin davom etadi
      e.preventDefault();
      e.stopPropagation();
      const href = url.pathname + url.search + url.hash;
      setPending(() => () => router.push(href));
    };
    window.addEventListener('click', onClick, true);
    return () => window.removeEventListener('click', onClick, true);
  }, [router]);

  const confirmLeave = useCallback((go: () => void) => {
    if (dirtyRef.current) setPending(() => go);
    else go();
  }, []);

  // qobiqdagi router.push o'tishlari ham shu tasdiqdan o'tadi
  useEffect(() => registerNavGuard(confirmLeave), [confirmLeave]);

  const dialog = (
    <ConfirmDialog
      open={pending !== null}
      onOpenChange={(o) => !o && setPending(null)}
      title="Saqlanmagan o'zgarishlar bor — chiqib ketasizmi?"
      description="Sahifadan chiqsangiz, saqlanmagan o'zgarishlar yo'qoladi."
      cancelLabel="Qolish"
      confirmLabel="Chiqish"
      destructive
      onConfirm={() => {
        const go = pending;
        setPending(null);
        dirtyRef.current = false;
        discardedRef.current = true;
        go?.();
      }}
    />
  );

  return { dialog, confirmLeave, discardedRef };
}
