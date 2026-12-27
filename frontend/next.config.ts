import type { NextConfig } from "next";

const isDev = process.env.NODE_ENV === "development";

// Nonce'siz CSP (node_modules/next/dist/docs/01-app/02-guides/content-security-policy.md → "Without Nonces").
// 'unsafe-inline' (script) — app/layout.tsx'dagi bloklovchi mavzu skripti va Next'ning inline RSC/hydration skriptlari uchun.
// 'unsafe-eval' faqat dev'da (React/Turbopack HMR va xato stek-izlari uchun).
// next/font/google build vaqtida o'z serverimizga ko'chiriladi → font-src 'self' yetarli; tashqi analitika ishlatilmaydi.
const csp = [
  "default-src 'self'",
  `script-src 'self' 'unsafe-inline'${isDev ? " 'unsafe-eval'" : ""}`,
  "style-src 'self' 'unsafe-inline'",
  // xarita plitkalari (components/map/OrgMap.tsx) — yagona tashqi manzil
  "img-src 'self' data: blob: https://tile.openstreetmap.org",
  "font-src 'self' data:",
  "connect-src 'self'",
  "frame-ancestors 'none'",
  "base-uri 'self'",
  "form-action 'self'",
  "object-src 'none'",
].join("; ");

// DRF backend (../backend). Berilsa — brauzerning /drf/* so'rovlari shu serverning /api/* yo'llariga proksilanadi
// (bir xil origin: CSP `connect-src 'self'` o'zgarmaydi). Berilmasa — ilova mustaqil demo rejimida, DRF'siz ishlaydi.
const drfUrl = process.env.AKM_DRF_URL?.replace(/\/+$/, "");

const securityHeaders = [
  { key: "Content-Security-Policy", value: csp },
  { key: "X-Frame-Options", value: "DENY" },
  { key: "X-Content-Type-Options", value: "nosniff" },
  { key: "Referrer-Policy", value: "strict-origin-when-cross-origin" },
  { key: "Permissions-Policy", value: "camera=(), microphone=(), geolocation=()" },
];

const nextConfig: NextConfig = {
  // Docker image (../deploy, frontend/Dockerfile): faqat ishlash uchun kerakli fayllar — `.next/standalone/server.js`.
  // Lokal `npm run build && npm start` uchun yoqilmaydi (AKM_STANDALONE berilmaganda odatdagi build).
  ...(process.env.AKM_STANDALONE === "1" ? { output: "standalone" as const } : {}),
  // taqdimotda dev rejimidagi "N" belgisi ekranni to'smasin
  devIndicators: false,
  // PGlite (lokal dev bazasi) WASM fayllarini o'z papkasidan yuklaydi — bundle qilinmaydi
  serverExternalPackages: ["@electric-sql/pglite"],
  async headers() {
    return [{ source: "/:path*", headers: securityHeaders }];
  },
  // hudud va AKMning yagona sahifasi — pasport; eski manzillar (xatcho'plar) ham shu yerga olib boradi
  async redirects() {
    return [
      { source: "/leader/regions/:id", destination: "/leader/organizations?region=:id", permanent: false },
      { source: "/leader/orgs/:id", destination: "/leader/organizations?org=:id", permanent: false },
      // olib tashlangan sahifalar: «Konstruktor» va AKMning «Ballarim» (reyting va ball — faqat rahbar va boshqaruvchida)
      { source: "/manager/templates", destination: "/manager/dashboard", permanent: false },
      { source: "/manager/templates/:id", destination: "/manager/dashboard", permanent: false },
      { source: "/akm/scores", destination: "/akm/statistics", permanent: false },
    ];
  },
  async rewrites() {
    return drfUrl ? [{ source: "/drf/:path*", destination: `${drfUrl}/api/:path*` }] : [];
  },
};

export default nextConfig;
