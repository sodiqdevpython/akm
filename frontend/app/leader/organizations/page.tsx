'use client';

import { Suspense } from 'react';
import { OrgRegistry } from '@/components/orgs/OrgRegistry';
import { PageSkeleton } from '@/components/common/states';

export default function Page() {
  return (
    <Suspense fallback={<PageSkeleton />}>
      <OrgRegistry readOnly />
    </Suspense>
  );
}
