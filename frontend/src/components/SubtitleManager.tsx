"use client";

import { useState, type FormEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { accountRequest, api, jsonRequest } from "@/lib/account";
import type { CaptionTrack } from "@/lib/subtitles";
import styles from "./subtitle-manager.module.css";

type Track = CaptionTrack & { status: string; review_notes: string | null };
type Language = { code: string; name: string };

export function SubtitleManager({ path, operator = false, canUpload = true, languages }: {
  path: string; operator?: boolean; canUpload?: boolean; languages?: Language[];
}) {
  const client = useQueryClient();
  const [open, setOpen] = useState(false);
  const [problem, setProblem] = useState("");
  const tracks = useQuery({
    queryKey: ["subtitle-manager", path], enabled: open,
    queryFn: () => accountRequest<Track[]>(path),
  });
  const languageList = useQuery({
    queryKey: ["subtitle-languages", path], enabled: open && operator,
    queryFn: () => accountRequest<Language[]>(`${path}/languages`),
  });
  const upload = useMutation({
    mutationFn: (body: Record<string, unknown>) => accountRequest<Track>(path, jsonRequest("POST", body)),
    onSuccess: () => client.invalidateQueries({ queryKey: ["subtitle-manager", path] }),
  });
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setProblem("");
    const form = event.currentTarget;
    const { file, grants_distribution: permission, ...fields } = Object.fromEntries(new FormData(form));
    if (!(file instanceof File) || !file.size || file.size > 300_000 || !/\.(srt|vtt)$/i.test(file.name)) {
      setProblem("Choose a WebVTT or SRT file under 300 KB.");
      return;
    }
    try {
      const text = await file.text();
      upload.mutate({ ...fields, grants_distribution: permission === "on",
        format: file.name.toLowerCase().endsWith(".srt") ? "srt" : "vtt", text },
      { onSuccess: () => form.reset() });
    } catch { setProblem("The subtitle file could not be read."); }
  }
  return <details className={styles.details} onToggle={(event) => setOpen(event.currentTarget.open)}>
    <summary>Subtitle tracks</summary>
    {tracks.isError && <p role="alert">{tracks.error.message}</p>}
    {tracks.data?.length === 0 && <p>No subtitle tracks.</p>}
    {tracks.data?.map((track) => <article className={styles.track} key={track.id}>
      <h3>{track.label} <small>{track.language_code} · {track.status}</small></h3>
      <p>{track.attribution} · <a href={track.license_url}>{track.license_type}</a> · <a href={track.source_url}>Source</a></p>
      {track.review_notes && <p>{track.review_notes}</p>}
      {operator && <TrackReview path={path} track={track} />}
    </article>)}
    {canUpload && <form onSubmit={(event) => void submit(event)} className={styles.form}>
      <label>Subtitle file<input name="file" accept=".srt,.vtt,text/vtt" type="file" required /></label>
      <label>Subtitle language<select name="language_code" required defaultValue=""><option value="">Choose a language</option>
        {(languages ?? languageList.data ?? []).map((language) =>
          <option value={language.code} key={language.code}>{language.name}</option>)}
      </select></label>
      <label>Subtitle label<input name="label" required minLength={2} maxLength={80} placeholder="English captions" /></label>
      <label>Subtitle source URL<input name="source_url" type="url" required /></label>
      <label>Subtitle license<input name="license_type" required minLength={2} maxLength={120} /></label>
      <label>Subtitle license URL<input name="license_url" type="url" required /></label>
      <label>Subtitle rights holder<input name="rights_holder" required minLength={2} maxLength={240} /></label>
      <label>Subtitle attribution<input name="attribution" required minLength={2} maxLength={2000} /></label>
      <label><span><input name="grants_distribution" type="checkbox" required /> I have permission to share this subtitle file.</span></label>
      <button disabled={upload.isPending}>Submit subtitles for review</button>
      {languageList.error && <p role="alert">{languageList.error.message}</p>}
      {(problem || upload.error) && <p role="alert">{problem || upload.error?.message}</p>}
    </form>}
  </details>;
}

function TrackReview({ path, track }: { path: string; track: Track }) {
  const client = useQueryClient();
  const decision = useMutation({
    mutationFn: (body: { approved: boolean; notes: string }) =>
      accountRequest(`${path}/${track.id}/review`, jsonRequest("POST", body)),
    onSuccess: () => client.invalidateQueries({ queryKey: ["subtitle-manager", path] }),
  });
  return <>
    <a href={`${api}/api/v1${path}/${track.id}.vtt`} target="_blank" rel="noreferrer">Preview timed text</a>
    <form className={styles.form} key={track.status} onSubmit={(event) => {
      event.preventDefault();
      const data = new FormData(event.currentTarget);
      decision.mutate({ approved: data.get("approved") === "on", notes: String(data.get("notes") ?? "") });
    }}>
      <label>Subtitle review notes<textarea name="notes" required minLength={10} maxLength={2000} /></label>
      <label><span><input name="approved" type="checkbox" defaultChecked={track.status === "approved"} /> Approve source, license, attribution and timing</span></label>
      <button disabled={decision.isPending}>Save subtitle decision</button>
      {decision.error && <p role="alert">{decision.error.message}</p>}
    </form>
  </>;
}
