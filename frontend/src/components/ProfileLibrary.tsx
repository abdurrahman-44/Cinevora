"use client";

import { posterSrc } from "@/lib/artwork";

import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { accountRequest, jsonRequest, useProfileSelection } from "@/lib/account";
import { useAccount } from "@/components/AppProviders";
import styles from "./profile-library.module.css";

type Movie = { id: string; title: string; description: string; release_year: number | null;
  genres: string[]; language_code: string | null; duration_seconds?: number | null;
  kind: "film" | "episode" | "series"; poster_url: string | null;
  license_type?: string; license_url?: string; attribution?: string };
type WatchlistData = { items: { movie: Movie | null; series: Movie | null; added_at: string }[]; total: number };
type ProgressData = { items: { movie: Movie; movie_id: string; current_time: number;
  duration: number; completed: boolean; last_watched_at: string }[]; total: number };
const progressPath = (profileId: string, movieId?: string) =>
  `/profiles/${encodeURIComponent(profileId)}/progress${movieId ? `/${encodeURIComponent(movieId)}` : ""}`;
const pageSize = 24;

function timeLabel(seconds: number) {
  const whole = Math.max(0, Math.floor(seconds));
  const hours = Math.floor(whole / 3600);
  const minutes = Math.floor((whole % 3600) / 60);
  const rest = whole % 60;
  return hours ? `${hours}:${String(minutes).padStart(2, "0")}:${String(rest).padStart(2, "0")}`
    : `${minutes}:${String(rest).padStart(2, "0")}`;
}

