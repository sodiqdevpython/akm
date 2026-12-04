// Kichik ifoda tili: hisoblanadigan ustunlar ("kitob.nomda + jurnal.nomda"),
// shartlar ("posts > 0 || subs > 0") va solishtirish operandlari ("plan * 3") uchun.
//
// Bo'sh qiymat semantikasi:
//   a + b  — ikkalasi bo'sh bo'lsa bo'sh, biri bo'sh bo'lsa 0 deb olinadi (Excel yig'indisi kabi)
//   a * b, a / b — biri bo'sh bo'lsa bo'sh; nolga bo'lish → bo'sh
//   solishtirish — biri bo'sh bo'lsa "noma'lum" (null) → shart bajarilmagan hisoblanadi

import type { CellValue, PairValue } from '@/types';
import { isPair, toNumberOrNull } from './values';

export type ExprValue = number | PairValue | boolean | null;

type Node =
  | { t: 'num'; v: number }
  | { t: 'id'; name: string }
  | { t: 'un'; op: '-' | '!'; e: Node }
  | { t: 'bin'; op: string; l: Node; r: Node };

type Tok = { k: 'num'; v: number } | { k: 'id'; v: string } | { k: 'op'; v: string };

const OPS = ['||', '&&', '==', '!=', '<=', '>=', '<', '>', '+', '-', '*', '/', '(', ')', '!'];

function tokenize(src: string): Tok[] {
  const out: Tok[] = [];
  let i = 0;
  while (i < src.length) {
    const ch = src[i];
    if (/\s/.test(ch)) {
      i++;
      continue;
    }
    const op = OPS.find((o) => src.startsWith(o, i));
    if (op) {
      out.push({ k: 'op', v: op });
      i += op.length;
      continue;
    }
    if (/[0-9]/.test(ch)) {
      let j = i;
      while (j < src.length && /[0-9.,]/.test(src[j])) j++;
      // "1.2" raqam; lekin "y2026.mablag" identifikator — raqamdan keyin harf kelsa identifikator
      if (j < src.length && /[A-Za-z_]/.test(src[j])) {
        while (j < src.length && /[A-Za-z0-9_.]/.test(src[j])) j++;
        out.push({ k: 'id', v: src.slice(i, j) });
      } else {
        out.push({ k: 'num', v: Number(src.slice(i, j).replace(',', '.')) });
      }
      i = j;
      continue;
    }
    if (/[A-Za-z_]/.test(ch)) {
      let j = i;
      while (j < src.length && /[A-Za-z0-9_.]/.test(src[j])) j++;
      out.push({ k: 'id', v: src.slice(i, j) });
      i = j;
      continue;
    }
    throw new Error(`Formulada kutilmagan belgi: "${ch}" (${i + 1}-o'rin)`);
  }
  return out;
}

class Parser {
  private i = 0;
  constructor(private toks: Tok[]) {}
  parse(): Node {
    const n = this.or();
    if (this.i < this.toks.length) throw new Error(`Formula oxirida ortiqcha belgi: "${this.peekText()}"`);
    return n;
  }
  private peekText() {
    const t = this.toks[this.i];
    return t ? String(t.v) : '';
  }
  private isOp(...ops: string[]) {
    const t = this.toks[this.i];
    return t?.k === 'op' && ops.includes(t.v);
  }
  private take() {
    return this.toks[this.i++];
  }
  private or(): Node {
    let l = this.and();
    while (this.isOp('||')) {
      this.take();
      l = { t: 'bin', op: '||', l, r: this.and() };
    }
    return l;
  }
  private and(): Node {
    let l = this.cmp();
    while (this.isOp('&&')) {
      this.take();
      l = { t: 'bin', op: '&&', l, r: this.cmp() };
    }
    return l;
  }
  private cmp(): Node {
    const l = this.add();
    if (this.isOp('==', '!=', '<=', '>=', '<', '>')) {
      const op = String(this.take().v);
      return { t: 'bin', op, l, r: this.add() };
    }
    return l;
  }
  private add(): Node {
    let l = this.mul();
    while (this.isOp('+', '-')) {
      const op = String(this.take().v);
      l = { t: 'bin', op, l, r: this.mul() };
    }
    return l;
  }
  private mul(): Node {
    let l = this.unary();
    while (this.isOp('*', '/')) {
      const op = String(this.take().v);
      l = { t: 'bin', op, l, r: this.unary() };
    }
    return l;
  }
  private unary(): Node {
    if (this.isOp('-', '!')) {
      const op = this.take().v as '-' | '!';
      return { t: 'un', op, e: this.unary() };
    }
    return this.primary();
  }
  private primary(): Node {
    const t = this.take();
    if (!t) throw new Error("Formula to'liq emas");
    if (t.k === 'num') return { t: 'num', v: t.v };
    if (t.k === 'id') return { t: 'id', name: t.v };
    if (t.v === '(') {
      const e = this.or();
      if (!this.isOp(')')) throw new Error('Yopuvchi qavs ")" yetishmaydi');
      this.take();
      return e;
    }
    throw new Error(`Kutilmagan belgi: "${t.v}"`);
  }
}

