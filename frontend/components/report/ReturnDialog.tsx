'use client';

// B6. Qaytarish: sabab majburiy, izohli kataklar ro'yxati avtomatik qo'shiladi.

import { useMemo, useState } from 'react';
import { Loader2, MessageSquare, RotateCcw } from 'lucide-react';
import { toast } from 'sonner';
import type { Finding } from '@/types';
import { Button } from '@/components/ui/button';
import { Checkbox } from '@/components/ui/checkbox';
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from '@/components/ui/dialog';
import { Textarea } from '@/components/ui/textarea';
import { SeverityIcon } from '@/components/common/badges';
import { reviewApi } from '@/services/api';
import { useSource } from '@/services/hooks';
import type { SubmissionRecord } from '@/services/mock/world';
import { stripTemplate } from '@/lib/validation';

export function ReturnDialog({
  open,
  onOpenChange,
  sub,
  findings,
  onReturned,
}: {
  open: boolean;
  onOpenChange: (o: boolean) => void;
  sub: SubmissionRecord;
  findings: Finding[];
  /** qaytarilgandan keyin (masalan navbatdagi keyingi hisobotga o'tish) */
  onReturned?: () => void;
}) {
  const commented = useMemo(() => sub.comments.filter((c) => c.kind === 'manager' && !c.resolved), [sub.comments]);
  const candidates = useMemo(() => findings.filter((f) => f.severity !== 'info' && f.where.includes('/')), [findings]);
  const [picked, setPicked] = useState<Set<string>>(() => new Set(candidates.filter((f) => f.severity === 'error' || f.severity === 'block').map((f) => f.key)));
  const [reason, setReason] = useState('');
  const [busy, setBusy] = useState(false);
  const src = useSource();
  const penalty = src.settings(src.campaign(sub.campaignId)).returnedForRevision.penalty;

  const cells = [
    ...commented.map((c) => ({ cell: c.cell, text: c.text, existing: true })),
    ...candidates.filter((f) => picked.has(f.key)).map((f) => ({ cell: f.where, text: f.message, existing: false })),
  ];

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="flex max-h-[90vh] flex-col gap-0 overflow-hidden p-0 sm:max-w-xl">
        <DialogHeader className="border-b px-6 pt-6 pb-5">
          <DialogTitle>Hisobotni qaytarish</DialogTitle>
          <DialogDescription>AKM qaytarilgan hisobotni tuzatib qayta yuboradi. Qayta yuborilganda qaytarilganlik jarimasi (−{penalty}) qo&apos;llanadi.</DialogDescription>
        </DialogHeader>
        <div className="min-h-0 flex-1 space-y-5 overflow-y-auto px-6 py-5">
          <div className="space-y-1.5">
            <label htmlFor="return-reason" className="text-[13px] font-medium">
              Sabab <span className="text-[var(--color-primary-hex)]">*</span>
            </label>
            <Textarea
              id="return-reason"
              value={reason}
              onChange={(e) => setReason(e.target.value)}
              placeholder="Masalan: 3.3 Xorijiy tillar bo'yicha yig'indi mos emas, J9 bilan kitob fondini solishtiring"
              className="min-h-24 text-sm"
              autoFocus
            />
            <div className="flex justify-between text-[12px] text-[var(--color-text-faint)]">
              <span>Kamida 5 ta belgi — AKM shu izohni ko&apos;radi</span>
              <span className="tabular">{reason.trim().length}</span>
            </div>
          </div>
          {commented.length > 0 && (
            <div className="space-y-2">
              <div className="text-[13px] font-medium">Izoh qoldirilgan kataklar (avtomatik qo&apos;shiladi)</div>
              <ul className="space-y-1.5 text-[12.5px]">
                {commented.map((c) => (
                  <li key={c.id} className="flex items-start gap-2 rounded-[10px] border-l-[3px] border-l-[var(--series-1)] bg-[var(--tone-violet-bg)] px-3 py-2">
                    <MessageSquare className="mt-0.5 size-3.5 shrink-0 text-[var(--tone-violet-fg)]" />
                    <span className="min-w-0">
                      <span className="font-mono font-semibold">{c.cell}</span>: {c.text}
                    </span>
                  </li>
                ))}
              </ul>
            </div>
          )}
          {candidates.length > 0 && (
            <div className="space-y-2">
              <div className="flex items-center justify-between gap-2 text-[13px] font-medium">
                Topilmalarni katak izohi sifatida qo&apos;shish
                <span className="text-[12px] font-normal text-muted-foreground tabular">
                  {picked.size}/{candidates.length} tanlangan
                </span>
              </div>
              <ul className="max-h-56 divide-y overflow-y-auto rounded-xl border text-[12.5px]">
                {candidates.map((f) => (
                  <li key={f.key}>
                    <label className="flex cursor-pointer items-start gap-2.5 px-3 py-2.5 transition-colors hover:bg-[var(--color-subtle)]">
                      <Checkbox
                        checked={picked.has(f.key)}
                        onCheckedChange={(v) => {
                          const n = new Set(picked);
                          if (v) n.add(f.key);
                          else n.delete(f.key);
                          setPicked(n);
                        }}
                        className="mt-0.5"
                      />
                      <SeverityIcon severity={f.severity} className="mt-0.5" />
                      <span>
                        <span className="font-mono">{stripTemplate(f.cells[0] ?? f.where)}</span> — {f.message}
                      </span>
                    </label>
                  </li>
                ))}
              </ul>
            </div>
          )}
        </div>
        <DialogFooter className="mx-0 mb-0">
          <Button variant="outline" onClick={() => onOpenChange(false)}>
            Bekor qilish
          </Button>
          <Button
            disabled={reason.trim().length < 5 || busy}
            onClick={async () => {
              setBusy(true);
              try {
                await reviewApi.return(
                  sub.id,
                  reason.trim(),
                  cells.filter((c) => !c.existing).map((c) => ({ cell: c.cell, text: c.text })),
                );
                toast.success(onReturned ? 'Hisobot AKMga qaytarildi — keyingisi ochildi' : 'Hisobot AKMga qaytarildi');
                onOpenChange(false);
                onReturned?.();
              } catch (e) {
                toast.error((e as Error).message);
              } finally {
                setBusy(false);
              }
            }}
          >
            {busy ? <Loader2 className="animate-spin" /> : <RotateCcw />} Qaytarish ({cells.length} ta katak)
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
