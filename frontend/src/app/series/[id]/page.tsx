"use client";

import { useEffect, useState } from "react";
import { ArrowLeft, Play } from "lucide-react";
import { useParams } from "next/navigation";
import styles from "@/app/home.module.css";
import { useAccount } from "@/components/AppProviders";
import { accountRequest, jsonRequest, useProfileSelection } from "@/lib/account";

type Season = { id: string; number: number; title: string; episode_count: number };
type Series = { id: string; title: string; description: string; release_year: number | null;
  language_code: string | null; genres: string[]; seasons: Season[] };
type Episode = { id: string; season_id: string; season_number: number; number: number; title: string;
  description: string; movie_id: string; duration_seconds: number | null };
type SeriesProgress = { seasons: { season_id: string; total: number; completed: number;
  episodes: { movie_id: string; current_time: number; duration: number; completed: boolean }[] }[] };
const api = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

export default function SeriesPage() {
  const { id } = useParams<{ id: string }>();
  const [series, setSeries] = useState<Series | null>(null);
  const [episodes, setEpisodes] = useState<Episode[]>([]);
  const [state, setState] = useState<"loading" | "ready" | "unavailable">("loading");
  const [saved, setSaved] = useState(false);
  const [saving, setSaving] = useState(false);
  const [progress, setProgress] = useState<SeriesProgress | null>(null);
  const [error, setError] = useState("");
  const account = useAccount();
  const hydrated = useProfileSelection((selection) => selection.hydrated);
  const owner = useProfileSelection((selection) => selection.accountId);
  const storedProfile = useProfileSelection((selection) => selection.profileId);
  const profileId = owner === account.data?.id ? storedProfile : null;
  useEffect(() => {
    if (account.isLoading || !hydrated) return;
    const controller = new AbortController();
    const profile = profileId ? `?profile_id=${encodeURIComponent(profileId)}` : "";
    fetch(`${api}/api/v1/series/${encodeURIComponent(id)}${profile}`, { signal: controller.signal, credentials: "include" }).then(async (response) => {
      if (!response.ok) throw new Error("Series unavailable");
      return response.json() as Promise<Series>;
    }).then(async (data) => {
      const pages = await Promise.all(data.seasons.map(async (season) => {
        const suffix = profileId ? `&profile_id=${encodeURIComponent(profileId)}` : "";
        const response = await fetch(`${api}/api/v1/series/${encodeURIComponent(data.id)}/seasons/${encodeURIComponent(season.id)}/episodes?limit=100${suffix}`, { signal: controller.signal, credentials: "include" });
        if (!response.ok) throw new Error("Episodes unavailable");
        return response.json() as Promise<Episode[]>;
      }));
      setSeries(data); setEpisodes(pages.flat()); setState("ready");
    }).catch((error: unknown) => { if (!(error instanceof Error && error.name === "AbortError")) setState("unavailable"); });
    return () => controller.abort();
  }, [id, account.isLoading, hydrated, profileId]);

  useEffect(() => {
    setSaved(false); setProgress(null); setError("");
    if (!profileId || !series || series.id !== id) return;
    let active = true;
    const base = `/profiles/${encodeURIComponent(profileId)}`;
    void Promise.all([
      accountRequest<{ saved: boolean }>(`${base}/series-watchlist/${encodeURIComponent(id)}`),
      accountRequest<SeriesProgress>(`${base}/series-progress/${encodeURIComponent(id)}`),
    ]).then(([list, viewing]) => { if (active) { setSaved(list.saved); setProgress(viewing); } })
      .catch(() => { if (active) setError("Profile library information could not be loaded."); });
    return () => { active = false; };
  }, [id, profileId, series]);

  async function toggleSeries() {
    if (!profileId) return;
    setSaving(true); setError("");
    try {
      const result = await accountRequest<{ saved: boolean }>(
        `/profiles/${encodeURIComponent(profileId)}/series-watchlist/${encodeURIComponent(id)}`,
        jsonRequest(saved ? "DELETE" : "PUT"),
      );
      setSaved(result.saved);
    } catch { setError("This series could not be saved. Check profile access and try again."); }
    finally { setSaving(false); }
  }

  return <main className={styles.page}>
    <header className={styles.header}><a href="/#catalog" aria-label="Back to Cinevora"><ArrowLeft size={16} /> Back to Cinevora</a>
      <a className={styles.browse} href="/account">Account</a></header>
    <section className={styles.catalog}>
      {state === "loading" && <p role="status" className={styles.message}>Opening the series…</p>}
      {state === "unavailable" && <div className={styles.message} role="status"><h1>This series isn’t available.</h1><p>Its episodes may have been removed from the verified collection.</p><a href="/">Return to Cinevora</a></div>}
      {state === "ready" && series && <><p className={styles.eyebrow}>Verified series · {series.release_year ?? "Independent"}{series.language_code ? ` · ${series.language_code}` : ""}</p>
        <h1>{series.title}</h1><p className={styles.lead}>{series.description}</p><p className={styles.cardMeta}>{series.genres.join(" / ")}</p>
        <div className="watch-library">{profileId ? <button className="library-action" type="button" disabled={saving} onClick={() => void toggleSeries()}>
          {saving ? "Saving…" : saved ? "Remove from My List" : "Add to My List"}</button> : <a href="/account">Choose a profile to save</a>}
          <a href="/my-list">My List</a></div>
        {error && <p role="alert" className="library-error">{error}</p>}
        {series.seasons.map((season) => <section className={styles.season} key={season.id} aria-labelledby={`season-${season.number}`}>
          <div className={styles.sectionHead}><div><p className={styles.eyebrow}>Season {season.number} · {season.episode_count} verified episodes</p><h2 id={`season-${season.number}`}>{season.title || `Season ${season.number}`}</h2></div></div>
          {progress?.seasons.find((item) => item.season_id === season.id) && (() => {
            const viewing = progress.seasons.find((item) => item.season_id === season.id)!;
            return <p className={styles.cardMeta}>{viewing.completed === viewing.total ? "Season completed" : `${viewing.completed} of ${viewing.total} episodes completed`}</p>;
          })()}
          <div className={styles.episodeGrid}>{episodes.filter((episode) => episode.season_id === season.id).map((episode) => <article className={styles.episodeCard} key={episode.id}>
            <span className={styles.episodeNumber}>{String(episode.number).padStart(2, "0")}</span><div><h3>{episode.title}</h3><p className={styles.cardDescription}>{episode.description}</p><p className={styles.cardMeta}>{episode.duration_seconds ? `${Math.round(episode.duration_seconds / 60)} min` : "Duration unavailable"}</p>
              {(() => { const viewing = progress?.seasons.find((item) => item.season_id === season.id)?.episodes.find((item) => item.movie_id === episode.movie_id);
                return viewing && (viewing.completed || viewing.current_time > 2) ? <p className={styles.cardMeta}>{viewing.completed ? "Watched" : `${Math.round(viewing.current_time / viewing.duration * 100) || 0}% watched`}</p> : null; })()}</div>
            <a className={styles.primary} aria-label={`Play ${episode.title}`} href={`/watch/${episode.movie_id}`}><Play size={15} fill="currentColor" /> Play</a>
          </article>)}</div>
        </section>)}</>}
    </section>
  </main>;
}
