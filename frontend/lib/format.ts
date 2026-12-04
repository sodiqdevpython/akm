import { TZDate } from '@date-fns/tz';
import { differenceInHours, differenceInMinutes, format, formatDistanceStrict } from 'date-fns';
import { uz } from 'date-fns/locale';

export const TZ = 'Asia/Tashkent';

function tz(iso: string | Date): TZDate {
  return new TZDate(typeof iso === 'string' ? new Date(iso) : iso, TZ);
}

export function fmtDate(iso?: string | null): string {
  if (!iso) return '—';
  return format(tz(iso), 'dd.MM.yyyy');
}

export function fmtDateTime(iso?: string | null): string {
  if (!iso) return '—';
  return format(tz(iso), 'dd.MM.yyyy HH:mm');
}

export function fmtTime(iso?: string | Date | null): string {
  if (!iso) return '—';
  return format(tz(iso), 'HH:mm');
}

export function fmtRelative(iso: string, now = new Date()): string {
  const d = new Date(iso);
  const mins = differenceInMinutes(now, d);
  if (mins < 1) return 'hozirgina';
  if (mins < 60) return `${mins} daqiqa oldin`;
  const hours = differenceInHours(now, d);
  if (hours < 24) return `${hours} soat oldin`;
  // pastga yaxlitlash: "9 kun 14 soat" — "9 kun oldin" (navbatdagi "9 kun" kutish belgisi bilan bir xil)
  return formatDistanceStrict(d, now, { locale: uz, addSuffix: true, roundingMethod: 'floor' });
}

export interface DeadlineInfo {
  overdue: boolean;
  days: number;
  hours: number;
  tone: 'ok' | 'soon' | 'overdue';
  label: string;
}

/** Muddatgacha qolgan vaqt: ≤3 kun — sariq, o'tib ketsa — qizil */
export function deadlineInfo(deadline: string, now = new Date()): DeadlineInfo {
  const ms = new Date(deadline).getTime() - now.getTime();
  const overdue = ms < 0;
  const abs = Math.abs(ms);
  const days = Math.floor(abs / 86_400_000);
  const hours = Math.floor((abs % 86_400_000) / 3_600_000);
  const tone = overdue ? 'overdue' : ms <= 3 * 86_400_000 ? 'soon' : 'ok';
  const label = overdue
    ? `Muddat ${days ? `${days} kun ` : ''}${hours} soat oldin o'tgan`
    : days
      ? `${days} kun ${hours} soat qoldi`
      : `${hours} soat qoldi`;
  return { overdue, days, hours, tone, label };
}

export function fmtInt(n: number | null | undefined): string {
  if (n === null || n === undefined || !Number.isFinite(n)) return '—';
  return Math.round(n).toLocaleString('ru-RU').replace(/,/g, ' ').replace(/ /g, ' ');
}

export function fmtNum(n: number | null | undefined, decimals = 1): string {
  if (n === null || n === undefined || !Number.isFinite(n)) return '—';
  return n.toLocaleString('ru-RU', { minimumFractionDigits: decimals, maximumFractionDigits: decimals }).replace(/ /g, ' ');
}

export function fmtPct(n: number | null | undefined, decimals = 1): string {
  if (n === null || n === undefined || !Number.isFinite(n)) return '—';
  return `${fmtNum(n, decimals)}%`;
}

export function fmtBytes(n: number): string {
  if (n < 1024) return `${n} B`;
  if (n < 1024 * 1024) return `${(n / 1024).toFixed(0)} KB`;
  return `${(n / 1024 / 1024).toFixed(1)} MB`;
}

export function pluralKun(n: number) {
  return `${n} kun`;
}
