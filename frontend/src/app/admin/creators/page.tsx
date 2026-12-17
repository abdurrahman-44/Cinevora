"use client";

import { useState, type FormEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useAccount } from "@/components/AppProviders";
import { SubtitleManager } from "@/components/SubtitleManager";
import { accountRequest, api, jsonRequest } from "@/lib/account";
import type { CreatorProfile, Submission } from "../../studio/page";
import styles from "../admin.module.css";

type Decision = "approve" | "reject" | "publish";
type ReviewFilm = Submission & { asset_sha256: string | null };

export default function CreatorModeration() {
  const account = useAccount();
  const permitted = account.data?.permissions.includes("catalog:manage");
  const [tab, setTab] = useState<"applications" | "submissions">("applications");
  const [offset, setOffset] = useState(0);
  const query = useQuery({
    queryKey: ["creator-moderation", tab, offset], enabled: !!permitted, refetchInterval: 20_000,
    queryFn: () => accountRequest<CreatorProfile[] | ReviewFilm[]>(`/admin/creators/${tab}?offset=${offset}`),
  });
  return <main className={styles.page}>
    <header><a href="/admin">← Administration</a><h1>Creator moderation</h1></header>
    {account.isPending && <p role="status">Checking access…</p>}
    {account.isSuccess && !permitted && <p>Catalog management permission is required.</p>}
    {permitted && <>
      <nav aria-label="Moderation sections">{(["applications", "submissions"] as const).map((item) =>
        <button key={item} aria-current={tab === item ? "page" : undefined}
          onClick={() => { setOffset(0); setTab(item); }}>{item}</button>)}</nav>
      {query.isError && <p role="alert">{query.error.message}</p>}
      {query.data?.length === 0 && <p>No {tab} to show.</p>}
      {tab === "applications" && (query.data as CreatorProfile[] | undefined)?.map((profile) =>
        <article key={profile.user_id} className={styles.row}><div>
          <h2>{profile.name}</h2><p>{profile.status}</p><p>{profile.bio}</p>
          {profile.website && <a href={profile.website} target="_blank" rel="noreferrer">Creator website</a>}
          {profile.review_notes && <p>{profile.review_notes}</p>}
          {profile.status === "pending" && <Review path={`/admin/creators/applications/${profile.user_id}`} choices={["approve", "reject"]} />}
        </div></article>)}
      {tab === "submissions" && (query.data as ReviewFilm[] | undefined)?.map((film) =>
        <article key={film.id} className={styles.row}><div>
          <h2>{film.title}</h2><p>{film.status} · {film.source_status.replaceAll("_", " ")}
            {film.processing_status && ` · Processing: ${film.processing_status}`}</p>
          <p>{film.description}</p><p>{film.rights_holder} · {film.attribution}</p>
          <p><a href={film.source_url} target="_blank" rel="noreferrer">Official source</a> · <a href={film.license_url}
            target="_blank" rel="noreferrer">{film.license_type}</a> · <a href={film.rights_reference}
            target="_blank" rel="noreferrer">Rights evidence</a></p>
          <blockquote>{film.declaration}</blockquote>
          {["submitted", "approved", "published"].includes(film.status) &&
            <SubtitleManager path={`/admin/movies/${film.id}/subtitles`} operator />}
          {film.has_poster && ["submitted", "approved", "published"].includes(film.status) &&
            <img src={`${api}/api/v1/admin/creators/submissions/${film.id}/poster`}
              alt={`Poster for ${film.title}`} width={140} loading="lazy" />}
          {film.review_notes && <p>{film.review_notes}</p>}
          {film.status === "submitted" && <Review path={`/admin/creators/submissions/${film.id}`} choices={["approve", "reject"]} />}
          {film.status === "approved" && <>
            {film.processing_status === "succeeded" && <details><summary>Preview processed video</summary>
              <video controls preload="none" width="320" src={`${api}/api/v1/admin/creators/submissions/${film.id}/preview`} />
            </details>}
            <p>Record the independent playback report before publishing. Submission ID: <code>{film.id}</code></p>
            {film.asset_sha256 && <p>Asset SHA-256: <code>{film.asset_sha256}</code></p>}
            <Review path={`/admin/creators/submissions/${film.id}`}
              choices={film.processing_status === "succeeded" ? ["publish", "reject"] : ["reject"]} />
          </>}
        </div></article>)}
      <div className={styles.paging}>
        <button disabled={offset === 0} onClick={() => setOffset(offset - 25)}>Previous</button>
        <button disabled={(query.data?.length ?? 0) < 25} onClick={() => setOffset(offset + 25)}>Next</button>
      </div>
    </>}
  </main>;
}

function Review({ path, choices }: { path: string; choices: Decision[] }) {
  const client = useQueryClient();
  const action = useMutation({
    mutationFn: (body: Record<string, FormDataEntryValue>) => accountRequest(path, jsonRequest("POST", body)),
    onSuccess: () => client.invalidateQueries({ queryKey: ["creator-moderation"] }),
  });
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    action.mutate(Object.fromEntries(new FormData(form)), { onSuccess: () => form.reset() });
  }
  return <form className={styles.form} onSubmit={submit}>
    <label>Review decision<select name="action" required defaultValue=""><option value="">Choose a decision</option>
      {choices.map((choice) => <option key={choice} value={choice}>{choice}</option>)}
    </select></label>
    <label>Review notes<textarea name="notes" minLength={10} maxLength={4000} required /></label>
    <button disabled={action.isPending}>Save decision</button>
    {action.isError && <p role="alert">{action.error.message}</p>}
  </form>;
}
