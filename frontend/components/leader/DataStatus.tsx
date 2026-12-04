'use client';

// Davr ma'lumotlari holati: ochiq (yakunlanmagan) e'lon uchun "Dastlabki ma'lumot (n/N)" belgisi va izohi.

import { Hourglass } from 'lucide-react';
import { cn } from '@/lib/utils';
import { Callout } from '@/components/common/visual';
import { fmtDateTime, fmtInt } from '@/lib/format';
import type { PeriodState } from '@/services/analytics';

/** n/N — filtr bo'yicha hisobga olingan shakllar / jami kutilgan */
function counts(state: PeriodState, acceptedOnly: boolean) {
  return { n: acceptedOnly ? state.accepted : state.sent, total: state.total };
}

/** Kichik chip: "Dastlabki ma'lumot (1 320/1 827)" */
export function ProvisionalBadge({ state, acceptedOnly, className }: { state: PeriodState; acceptedOnly: boolean; className?: string }) {
  if (state.final) return null;
  const { n, total } = counts(state, acceptedOnly);
  return (
    <span
      className={cn('inline-flex h-[26px] shrink-0 items-center gap-1.5 rounded-full border border-[color-mix(in_oklab,var(--tone-amber-fg),transparent_72%)] bg-[var(--tone-amber-bg)] px-2.5 text-[12.5px] font-medium whitespace-nowrap text-[var(--tone-amber-fg)] tabular', className)}
      title="Hisobot yuborish hali yopilmagan — ko'rsatkichlar o'zgarishi mumkin"
    >
      <Hourglass className="size-3.5" />
      Dastlabki ma&apos;lumot ({fmtInt(n)}/{fmtInt(total)})
    </span>
  );
}

/** Sahifa boshidagi izoh: ochiq davr tanlanganda */
export function ProvisionalCallout({ state, acceptedOnly, onPickFinal, className }: { state: PeriodState; acceptedOnly: boolean; onPickFinal?: () => void; className?: string }) {
  if (state.final) return null;
  const { n, total } = counts(state, acceptedOnly);
  return (
    <Callout
      tone="warning"
      className={className}
      icon={<Hourglass />}
      title={`Dastlabki ma'lumot (${fmtInt(n)}/${fmtInt(total)})`}
      action={
        onPickFinal ? (
          <button type="button" onClick={onPickFinal} className="text-[13px] font-medium underline-offset-2 hover:underline">
            Yakunlangan davrni ko&apos;rish
          </button>
        ) : undefined
      }
    >
      Hisobot yuborish hali yopilmagan{state.deadline ? ` (muddat: ${fmtDateTime(state.deadline)})` : ''} — {acceptedOnly ? 'qabul qilingan' : 'yuborilgan'} {fmtInt(n)} ta shakl asosida. Ko&apos;rsatkichlar
      o&apos;zgarishi mumkin; intizomda muddati kelmagan shakllar hisobga olinmaydi, trend ko&apos;rsatilmaydi.
    </Callout>
  );
}
