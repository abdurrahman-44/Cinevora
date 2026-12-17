"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { useAccount } from "@/components/AppProviders";
import { SubtitleManager } from "@/components/SubtitleManager";
import { accountRequest, jsonRequest } from "@/lib/account";
import styles from "../admin/admin.module.css";

export type CreatorProfile = {
  user_id: string; name: string; bio: string; website: string | null; status: string; review_notes: string | null;
};
export type Submission = {
  id: string; title: string; description: string; status: string; source_status: string;
  processing_status: string | null; has_video: boolean; review_notes: string | null;
  license_type: string; license_url: string; rights_holder: string; attribution: string;
  source_url: string; rights_reference: string; declaration: string;
  language_code: string | null; genres: string[]; has_poster: boolean;
};

export default function StudioPage() {
  const account = useAccount();
  const client = useQueryClient();
  const key = ["studio", account.data?.id];
  const profile = useQuery({ queryKey: [...key, "profile"], enabled: !!account.data,
    queryFn: () => accountRequest<CreatorProfile | null>("/creators/profile") });
  const approved = profile.data?.status === "approved" && !!account.data?.permissions.includes("creator:submit");
  const films = useQuery({ queryKey: [...key, "films"], enabled: approved,
    queryFn: () => accountRequest<Submission[]>("/creators/submissions"), refetchInterval: 20_000 });
  const languages = useQuery({ queryKey: [...key, "languages"], enabled: approved,
    queryFn: () => accountRequest<{ code: string; name: string }[]>("/creators/languages") });
  const save = useMutation({
    mutationFn: ({ path, method, body }: { path: string; method: string; body?: unknown }) =>
      accountRequest(path, jsonRequest(method, body)),
    onSuccess: () => client.invalidateQueries({ queryKey: key }),
  });
  function profileSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const { name, bio, website } = Object.fromEntries(new FormData(event.currentTarget));
    save.mutate({ path: "/creators/profile", method: "PUT", body: { name, bio, website: website || null } });
  }
  function filmSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const data = Object.fromEntries(new FormData(form));
    save.mutate({ path: "/creators/submissions", method: "POST", body: {
      ...data, release_year: data.release_year ? Number(data.release_year) : null,
      language_code: data.language_code || null, grants_distribution: data.grants_distribution === "on",
      genres: String(data.genres || "").split(",").map((x) => x.trim()).filter(Boolean),
    } }, { onSuccess: () => form.reset() });
  }
  return <main className={styles.page}>
    <header><a href="/account">← Account</a><h1>Creator studio</h1></header>
    {account.isPending && <p role="status">Checking your session…</p>}
    {account.isError && <p role="alert">{account.error.message}</p>}
    {account.data === null && <p><a href="/account">Sign in</a> to apply as a creator.</p>}
    {profile.isError && <p role="alert">{profile.error.message}</p>}
    {save.error && <p role="alert">{save.error.message}</p>}
    {profile.isSuccess && <section>
      <h2>Creator profile</h2>
      {profile.data && <p>Application status: <strong>{profile.data.status}</strong>. {profile.data.review_notes}</p>}
      <form key={JSON.stringify(profile.data)} className={styles.form} onSubmit={profileSubmit}>
        <label>Creator name<input name="name" required minLength={2} maxLength={120} defaultValue={profile.data?.name} /></label>
        <label>Biography<textarea name="bio" required minLength={10} maxLength={2000} defaultValue={profile.data?.bio} /></label>
        <label>Website<input name="website" type="url" defaultValue={profile.data?.website ?? ""} /></label>
        <button disabled={save.isPending}>{profile.data ? "Save creator profile" : "Apply as a creator"}</button>
      </form>
    </section>}
    {approved && <>
      <details><summary>Start a film submission</summary>
        <form className={styles.form} onSubmit={filmSubmit}>
          <label>Film title<input name="title" required maxLength={240} /></label>
          <label>Description<textarea name="description" required maxLength={6000} /></label>
          <label>Release year<input name="release_year" type="number" min={1888} max={2100} /></label>
          <label>Language<select name="language_code"><option value="">Unspecified</option>
            {languages.data?.map((language) => <option key={language.code} value={language.code}>{language.name}</option>)}
          </select></label>
          <label>Genres, separated by commas<input name="genres" maxLength={400} /></label>
          <label>Official source URL<input name="source_url" required type="url" placeholder="https://" /></label>
          <label>License<select name="license_type" required>
            <option value="">Choose a license</option><option>CC BY 4.0</option><option>CC BY-SA 4.0</option>
            <option>CC0 1.0</option><option>Creator distribution agreement</option>
          </select></label>
          <label>License or agreement URL<input name="license_url" required type="url" placeholder="https://" /></label>
          <label>Rights holder<input name="rights_holder" required maxLength={240} /></label>
          <label>Attribution<input name="attribution" required maxLength={2000} /></label>
          <label>Rights evidence URL<input name="rights_reference" required type="url" placeholder="https://" /></label>
          <label>Rights declaration<textarea name="declaration" required minLength={20} maxLength={4000} /></label>
          <label><input type="checkbox" name="grants_distribution" required /> I grant Cinevora permission to store and stream this film and display its supplied artwork under the stated license and attribution.</label>
          <button disabled={save.isPending}>Create draft</button>
        </form>
      </details>
      <section><h2>Your films</h2>
        {films.isError && <p role="alert">{films.error.message}</p>}
        {films.data?.length === 0 && <p>No films submitted yet.</p>}
        {films.data?.map((film) => <Film key={film.id} film={film} languages={languages.data ?? []} refresh={() => films.refetch()} />)}
      </section>
    </>}
  </main>;
}

