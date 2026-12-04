'use client';

import { useParams } from 'next/navigation';
import { ReportWorkspace } from '@/components/report/ReportWorkspace';

// Ochishning o'zi holatni o'zgartirmaydi: "yuborilgan" → "ko'rib chiqilmoqda" boshqaruvchining
// birinchi amalida (katak izohi, izoh qarori, qaytarish yoki qabul) — services/api.ts reviewApi.
export default function ReviewPage() {
  const { id } = useParams<{ id: string }>();
  return <ReportWorkspace subId={decodeURIComponent(id)} mode="manager" />;
}
