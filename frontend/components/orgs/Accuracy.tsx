'use client';

// AKM ma'lumotni o'zi kiritadi va to'g'riligini tasdiqlaydi — javobgarlik o'zida (backend docs/passport-spec.md 4.1).

import { useCallback, useRef, useState } from 'react';
import { BadgeCheck } from 'lucide-react';
import { Button } from '@/components/ui/button';
import { Checkbox } from '@/components/ui/checkbox';
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from '@/components/ui/dialog';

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
