import { redirect } from 'next/navigation';

// /manager → rolning bosh sahifasi (ROLE_HOME.manager bilan bir xil)
export default function Page() {
  redirect('/manager/dashboard');
}
