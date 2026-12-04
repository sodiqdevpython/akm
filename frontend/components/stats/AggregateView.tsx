'use client';

// Hudud/respublika bo'yicha avtomatik yig'ilgan shakl (faqat o'qish) — ReportGrid asosida.

import { useMemo } from 'react';
import { CheckCircle2, CircleDashed, Sigma } from 'lucide-react';
import type { Campaign, Organization } from '@/types';
import { ReportGrid } from '@/components/grid/ReportGrid';
import { EmptyState } from '@/components/common/states';
import { Bar } from '@/components/common/visual';
import { getModel, prepare } from '@/lib/validation/engine';
import { useSource } from '@/services/hooks';
import { aggregate } from '@/services/stats';

export function useAggregate(campaign: Campaign | null, code: string, orgs: Organization[], acceptedOnly = true) {
  const src = useSource();
  return useMemo(() => {
    if (!campaign) return null;
    const r = aggregate(src, campaign, code, orgs.map((o) => o.id), { acceptedOnly });
    if (!r.template) return null;
    const firstSub = r.included.length ? src.orgSubmissions(campaign.id, r.included[0]).find((s) => src.template(s.templateId)?.code === code) : undefined;
    const dyn = firstSub ? src.materialize(firstSub).dynamicRows : undefined;
    const data = prepare({ template: r.template, values: r.values, dynamicRows: dyn });
    return { ...r, template: r.template, model: getModel(r.template, dyn), resolved: data.grid.values };
  }, [src, campaign, code, orgs, acceptedOnly]);
}

export function AggregateView({ agg, maxHeight }: { agg: ReturnType<typeof useAggregate>; maxHeight?: string }) {
  if (!agg) return <EmptyState icon={<Sigma />} title="Bu davrda shakl yo'q" />;
  if (!agg.included.length) return <EmptyState icon={<Sigma />} title="Qabul qilingan hisobot hali yo'q" description="Yig'indi faqat qabul qilingan hisobotlardan tuziladi." />;
  const total = agg.included.length + agg.missing.length;
  const share = total ? agg.included.length / total : 0;
  return (
    <div className="min-w-0 space-y-3">
      <div className="flex flex-wrap items-center gap-x-5 gap-y-2.5 rounded-xl border bg-[var(--color-subtle)] px-4 py-3 text-[13px]">
        <span className="inline-flex min-w-0 items-center gap-2.5 font-medium">
          <span className="flex size-8 shrink-0 items-center justify-center rounded-full bg-[var(--color-primary-soft)] text-[var(--color-primary-hex)]">
            <Sigma className="size-4" />
          </span>
          <span className="truncate">{agg.template.code}. Yig&apos;ma shakl</span>
        </span>
        <span className="inline-flex items-center gap-1.5 text-muted-foreground">
          <CheckCircle2 className="size-4 text-[var(--series-4)]" /> yig&apos;ildi: <b className="font-semibold text-foreground tabular">{agg.included.length}</b>/{total} tashkilot
        </span>
        {agg.missing.length > 0 && (
          <span className="inline-flex items-center gap-1.5 text-muted-foreground">
            <CircleDashed className="size-4 text-[var(--series-3)]" /> hali yo&apos;q: <b className="font-semibold text-foreground tabular">{agg.missing.length}</b>
          </span>
        )}
        <span className="ml-auto hidden items-center gap-2.5 sm:flex" aria-hidden>
          <Bar value={share} tone={share >= 1 ? 'good' : 'primary'} className="w-32" />
          <span className="text-[12.5px] text-muted-foreground tabular">{Math.round(share * 100)}%</span>
        </span>
      </div>
      <ReportGrid
        template={agg.template}
        model={agg.model}
        values={agg.resolved}
        resolved={agg.resolved}
        findings={[]}
        readOnly
        maxHeight={maxHeight ?? '60vh'}
      />
    </div>
  );
}
