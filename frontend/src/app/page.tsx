"use client";

import { useEffect, useMemo, useState } from "react";
import { ArrowDown, Clapperboard, Search, ShieldCheck, Sparkles } from "lucide-react";

type Movie = { id: string; title: string; description: string; release_year?: number; genres: string[]; poster_url?: string; playback_url: string };
const api = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

export default function Home() {
  const [movies, setMovies] = useState<Movie[]>([]);
  const [query, setQuery] = useState("");
  const [status, setStatus] = useState<"loading" | "ready" | "offline">("loading");

  useEffect(() => {
    const controller = new AbortController();
    fetch(`${api}/api/v1/movies`, { signal: controller.signal })
      .then((response) => { if (!response.ok) throw new Error("Catalog unavailable"); return response.json() as Promise<Movie[]>; })
      .then((data) => { setMovies(data); setStatus("ready"); })
      .catch((error: unknown) => { if (error instanceof Error && error.name === "AbortError") return; setStatus("offline"); });
    return () => controller.abort();
  }, []);

  const filtered = useMemo(() => movies.filter((movie) => `${movie.title} ${movie.description} ${movie.genres.join(" ")}`.toLowerCase().includes(query.toLowerCase())), [movies, query]);

  return <main>
    <nav className="nav"><a className="brand" href="#home"><span className="brand-mark"><Clapperboard size={17} /></span>CINEVORA</a><div className="nav-links"><a href="#catalog">Discover</a><a href="#about">Our promise</a></div><a className="nav-cta" href="#catalog">Browse films <ArrowDown size={15} /></a></nav>
    <section className="hero" id="home"><div className="hero-glow" /><div className="hero-copy"><div className="eyebrow"><Sparkles size={14} /> A different kind of cinema</div><h1>Stories worth<br /><em>staying for.</em></h1><p className="hero-text">Independent films, shared freely by the people who made them. Always free to watch. Always clear about where they come from.</p><a className="primary-button" href="#catalog">Explore the collection <ArrowDown size={16} /></a><div className="hero-proof"><span className="proof-icon"><ShieldCheck size={16} /></span><span>Every film reviewed for rights<br /><b>before it reaches your screen</b></span></div></div><div className="hero-art" aria-hidden="true"><div className="orbit orbit-one" /><div className="orbit orbit-two" /><div className="film-frame"><div className="film-sun" /><div className="film-hill hill-back" /><div className="film-hill hill-front" /><div className="film-caption">INDEPENDENT STORIES<br /><span>SHARED WITH CARE</span></div></div><div className="art-label label-top">CINEMA, OPENED UP</div><div className="art-label label-bottom">01 — ALWAYS FREE</div></div><div className="hero-index">01 <span>—</span> A NEW WAY TO WATCH</div></section>
    <section className="catalog" id="catalog"><div className="section-heading"><div><div className="eyebrow muted">THE COLLECTION</div><h2>Find your next <em>favourite.</em></h2></div><label className="search"><Search size={17} /><input aria-label="Search films" placeholder="Search the collection" value={query} onChange={(event) => setQuery(event.target.value)} /></label></div>
      {status === "loading" && <div className="notice">Opening the collection…</div>}
      {status === "offline" && <div className="notice"><b>The collection is taking a moment.</b><span>Catalog service is unavailable. Please try again shortly.</span></div>}
      {status === "ready" && filtered.length === 0 && <div className="empty"><div className="empty-icon"><Clapperboard size={24} /></div><h3>{query ? "No matching stories yet." : "The opening credits are rolling."}</h3><p>{query ? "Try another title or clear your search." : "We’re reviewing the first films now. Only titles with confirmed distribution rights and tested playback will appear here."}</p><div className="empty-rule"><span>{movies.length}</span> {movies.length === 1 ? "film" : "films"} cleared for viewing <i /></div></div>}
      {filtered.length > 0 && <div className="movie-grid">{filtered.map((movie) => <article className="movie-card" key={movie.id}><img src={movie.poster_url ?? "/poster-fallback.svg"} alt="" /><div><p className="movie-meta">{movie.release_year ?? "Independent"} · {movie.genres.join(" / ")}</p><h3>{movie.title}</h3><p>{movie.description}</p><a href={`/watch/${movie.id}`}>Watch film <span>↗</span></a></div></article>)}</div>}
    </section>
    <section className="promise" id="about"><div className="promise-no">01 / THE PROMISE</div><div><h2>Free to watch<br />should mean <em>free to trust.</em></h2><p>We don’t scrape. We don’t guess. Before a film is available, we confirm who made it, what license allows us to share it, and that the video actually plays.</p></div><div className="promise-seal"><ShieldCheck size={25} /><span>RIGHTS<br />FIRST</span></div></section>
    <footer><a className="brand" href="#home"><span className="brand-mark"><Clapperboard size={15} /></span>CINEVORA</a><span>Unlimited Entertainment. Zero Subscriptions.</span><span>Made with care · 2026</span></footer>
  </main>;
}
