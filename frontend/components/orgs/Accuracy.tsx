'use client';

// AKM ma'lumotni o'zi kiritadi va to'g'riligini tasdiqlaydi — javobgarlik o'zida (backend docs/passport-spec.md 4.1).

import { useCallback, useRef, useState } from 'react';
import { BadgeCheck, ShieldAlert } from 'lucide-react';
import { Button } from '@/components/ui/button';
import { Checkbox } from '@/components/ui/checkbox';
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from '@/components/ui/dialog';
import { cn } from '@/lib/utils';
import { fmtDateTime } from '@/lib/format';
import type { Confirmation } from '@/services/passports';

/** `ask()` — oyna ochiladi; belgi qo'yilib tasdiqlansa `true`, yopilsa `false` */
export function useAccuracyConfirm() {
  const [open, setOpen] = useState(false);
  const [checked, setChecked] = useState(false);
  const answer = useRef<((ok: boolean) => void) | null>(null);
  const ask = useCallback(
    () =>
      new Promise<boolean>((resolve) => {
        answer.current?.(false);
        answer.current = resolve;
        setChecked(false);
        setOpen(true);
      }),
    [],
  );
  const finish = (ok: boolean) => {
    setOpen(false);
    answer.current?.(ok);
    answer.current = null;
  };
  const dialog = (
    <Dialog open={open} onOpenChange={(next) => !next && finish(false)}>
      <DialogContent className="sm:max-w-[520px]">
        <DialogHeader>
          <DialogTitle>Ma&apos;lumotlar to&apos;g&apos;rimi?</DialogTitle>
          <DialogDescription className="text-[15px]">Kiritilgan ma&apos;lumotlarning to&apos;g&apos;riligiga kutubxonangiz javobgar. Ismingiz va tasdiqlagan vaqtingiz saqlanadi.</DialogDescription>
        </DialogHeader>
        <label className="flex cursor-pointer items-start gap-3 rounded-xl border bg-secondary px-4 py-3.5 text-[15px] leading-snug font-medium">
          <Checkbox checked={checked} onCheckedChange={(v) => setChecked(v === true)} className="mt-0.5 size-5 bg-card" />
          Ma&apos;lumotlarni tekshirdim, hammasini to&apos;g&apos;ri kiritdim
        </label>
        <DialogFooter>
          <Button variant="outline" onClick={() => finish(false)}>
            Bekor qilish
          </Button>
          <Button disabled={!checked} onClick={() => finish(true)}>
            <BadgeCheck /> Tasdiqlash
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
  return { ask, dialog };
}

/** Tasdiq holati. `onConfirm` berilsa (AKMning o'zi) — tugma bilan; boshqalarga — faqat holat */
export function AccuracyStatus({ value, onConfirm, busy }: { value: Confirmation | null; onConfirm?: () => void; busy?: boolean }) {
  const good = value?.current === true;
  const title = good ? "Ma'lumotlar to'g'riligi tasdiqlangan" : value ? "Tasdiqdan keyin ma'lumot o'zgargan" : "Ma'lumotlar to'g'riligi hali tasdiqlanmagan";
  const by = value ? `${value.confirmedBy} · ${fmtDateTime(value.confirmedAt)}` : null;
  return (
    <section
      aria-label="Tasdiq holati"
      className={cn(
        'flex flex-wrap items-center gap-x-4 gap-y-3 rounded-2xl border px-5 py-4',
        good ? 'bg-[var(--tone-green-bg)] text-[var(--tone-green-fg)]' : 'bg-[var(--tone-amber-bg)] text-[var(--tone-amber-fg)]',
      )}
    >
      {good ? <BadgeCheck className="size-6 shrink-0" /> : <ShieldAlert className="size-6 shrink-0" />}
      <div className="min-w-0 flex-1 basis-72">
        <h2 className="text-[16px] font-semibold">{title}</h2>
        <p className="text-[14px]">
          {good
            ? by
            : onConfirm
              ? `${by ? `Avvalgi tasdiq: ${by}. ` : ''}Pasport, bino va jihozlar, profilni tekshirib chiqing va tasdiqlang.`
              : by
                ? `Avvalgi tasdiq: ${by}`
                : "Kutubxona o'z ma'lumotlarini tekshirib, tasdiqlashi kerak."}
        </p>
      </div>
      {onConfirm && !good && (
        <Button onClick={onConfirm} disabled={busy}>
          <BadgeCheck /> Ma&apos;lumotlarni tasdiqlash
        </Button>
      )}
    </section>
  );
}
