'use client';

// A4. Yuborish oynasi: shakllar bo'yicha xulosa, bloklovchi xatolar, asoslanmagan ogohlantirishlar,
// tasdiq belgisi. Ball AKMga ko'rsatilmaydi. Imzolash bosqichi yo'q — tasdiqlangach darhol yuboriladi.

import { useMemo, useState } from 'react';
import { AlertOctagon, AlertTriangle, Loader2, Send } from 'lucide-react';
import { toast } from 'sonner';
import type { Finding } from '@/types';
import { Button } from '@/components/ui/button';
import { Checkbox } from '@/components/ui/checkbox';
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from '@/components/ui/dialog';
import { SeverityIcon, StatusBadge } from '@/components/common/badges';
import { evaluate } from '@/services/evaluation';
import { reportsApi } from '@/services/api';
import { useSource } from '@/services/hooks';
import { justificationState } from '@/lib/scoring';
import type { SubmissionRecord } from '@/services/mock/world';
import { cn } from '@/lib/utils';
import { ServerCheck } from './ServerCheck';

interface Props {
  open: boolean;
  onOpenChange: (o: boolean) => void;
  subs: SubmissionRecord[];
  currentId: string;
  /** joriy shaklning jonli topilmalari (saqlanmagan o'zgarishlar bilan) */
  liveFindings: Finding[];
  onGoTo: (subId: string, f?: Finding) => void;
  beforeSubmit: () => Promise<void>;
}

