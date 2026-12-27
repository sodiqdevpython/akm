'use client';

// AKM statistikasi: viloyat AKM — o'zi va tuman (shahar) AKMlari, tuman AKM — faqat o'zi.

import { PageSkeleton } from '@/components/common/states';
import { StatisticsView } from '@/components/stats/StatisticsView';
import { useCurrentOrg } from '@/services/hooks';

export default function AkmStatisticsPage() {
  const org = useCurrentOrg();
  return org ? <StatisticsView key={org.id} home={org} /> : <PageSkeleton />;
}
