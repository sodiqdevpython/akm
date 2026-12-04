import { redirect } from 'next/navigation';

// /akm → rolning bosh sahifasi (ROLE_HOME.akm bilan bir xil)
export default function Page() {
  redirect('/akm/dashboard');
}
