"use client";

import { useEffect, useState } from "react";
import { ArrowLeft, Clapperboard } from "lucide-react";
import { useParams } from "next/navigation";

type Movie = { id: string; title: string; description: string; release_year?: number; genres: string[]; playback_url: string };
const api = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

export default function WatchPage() {
  const { id } = useParams<{ id: string }>();
  const [movie, setMovie] = useState<Movie | null>(null);
  const [state, setState] = useState<"loading" | "ready" | "unavailable" | "playback-error">("loading");

  useEffect(() => {
    const controller = new AbortController();
    fetch(`${api}/api/v1/movies/${encodeURIComponent(id)}`, { signal: controller.signal })
      .then((response) => { if (!response.ok) throw new Error("Movie unavailable"); return response.json() as Promise<Movie>; })
      .then((data) => { setMovie(data); setState("ready"); })
      .catch((error: unknown) => { if (error instanceof Error && error.name === "AbortError") return; setState("unavailable"); });
    return () => controller.abort();
  }, [id]);

  return <main className="watch-page">
    <header className="watch-header"><a href="/#catalog"><ArrowLeft size={17} /> Back to the collection</a><a className="brand" href="/"><span className="brand-mark"><Clapperboard size={16} /></span>CINEVORA</a></header>
    <section className="watch-content">
      {state === "loading" && <p className="watch-message">Checking the verified source…</p>}
      {state === "unavailable" && <div className="watch-message"><h1>This film isn’t available.</h1><p>It may have been removed from the verified collection.</p></div>}
      {state === "playback-error" && <div className="watch-message"><h1>Playback couldn’t start.</h1><p>The verified source is currently unavailable. Please try again later.</p><button onClick={() => window.location.reload()}>Retry source</button></div>}
      {state === "ready" && movie && <><video className="video-player" src={movie.playback_url} controls playsInline preload="metadata" onError={() => setState("playback-error")} aria-label={`Play ${movie.title}`} /><p className="movie-meta">{movie.release_year ?? "Independent"} · {movie.genres.join(" / ")}</p><h1>{movie.title}</h1><p className="watch-description">{movie.description}</p></>}
    </section>
  </main>;
}
