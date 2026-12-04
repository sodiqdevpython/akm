// Ko'rsatkichlar piramidasi: qator daraxti, har bir ota tugun uchun ✓ yoki ⚠ va farq.

import type { ChildrenRelation } from '@/types';
import { val, type TemplateData } from './context';
import { columnLabel, type FlatRow } from './model';
import { approxEqual, isNumericType, num } from './values';

export interface PyramidIssue {
  col: string;
  colLabel: string;
  entered: number;
  expected: number;
  diff: number;
  kind: 'sum' | 'subset';
  child?: string;
}

export interface PyramidNode {
  code: string;
  label: string;
  depth: number;
  relation: ChildrenRelation | 'leaf';
  auto: boolean;
  status: 'ok' | 'warn' | 'info' | 'empty';
  issues: PyramidIssue[];
  children: PyramidNode[];
}

export function buildPyramid(data: TemplateData): PyramidNode[] {
  const { model } = data;
  const cols = model.leafColumns.filter((c) => !c.computed && isNumericType(c.valueType) && c.valueType !== 'pair');
  const byCode = model.rowByCode;

  const build = (r: FlatRow): PyramidNode => {
    const children = r.childCodes.map((c) => build(byCode.get(c)!));
    const relation: PyramidNode['relation'] = r.childCodes.length ? r.node.childrenRelation ?? 'none' : 'leaf';
    const issues: PyramidIssue[] = [];
    let anyValue = false;
    for (const c of cols) {
      const p = num(val(data, r.code, c.path));
      if (p !== null) anyValue = true;
      if (relation === 'sum' && p !== null) {
        let s = 0;
        let any = false;
        for (const cc of r.childCodes) {
          const v = num(val(data, cc, c.path));
          if (v !== null) {
            s += v;
            any = true;
          }
        }
        s = Math.round(s * 1e6) / 1e6;
        if (any && !approxEqual(p, s)) {
          issues.push({ col: c.path, colLabel: columnLabel(model, c.path), entered: p, expected: s, diff: Math.round((p - s) * 1e6) / 1e6, kind: 'sum' });
        }
      }
      if (relation === 'subset' && p !== null) {
        for (const cc of r.childCodes) {
          const v = num(val(data, cc, c.path));
          if (v !== null && v > p + 0.001) {
            issues.push({ col: c.path, colLabel: columnLabel(model, c.path), entered: v, expected: p, diff: v - p, kind: 'subset', child: cc });
          }
        }
      }
    }
    const childWarn = children.some((c) => c.status === 'warn');
    const status: PyramidNode['status'] = issues.length ? 'warn' : !anyValue && !children.length ? 'empty' : relation === 'none' || relation === 'leaf' ? (childWarn ? 'warn' : 'info') : 'ok';
    return { code: r.code, label: r.node.label, depth: r.depth, relation, auto: r.isAuto, status, issues, children };
  };

  return model.rows.filter((r) => r.parentCode === null).map(build);
}
