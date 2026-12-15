"use client";

import { useEffect, useRef, useState } from "react";
import { ArrowLeft } from "lucide-react";
import { ResetForm } from "@/components/account/AccountForms";
import styles from "@/components/account/account.module.css";

export default function ResetPage() {
  const [token, setToken] = useState<string | null>(null);
  const initialized = useRef(false);
  useEffect(() => {
    if (initialized.current) return;
    initialized.current = true;
    setToken(new URLSearchParams(window.location.hash.slice(1)).get("token") ?? "");
    window.history.replaceState(null, "", window.location.pathname);
  }, []);
  return <main className={styles.page}><header className={styles.header}><a href="/account"><ArrowLeft size={16} /> Back to account</a></header>
    <div className={styles.content}><p className={styles.kicker}>Account security</p><h1>Reset <em>password.</em></h1>
      {token === null ? <p role="status">Checking reset link…</p> : <ResetForm token={token} />}</div></main>;
}
