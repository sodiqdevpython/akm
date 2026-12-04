'use client';

import { SectionError } from '@/components/common/ErrorFallback';

// Bo'lim ichidagi xatolik chegarasi: layout (AppShell) shu chegaradan tashqarida — sidebar va yuqori panel ishlashda davom etadi.
export default function Error({ error, retry, reset }: { error: Error & { digest?: string }; retry?: () => void; reset?: () => void }) {
  return <SectionError error={error} retry={retry} reset={reset} homeHref="/manager/dashboard" />;
}
