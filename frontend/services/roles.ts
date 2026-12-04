// Rollar bo'yicha bosh sahifa va nomlar (React'siz — proxy/serverda ham ishlatiladi)
import type { Role } from '@/types';

export const ROLE_HOME: Record<Role, string> = {
  leader: '/leader/dashboard',
  manager: '/manager/dashboard',
  akm: '/akm/dashboard',
};

export const ROLE_LABEL: Record<Role, string> = {
  leader: 'Rahbar',
  manager: 'Boshqaruvchi',
  akm: 'AKM',
};

export const ROLES: readonly Role[] = ['akm', 'manager', 'leader'];

export function isRole(v: unknown): v is Role {
  return typeof v === 'string' && (ROLES as readonly string[]).includes(v);
}
