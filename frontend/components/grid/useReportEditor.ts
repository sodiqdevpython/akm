'use client';

// AKM to'ldirish ekrani holati: ishchi nusxa, avtosaqlash, bekor qilish (Ctrl+Z),
// jonli tekshiruv (150 ms debounce, inkremental — faqat ta'sirlangan qoidalar).

import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import type { Attachment, CellValue, Finding, RowNode, ValueGrid } from '@/types';
import { IncrementalValidator, getModel } from '@/lib/validation/engine';
import { buildPyramid, prepare } from '@/lib/validation';
import { scoreImpacts } from '@/lib/scoring';
import { buildValidateInput } from '@/services/evaluation';
import { getSource } from '@/services/store';
import { useValidationEnabled } from '@/services/useValidationEnabled';
import { reportsApi } from '@/services/api';
import type { SubmissionRecord } from '@/services/mock/world';
import type { CellPatch } from './ReportGrid';

interface Working {
  values: ValueGrid;
  dynamicRows?: Record<string, RowNode[]>;
}

const NO_FINDINGS: Finding[] = [];

export function useReportEditor(sub: SubmissionRecord | null, readOnly: boolean) {
  const subId = sub?.id ?? null;
  const [working, setWorking] = useState<Working | null>(null);
  const workingRef = useRef<Working | null>(null);
  const [undoDepth, setUndoDepth] = useState(0);
  const [rawFindings, setFindings] = useState<Finding[]>([]);
  // Django admin'da jadval tekshiruvi o'chirilgan bo'lsa — topilmalar ko'rsatilmaydi va yuborishni to'xtatmaydi
  const validationOn = useValidationEnabled();
  const findings = validationOn ? rawFindings : NO_FINDINGS;
  const [validationMs, setValidationMs] = useState<number | null>(null);
  const [saveState, setSaveState] = useState<{ state: 'idle' | 'dirty' | 'saving' | 'saved'; at?: Date }>({ state: 'idle' });
  const undo = useRef<Working[]>([]);
  const validator = useRef<IncrementalValidator | null>(null);
  const vTimer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const sTimer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const pendingSave = useRef<Working | null>(null);
  const attachments = sub?.attachments;
  const [attachmentsState, setAttachmentsState] = useState<Attachment[]>([]);

  // yangi hisobot ochilganda — ishchi nusxa va validator
  useEffect(() => {
    if (!subId) return;
    const src = getSource();
    const s = src.submission(subId);
    if (!s) return;
    const m = src.materialize(s);
    const w: Working = { values: structuredClone(m.values), dynamicRows: m.dynamicRows ? structuredClone(m.dynamicRows) : undefined };
    // tashqi manbadan (do'kon) ishchi nusxani yuklash — hisobot almashganda bir marta
    // eslint-disable-next-line react-hooks/set-state-in-effect
    setWorking(w);
    workingRef.current = w;
    setAttachmentsState(m.attachments);
    undo.current = [];
    lastAtts.current = null;
    const input = buildValidateInput(src, subId, { ...m, values: w.values });
    if (input) {
      const t0 = performance.now();
      validator.current = new IncrementalValidator(input);
      setValidationMs(performance.now() - t0);
      setFindings(validator.current.findings);
    }
    setSaveState({ state: 'idle' });
  }, [subId]);

  // biriktirmalar o'zgarsa (IR dalil) — qayta tekshirish
  useEffect(() => {
    if (!subId || !attachments) return;
    const m = getSource().materialize(getSource().submission(subId)!);
    // biriktirmalar do'konda o'zgardi (tashqi manba bilan sinxronlash)
    // eslint-disable-next-line react-hooks/set-state-in-effect
    setAttachmentsState(m.attachments);
  }, [attachments, subId]);

  const lastAtts = useRef<Attachment[] | null>(null);
  const revalidate = useCallback(
    (w: Working, atts: Attachment[]) => {
      if (vTimer.current) clearTimeout(vTimer.current);
      vTimer.current = setTimeout(() => {
        if (!validator.current || !subId) return;
        const t0 = performance.now();
        // dinamik qatorlar yoki biriktirmalar (IR dalili) o'zgarsa — validatorni qayta quramiz:
        // inkremental indeks faqat katak o'zgarishlarini kuzatadi
        const cur = validator.current.data;
        const attsChanged = lastAtts.current !== null && lastAtts.current !== atts;
        lastAtts.current = atts;
        if (attsChanged || JSON.stringify(cur.model.rows.filter((r) => r.dynamic).map((r) => r.code)) !== JSON.stringify(getModel(cur.template, w.dynamicRows).rows.filter((r) => r.dynamic).map((r) => r.code))) {
          const input = buildValidateInput(getSource(), subId, { values: w.values, dynamicRows: w.dynamicRows, attachments: atts });
          if (input) validator.current = new IncrementalValidator(input);
          setFindings(validator.current.findings);
        } else {
          setFindings(validator.current.update(w.values, atts).findings);
        }
        setValidationMs(performance.now() - t0);
      }, 150);
    },
    [subId],
  );

  useEffect(() => {
    if (working) revalidate(working, attachmentsState);
  }, [attachmentsState, working, revalidate]);

  const flushSave = useCallback(async () => {
    if (!subId || !pendingSave.current) return;
    const w = pendingSave.current;
    pendingSave.current = null;
    setSaveState({ state: 'saving' });
    await reportsApi.saveValues(subId, w.values, w.dynamicRows);
    setSaveState({ state: 'saved', at: new Date() });
  }, [subId]);

  const scheduleSave = useCallback(
    (w: Working) => {
      pendingSave.current = w;
      setSaveState({ state: 'dirty' });
      if (sTimer.current) clearTimeout(sTimer.current);
      sTimer.current = setTimeout(flushSave, 900);
    },
    [flushSave],
  );

  // sahifadan chiqishda saqlanmaganini saqlash
  useEffect(
    () => () => {
      if (sTimer.current) clearTimeout(sTimer.current);
      if (pendingSave.current && subId) void reportsApi.saveValues(subId, pendingSave.current.values, pendingSave.current.dynamicRows);
    },
    [subId],
  );


  const apply = useCallback(
    (next: Working, pushUndo = true) => {
      if (readOnly) return;
      const prev = workingRef.current;
      if (prev && pushUndo) {
        undo.current.push(prev);
        if (undo.current.length > 100) undo.current.shift();
        setUndoDepth(undo.current.length);
      }
      workingRef.current = next;
      setWorking(next);
      scheduleSave(next);
    },
    [readOnly, scheduleSave],
  );

  const change = useCallback(
    (patches: CellPatch[]) => {
      const working = workingRef.current;
      if (!working) return;
      const values = structuredClone(working.values);
      for (const p of patches) {
        const row = (values[p.row] ??= {});
        if (p.value === null) delete row[p.col];
        else row[p.col] = p.value;
      }
      apply({ ...working, values });
    },
    [apply],
  );

  // yuborilgandan keyin (faqat o'qish) bekor qilish tarixi tozalanadi
  useEffect(() => {
    if (!readOnly) return;
    undo.current = [];
    // eslint-disable-next-line react-hooks/set-state-in-effect
    setUndoDepth(0);
  }, [readOnly]);

  // sahifa yopilayotganda saqlanmagan o'zgarish bo'lsa — ogohlantirish
  useEffect(() => {
    const onUnload = (e: BeforeUnloadEvent) => {
      if (!pendingSave.current) return;
      e.preventDefault();
      e.returnValue = '';
    };
    window.addEventListener('beforeunload', onUnload);
    return () => window.removeEventListener('beforeunload', onUnload);
  }, []);

  const undoLast = useCallback(() => {
    if (readOnly) return false;
    const prev = undo.current.pop();
    setUndoDepth(undo.current.length);
    if (!prev) return false;
    workingRef.current = prev;
    setWorking(prev);
    scheduleSave(prev);
    return true;
  }, [readOnly, scheduleSave]);

  const setDynamicRows = useCallback(
    (dynamicRows: Record<string, RowNode[]>, valuesPatch?: (v: ValueGrid) => void) => {
      const working = workingRef.current;
      if (!working) return;
      const values = structuredClone(working.values);
      valuesPatch?.(values);
      apply({ values, dynamicRows });
    },
    [apply],
  );

  const template = sub ? getSource().template(sub.templateId) ?? null : null;
  const model = useMemo(() => (template ? getModel(template, working?.dynamicRows) : null), [template, working?.dynamicRows]);
  const data = useMemo(
    () => (template && working ? prepare({ template, values: working.values, dynamicRows: working.dynamicRows, attachments: attachmentsState }) : null),
    [template, working, attachmentsState],
  );
  const pyramid = useMemo(() => (data ? buildPyramid(data) : []), [data]);
  const settings = sub ? getSource().settings(getSource().campaign(sub.campaignId)) : null;
  // ball va topilmalar paneli bir xil hisobdan: qoida bo'yicha cheklovlar ham, eskirgan izohlar ham hisobga olinadi
  const impacts = useMemo(() => (settings ? scoreImpacts(findings, settings, sub?.justifications ?? []) : null), [findings, settings, sub?.justifications]);
  const score = impacts?.score ?? null;

  return {
    working,
    model,
    resolved: data?.grid.values ?? {},
    findings,
    score,
    impacts,
    pyramid,
    validationMs,
    saveState,
    change,
    undo: undoLast,
    canUndo: undoDepth > 0,
    setDynamicRows,
    flushSave,
    attachments: attachmentsState,
    setCell: (row: string, col: string, value: CellValue) => change([{ row, col, value }]),
  };
}
