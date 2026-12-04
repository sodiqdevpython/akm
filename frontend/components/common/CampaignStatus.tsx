import type { Campaign } from '@/types';
import { cn } from '@/lib/utils';

export const CAMPAIGN_STATUS: Record<Campaign['status'], { label: string; cls: string }> = {
  draft: { label: 'Qoralama', cls: 'bg-[var(--tone-slate-bg)] text-[var(--tone-slate-fg)] before:bg-[var(--status-none)]' },
  published: { label: "E'lon qilingan", cls: 'bg-[var(--tone-green-bg)] text-[var(--tone-green-fg)] before:bg-[var(--status-good)]' },
  closed: { label: 'Yopilgan', cls: 'bg-[var(--tone-violet-bg)] text-[var(--tone-violet-fg)] before:bg-[var(--series-1)]' },
};

export function CampaignStatus({ status }: { status: Campaign['status'] }) {
  return <span className={cn('inline-flex h-[22px] items-center gap-1.5 rounded-full px-2 text-[12px] font-medium whitespace-nowrap before:size-1.5 before:rounded-full', CAMPAIGN_STATUS[status].cls)}>{CAMPAIGN_STATUS[status].label}</span>;
}

