'use client';

// A6. Kutubxona profili — o'z tashkilotining pasport sahifasi: AKMning o'zi to'ldiradi va to'g'riligini tasdiqlaydi.

import { OrgPage } from '@/components/orgs/OrgPage';
import { useFocusModeEffect } from '@/components/orgs/parts';
import { PageSkeleton } from '@/components/common/states';
import { useCurrentOrg } from '@/services/hooks';

export default function ProfilePage() {
  const org = useCurrentOrg();
  useFocusModeEffect();
  if (!org) return <PageSkeleton />;
  // hudud pasporti faqat viloyat AKMda bor — tuman AKMda yo'l oddiy matn bo'lib chiqadi
  const base = '/akm/organizations';
  return <OrgPage key={org.id} id={org.id} viewer="akm" links={org.level === 'region' ? { region: () => base, district: (id) => `${base}?district=${id}` } : {}} />;
}
