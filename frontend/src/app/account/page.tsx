"use client";

import { useQueryClient } from "@tanstack/react-query";
import { ArrowLeft } from "lucide-react";
import { useAccount } from "@/components/AppProviders";
import { AccountDashboard } from "@/components/account/AccountDashboard";
import { AuthForm, errorMessage } from "@/components/account/AccountForms";
import styles from "@/components/account/account.module.css";
import { accountKey, useProfileSelection } from "@/lib/account";

export default function AccountPage() {
  const account = useAccount();
  const client = useQueryClient();
  const clear = useProfileSelection((state) => state.clear);
  return <main className={styles.page}>
    <header className={styles.header}><a href="/"><ArrowLeft size={16} /> Cinevora home</a><span>ACCOUNT / CINEVORA</span></header>
    <div className={styles.content}><p className={styles.kicker}>Your Cinevora</p><h1>Account <em>& profiles.</em></h1>
      {account.isLoading ? <p role="status">Checking your session…</p> : account.isError ?
        <div className={styles.panel} role="alert">{errorMessage(account.error)} <button className={styles.textButton} onClick={() => account.refetch()}>Retry</button></div> :
        account.data ? <AccountDashboard account={account.data} /> : <AuthForm onAccount={(user) => { clear(); client.setQueryData(accountKey, user); }} />}
    </div>
  </main>;
}
