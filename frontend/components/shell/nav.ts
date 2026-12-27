import {
  Award,
  BarChart3,
  Bell,
  Building2,
  ClipboardList,
  FileSpreadsheet,
  GitCompare,
  Inbox,
  LayoutDashboard,
  Library,
  Map,
  Megaphone,
  SlidersHorizontal,
  Users,
  type LucideIcon,
} from 'lucide-react';
import type { Role } from '@/types';
import type { TKey } from '@/lib/i18n';

export interface NavItem {
  href: string;
  label: TKey;
  icon: LucideIcon;
  badge?: 'inbox' | 'notifications' | 'returned' | 'moderation';
  onlyRegional?: boolean;
}

export interface NavSection {
  label?: TKey;
  items: NavItem[];
}

export const NAV: Record<Role, NavSection[]> = {
  akm: [
    {
      label: 'nav.section.main',
      items: [
        { href: '/akm/dashboard', label: 'nav.dashboard', icon: LayoutDashboard },
        { href: '/akm/reports', label: 'nav.reports', icon: ClipboardList, badge: 'returned' },
        { href: '/akm/statistics', label: 'nav.statistics', icon: BarChart3 },
      ],
    },
    {
      label: 'nav.section.org',
      items: [
        { href: '/akm/profile', label: 'nav.profile', icon: Library },
        { href: '/akm/staff', label: 'nav.staff', icon: Users },
        { href: '/akm/organizations', label: 'nav.regionPassport', icon: Building2, onlyRegional: true },
        { href: '/akm/region', label: 'nav.region', icon: Map, onlyRegional: true },
        { href: '/akm/notifications', label: 'nav.notifications', icon: Bell, badge: 'notifications' },
      ],
    },
  ],
  manager: [
    {
      label: 'nav.section.work',
      items: [
        { href: '/manager/dashboard', label: 'nav.dashboard', icon: LayoutDashboard },
        { href: '/manager/campaigns', label: 'nav.campaigns', icon: Megaphone },
        { href: '/manager/inbox', label: 'nav.inbox', icon: Inbox, badge: 'inbox' },
      ],
    },
    {
      label: 'nav.section.analytics',
      items: [
        { href: '/manager/statistics', label: 'nav.statistics', icon: BarChart3 },
        { href: '/manager/rating', label: 'nav.rating', icon: Award },
        { href: '/manager/staff', label: 'nav.staff', icon: Users },
      ],
    },
    {
      label: 'nav.section.admin',
      items: [
        { href: '/manager/settings', label: 'nav.settings', icon: SlidersHorizontal },
        { href: '/manager/organizations', label: 'nav.organizations', icon: Building2, badge: 'moderation' },
        { href: '/manager/notifications', label: 'nav.notifications', icon: Bell, badge: 'notifications' },
      ],
    },
  ],
  leader: [
    {
      label: 'nav.section.analytics',
      items: [
        { href: '/leader/dashboard', label: 'nav.leaderDashboard', icon: LayoutDashboard },
        { href: '/leader/compare', label: 'nav.compare', icon: GitCompare },
        { href: '/leader/rating', label: 'nav.rating', icon: Award },
      ],
    },
    {
      label: 'nav.section.org',
      items: [
        { href: '/leader/organizations', label: 'nav.organizations', icon: Building2 },
        { href: '/leader/staff', label: 'nav.staff', icon: Users },
        { href: '/leader/exports', label: 'nav.exports', icon: FileSpreadsheet },
        { href: '/leader/notifications', label: 'nav.notifications', icon: Bell, badge: 'notifications' },
      ],
    },
  ],
};

export function findNavItem(role: Role, pathname: string): NavItem | undefined {
  return NAV[role].flatMap((s) => s.items).find((it) => pathname === it.href || pathname.startsWith(it.href + '/'));
}
