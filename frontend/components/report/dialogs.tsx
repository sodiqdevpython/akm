'use client';

import { useRef, useState, type ReactNode } from 'react';
import { Download, FileSpreadsheet, FileText, Loader2, Trash2, UploadCloud } from 'lucide-react';
import { toast } from 'sonner';
import type { Attachment, CellComment, CellValue, ReportTemplate, ValueGrid } from '@/types';
import { Button } from '@/components/ui/button';
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from '@/components/ui/dialog';
import { Textarea } from '@/components/ui/textarea';
import { fmtBytes, fmtDateTime } from '@/lib/format';
import { formatValue, type TemplateModel } from '@/lib/validation';
import { exportReport, parseReportFile, type ImportResult } from '@/lib/excel/report';
import type { SubmissionRecord } from '@/services/mock/world';
import { cn } from '@/lib/utils';
import { downloadFile } from '@/services/fileStore';
import { ACCEPT, checkFile } from '@/lib/fileCheck';

export function TextDialog({
  open,
  onOpenChange,
  title,
  description,
  initial = '',
  placeholder,
  confirm = 'Saqlash',
  onSubmit,
  minLength = 1,
}: {
  open: boolean;
  onOpenChange: (o: boolean) => void;
  title: string;
  description?: string;
  initial?: string;
  placeholder?: string;
  confirm?: string;
  minLength?: number;
  onSubmit: (text: string) => void | Promise<void>;
}) {
  const [text, setText] = useState(initial);
  const [busy, setBusy] = useState(false);
  // tashqaridan ochilganda (boshqa katak uchun) oldingi matn qolib ketmasligi uchun
  const [openedFor, setOpenedFor] = useState<string | null>(null);
  const key = open ? `${title}|${description ?? ''}|${initial}` : null;
  if (key !== openedFor) {
    setOpenedFor(key);
    if (key !== null) setText(initial);
  }
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="sm:max-w-lg">
        <DialogHeader>
          <DialogTitle>{title}</DialogTitle>
          {description && <DialogDescription>{description}</DialogDescription>}
        </DialogHeader>
        <Textarea autoFocus value={text} onChange={(e) => setText(e.target.value)} placeholder={placeholder} className="min-h-32 text-sm" />
        <DialogFooter>
          <Button variant="outline" onClick={() => onOpenChange(false)}>
            Bekor qilish
          </Button>
          <Button
            disabled={busy || text.trim().length < minLength}
            onClick={async () => {
              setBusy(true);
              try {
                await onSubmit(text.trim());
                onOpenChange(false);
              } catch (e) {
                toast.error((e as Error).message);
              } finally {
                setBusy(false);
              }
            }}
          >
            {busy && <Loader2 className="animate-spin" />} {confirm}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

/**
 * Tasdiqlash oynasi (window.confirm o'rniga). `children` — tafsilotlar (sonlar, ogohlantirishlar);
 * `confirmDisabled` — masalan majburiy belgi qo'yilmagan bo'lsa.
 */
export function ConfirmDialog({
  open,
  onOpenChange,
  title,
  description,
  children,
  confirm = 'Tasdiqlash',
  confirmIcon,
  destructive,
  confirmDisabled,
  onConfirm,
}: {
  open: boolean;
  onOpenChange: (o: boolean) => void;
  title: string;
  description?: ReactNode;
  children?: ReactNode;
  confirm?: string;
  confirmIcon?: ReactNode;
  destructive?: boolean;
  confirmDisabled?: boolean;
  onConfirm: () => void | Promise<void>;
}) {
  const [busy, setBusy] = useState(false);
  return (
    <Dialog open={open} onOpenChange={(o) => !busy && onOpenChange(o)}>
      <DialogContent className="sm:max-w-md">
        <DialogHeader>
          <DialogTitle>{title}</DialogTitle>
          {description && <DialogDescription>{description}</DialogDescription>}
        </DialogHeader>
        {children}
        <DialogFooter>
          <Button variant="outline" onClick={() => onOpenChange(false)} disabled={busy}>
            Bekor qilish
          </Button>
          <Button
            variant={destructive ? 'destructive' : 'default'}
            disabled={busy || confirmDisabled}
            onClick={async () => {
              setBusy(true);
              try {
                await onConfirm();
                onOpenChange(false);
              } catch (e) {
                toast.error((e as Error).message);
              } finally {
                setBusy(false);
              }
            }}
          >
            {busy ? <Loader2 className="animate-spin" /> : confirmIcon} {confirm}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

export function AttachmentsDialog({
  open,
  onOpenChange,
  attachments,
  rowCode,
  rowLabel,
  readOnly,
  onUpload,
  onRemove,
}: {
  open: boolean;
  onOpenChange: (o: boolean) => void;
  attachments: Attachment[];
  rowCode?: string | null;
  rowLabel?: string;
  readOnly?: boolean;
  onUpload: (file: File, rowCode?: string) => Promise<void>;
  onRemove: (id: string) => void | Promise<void>;
}) {
  const input = useRef<HTMLInputElement>(null);
  const [busy, setBusy] = useState(false);
  const [drag, setDrag] = useState(false);
  const list = rowCode ? attachments.filter((a) => a.rowCode === rowCode) : attachments;
  // bir nechta fayl: har biri alohida tekshiriladi (tur + mazmun imzosi, bajariladigan fayl — yo'q) va ketma-ket yuklanadi
  const upload = async (picked: FileList | File[] | null | undefined) => {
    const files = Array.from(picked ?? []);
    if (!files.length) return;
    setBusy(true);
    let ok = 0;
    try {
      for (const f of files) {
        const problem = await checkFile(f);
        if (problem) {
          toast.error(problem);
          continue;
        }
        try {
          await onUpload(f, rowCode ?? undefined);
          ok++;
        } catch (err) {
          toast.error(`«${f.name}»: ${(err as Error).message}`);
        }
      }
    } finally {
      setBusy(false);
    }
    if (ok) toast.success(ok === 1 ? 'Fayl biriktirildi' : `${ok} ta fayl biriktirildi`);
  };
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="sm:max-w-lg">
        <DialogHeader>
          <DialogTitle>{rowCode ? 'Ijro dalili' : 'Tasdiqlovchi hujjatlar'}</DialogTitle>
          <DialogDescription>{rowCode ? `${rowCode}. ${rowLabel ?? ''}` : "Hisobotga ilova qilinadigan fayllar (dalolatnoma, buyruq, rasm va h.k.)"}</DialogDescription>
        </DialogHeader>
        {!readOnly && (
          <>
            <input
              ref={input}
              type="file"
              multiple
              accept={ACCEPT}
              className="hidden"
              onChange={async (e) => {
                const picked = Array.from(e.target.files ?? []);
                e.target.value = '';
                await upload(picked);
              }}
            />
            <button
              type="button"
              disabled={busy}
              onClick={() => input.current?.click()}
              onDragOver={(e) => {
                e.preventDefault();
                setDrag(true);
              }}
              onDragLeave={() => setDrag(false)}
              onDrop={(e) => {
                e.preventDefault();
                setDrag(false);
                void upload(e.dataTransfer.files);
              }}
              className={cn(
                'flex flex-col items-center justify-center gap-2 rounded-xl border-2 border-dashed px-4 py-7 text-center transition-colors disabled:opacity-60',
                drag ? 'border-[var(--brand)] bg-[var(--color-primary-soft)]' : 'border-input bg-[var(--color-subtle)] hover:border-[var(--color-primary-ghost)]',
              )}
            >
              <span className="flex size-10 items-center justify-center rounded-full border bg-card text-muted-foreground shadow-[var(--shadow-xs)]">
                {busy ? <Loader2 className="size-5 animate-spin" /> : <UploadCloud className="size-5" />}
              </span>
              <span className="text-[14px] text-muted-foreground">
                Fayllarni shu yerga tashlang yoki <span className="font-semibold text-[var(--color-primary-hex)]">tanlang</span> (bir nechtasini birdan ham)
              </span>
              <span className="text-[12px] text-[var(--color-text-faint)]">PDF, JPG, PNG, DOC(X), XLS(X) · har biri 10 MB gacha</span>
            </button>
          </>
        )}
        <ul className="max-h-72 space-y-2 overflow-y-auto">
          {list.length === 0 && <li className="rounded-xl border border-dashed p-5 text-center text-[13px] text-muted-foreground">Fayl biriktirilmagan</li>}
          {list.map((a) => (
            <li key={a.id} className="flex items-center gap-3 rounded-xl border bg-card px-3 py-2.5 shadow-[var(--shadow-xs)]">
              <span className="flex size-9 shrink-0 items-center justify-center rounded-full bg-[var(--color-primary-soft)] text-[var(--color-primary-hex)]">
                <FileText className="size-4" />
              </span>
              <div className="min-w-0 flex-1">
                <div className="truncate text-[14px] font-medium">{a.name}</div>
                <div className="truncate text-[12px] text-muted-foreground">
                  {fmtBytes(a.size)} · {fmtDateTime(a.uploadedAt)} · {a.uploadedBy}
                  {!rowCode && a.rowCode && ` · qator ${a.rowCode}`}
                </div>
              </div>
              {a.dataUrl && (
                <Button
                  size="icon-sm"
                  variant="outline"
                  aria-label="Yuklab olish"
                  onClick={async () => {
                    try {
                      // data URL (eski) yoki brauzer omboridagi fayl havolasi (idb:…)
                      await downloadFile(a.dataUrl!, a.name);
                    } catch (err) {
                      toast.error((err as Error).message);
                    }
                  }}
                >
                  <Download />
                </Button>
              )}
              {!readOnly && (
                <Button
                  size="icon-sm"
                  variant="outline"
                  className="text-muted-foreground hover:text-[var(--tone-rose-fg)]"
                  onClick={async () => {
                    try {
                      await onRemove(a.id);
                    } catch (err) {
                      toast.error((err as Error).message);
                    }
                  }}
                  aria-label="O'chirish"
                >
                  <Trash2 />
                </Button>
              )}
            </li>
          ))}
        </ul>
      </DialogContent>
    </Dialog>
  );
}

export function CellHistoryDialog({
  open,
  onOpenChange,
  sub,
  cell,
  current,
  prev,
  comments,
}: {
  open: boolean;
  onOpenChange: (o: boolean) => void;
  sub: SubmissionRecord;
  cell: { row: string; col: string } | null;
  current: CellValue;
  prev?: { label: string; value: CellValue } | null;
  comments: CellComment[];
}) {
  if (!cell) return null;
  const versions = sub.versions.map((v) => ({ at: v.at, label: `Versiya ${v.version} (yuborilgan)`, value: v.values[cell.row]?.[cell.col] ?? null }));
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="sm:max-w-md">
        <DialogHeader>
          <DialogTitle>Katak tarixi</DialogTitle>
          <DialogDescription className="font-mono">
            {cell.row}/{cell.col}
          </DialogDescription>
        </DialogHeader>
        <ul className="divide-y overflow-hidden rounded-xl border text-sm">
          {prev && (
            <li className="flex items-center justify-between gap-3 bg-[var(--color-subtle)] px-3 py-2.5">
              <span className="text-muted-foreground">{prev.label}</span>
              <span className="tabular">{formatValue(prev.value) || '—'}</span>
            </li>
          )}
          {versions.map((v) => (
            <li key={v.at} className="flex items-center justify-between gap-3 px-3 py-2.5">
              <span>
                {v.label}
                <span className="block text-[12px] text-muted-foreground">{fmtDateTime(v.at)}</span>
              </span>
              <span className="tabular">{formatValue(v.value) || '—'}</span>
            </li>
          ))}
          <li className="flex items-center justify-between gap-3 bg-[var(--color-primary-soft)] px-3 py-2.5">
            <span className="font-medium">Joriy qiymat</span>
            <span className="font-semibold text-[var(--color-primary-hex)] tabular">{formatValue(current) || '—'}</span>
          </li>
        </ul>
        {comments.length > 0 && (
          <div className="space-y-2">
            <div className="text-[13px] font-semibold">Izohlar</div>
            {comments.map((c) => (
              <div key={c.id} className={cn('rounded-[10px] border-l-[3px] px-3 py-2 text-[12.5px]', c.kind === 'manager' ? 'border-l-[var(--series-1)] bg-[var(--tone-violet-bg)]' : 'border-l-[var(--chart-grid)] bg-[var(--color-subtle)]')}>
                <div className="text-[11.5px] text-muted-foreground">
                  {c.author} · {fmtDateTime(c.at)}
                </div>
                {c.text}
              </div>
            ))}
          </div>
        )}
      </DialogContent>
    </Dialog>
  );
}

export function ExcelImportDialog({
  open,
  onOpenChange,
  template,
  model,
  values,
  meta,
  onApply,
}: {
  open: boolean;
  onOpenChange: (o: boolean) => void;
  template: ReportTemplate;
  model: TemplateModel;
  values: ValueGrid;
  meta: { orgName: string; period: string };
  onApply: (patches: ImportResult['patches']) => void;
}) {
  const input = useRef<HTMLInputElement>(null);
  const [result, setResult] = useState<ImportResult | null>(null);
  const [busy, setBusy] = useState(false);
  return (
    <Dialog
      open={open}
      onOpenChange={(o) => {
        if (!o) setResult(null);
        onOpenChange(o);
      }}
    >
      <DialogContent className="sm:max-w-xl">
        <DialogHeader>
          <DialogTitle>Excel&apos;dan import</DialogTitle>
          <DialogDescription>Namuna shablonni yuklab oling, to&apos;ldiring va qayta yuklang. Qatorlar T/r kodi, ustunlar raqami bo&apos;yicha moslanadi.</DialogDescription>
        </DialogHeader>
        <div className="grid gap-2.5 sm:grid-cols-2">
          <Button variant="outline" onClick={() => exportReport(template, null, { title: `${template.code}. ${template.title}`, ...meta }, `${template.code}_namuna`)}>
            <Download /> Bo&apos;sh namuna
          </Button>
          <Button variant="outline" onClick={() => exportReport(template, values, { title: `${template.code}. ${template.title}`, ...meta }, `${template.code}_joriy`)}>
            <FileSpreadsheet /> Joriy qiymatlar bilan
          </Button>
        </div>
        <input
          ref={input}
          type="file"
          accept=".xlsx,.xls"
          className="hidden"
          onChange={async (e) => {
            const f = e.target.files?.[0];
            if (!f) return;
            setBusy(true);
            try {
              setResult(await parseReportFile(f, template, model));
            } catch (err) {
              toast.error(`Faylni o'qib bo'lmadi: ${(err as Error).message}`);
            }
            setBusy(false);
            e.target.value = '';
          }}
        />
        <button
          type="button"
          onClick={() => input.current?.click()}
          disabled={busy}
          className="flex flex-col items-center justify-center gap-2 rounded-xl border-2 border-dashed border-input bg-[var(--color-subtle)] px-4 py-7 text-center transition-colors hover:border-[var(--color-primary-ghost)] disabled:opacity-60"
        >
          <span className="flex size-10 items-center justify-center rounded-full border bg-card text-muted-foreground shadow-[var(--shadow-xs)]">
            {busy ? <Loader2 className="size-5 animate-spin" /> : <UploadCloud className="size-5" />}
          </span>
          <span className="text-[14px] text-muted-foreground">
            To&apos;ldirilgan faylni <span className="font-semibold text-[var(--color-primary-hex)]">yuklang</span> (.xlsx)
          </span>
        </button>
        {result && (
          <div className="space-y-2.5 rounded-xl border p-4 text-[12.5px]">
            <div className="text-[14px] font-semibold">Moslash natijasi</div>
            <div className="grid grid-cols-2 gap-2">
              <Stat label="Mos kelgan qatorlar" value={`${result.matchedRows.length}`} ok />
              <Stat label="Qiymatlar" value={`${result.patches.length}`} ok />
              <Stat label="Ustunlar" value={`${result.columnsMatched} / ${result.columnsExpected}`} ok={result.columnsMatched === result.columnsExpected} />
              <Stat label="Topilmagan qatorlar" value={`${result.unknownRows.length}`} ok={!result.unknownRows.length} />
            </div>
            {result.unknownRows.length > 0 && <div className="text-[var(--tone-amber-fg)]">Shaklda yo&apos;q kodlar: {result.unknownRows.slice(0, 12).join(', ')}</div>}
            {result.missingRows.length > 0 && <div className="text-muted-foreground">Faylda yo&apos;q qatorlar: {result.missingRows.slice(0, 12).join(', ')}{result.missingRows.length > 12 ? '…' : ''}</div>}
            {result.warnings.map((w) => (
              <div key={w} className="text-[var(--tone-amber-fg)]">
                ⚠ {w}
              </div>
            ))}
          </div>
        )}
        <DialogFooter>
          <Button variant="outline" onClick={() => onOpenChange(false)}>
            Bekor qilish
          </Button>
          <Button
            disabled={!result?.patches.length}
            onClick={() => {
              onApply(result!.patches);
              toast.success(`${result!.patches.length} ta qiymat import qilindi`);
              onOpenChange(false);
            }}
          >
            Qo&apos;llash
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

function Stat({ label, value, ok }: { label: string; value: string; ok?: boolean }) {
  return (
    <div className={cn('rounded-[10px] px-3 py-2', ok ? 'bg-[var(--tone-green-bg)]' : 'bg-[var(--tone-amber-bg)]')}>
      <div className="text-[11.5px] text-muted-foreground">{label}</div>
      <div className={cn('text-[15px] font-semibold tabular', ok ? 'text-[var(--tone-green-fg)]' : 'text-[var(--tone-amber-fg)]')}>{value}</div>
    </div>
  );
}

/** «Oldingi hisobotdan to'ldirish» tasdig'i: qaysi hisobotdan, nechta katak, mavjud qiymatlar ustidan yoziladi */
export function PrefillDialog({
  open,
  onOpenChange,
  source,
  cells,
  overwrite,
  onConfirm,
}: {
  open: boolean;
  onOpenChange: (o: boolean) => void;
  source: { campaignTitle: string; submittedAt: string; kind?: 'report' | 'organization'; note?: string } | null;
  cells: number;
  overwrite: number;
  onConfirm: () => void;
}) {
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="sm:max-w-md">
        <DialogHeader>
          <DialogTitle>{source?.kind === 'organization' ? "Bino ma'lumotlaridan to'ldirish" : "Oldingi hisobotdan to'ldirish"}</DialogTitle>
          <DialogDescription>
            {source?.kind === 'organization' ? (
              <>
                Tashkilotga biriktirilgan bino ma&apos;lumotlari{source.note ? ` (${source.note}, ${fmtDateTime(source.submittedAt)})` : ''} shu shaklga
                ko&apos;chiriladi: <b className="text-foreground">{cells}</b> ta katak.
              </>
            ) : source ? (
              <>
                «{source.campaignTitle}» ({fmtDateTime(source.submittedAt)} da yuborilgan) hisobotidagi qiymatlar shu shaklga
                ko&apos;chiriladi: <b className="text-foreground">{cells}</b> ta katak.
              </>
            ) : null}
          </DialogDescription>
        </DialogHeader>
        <div className="space-y-2 text-[13.5px] text-muted-foreground">
          {overwrite > 0 && (
            <p className="rounded-lg border border-[var(--tone-amber-fg)]/30 bg-[var(--tone-amber-bg)] px-3 py-2 text-[var(--tone-amber-fg)]">
              Hozir kiritilgan {overwrite} ta qiymat almashtiriladi.
            </p>
          )}
          <p>To&apos;ldirilgach, har bir savolni tekshirib chiqing va o&apos;zgarganlarini tuzating. Kerak bo&apos;lsa, darhol chiqadigan «Bekor qilish» tugmasi bilan qaytarasiz.</p>
        </div>
        <DialogFooter>
          <Button variant="outline" onClick={() => onOpenChange(false)}>
            Bekor qilish
          </Button>
          <Button
            onClick={() => {
              onConfirm();
              onOpenChange(false);
            }}
            disabled={cells === 0}
          >
            To&apos;ldirish
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
