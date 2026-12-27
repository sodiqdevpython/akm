'use client';

// Hudud pasporti (faqat viloyat AKM): o'z viloyati → tuman → AKM. Faqat o'qish; o'z tashkiloti — «Kutubxona profili»da.

import { Suspense, useEffect } from 'react';
import { useRouter, useSearchParams } from 'next/navigation';
import { MapPinOff } from 'lucide-react';
import { AreaPassport, type OrgLinks } from '@/components/orgs/AreaPassport';
import { OrgPage } from '@/components/orgs/OrgPage';
import { useFocusModeEffect } from '@/components/orgs/parts';
import { EmptyState, PageSkeleton } from '@/components/common/states';
import { useCurrentOrg } from '@/services/hooks';

const BASE = '/akm/organizations';

function RegionPassport() {
  const params = useSearchParams();
  const router = useRouter();
  const own = useCurrentOrg();
  useFocusModeEffect();
  const org = params.get('org');
  const district = params.get('district');
  useEffect(() => {
    document.getElementById('app-main')?.scrollTo({ top: 0 });
  }, [org, district]);

  if (!own) return <PageSkeleton />;
  if (own.level !== 'region') return <EmptyState icon={<MapPinOff />} title="Hudud pasporti viloyat AKM uchun" description="O'z kutubxonangiz ma'lumotlari «Kutubxona profili»da." />;

  const links: OrgLinks = {
    region: () => BASE,
    district: (id) => `${BASE}?district=${id}`,
    org: (id) => (id === own.id ? '/akm/profile' : `${BASE}?org=${id}`),
  };
  if (org) return <OrgPage key={org} id={org} viewer="akm" links={links} />;
  const place = district ? ({ kind: 'district', id: district } as const) : ({ kind: 'region', id: own.regionId } as const);
  return <AreaPassport key={place.kind + place.id} {...place} canEdit={false} links={links} onOpen={(href) => router.push(href)} />;
}

export default function Page() {
  return (
    <Suspense fallback={<PageSkeleton />}>
      <RegionPassport />
    </Suspense>
  );
}
