import type { Metadata } from 'next';
import { Geist_Mono, Inter_Tight } from 'next/font/google';
import './globals.css';
import { Providers } from '@/components/shell/Providers';

// Trendora dizayn tizimi: Inter Tight — interfeys va sarlavhalar, Geist Mono — kodlar (preload shart emas)
const interTight = Inter_Tight({
  variable: '--font-inter-tight',
  subsets: ['latin', 'latin-ext', 'cyrillic'],
  display: 'swap',
});
const geistMono = Geist_Mono({
  variable: '--font-geist-mono',
  subsets: ['latin', 'latin-ext', 'cyrillic'],
  display: 'swap',
  preload: false,
});

export const metadata: Metadata = {
  title: 'AKM Monitoring',
  description: "O'zbekiston Milliy kutubxonasi — hududiy AKMlar hisobotlarini yig'ish, tekshirish va baholash tizimi",
};

// Qorong'i mavzu birinchi bo'yashdan oldin qo'llanadi (saqlangan sessiyadan) — oq "chaqnash" bo'lmasligi uchun.
// Providers keyin shu holatni sessiya store'i bilan sinxron ushlab turadi.
const THEME_SCRIPT = `try{var s=JSON.parse(localStorage.getItem('akm-monitoring-session')||'null');if(s&&s.state&&s.state.theme==='dark')document.documentElement.classList.add('dark')}catch(e){}`;

export default function RootLayout({ children }: LayoutProps<'/'>) {
  return (
    <html lang="uz" className={`${interTight.variable} ${geistMono.variable} h-full antialiased`} suppressHydrationWarning>
      <head>
        <script dangerouslySetInnerHTML={{ __html: THEME_SCRIPT }} />
      </head>
      <body className="min-h-full bg-background font-sans text-foreground">
        <Providers>{children}</Providers>
      </body>
    </html>
  );
}