export function SubmitDialog({ open, onOpenChange, subs, currentId, liveFindings, onGoTo, beforeSubmit }: Props) {
  const src = useSource();
  const [picked, setPicked] = useState<Set<string>>(new Set([currentId]));
  const [agreeWarnings, setAgreeWarnings] = useState(false);
  const [confirm, setConfirm] = useState(false);
  const [sending, setSending] = useState(false);

  const rows = useMemo(() => {
    return subs.map((s) => {
      const t = src.template(s.templateId)!;
      const ev = s.status === 'not_started' ? null : evaluate(src, s.id);
      const findings = s.id === currentId ? liveFindings : ev?.findings ?? [];
      const jByKey = new Map(s.justifications.map((j) => [j.findingKey, j]));
      // asoslangan: izoh rad etilmagan va eskirmagan (yozilgandan keyin qiymat o'zgarmagan)
      const justified = (f: Finding) => {
        const st = justificationState(jByKey.get(f.key), f);
        return st === 'pending' || st === 'accepted';
      };
      const blockers = findings.filter((f) => f.severity === 'block');
      const warnings = findings.filter((f) => f.severity === 'warning' && !justified(f));
      // bo'sh shakl (birorta ko'rsatkich kiritilmagan) tanlanmaydi va yuborilmaydi
      const empty = findings.some((f) => f.ruleType === 'not_empty' && f.severity === 'block');
      const editable = s.status === 'draft' || s.status === 'returned' || (s.id === currentId && s.status === 'not_started');
      // joriy shakl tahrirlanmagan bo'lsa ham (masalan profildan to'lgan J5) yuborilishi mumkin — bo'sh bo'lmasa
      const canSubmit = editable && !empty;
      return { s, t, findings, blockers, warnings, canSubmit, empty: editable && empty };
    });
  }, [subs, src, currentId, liveFindings]);

  const selected = rows.filter((r) => picked.has(r.s.id) && r.canSubmit);
  const emptyRows = rows.filter((r) => r.empty);
  const blockers = selected.flatMap((r) => r.blockers.map((f) => ({ r, f })));
  const warnings = selected.flatMap((r) => r.warnings.map((f) => ({ r, f })));
  const campaign = src.campaign(subs[0]?.campaignId ?? '');
  const ready = selected.length > 0 && blockers.length === 0 && (warnings.length === 0 || agreeWarnings) && confirm;
  // tugma nega o'chirilganini footerda aytamiz (tasdiq belgisi ko'pincha ro'yxat ostida, ko'rinmay qoladi)
  const blockedReason =
    selected.length === 0
      ? 'Kamida bitta shaklni tanlang'
      : blockers.length > 0
        ? `${blockers.length} ta bloklovchi xatoni tuzating`
        : warnings.length > 0 && !agreeWarnings
          ? "Ogohlantirishlarni asoslang yoki shu holicha yuborishni belgilang"
          : !confirm
            ? "Ma'lumotlar to'g'riligini tasdiqlang"
            : null;

  const doSubmit = async () => {
    setSending(true);
    try {
      await beforeSubmit();
      await reportsApi.submit(selected.map((r) => r.s.id));
      const resent = selected.every((r) => r.s.status === 'returned');
      toast.success(resent ? `${selected.length} ta shakl tuzatilib qayta yuborildi` : `${selected.length} ta shakl yuborildi`, {
        description: "Boshqaruvchiga bildirishnoma ketdi — qaror chiqqach sizga xabar keladi",
      });
      onOpenChange(false);
    } catch (e) {
      toast.error((e as Error).message);
    } finally {
      setSending(false);
    }
  };

  return (
    <Dialog open={open} onOpenChange={(o) => !sending && onOpenChange(o)}>
      <DialogContent className="flex max-h-[90vh] flex-col gap-0 overflow-hidden p-0 sm:max-w-2xl">
        <DialogHeader className="px-6 pt-6 pb-5">
          <DialogTitle>Hisobotni yuborish</DialogTitle>
          <DialogDescription>{campaign?.title ?? ''} — yuboriladigan shakllarni tanlang.</DialogDescription>
        </DialogHeader>

        <div className="min-h-0 flex-1 overflow-y-auto border-t px-6 py-5">
          <div className="space-y-4">
              <div className="overflow-x-auto rounded-xl border">
                <table className="w-full text-[13px]">
                  <thead className="bg-secondary text-[12.5px] text-muted-foreground">
                    <tr className="border-b">
                      <th className="w-10 px-3 py-2.5" />
                      <th className="px-2 py-2.5 text-left font-medium">Shakl</th>
                      <th className="hidden px-2 py-2.5 text-left font-medium sm:table-cell">Holat</th>
                      <th className="px-2 py-2.5 text-center font-medium" title="Bloklovchi xatolar">
                        Blok.
                      </th>
                      <th className="px-2 py-2.5 text-center font-medium" title="Asoslanmagan ogohlantirishlar">
                        Ogohl.
                      </th>
                    </tr>
                  </thead>
                  <tbody>
                    {rows.map((r) => (
                      <tr key={r.s.id} className={cn('border-t first:border-t-0', r.s.id === currentId && 'bg-[var(--color-primary-soft)]', !r.canSubmit && 'text-muted-foreground')}>
                        <td className="px-3">
                          <Checkbox
                            disabled={!r.canSubmit}
                            title={r.empty ? "Shakl bo'sh — avval ko'rsatkichlarni kiriting" : undefined}
                            checked={picked.has(r.s.id) && r.canSubmit}
                            onCheckedChange={(v) => {
                              const n = new Set(picked);
                              if (v) n.add(r.s.id);
                              else n.delete(r.s.id);
                              setPicked(n);
                            }}
                            aria-label={`${r.t.code} ni tanlash`}
                          />
                        </td>
                        <td className="px-2 py-2">
                          <button className="flex items-center gap-2.5 rounded-[6px] text-left outline-none hover:underline focus-visible:ring-3 focus-visible:ring-ring/30" onClick={() => onGoTo(r.s.id)}>
                            <span className="flex size-8 shrink-0 items-center justify-center rounded-full bg-secondary text-[11.5px] font-semibold text-foreground tabular">{r.t.code}</span>
                            <span className="line-clamp-2">{r.t.title}</span>
                          </button>
                        </td>
                        <td className="hidden px-2 sm:table-cell">
                          {r.empty ? (
                            <span className="inline-flex h-[22px] items-center rounded-full bg-[var(--tone-rose-bg)] px-2 text-[12px] font-medium text-[var(--tone-rose-fg)]">Bo&apos;sh</span>
                          ) : (
                            <StatusBadge status={r.s.status} />
                          )}
                        </td>
                        <td className="px-2 text-center tabular">
                          {r.blockers.length ? <span className="inline-flex h-5 min-w-5 items-center justify-center rounded-full bg-[var(--tone-rose-bg)] px-1.5 font-semibold text-[var(--tone-rose-fg)]">{r.blockers.length}</span> : <span className="text-muted-foreground">—</span>}
                        </td>
                        <td className="px-2 text-center tabular">
                          {r.warnings.length ? <span className="inline-flex h-5 min-w-5 items-center justify-center rounded-full bg-[var(--tone-amber-bg)] px-1.5 font-medium text-[var(--tone-amber-fg)]">{r.warnings.length}</span> : <span className="text-muted-foreground">—</span>}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>

              {/* DRF backend ulangan bo'lsa — tanlangan shakllar serverda (Python dvigatel) qayta tekshiriladi */}
              <ServerCheck
                items={selected.map((r) => ({ subId: r.s.id, code: r.t.code, findings: r.findings, justifications: r.s.justifications }))}
                beforeCheck={beforeSubmit}
              />

              {emptyRows.length > 0 && (
                <div className="rounded-xl border border-[color-mix(in_oklab,var(--tone-rose-fg),transparent_78%)] bg-[var(--tone-rose-bg)] p-3.5 text-[12.5px] text-[var(--tone-rose-fg)]">
                  <div className="flex items-center gap-1.5 text-[14px] font-semibold">
                    <AlertOctagon className="size-4 shrink-0" /> Bo&apos;sh shakl yuborilmaydi: {emptyRows.map((r) => r.t.code).join(', ')}
                  </div>
                  <div className="mt-1 opacity-90">Kamida bitta ko&apos;rsatkich kiritilishi kerak. Ko&apos;rsatkich tatbiq etilmasa, katakka «—» qo&apos;yib sababini yozing.</div>
                </div>
              )}

              {blockers.length > 0 && (
                <div className="rounded-xl border border-[color-mix(in_oklab,var(--tone-rose-fg),transparent_78%)] bg-[var(--tone-rose-bg)] p-3.5 text-[12.5px]">
                  <div className="mb-2.5 flex items-center gap-1.5 text-[14px] font-semibold text-[var(--tone-rose-fg)]">
                    <AlertOctagon className="size-4 shrink-0" /> {blockers.length} ta bloklovchi xato — tuzatilmaguncha yuborib bo&apos;lmaydi
                  </div>
                  <ul className="space-y-1.5">
                    {blockers.slice(0, 8).map(({ r, f }) => (
                      <li key={r.s.id + f.key} className="flex items-center justify-between gap-2 rounded-[10px] bg-card px-3 py-2">
                        <span className="min-w-0">
                          <b>{r.t.code}</b> · {f.where}: {f.message}
                        </span>
                        <Button size="xs" variant="outline" className="shrink-0" onClick={() => onGoTo(r.s.id, f)}>
                          Tuzatishga o&apos;tish
                        </Button>
                      </li>
                    ))}
                  </ul>
                </div>
              )}

              {warnings.length > 0 && (
                <div className="rounded-xl border border-[color-mix(in_oklab,var(--tone-amber-fg),transparent_75%)] bg-[var(--tone-amber-bg)] p-3.5 text-[12.5px]">
                  <div className="mb-1 flex items-center gap-1.5 text-[14px] font-semibold text-[var(--tone-amber-fg)]">
                    <AlertTriangle className="size-4 shrink-0" /> {warnings.length} ta asoslanmagan ogohlantirish
                  </div>
                  <div className="mb-2 text-[var(--tone-amber-fg)] opacity-90">Har biriga izoh yozing yoki shu holicha yuborishni belgilang.</div>
                  <ul className="mb-2 max-h-36 space-y-1.5 overflow-y-auto">
                    {warnings.map(({ r, f }) => (
                      <li key={r.s.id + f.key} className="flex items-center justify-between gap-2 rounded-[10px] bg-card px-3 py-2">
                        <span className="flex min-w-0 items-start gap-1.5">
                          <SeverityIcon severity="warning" className="mt-0.5" />
                          <span>
                            <b>{r.t.code}</b> · {f.message}
                          </span>
                        </span>
                        <Button size="xs" variant="outline" className="shrink-0" onClick={() => onGoTo(r.s.id, f)}>
                          Asoslash
                        </Button>
                      </li>
                    ))}
                  </ul>
                  <label className="flex cursor-pointer items-center gap-2 font-medium text-[var(--tone-amber-fg)]">
                    <Checkbox checked={agreeWarnings} onCheckedChange={(v) => setAgreeWarnings(Boolean(v))} className="bg-card" /> Ogohlantirishlarni ko&apos;rib chiqdim, shu holicha yuboraman
                  </label>
                </div>
              )}

              <label className={cn('flex cursor-pointer items-start gap-3 rounded-xl border p-3.5 text-[13.5px] transition-colors', confirm ? 'border-[color-mix(in_oklab,var(--tone-green-fg),transparent_70%)] bg-[var(--tone-green-bg)]' : 'bg-card hover:bg-[var(--color-subtle)]')}>
                <Checkbox checked={confirm} onCheckedChange={(v) => setConfirm(Boolean(v))} className="mt-0.5 bg-card" />
                Ma&apos;lumotlar to&apos;g&apos;riligini tasdiqlayman. Yuborilgandan so&apos;ng qiymatlarni faqat boshqaruvchi qaytargan taqdirda o&apos;zgartirish mumkin.
              </label>
          </div>
        </div>

        <DialogFooter className="mx-0 mb-0">
          {blockedReason && (
                <span className="flex items-center gap-1.5 text-[12.5px] text-muted-foreground sm:mr-auto" aria-live="polite">
                  <AlertTriangle className="size-3.5 shrink-0 text-[var(--color-text-faint)]" /> {blockedReason}
                </span>
              )}
              <Button variant="outline" disabled={sending} onClick={() => onOpenChange(false)}>
                Bekor qilish
              </Button>
              <Button disabled={!ready || sending} onClick={doSubmit}>
                {sending ? <Loader2 className="animate-spin" /> : <Send />} {sending ? 'Yuborilmoqda…' : `Yuborish (${selected.length})`}
              </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
