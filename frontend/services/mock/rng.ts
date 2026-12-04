// Deterministik tasodifiy sonlar — mock ma'lumotlar har yuklanishda bir xil chiqadi.

export function hashString(s: string): number {
  let h = 2166136261;
  for (let i = 0; i < s.length; i++) {
    h ^= s.charCodeAt(i);
    h = Math.imul(h, 16777619);
  }
  return h >>> 0;
}

export function mulberry32(seed: number): () => number {
  let a = seed >>> 0;
  return () => {
    a = (a + 0x6d2b79f5) >>> 0;
    let t = a;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

export function rngFor(...parts: (string | number)[]): () => number {
  return mulberry32(hashString(parts.join('|')));
}

export function pick<T>(rng: () => number, arr: readonly T[]): T {
  return arr[Math.floor(rng() * arr.length)];
}

export function between(rng: () => number, min: number, max: number): number {
  return min + (max - min) * rng();
}

export function intBetween(rng: () => number, min: number, max: number): number {
  return Math.floor(between(rng, min, max + 1));
}

export function shuffle<T>(rng: () => number, arr: T[]): T[] {
  const a = [...arr];
  for (let i = a.length - 1; i > 0; i--) {
    const j = Math.floor(rng() * (i + 1));
    [a[i], a[j]] = [a[j], a[i]];
  }
  return a;
}

/**
 * Butun sonni og'irliklar bo'yicha taqsimlaydi (eng katta qoldiq usuli), yig'indi aynan `total`.
 * `caps` berilsa — har bir ulush o'z chegarasidan oshmaydi (ortig'i qolganlarga o'tadi).
 */
export function allocate(total: number, weights: number[], caps?: number[]): number[] {
  const n = weights.length;
  const out = new Array(n).fill(0);
  if (n === 0 || total <= 0) return out;
  let remaining = Math.round(total);
  let active = weights.map((w, i) => (w > 0 && (caps ? caps[i] > 0 : true) ? i : -1)).filter((i) => i >= 0);
  if (!active.length) active = weights.map((_, i) => i).filter((i) => (caps ? caps[i] > 0 : true));
  if (!active.length) return out;
  for (let guard = 0; guard < 10 && remaining > 0 && active.length; guard++) {
    const wsum = active.reduce((s, i) => s + (weights[i] > 0 ? weights[i] : 1), 0);
    const raw = active.map((i) => (remaining * (weights[i] > 0 ? weights[i] : 1)) / wsum);
    const floors = raw.map(Math.floor);
    let left = remaining - floors.reduce((s, v) => s + v, 0);
    const order = raw.map((v, k) => ({ k, frac: v - Math.floor(v) })).sort((a, b) => b.frac - a.frac);
    for (const { k } of order) {
      if (left <= 0) break;
      floors[k]++;
      left--;
    }
    let overflow = 0;
    const nextActive: number[] = [];
    active.forEach((i, k) => {
      const room = caps ? caps[i] - out[i] : Infinity;
      const add = Math.min(floors[k], room);
      out[i] += add;
      overflow += floors[k] - add;
      if (!caps || out[i] < caps[i]) nextActive.push(i);
    });
    remaining = overflow;
    active = nextActive;
  }
  return out;
}