const cache = new Map<string, Node>();

export function parseExpr(src: string): Node {
  let n = cache.get(src);
  if (!n) {
    n = new Parser(tokenize(src)).parse();
    cache.set(src, n);
  }
  return n;
}

export function exprIdentifiers(src: string): string[] {
  const out: string[] = [];
  const walk = (n: Node) => {
    if (n.t === 'id') out.push(n.name);
    else if (n.t === 'un') walk(n.e);
    else if (n.t === 'bin') {
      walk(n.l);
      walk(n.r);
    }
  };
  walk(parseExpr(src));
  return Array.from(new Set(out));
}

/** Formulani sintaktik tekshirish (konstruktor uchun) */
export function checkExpr(src: string, known?: (id: string) => boolean): { ok: true } | { ok: false; error: string } {
  try {
    const ids = exprIdentifiers(src);
    if (known) {
      const unknown = ids.filter((id) => !known(id));
      if (unknown.length) return { ok: false, error: `Noma'lum ustun: ${unknown.join(', ')}` };
    }
    return { ok: true };
  } catch (e) {
    return { ok: false, error: (e as Error).message };
  }
}

function toExprValue(v: CellValue | undefined): ExprValue {
  if (v === null || v === undefined || v === 'NA') return null;
  if (typeof v === 'number') return v;
  if (isPair(v)) return v;
  if (typeof v === 'string') return toNumberOrNull(v);
  return null;
}

function truthy(v: ExprValue): boolean {
  if (v === null) return false;
  if (typeof v === 'boolean') return v;
  if (typeof v === 'number') return v !== 0;
  return v.a !== null || v.b !== null;
}

function addValues(l: ExprValue, r: ExprValue, sign: 1 | -1): ExprValue {
  if (l === null && r === null) return null;
  if (isPair(l) || isPair(r)) {
    const lp = isPair(l) ? l : l === null ? { a: null, b: null } : null;
    const rp = isPair(r) ? r : r === null ? { a: null, b: null } : null;
    if (!lp || !rp) return null;
    const comp = (x: number | null, y: number | null) => (x === null && y === null ? null : (x ?? 0) + sign * (y ?? 0));
    return { a: comp(lp.a, rp.a), b: comp(lp.b, rp.b) };
  }
  if (typeof l === 'boolean' || typeof r === 'boolean') return null;
  return (l ?? 0) + sign * (r ?? 0);
}

function cmp(op: string, l: ExprValue, r: ExprValue): boolean | null {
  if (typeof l !== 'number' || typeof r !== 'number') return null;
  const eps = 0.001;
  switch (op) {
    case '==':
      return Math.abs(l - r) <= eps;
    case '!=':
      return Math.abs(l - r) > eps;
    case '<':
      return l < r - eps;
    case '<=':
      return l <= r + eps;
    case '>':
      return l > r + eps;
    case '>=':
      return l >= r - eps;
  }
  return null;
}

export function evalExpr(src: string | Node, resolve: (id: string) => CellValue | undefined): ExprValue {
  const node = typeof src === 'string' ? parseExpr(src) : src;
  const ev = (n: Node): ExprValue => {
    switch (n.t) {
      case 'num':
        return n.v;
      case 'id':
        return toExprValue(resolve(n.name));
      case 'un': {
        const v = ev(n.e);
        // noma'lum (bo'sh) shartning inkori ham noma'lum — "shart bajarilmagan" hisoblanadi
        if (n.op === '!') return v === null ? null : !truthy(v);
        return typeof v === 'number' ? -v : null;
      }
      case 'bin': {
        if (n.op === '||') return truthy(ev(n.l)) || truthy(ev(n.r));
        if (n.op === '&&') return truthy(ev(n.l)) && truthy(ev(n.r));
        const l = ev(n.l);
        const r = ev(n.r);
        if (n.op === '+') return addValues(l, r, 1);
        if (n.op === '-') return addValues(l, r, -1);
        if (n.op === '*' || n.op === '/') {
          if (typeof l !== 'number' || typeof r !== 'number') return null;
          if (n.op === '/') return r === 0 ? null : l / r;
          return l * r;
        }
        return cmp(n.op, l, r);
      }
    }
  };
  return ev(node);
}

export function isTruthy(v: ExprValue): boolean {
  return truthy(v);
}

/**
 * Hisoblanadigan ustun formulasidagi identifikatorni yo'lga aylantiradi:
 * avval ota ustun ichida (nisbiy: J2 "yosh.jami" = "y6_15 + …"), keyin mutlaq yo'l.
 */
export function resolveColumnIdent(ident: string, parentPath: string, exists: (path: string) => boolean): string | null {
  if (parentPath) {
    const rel = `${parentPath}.${ident}`;
    if (exists(rel)) return rel;
  }
  if (exists(ident)) return ident;
  return null;
}
