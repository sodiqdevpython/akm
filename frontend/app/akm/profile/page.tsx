'use client';

// A6. Kutubxona profili: ikki qavatli sarlavha kartasi (avatar, nom, daraja, to'liqlik halqasi) va
// Trendora «Settings» uslubidagi tahrir (ProfileEditor).

import { CheckCircle2, MapPin, ShieldCheck } from 'lucide-react';
import { PageSkeleton } from '@/components/common/states';
import { OrgAvatar, ProgressRing } from '@/components/common/visual';
import { TONE } from '@/components/common/badges';
import { ProfileEditor } from '@/components/profile/ProfileEditor';
import { useCurrentOrg, useOrgs, useRegions } from '@/services/hooks';
import { profileCompleteness } from '@/lib/profile';
import { cn } from '@/lib/utils';
import type { OrgLevel } from '@/types';

const LEVEL: Record<OrgLevel, string> = { national: 'Respublika darajasi', region: 'Viloyat darajasi', district: 'Tuman (shahar) darajasi' };

export default function ProfilePage() {
  const org = useCurrentOrg();
  const orgs = useOrgs();
  const regions = useRegions();
  if (!org) return <PageSkeleton />;

  const completeness = profileCompleteness(org);
  const region = regions.find((r) => r.id === org.regionId);
  const parent = org.parentId ? orgs.find((o) => o.id === org.parentId) : null;

  return (
    <div className="space-y-6">
      <section className="fade-in-up min-w-0 rounded-2xl border bg-[var(--color-subtle)] p-1 shadow-[var(--shadow-card)]">
        <div className="flex flex-col gap-4 rounded-xl border bg-card px-4 py-4 shadow-[var(--shadow-xs)] md:flex-row md:items-center md:px-5">
          <div className="flex min-w-0 flex-1 items-center gap-4">
            <OrgAvatar name={org.shortName} size="lg" className="size-12 text-base sm:size-14 sm:text-lg" />
            <div className="min-w-0">
              <div className="mono-label">Kutubxona profili</div>
              <h1 className="mt-0.5 line-clamp-2 text-[18px] leading-tight font-semibold tracking-[-0.02em] text-balance sm:text-[20px] md:line-clamp-1 md:text-[22px]" title={org.name}>
                {org.name}
              </h1>
            </div>
          </div>
          <div className="flex items-center gap-3 md:border-l md:pl-5">
            <ProgressRing value={completeness.pct / 100} size={56} stroke={6} />
            <div className="min-w-0 text-[13px]">
              <div className="font-semibold">Profil to&apos;liqligi</div>
              <div className="max-w-60 text-muted-foreground">
                {completeness.missing.length ? `To'ldirilmagan: ${completeness.missing.slice(0, 3).join(', ')}${completeness.missing.length > 3 ? '…' : ''}` : "Barcha asosiy ma'lumotlar kiritilgan"}
              </div>
            </div>
          </div>
        </div>
        <div className="flex flex-wrap gap-2 px-3 pt-2.5 pb-1.5">
          <span className={cn('inline-flex h-[22px] items-center gap-1.5 rounded-full px-2 text-[12px] font-medium', TONE.violet)}>
            <ShieldCheck className="size-3" /> {org.type}
          </span>
          <span className="inline-flex h-[22px] items-center rounded-full border bg-card px-2 text-[12px] text-muted-foreground">{LEVEL[org.level]}</span>
          {region && (
            <span className="inline-flex h-[22px] items-center gap-1 rounded-full border bg-card px-2 text-[12px] text-muted-foreground">
              <MapPin className="size-3" /> {region.name}
            </span>
          )}
          {parent && <span className="inline-flex h-[22px] max-w-full items-center truncate rounded-full border bg-card px-2 text-[12px] text-muted-foreground">Yuqori tashkilot: {parent.shortName}</span>}
          {completeness.pct >= 100 && (
            <span className={cn('inline-flex h-[22px] items-center gap-1.5 rounded-full px-2 text-[12px] font-medium', TONE.green)}>
              <CheckCircle2 className="size-3" /> Profil to&apos;liq
            </span>
          )}
        </div>
      </section>
      <ProfileEditor org={org} />
    </div>
  );
}
