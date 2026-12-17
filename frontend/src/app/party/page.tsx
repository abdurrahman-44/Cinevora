"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import styles from "../admin/admin.module.css";

export default function WatchPartyIndex() {
  const router = useRouter();
  const [code, setCode] = useState("");
  return <main className={styles.page}>
    <header><a href="/">← Cinevora</a><h1>Watch parties</h1></header>
    <form className={styles.form} onSubmit={(e) => {
      e.preventDefault();
      if (/^[A-Za-z0-9_-]{16}$/.test(code.trim())) router.push(`/party/${code.trim()}`);
    }}>
      <label>Invite code<input required pattern="[A-Za-z0-9_\-]{16}" autoComplete="off" value={code}
        onChange={(event) => setCode(event.target.value)} /></label>
      <button>Open room</button>
    </form>
    <p>To host a party, open a film and choose Start watch party.</p>
  </main>;
}
