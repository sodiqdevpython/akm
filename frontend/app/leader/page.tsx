import { redirect } from 'next/navigation';

// /leader → rolning bosh sahifasi (ROLE_HOME.leader bilan bir xil)
export default function Page() {
  redirect('/leader/dashboard');
}
