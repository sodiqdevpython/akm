import { create } from 'zustand';
import { createJSONStorage, persist } from 'zustand/middleware';
import type { Role } from '@/types';
import type { Lang } from '@/lib/i18n';
import { setActorProvider } from './commandContext';

export { ROLE_HOME, ROLE_LABEL } from './roles';

export interface SessionState {
  userId: string | null;
  role: Role | null;
  lang: Lang;
  theme: 'light' | 'dark';
  sidebarCollapsed: boolean;
  hydrated: boolean;
  login: (userId: string) => void;
  setRole: (role: Role) => void;
  logout: () => void;
  setLang: (lang: Lang) => void;
  setTheme: (t: 'light' | 'dark') => void;
  toggleSidebar: () => void;
}

export const useSession = create<SessionState>()(
  persist(
    (set) => ({
      userId: null,
      role: null,
      lang: 'uz-Latn',
      theme: 'light',
      sidebarCollapsed: false,
      hydrated: false,
      login: (userId) => set({ userId, role: null }),
      setRole: (role) => set({ role }),
      logout: () => set({ userId: null, role: null }),
      setLang: (lang) => set({ lang }),
      setTheme: (theme) => set({ theme }),
      toggleSidebar: () => set((s) => ({ sidebarCollapsed: !s.sidebarCollapsed })),
    }),
    {
      name: 'akm-monitoring-session',
      storage: createJSONStorage(() => localStorage),
      skipHydration: true,
      partialize: (s) => ({ userId: s.userId, role: s.role, lang: s.lang, theme: s.theme, sidebarCollapsed: s.sidebarCollapsed }),
      onRehydrateStorage: () => () => useSession.setState({ hydrated: true }),
    },
  ),
);

// amallar (services/api.ts) kim bajarayotganini shu yerdan biladi
setActorProvider(() => {
  const s = useSession.getState();
  return { userId: s.userId, role: s.role };
});
