"use client";

import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { accountRequest, jsonRequest } from "@/lib/account";
import type { DiscoveryRail, DiscoveryTitle, RatingSummary } from "@/lib/discovery";
import { TitleCard, TitleRail, useViewerProfile } from "./DiscoveryCards";
import styles from "./discovery.module.css";

type Options = { genres: string[]; languages: { code: string; name: string }[] };
type ContinueData = { items: { movie: Omit<DiscoveryTitle, "reasons">; current_time: number; duration: number }[] };

export function SurprisePicker() {
  const { profileId, ready } = useViewerProfile();
  const [open, setOpen] = useState(false);
  const [genre, setGenre] = useState("");
  const [language, setLanguage] = useState("");
  const [runtime, setRuntime] = useState("");
  const [exclude, setExclude] = useState(true);
  const [result, setResult] = useState<DiscoveryTitle | null | undefined>(undefined);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const options = useQuery({ queryKey: ["discovery-options"], enabled: open,
    queryFn: () => accountRequest<Options>("/search/options") });
  async function pick() {
    setBusy(true); setError("");
    try {
      const response = await accountRequest<{ item: DiscoveryTitle | null }>("/discovery/surprise", jsonRequest("POST", {
        profile_id: profileId, genre: genre || null, language_code: language || null,
        max_runtime_minutes: runtime ? Number(runtime) : null, exclude_watched: exclude,
      }));
      setResult(response.item);
    } catch { setError("A title could not be selected. Check profile access and try again."); }
    finally { setBusy(false); }
  }
  return <div className={styles.surprise}>
    <button className={styles.outline} type="button" aria-expanded={open} onClick={() => setOpen(!open)}>Surprise me</button>
    {open && <form className={styles.panel} onSubmit={(event) => { event.preventDefault(); void pick(); }}>
      <h3>Choose a surprise</h3><p>Use your profile preferences or narrow the selection.</p>
      <div className={styles.fields}>
        <label>Genre<select value={genre} onChange={(event) => setGenre(event.target.value)}><option value="">Any genre</option>
          {options.data?.genres.map((name) => <option key={name}>{name}</option>)}</select></label>
        <label>Language<select value={language} onChange={(event) => setLanguage(event.target.value)}><option value="">Any language</option>
          {options.data?.languages.map((item) => <option key={item.code} value={item.code}>{item.name}</option>)}</select></label>
        <label>Maximum minutes<input type="number" min={1} max={1440} value={runtime} onChange={(event) => setRuntime(event.target.value)} placeholder="Any" /></label>
      </div>
      {profileId && <label className={styles.check}><input type="checkbox" checked={exclude} onChange={(event) => setExclude(event.target.checked)} /> Exclude watched titles</label>}
      <button className={styles.action} disabled={busy || !ready}>{busy ? "Choosing…" : "Pick a title"}</button>
      {error && <p role="alert" className={styles.error}>{error}</p>}
      {result === null && <p role="status">No verified titles match these filters.</p>}
      {result && <div className={styles.result}><TitleCard item={result} /></div>}
    </form>}
  </div>;
}

export function DiscoveryRails() {
  const { profileId, ready } = useViewerProfile();
  const rails = useQuery({ queryKey: ["discovery-rails", profileId], enabled: ready,
    queryFn: () => accountRequest<{ rails: DiscoveryRail[] }>(`/discovery/rails${profileId ? `?profile_id=${encodeURIComponent(profileId)}` : ""}`) });
  const continuing = useQuery({ queryKey: ["continue-rail", profileId], enabled: ready && !!profileId,
    queryFn: () => accountRequest<ContinueData>(`/profiles/${encodeURIComponent(profileId!)}/progress?continue_watching=true&limit=12`) });
  const continueItems = continuing.data?.items.map((item) => ({ ...item.movie,
    reasons: [item.duration ? `${Math.round(item.current_time / item.duration * 100)}% watched` : "Continue watching"] })) ?? [];
  return <div className={styles.homeRails}>
    <div className={styles.tools}><div><p className={styles.kicker}>Discovery tools</p><h2>Explore the collection</h2></div>
      <div className={styles.toolActions}><a className={styles.outline} href="/finder">Movie finder</a><SurprisePicker /></div>
    </div>
    <TitleRail title="Continue watching" items={continueItems} />
    {rails.data?.rails.map((rail) => <TitleRail key={rail.key} title={rail.title} items={rail.items} />)}
  </div>;
}

export function SimilarTitles({ movieId }: { movieId: string }) {
  const { profileId, ready } = useViewerProfile();
  const similar = useQuery({ queryKey: ["similar", movieId, profileId], enabled: ready,
    queryFn: () => accountRequest<{ items: DiscoveryTitle[] }>(`/discovery/recommendations?similar_to=${encodeURIComponent(movieId)}${profileId ? `&profile_id=${encodeURIComponent(profileId)}` : ""}&limit=6`) });
  return <TitleRail title="Similar titles" items={similar.data?.items ?? []} />;
}

export function RatingControl({ movieId }: { movieId: string }) {
  const { profileId, ready } = useViewerProfile();
  const [updated, setUpdated] = useState<RatingSummary | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const summary = useQuery({ queryKey: ["rating-summary", movieId, profileId], enabled: ready,
    queryFn: () => accountRequest<RatingSummary>(`/discovery/ratings/${encodeURIComponent(movieId)}${profileId ? `?profile_id=${encodeURIComponent(profileId)}` : ""}`) });
  const rating = updated ?? summary.data;
  async function rate(value: number | null) {
    if (!profileId) return;
    setBusy(true); setError("");
    try {
      setUpdated(await accountRequest<RatingSummary>(`/profiles/${encodeURIComponent(profileId)}/ratings/${encodeURIComponent(movieId)}`,
        jsonRequest(value === null ? "DELETE" : "PUT", value === null ? undefined : { rating: value })));
    } catch { setError("Your rating could not be saved."); }
    finally { setBusy(false); }
  }
  return <section className={styles.rating} aria-label="Viewer ratings">
    <h2>Viewer rating</h2><p>{!rating ? (summary.isError ? "Ratings unavailable" : "Loading ratings…") : rating.count ? `${rating.average?.toFixed(1)} / 5 from ${rating.count} rating${rating.count === 1 ? "" : "s"}` : "No ratings yet"}</p>
    {profileId ? <div className={styles.stars} aria-label="Rate this title">
      {[1, 2, 3, 4, 5].map((value) => <button key={value} type="button" aria-label={`Rate ${value} out of 5`}
        aria-pressed={rating?.yours === value} disabled={busy} onClick={() => void rate(value)}>{value} ★</button>)}
      {rating?.yours && <button type="button" disabled={busy} onClick={() => void rate(null)}>Remove rating</button>}
    </div> : <a className={styles.link} href="/account">Choose a profile to rate</a>}
    {error && <p className={styles.error} role="alert">{error}</p>}
  </section>;
}
