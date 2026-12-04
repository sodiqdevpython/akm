'use client';

import { useParams } from 'next/navigation';
import { ReportWorkspace } from '@/components/report/ReportWorkspace';

export default function LeaderReportPage() {
  const { id } = useParams<{ id: string }>();
  return <ReportWorkspace subId={decodeURIComponent(id)} mode="leader" />;
}