export function ProfileLibrary({ mode }: { mode: "watchlist" | "history" }) {
  const client = useQueryClient();
  const account = useAccount();
  const hydrated = useProfileSelection((state) => state.hydrated);
  const owner = useProfileSelection((state) => state.accountId);
  const storedProfile = useProfileSelection((state) => state.profileId);
  const profileId = owner === account.data?.id ? storedProfile : null;
  const [continueOnly, setContinueOnly] = useState(true);
  const [offset, setOffset] = useState(0);
  const [confirmClear, setConfirmClear] = useState(false);
  const [error, setError] = useState("");
  const list = useQuery<WatchlistData | ProgressData>({
    queryKey: ["profile-library", mode, profileId, mode === "history" && continueOnly, offset],
    enabled: hydrated && !account.isLoading && !!profileId,
    queryFn: () => mode === "watchlist"
      ? accountRequest<WatchlistData>(`/profiles/${encodeURIComponent(profileId!)}/watchlist?offset=${offset}&limit=${pageSize}`)
      : accountRequest<ProgressData>(`${progressPath(profileId!)}?continue_watching=${continueOnly}&offset=${offset}&limit=${pageSize}`),
  });

  async function changeEntry(movieId: string, series: boolean) {
    if (!profileId) return;
    setError("");
    try {
      await accountRequest(mode === "watchlist"
        ? `/profiles/${encodeURIComponent(profileId)}/${series ? "series-watchlist" : "watchlist"}/${encodeURIComponent(movieId)}`
        : progressPath(profileId, movieId), jsonRequest("DELETE"));
      if (list.data?.items.length === 1 && offset > 0) setOffset(Math.max(0, offset - pageSize));
      await client.invalidateQueries({ queryKey: ["profile-library", mode, profileId] });
    } catch {
      setError("The item could not be removed. Check profile access and try again.");
    }
  }

  async function clearHistory() {
    if (!profileId) return;
    setError("");
    try {
      await accountRequest(progressPath(profileId), jsonRequest("DELETE"));
      setOffset(0); setConfirmClear(false);
      await client.invalidateQueries({ queryKey: ["profile-library", "history", profileId] });
    } catch {
      setError("Watch history could not be cleared. Check profile access and try again.");
    }
  }

  const items = list.data?.items ?? [];
  const heading = mode === "watchlist" ? "My List" : "Watch history";

  return <main className={styles.page}>
    <header className={styles.header}><a href="/" className={styles.brand}>CINEVORA</a>
      <nav aria-label="Library navigation"><a href="/my-list">My List</a><a href="/history">History</a><a href="/account">Account</a></nav>
    </header>
    <section className={styles.content}>
      <p className={styles.kicker}>{mode === "watchlist" ? "Saved for later" : "Across your devices"}</p>
      <div className={styles.titleRow}><h1>{heading}</h1>
        {mode === "history" && profileId && <button className={styles.outline} type="button" onClick={() => setConfirmClear(true)}>Clear history</button>}
      </div>
      {confirmClear && mode === "history" && <div className={styles.empty} role="alert">
        <h2>Clear this profile’s watch history?</h2><p>This removes saved playback progress on every device.</p>
        <div className={styles.actions}><button className={styles.action} type="button" onClick={() => void clearHistory()}>Confirm clear</button>
          <button className={styles.outline} type="button" onClick={() => setConfirmClear(false)}>Cancel</button></div>
      </div>}
      {mode === "history" && profileId && <div className={styles.tabs}>
        <button type="button" aria-pressed={continueOnly} onClick={() => { setContinueOnly(true); setOffset(0); }}>Continue watching</button>
        <button type="button" aria-pressed={!continueOnly} onClick={() => { setContinueOnly(false); setOffset(0); }}>All activity</button>
      </div>}
      {!account.isLoading && !profileId && <div className={styles.empty}>
        <h2>Choose a viewer profile</h2><p>My List and watch history are private to the selected profile.</p>
        <a className={styles.action} href="/account">Open account and select a profile</a>
      </div>}
      {list.isLoading && profileId && <p role="status" className={styles.notice}>Loading your library…</p>}
      {list.isError && <div className={styles.empty} role="alert"><h2>Library unavailable</h2><p>Check that your profile is unlocked, then retry.</p><button className={styles.outline} onClick={() => void list.refetch()}>Retry</button></div>}
      {list.isSuccess && items.length === 0 && <div className={styles.empty}>
        <h2>{mode === "watchlist" ? "Your list is ready." : continueOnly ? "Nothing to resume yet." : "No watch history yet."}</h2>
        <p>{mode === "watchlist" ? "Add verified films and episodes from their watch pages." : "Your profile’s playback will appear here after you start a film or episode."}</p>
        <a className={styles.action} href="/discover">Browse verified titles</a>
      </div>}
      {list.isSuccess && items.length > 0 && <div className={styles.grid}>
        {items.map((item) => {
          const movie = item.movie ?? ("series" in item ? item.series : null);
          if (!movie) return null;
          const href = movie.kind === "series" ? `/series/${movie.id}` : `/watch/${movie.id}`;
          const progress = mode === "history" ? item as ProgressData["items"][number] : null;
          const percent = progress && progress.duration > 0 ? Math.min(100, Math.round(progress.current_time / progress.duration * 100)) : 0;
          return <article className={styles.card} key={movie.id}>
            <a className={styles.poster} href={href} aria-label={`Open ${movie.title}`}>
              <img src={posterSrc(movie.poster_url)} alt="" loading="lazy" />
            </a>
            <div className={styles.cardBody}>
              <p className={styles.meta}>{movie.release_year ?? "Independent"} · {movie.kind === "episode" ? "Episode" : movie.kind === "series" ? "Series" : movie.genres.slice(0, 2).join(" / ")}</p>
              <h2><a href={href}>{movie.title}</a></h2>
              <p className={styles.description}>{movie.description}</p>
              {movie.attribution && movie.license_url && <p className={styles.runtime}>{movie.attribution} · <a href={movie.license_url}>{movie.license_type}</a></p>}
              {progress && <><div className={styles.progressTrack} role="progressbar" aria-label={`${percent}% watched`} aria-valuenow={percent} aria-valuemin={0} aria-valuemax={100}><span style={{ width: `${percent}%` }} /></div>
                <p className={styles.runtime}>{progress.completed ? "Completed" : `${timeLabel(progress.current_time)} watched · ${timeLabel(Math.max(0, progress.duration - progress.current_time))} left`}</p></>}
              <div className={styles.actions}><a className={styles.action} href={href}>{movie.kind === "series" ? "View series" : progress && !progress.completed ? "Resume" : "Watch"}</a>
                <button type="button" className={styles.outline} onClick={() => void changeEntry(movie.id, movie.kind === "series")}>{mode === "watchlist" ? "Remove" : "Remove history"}</button></div>
            </div>
          </article>;
        })}
      </div>}
      {list.isSuccess && (offset > 0 || offset + pageSize < list.data.total) && <nav className={styles.actions} aria-label="Library pages">
        <button className={styles.outline} type="button" disabled={offset === 0} onClick={() => setOffset(Math.max(0, offset - pageSize))}>Previous</button>
        <span className={styles.runtime}>Page {Math.floor(offset / pageSize) + 1}</span>
        <button className={styles.outline} type="button" disabled={offset + pageSize >= list.data.total} onClick={() => setOffset(offset + pageSize)}>Next</button>
      </nav>}
      {error && <p className={styles.error} role="alert">{error}</p>}
    </section>
  </main>;
}
