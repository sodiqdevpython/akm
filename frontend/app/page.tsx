'use client';

import { useEffect } from 'react';
import { useRouter } from 'next/navigation';
import { useHydrated } from '@/services/hooks';
import { ROLE_HOME, useSession } from '@/services/session';
import { PageSkeleton } from '@/components/common/states';

export default function Home() {
  const hydrated = useHydrated();
  const router = useRouter();
  const { userId, role } = useSession();
  useEffect(() => {
    if (!hydrated) return;
    router.replace(!userId ? '/login' : !role ? '/role' : ROLE_HOME[role]);
  }, [hydrated, userId, role, router]);
  return (
    <div className="p-6">
      <PageSkeleton />
    </div>
  );
}