function Film({ film, languages, refresh }: { film: Submission; languages: { code: string; name: string }[]; refresh: () => Promise<unknown> }) {
  const [media, setMedia] = useState<File | null>(null);
  const [poster, setPoster] = useState<File | null>(null);
  const [confirmWithdrawal, setConfirmWithdrawal] = useState(false);
  const [showAnalytics, setShowAnalytics] = useState(false);
  const root = `/creators/submissions/${film.id}`;
  const analytics = useQuery({ queryKey: ["studio-analytics", film.id], enabled: showAnalytics,
    queryFn: () => accountRequest<{ viewing_records: number; completed_records: number }>(`${root}/analytics`) });
  const action = useMutation({
    mutationFn: (kind: "upload" | "submit" | "withdraw") => kind === "upload"
      ? accountRequest(`${root}/media`, { method: "PUT", headers: { "Content-Type": "video/mp4" }, body: media! })
      : accountRequest(`${root}/${kind}`, jsonRequest("POST")),
    onSuccess: async () => { setMedia(null); setConfirmWithdrawal(false); await refresh(); },
  });
  const edit = useMutation({
    mutationFn: (body: Record<string, unknown>) => accountRequest(root, jsonRequest("PATCH", body)),
    onSuccess: refresh,
  });
  const uploadPoster = useMutation({
    mutationFn: (file: File) => accountRequest(`${root}/poster`, { method: "PUT", headers: { "Content-Type": "image/png" }, body: file }),
    onSuccess: async () => { setPoster(null); await refresh(); },
  });
  function editDraft(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = Object.fromEntries(new FormData(event.currentTarget));
    edit.mutate({ ...data, language_code: data.language_code || null,
      genres: String(data.genres || "").split(",").map((genre) => genre.trim()).filter(Boolean) });
  }
  return <article className={styles.row}>
    <div><h3>{film.title}</h3><p>{film.status} · {film.source_status.replaceAll("_", " ")}
      {film.processing_status && ` · Processing: ${film.processing_status}`}</p>
      {film.review_notes && <p>{film.review_notes}</p>}
      {action.isError && <p role="alert">{action.error.message}</p>}
      <SubtitleManager path={`${root}/subtitles`} canUpload={film.status === "draft"} languages={languages} />
      {film.status === "draft" && <details><summary>Edit draft or add artwork</summary>
        <form className={styles.form} onSubmit={editDraft}>
          <label>Draft title<input name="title" required maxLength={240} defaultValue={film.title} /></label>
          <label>Draft description<textarea name="description" required maxLength={6000} defaultValue={film.description} /></label>
          <label>Draft language<select name="language_code" defaultValue={film.language_code ?? ""}><option value="">Unspecified</option>
            {languages.map((language) => <option key={language.code} value={language.code}>{language.name}</option>)}
          </select></label>
          <label>Draft genres<input name="genres" defaultValue={film.genres?.join(", ") ?? ""} /></label>
          <button disabled={edit.isPending}>Save draft</button>
          {edit.isError && <p role="alert">{edit.error.message}</p>}
        </form>
        <form className={styles.form} onSubmit={(e) => { e.preventDefault(); if (poster) uploadPoster.mutate(poster); }}>
          <label>Authorized PNG poster (up to 2 MiB)<input type="file" accept="image/png" required
            onChange={(e) => setPoster(e.target.files?.[0] ?? null)} /></label>
          <p>Use artwork covered by your declaration, license and attribution.</p>
          <button disabled={uploadPoster.isPending || !poster}>{film.has_poster ? "Replace poster" : "Upload poster"}</button>
          {film.has_poster && <p role="status">Poster uploaded.</p>}
          {uploadPoster.isError && <p role="alert">{uploadPoster.error.message}</p>}
        </form>
      </details>}
      {film.status === "draft" && (film.has_video
        ? <button disabled={action.isPending} onClick={() => action.mutate("submit")}>Submit for review</button>
        : <form className={styles.form} onSubmit={(e) => { e.preventDefault(); if (media) action.mutate("upload"); }}>
          <label>MP4 video (up to 256 MiB)<input type="file" accept="video/mp4,.mp4" required
            onChange={(e) => setMedia(e.target.files?.[0] ?? null)} /></label>
          <button disabled={action.isPending || !media}>{action.isPending ? "Uploading…" : "Upload video"}</button>
        </form>)}
      <div className={styles.paging}>
        {film.status === "published" && <a href={`/watch/${film.id}`}>Watch film</a>}
        {(film.status === "published" || film.status === "withdrawn") &&
          <button onClick={() => setShowAnalytics(!showAnalytics)}>{showAnalytics ? "Hide analytics" : "View analytics"}</button>}
        {!["withdrawn", "rejected"].includes(film.status) && (confirmWithdrawal
          ? <><button disabled={action.isPending} onClick={() => action.mutate("withdraw")}>Confirm withdrawal</button>
            <button onClick={() => setConfirmWithdrawal(false)}>Cancel</button></>
          : <button onClick={() => setConfirmWithdrawal(true)}>Withdraw film</button>)}
      </div>
      {showAnalytics && (analytics.data ? <p>{analytics.data.viewing_records} viewing records · {analytics.data.completed_records} completed</p>
        : <p>{analytics.error?.message ?? "Loading analytics…"}</p>)}
    </div>
  </article>;
}
