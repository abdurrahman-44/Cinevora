"use client";

import { useState, type FormEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { accountRequest, jsonRequest } from "@/lib/account";
import { useAccount } from "@/components/AppProviders";
import { SubtitleManager } from "@/components/SubtitleManager";
import styles from "./admin.module.css";

type Site = { brand_name: string; maintenance: boolean; featured_movie_ids: string[] };
type User = { id: string; email: string; role: string; active: boolean };
type Movie = { id: string; title: string; status: string; license_type: string; license_url: string; rights_holder: string;
  attribution: string; source_url: string; failures: number };
type Audit = { id: string; action: string; resource_type: string; resource_id: string; created_at: string; details: Record<string, unknown> };
type Stats = { users: number; published_films: number; published_series: number; verified_sources: number; failed_sources: number;
  viewing_records: number; recorded_position_seconds: number; popular_genres: { name: string; viewing_records: number }[] };
type Verification = { id: string; passed: boolean; checked_at: string; error: string | null; video_codec: string | null; width: number | null; height: number | null };
type Job = { id: string; movie_id: string; title: string; status: string; attempts: number; error: string | null };

export default function AdminPage() {
  const account = useAccount();
  const allowed = account.data?.permissions.includes("platform:manage");
  const [tab, setTab] = useState<"overview" | "users" | "catalog" | "jobs" | "settings" | "audit">("overview");
  const [offset, setOffset] = useState(0);
  const [selected, setSelected] = useState<string | null>(null);
  const [message, setMessage] = useState("");
  const client = useQueryClient();
  const data = useQuery({ queryKey: ["admin", tab, offset], enabled: !!allowed,
    queryFn: () => accountRequest<Stats | User[] | Movie[] | Site | Audit[] | Job[]>(
      `/admin/${tab === "overview" ? "dashboard" : tab === "catalog" ? "movies" : tab}${["users", "catalog", "jobs", "audit"].includes(tab) ? `?offset=${offset}&limit=25` : ""}`) });
  const mutation = useMutation({ mutationFn: ({ path, method, body }: { path: string; method: string; body: unknown }) =>
    accountRequest(path, jsonRequest(method, body)), onSuccess: async () => {
      setMessage("Changes saved."); await client.invalidateQueries({ queryKey: ["admin"] });
    }, onError: (error) => setMessage(error.message) });
  function change(path: string, method: string, body: unknown) { setMessage(""); mutation.mutate({ path, method, body }); }
  function switchTab(next: typeof tab) { setTab(next); setOffset(0); setSelected(null); setMessage(""); }
  if (account.isLoading) return <main className={styles.page}>Checking access…</main>;
  if (!allowed) return <main className={styles.page}><h1>Administration</h1><p>Administrator access is required.</p><a href="/account">Go to account</a></main>;
  return <main className={styles.page}>
    <header><a href="/">← Cinevora</a><h1>Administration</h1><p><a href="/admin/creators">Creator moderation</a></p></header>
    <nav aria-label="Administration sections">{(["overview", "users", "catalog", "jobs", "settings", "audit"] as const).map((item) =>
      <button key={item} aria-current={tab === item ? "page" : undefined} onClick={() => switchTab(item)}>{item}</button>)}</nav>
    {message && <p role="status">{message}</p>}
    {data.isLoading && <p>Loading…</p>}
    {data.isError && <p role="alert">{data.error.message} <button onClick={() => data.refetch()}>Retry</button></p>}
    {data.data && tab === "overview" && <section><h2>Overview</h2><div className={styles.metrics}>
      {Object.entries(data.data as Stats).filter(([key]) => key !== "popular_genres").map(([key, value]) =>
        <article key={key}><span>{key.replaceAll("_", " ")}</span><strong>{Math.round(value as number).toLocaleString()}</strong></article>)}
    </div><h3>Genres by viewing records</h3>{(data.data as Stats).popular_genres.length ?
      (data.data as Stats).popular_genres.map((g) => <p key={g.name}>{g.name}: {g.viewing_records}</p>) : <p>No viewing records yet.</p>}</section>}
    {data.data && tab === "users" && <section><h2>Users</h2>{(data.data as User[]).map((user) =>
      <article className={styles.row} key={user.id}><div><b>{user.email}</b><p>{user.role} · {user.active ? "Active" : "Suspended"}</p></div>
        <button disabled={user.id === account.data?.id || mutation.isPending} onClick={() => change(`/admin/users/${user.id}`, "PATCH", { active: !user.active })}>{user.active ? "Suspend" : "Restore"}</button>
        {account.data?.permissions.includes("roles:manage") && user.id !== account.data.id && <select aria-label={`Role for ${user.email}`} value={user.role}
          onChange={(e) => change(`/admin/users/${user.id}`, "PATCH", { role: e.target.value })}>
          {["viewer", "creator", "moderator", "administrator", "super_administrator"].map((role) => <option key={role}>{role}</option>)}
        </select>}</article>)}</section>}
    {data.data && tab === "catalog" && <section><h2>Catalog and sources</h2><BlenderImport />{(data.data as Movie[]).map((movie) =>
      <article className={styles.row} key={movie.id}><div><b>{movie.title}</b><p>{movie.status} · {movie.license_type} · {movie.rights_holder}</p>
        <a href={movie.source_url} target="_blank" rel="noreferrer">Source record</a> · <a href={movie.license_url} target="_blank" rel="noreferrer">License</a>
        <p>{movie.attribution}</p></div>
        <button onClick={() => setSelected(selected === movie.id ? null : movie.id)}>Inspect</button>
        {selected === movie.id && <SourceDetails id={movie.id} title={movie.title} change={change} />}</article>)}</section>}
    {data.data && tab === "settings" && <SettingsForm key={JSON.stringify(data.data)} site={data.data as Site} save={(site) => change("/admin/settings", "PUT", site)} />}
    {data.data && tab === "jobs" && <section><h2>Media checks</h2>{(data.data as Job[]).length === 0 && <p>No checks queued.</p>}
      {(data.data as Job[]).map((job) => <article className={styles.row} key={job.id}><div><b>{job.title}</b>
        <p>{job.status} · {job.attempts} attempts {job.error}</p></div></article>)}</section>}
    {data.data && tab === "audit" && <section><h2>Audit log</h2>{(data.data as Audit[]).map((event) =>
      <article className={styles.row} key={event.id}><div><b>{event.action}</b><p>{event.resource_type} · {event.resource_id} · {new Date(event.created_at).toLocaleString()}</p>
        <pre>{JSON.stringify(event.details, null, 2)}</pre></div></article>)}</section>}
    {["users", "catalog", "jobs", "audit"].includes(tab) && <div className={styles.paging}>
      <button disabled={offset === 0} onClick={() => setOffset(Math.max(0, offset - 25))}>Previous</button>
      <button disabled={!Array.isArray(data.data) || data.data.length < 25} onClick={() => setOffset(offset + 25)}>Next</button></div>}
  </main>;
}

function SettingsForm({ site, save }: { site: Site; save: (site: Site) => void }) {
  const [name, setName] = useState(site.brand_name);
  const [maintenance, setMaintenance] = useState(site.maintenance);
  const [ids, setIds] = useState(site.featured_movie_ids.join(", "));
  function submit(e: FormEvent) { e.preventDefault(); save({ brand_name: name, maintenance, featured_movie_ids: ids.split(",").map((v) => v.trim()).filter(Boolean) }); }
  return <section><h2>Platform settings</h2><form className={styles.form} onSubmit={submit}>
    <label>Brand name<input required maxLength={60} value={name} onChange={(e) => setName(e.target.value)} /></label>
    <label><input type="checkbox" checked={maintenance} onChange={(e) => setMaintenance(e.target.checked)} /> Maintenance mode</label>
    <label>Featured verified movie IDs, in order<input value={ids} onChange={(e) => setIds(e.target.value)} /></label>
    <button>Save settings</button></form></section>;
}

function SourceDetails({ id, title, change }: { id: string; title: string; change: (path: string, method: string, body: unknown) => void }) {
  const [reason, setReason] = useState("");
  const [description, setDescription] = useState("");
  const [newTitle, setNewTitle] = useState(title);
  const [allowCopy, setAllowCopy] = useState(false);
  const [notes, setNotes] = useState("");
  const [approved, setApproved] = useState(false);
  const log = useQuery({ queryKey: ["admin", "verification", id], queryFn: () => accountRequest<Verification[]>(`/admin/movies/${id}/verification`) });
  return <div className={styles.details}><h3>Verification history</h3>
    <SubtitleManager path={`/admin/movies/${id}/subtitles`} operator />
    {log.isError && <p role="alert">{log.error.message}</p>}
    {log.data?.length === 0 && <p>No verification records.</p>}
    {log.data?.map((v) => <p key={v.id}>{v.passed ? "Passed" : "Failed"} · {new Date(v.checked_at).toLocaleString()} · {v.video_codec ?? "Unknown codec"} {v.error}</p>)}
    <form className={styles.form} onSubmit={(e) => { e.preventDefault(); change(`/admin/movies/${id}/rights-review`, "POST", { approved, notes }); }}>
      <label>Rights review notes<textarea required minLength={10} value={notes} onChange={(e) => setNotes(e.target.value)} /></label>
      <label><input type="checkbox" checked={approved} onChange={(e) => setApproved(e.target.checked)} /> Rights and attribution confirmed</label>
      <button>Record rights review</button></form>
    <form className={styles.form} onSubmit={(e) => { e.preventDefault(); change(`/admin/movies/${id}/check`, "POST", { allow_temporary_copy: allowCopy }); }}>
      <label><input type="checkbox" checked={allowCopy} onChange={(e) => setAllowCopy(e.target.checked)} /> I authorize a temporary copy for remote verification</label>
      <button>Queue source check</button></form>
    <form className={styles.form} onSubmit={(e) => { e.preventDefault(); change(`/admin/movies/${id}/metadata`, "PATCH", { title: newTitle, ...(description ? { description } : {}) }); }}>
      <label>Title<input required value={newTitle} onChange={(e) => setNewTitle(e.target.value)} /></label>
      <label>New description (optional)<textarea value={description} onChange={(e) => setDescription(e.target.value)} /></label><button>Save metadata</button>
    </form>
    <form className={styles.form} onSubmit={(e) => { e.preventDefault(); change(`/admin/movies/${id}/disable`, "POST", { reason }); }}>
      <label>Reason to disable source<input required minLength={3} maxLength={500} value={reason} onChange={(e) => setReason(e.target.value)} /></label><button>Disable source</button>
    </form></div>;
}

function BlenderImport() {
  const client = useQueryClient();
  const [selected, setSelected] = useState<string[]>([]);
  const projects = useQuery({ queryKey: ["admin", "blender"], queryFn: () =>
    accountRequest<{ video_id: string; title: string; license_url: string; rights_reference: string }[]>("/admin/imports/blender") });
  const run = useMutation({ mutationFn: () => accountRequest<{ video_id: string; error?: string; created?: boolean }[]>(
    "/admin/imports/blender", jsonRequest("POST", { video_ids: selected })),
    onSuccess: async () => { setSelected([]); await client.invalidateQueries({ queryKey: ["admin", "catalog"] }); } });
  return <details className={styles.details}><summary>Import Blender titles</summary>
    <p>Select up to 10 titles. Imported films remain unavailable until rights and playback are verified.</p>
    {projects.data?.map((p) => <p key={p.video_id}><label><input type="checkbox" checked={selected.includes(p.video_id)}
      disabled={selected.length >= 10 && !selected.includes(p.video_id)}
      onChange={(e) => setSelected(e.target.checked ? [...selected, p.video_id] : selected.filter((id) => id !== p.video_id))} /> {p.title}</label> · <a href={p.license_url}>License</a></p>)}
    <button disabled={!selected.length || run.isPending} onClick={() => run.mutate()}>Import selected</button>
    {run.error && <p role="alert">{run.error.message}</p>}
    {run.data?.map((r) => <p key={r.video_id}>{r.video_id}: {r.error ?? (r.created ? "Imported for review" : "Already imported")}</p>)}
  </details>;
}
