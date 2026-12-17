"use client";

import { useEffect, useState } from "react";
import { ArrowLeft, Clapperboard } from "lucide-react";
import { useParams } from "next/navigation";
import { VideoPlayer } from "@/components/VideoPlayer";
import { StartParty } from "@/components/StartParty";
import { RatingControl, SimilarTitles } from "@/components/DiscoveryFeatures";
import { useAccount } from "@/components/AppProviders";
import { accountRequest, jsonRequest, useProfileSelection } from "@/lib/account";

type Movie = { id: string; title: string; description: string; release_year?: number; genres: string[]; playback_url: string;
  source_url: string; license_type: string; license_url: string; rights_holder: string; attribution: string;
  language_code: string | null; content_rating: string | null; duration_seconds: number | null;
  cast: string[]; directors: string[]; kind: "film" | "episode" };
type EpisodeContext = { series_id: string; series_title: string; season_number: number; season_title: string;
  number: number; previous_movie_id: string | null; next_movie_id: string | null };
type WatchlistState = { saved: boolean };
const api = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

export default function WatchPage() {
  const { id } = useParams<{ id: string }>();
  const [movie, setMovie] = useState<Movie | null>(null);
  const [state, setState] = useState<"loading" | "ready" | "unavailable">("loading");
  const [episode, setEpisode] = useState<EpisodeContext | null>(null);
  const [saved, setSaved] = useState(false);
  const [saving, setSaving] = useState(false);
  const [libraryError, setLibraryError] = useState("");
  const [autoplay, setAutoplay] = useState(true);
  const [autoplayRequested, setAutoplayRequested] = useState(false);
  const [countdown, setCountdown] = useState<number | null>(null);
  const account = useAccount();
  const hydrated = useProfileSelection((selection) => selection.hydrated);
  const owner = useProfileSelection((selection) => selection.accountId);
  const storedProfile = useProfileSelection((selection) => selection.profileId);
  const profileId = owner === account.data?.id ? storedProfile : null;

  useEffect(() => {
    try { setAutoplay(window.localStorage.getItem("cinevora:autoplay-next") !== "off"); } catch { /* optional storage */ }
  }, []);

  useEffect(() => {
    setCountdown(null);
    setAutoplayRequested(new URLSearchParams(window.location.search).get("autoplay") === "1");
  }, [id]);

  useEffect(() => {
    if (countdown === null || !episode?.next_movie_id) return;
    if (countdown === 0) { window.location.assign(`/watch/${episode.next_movie_id}?autoplay=1`); return; }
    const timer = window.setTimeout(() => setCountdown((value) => value === null ? null : value - 1), 1000);
    return () => window.clearTimeout(timer);
  }, [countdown, episode]);

  useEffect(() => {
    if (account.isLoading || !hydrated) return;
    const controller = new AbortController();
    const profile = profileId ? `?profile_id=${encodeURIComponent(profileId)}` : "";
    fetch(`${api}/api/v1/movies/${encodeURIComponent(id)}${profile}`, { signal: controller.signal, credentials: "include" })
      .then((response) => { if (!response.ok) throw new Error("Movie unavailable"); return response.json() as Promise<Movie>; })
      .then(async (data) => {
        setMovie(data); setState("ready");
        if (data.kind === "episode") {
          try {
            const response = await fetch(`${api}/api/v1/episodes/by-movie/${encodeURIComponent(id)}${profile}`, { signal: controller.signal, credentials: "include" });
            if (response.ok) setEpisode(await response.json() as EpisodeContext);
          } catch (error) { if (error instanceof Error && error.name !== "AbortError") setEpisode(null); }
        } else setEpisode(null);
      })
      .catch((error: unknown) => { if (error instanceof Error && error.name === "AbortError") return; setState("unavailable"); });
    return () => controller.abort();
  }, [id, account.isLoading, hydrated, profileId]);

  useEffect(() => {
    if (!movie || !profileId) { setSaved(false); return; }
    let active = true;
    void accountRequest<WatchlistState>(`/profiles/${encodeURIComponent(profileId)}/watchlist/${encodeURIComponent(movie.id)}`)
      .then((value) => { if (active) setSaved(value.saved); })
      .catch(() => { if (active) setSaved(false); });
    return () => { active = false; };
  }, [movie, profileId]);

  async function toggleWatchlist() {
    if (!movie || !profileId) return;
    setSaving(true); setLibraryError("");
    try {
      const result = await accountRequest<WatchlistState>(
        `/profiles/${encodeURIComponent(profileId)}/watchlist/${encodeURIComponent(movie.id)}`,
        jsonRequest(saved ? "DELETE" : "PUT"),
      );
      setSaved(result.saved);
    } catch {
      setLibraryError("Your list could not be updated. Check your profile access and try again.");
    } finally { setSaving(false); }
  }

  return <main className="watch-page">
    <header className="watch-header"><a href={episode ? `/series/${episode.series_id}` : "/#catalog"}><ArrowLeft size={17} /> {episode ? episode.series_title : "Back to the collection"}</a><a className="brand" href="/"><span className="brand-mark"><Clapperboard size={16} /></span>CINEVORA</a></header>
    <section className="watch-content">
      {state === "loading" && <p className="watch-message">Checking the verified source…</p>}
      {state === "unavailable" && <div className="watch-message"><h1>This film isn’t available.</h1><p>It may have been removed from the verified collection.</p></div>}
      {state === "ready" && movie && <><VideoPlayer movieId={movie.id} title={movie.title} profileId={profileId} catalogSubtitles autoPlay={autoplayRequested && autoplay} onComplete={() => { if (autoplay && episode?.next_movie_id) setCountdown(8); }} src={movie.playback_url.startsWith("/") ? `${api}${movie.playback_url}` : movie.playback_url} /><p className="movie-meta">{episode ? `${episode.series_title} · Season ${episode.season_number} · Episode ${episode.number}` : `${movie.release_year ?? "Independent"} · ${movie.genres.join(" / ")}`}</p><h1>{movie.title}</h1>
        {profileId && <StartParty movieId={movie.id} profileId={profileId} />}
        <div className="watch-library"><button type="button" className="library-action" onClick={() => profileId ? void toggleWatchlist() : window.location.assign("/account")} disabled={saving}>{profileId ? (saving ? "Saving…" : saved ? "Remove from My List" : "Add to My List") : "Choose a profile to save"}</button><a href="/my-list">My List</a><a href="/history">Watch history</a></div>
        {libraryError && <p className="library-error" role="alert">{libraryError}</p>}
        <p className="watch-description">{movie.description}</p>
        {movie.duration_seconds && <p className="watch-description">Runtime · {Math.floor(movie.duration_seconds / 60)} minutes{movie.language_code ? ` · ${movie.language_code}` : ""}{movie.content_rating ? ` · ${movie.content_rating}` : ""}</p>}
        {movie.cast.length > 0 && <p className="watch-description">Cast · {movie.cast.join(", ")}</p>}{movie.directors.length > 0 && <p className="watch-description">Director · {movie.directors.join(", ")}</p>}
        {episode && <nav className="episode-navigation" aria-label="Episode navigation">{episode.previous_movie_id && <a href={`/watch/${episode.previous_movie_id}`}>← Previous episode</a>}{episode.next_movie_id && <a href={`/watch/${episode.next_movie_id}`}>Next episode →</a>}</nav>}
        {episode?.next_movie_id && <label className="watch-autoplay"><input type="checkbox" checked={autoplay} onChange={(event) => {
          const enabled = event.target.checked; setAutoplay(enabled); if (!enabled) setCountdown(null);
          try { window.localStorage.setItem("cinevora:autoplay-next", enabled ? "on" : "off"); } catch { /* optional storage */ }
        }} /> Autoplay next episode</label>}
        {countdown !== null && episode?.next_movie_id && <div className="watch-library" role="status"><span>Next episode in {countdown}s</span>
          <button className="library-action" type="button" onClick={() => setCountdown(null)}>Cancel autoplay</button></div>}
        <p className="watch-description">{movie.attribution} · <a href={movie.license_url}>{movie.license_type}</a> · <a href={movie.source_url}>Source and credits</a></p></>}
      {state === "ready" && movie && <><RatingControl key={`${movie.id}:${profileId}`} movieId={movie.id} /><SimilarTitles movieId={movie.id} /></>}
    </section>
  </main>;
}
