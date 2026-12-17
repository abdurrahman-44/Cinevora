"use client";

import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { accountKey, accountRequest, jsonRequest, type Account, type DeviceSession, useProfileSelection } from "@/lib/account";
import { errorMessage } from "./AccountForms";
import { ProfileManager } from "./ProfileManager";
import styles from "./account.module.css";

export function AccountDashboard({ account }: { account: Account }) {
  const client = useQueryClient();
  const clear = useProfileSelection((state) => state.clear);
  const [error, setError] = useState("");
  const [deleting, setDeleting] = useState(false);
  const [password, setPassword] = useState("");
  const sessions = useQuery({ queryKey: ["sessions", account.id], queryFn: () => accountRequest<DeviceSession[]>("/auth/sessions") });

  function signedOut() {
    clear(); client.removeQueries({ queryKey: ["profiles"] }); client.removeQueries({ queryKey: ["sessions"] });
    client.removeQueries({ queryKey: ["profile-library"] });
    client.setQueryData(accountKey, null);
  }
  async function action(path: string, method: string, body?: unknown, signOut = false) {
    setError("");
    try {
      await accountRequest(path, jsonRequest(method, body), path !== "/auth/logout");
      if (signOut) signedOut(); else void sessions.refetch();
    } catch (cause) { setError(errorMessage(cause)); }
  }
  return <>
    <div className={styles.panel}><div className={styles.sectionTitle}><div><p className={styles.kicker}>Signed in</p><h2>{account.email}</h2></div>
      <button className={styles.textButton} onClick={() => void action("/auth/logout", "POST", undefined, true)}>Sign out</button></div>
      <p className={styles.muted}>Account role: {account.role.replaceAll("_", " ")}</p>
      <a className={styles.textButton} href="/studio">Creator studio</a></div>
    <ProfileManager account={account} />
    <section className={styles.section}><p className={styles.kicker}>Viewing space</p><h2>Profile library</h2>
      <div className={styles.row}><a className={styles.textButton} href="/my-list">My List</a><a className={styles.textButton} href="/history">Watch history</a></div>
    </section>
    <section className={styles.section}><p className={styles.kicker}>Security</p><h2>Devices and sessions</h2>
      {sessions.isLoading && <p role="status">Loading sessions…</p>}
      {sessions.isError && <p role="alert" className={styles.error}>{errorMessage(sessions.error)}</p>}
      {sessions.data?.map((session) => <div className={styles.session} key={session.id}>
        <div><b>{session.device}</b><p className={styles.muted}>{session.current ? "This device" : `Signed in ${new Date(session.created_at).toLocaleDateString()}`}</p></div>
        <button className={styles.textButton} onClick={() => void action(`/auth/sessions/${session.id}`, "DELETE", undefined, session.current)}>Revoke</button>
      </div>)}
    </section>
    <section className={styles.section}><h2>Account deletion</h2><p className={styles.muted}>Delete your account and its viewer profiles and sessions.</p>
      {!deleting ? <button className={styles.textButton} onClick={() => setDeleting(true)}>Delete account</button> :
        <form className={`${styles.panel} ${styles.form}`} onSubmit={(event) => { event.preventDefault(); void action("/auth/delete-account", "POST", { password }, true); }}>
          <label>Confirm account password<input type="password" required autoComplete="current-password" value={password} onChange={(event) => setPassword(event.target.value)} /></label>
          <div className={styles.row}><button className={styles.action}>Confirm deletion</button><button type="button" className={styles.textButton} onClick={() => { setDeleting(false); setPassword(""); }}>Cancel</button></div>
        </form>}
    </section>
    {error && <p className={styles.error} role="alert">{error}</p>}
  </>;
}
