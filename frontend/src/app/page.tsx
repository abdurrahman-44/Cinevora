"use client";

import { useEffect, useMemo, useState } from "react";
import { ArrowDown, ArrowUpRight, Clapperboard, Play, Search, ShieldCheck } from "lucide-react";
import { AccountLink } from "@/components/AccountLink";
import styles from "./home.module.css";
import { SeriesRail } from "@/components/SeriesRail";
import { useAccount } from "@/components/AppProviders";
import { useProfileSelection } from "@/lib/account";
import { DiscoveryRails } from "@/components/DiscoveryFeatures";
import { posterSrc } from "@/lib/artwork";
import { useQuery } from "@tanstack/react-query";

type Movie = {
  id: string; title: string; description: string; release_year: number | null; genres: string[];
  poster_url: string | null; license_type: string; license_url: string; attribution: string;
};

const api = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

function Brand() {
  return <span className={styles.brand}><img className={styles.mark} src="/cinevora-mark.svg" alt="" />CINEVORA</span>;
}

function FeaturedFilm({ movie }: { movie?: Movie }) {
  return <section className={styles.hero} aria-labelledby="hero-title">
    <div className={styles.heroCopy}>
      <p className={styles.eyebrow}><span className={styles.dot} /> {movie ? "Featured open film" : "A different kind of cinema"}</p>
      <h1 id="hero-title">{movie ? movie.title : <>Stories worth<br /><em>staying for.</em></>}</h1>
      <p className={styles.lead}>{movie?.description || "Independent stories, shared freely by the people who made them. Always free to watch. Always clear about their source."}</p>
      <div className={styles.actions}>
        {movie ? <a className={styles.primary} href={`/watch/${movie.id}`}><Play size={16} fill="currentColor" /> Watch film</a>
          : <a className={styles.primary} href="#catalog">Explore collection <ArrowDown size={16} /></a>}
        <a className={styles.secondary} href="#catalog">Browse collection <ArrowDown size={15} /></a>
      </div>
      <p className={styles.proof}><ShieldCheck size={17} /> {movie ? `${movie.release_year ?? "Open film"} · ${movie.license_type} · Playback verified` : "Rights and playback reviewed before publication"}</p>
    </div>
    <div className={styles.heroVisual}>
      <div className={styles.orbit} aria-hidden="true" />
      <div className={styles.frame}>
        {movie?.poster_url ? <img src={posterSrc(movie.poster_url)} alt="" className={styles.heroImage} /> : <div className={styles.abstractArt}><i /><b /></div>}
        <div className={styles.frameCaption}><span>CINEVORA / FILM INDEX</span><span>{movie ? "FEATURE 01" : "OPEN CINEMA"}</span></div>
      </div>
      <span className={styles.visualLabel}>{movie?.poster_url ? <>Film still · {movie.attribution} · <a href={movie.license_url}>{movie.license_type}</a></> : "01 / OPEN SCREEN"}</span>
    </div>
  </section>;
}

function FilmCard({ movie }: { movie: Movie }) {
  return <article className={styles.card}>
    <a className={styles.cardImage} href={`/watch/${movie.id}`} aria-label={`Watch ${movie.title}`}>
      <img src={posterSrc(movie.poster_url)} alt="" loading="lazy" />
      <span className={styles.cardPlay}><Play size={17} fill="currentColor" /></span>
    </a>
    <div className={styles.cardBody}>
      <p className={styles.cardMeta}>{movie.release_year ?? "Open film"} · {movie.license_type}</p>
      <h3>{movie.title}</h3>
      <p className={styles.cardDescription}>{movie.description}</p>
      <a className={styles.cardLink} href={`/watch/${movie.id}`}>Watch film <ArrowUpRight size={14} /></a>
      {movie.poster_url && <p className={styles.cardCredit}>{movie.attribution} · <a href={movie.license_url}>{movie.license_type}</a></p>}
    </div>
  </article>;
}

export default function Home() {
  const [movies, setMovies] = useState<Movie[]>([]);
  const [query, setQuery] = useState("");
  const [status, setStatus] = useState<"loading" | "ready" | "offline">("loading");
  const [attempt, setAttempt] = useState(0);
  const account = useAccount();
  const site = useQuery({ queryKey: ["site"], queryFn: async () => {
    const response = await fetch(`${api}/api/v1/site`, { cache: "no-store" });
    if (!response.ok) throw new Error("Site settings unavailable");
    return response.json() as Promise<{ brand_name: string; maintenance: boolean; featured_movie_ids: string[] }>;
  } });
  const selectionHydrated = useProfileSelection((state) => state.hydrated);
  const selectionOwner = useProfileSelection((state) => state.accountId);
  const storedProfile = useProfileSelection((state) => state.profileId);
  const profileId = selectionOwner === account.data?.id ? storedProfile : null;

  useEffect(() => {
    if (account.isLoading || !selectionHydrated) return;
    const controller = new AbortController();
    const query = profileId ? `?profile_id=${encodeURIComponent(profileId)}` : "";
    fetch(`${api}/api/v1/movies${query}`, { signal: controller.signal, credentials: "include" })
      .then((response) => { if (!response.ok) throw new Error("Catalog unavailable"); return response.json() as Promise<Movie[]>; })
      .then((data) => { setMovies(data); setStatus("ready"); })
      .catch((error: unknown) => { if (!(error instanceof Error && error.name === "AbortError")) setStatus("offline"); });
    return () => controller.abort();
  }, [attempt, account.isLoading, selectionHydrated, profileId]);

  const filtered = useMemo(() => {
    const search = query.trim().toLowerCase();
    return movies.filter((movie) => `${movie.title} ${movie.description} ${movie.genres.join(" ")}`.toLowerCase().includes(search));
  }, [movies, query]);

  return <main className={styles.page} id="home">
    <header className={styles.header}>
      <a href="#home" aria-label="Cinevora home">{site.data?.brand_name && site.data.brand_name !== "Cinevora" ? site.data.brand_name : <Brand />}</a>
      <nav className={styles.nav} aria-label="Main navigation"><a href="#catalog">Discover</a><a href="#about">Our promise</a></nav>
      <AccountLink className={styles.browse} />
    </header>
    {site.data?.maintenance && <p role="status">Cinevora is temporarily in maintenance mode.</p>}
    <FeaturedFilm movie={movies.find((movie) => movie.id === site.data?.featured_movie_ids[0]) ?? movies[0]} />
    <DiscoveryRails />
    <section className={styles.catalog} id="catalog" aria-labelledby="catalog-title">
      <div className={styles.sectionHead}>
        <div><p className={styles.eyebrow}>The collection</p><h2 id="catalog-title">Find your next <em>favourite.</em></h2></div>
        <label className={styles.search}><Search size={18} /><input aria-label="Search films" placeholder="Search the collection" value={query} onChange={(event) => setQuery(event.target.value)} /></label>
      </div>
      {status === "loading" && <div className={styles.message} role="status">Opening the collection…</div>}
      {status === "offline" && <div className={styles.message} role="status"><b>The collection is unavailable.</b><button type="button" onClick={() => { setStatus("loading"); setAttempt((value) => value + 1); }}>Try again</button></div>}
      {status === "ready" && filtered.length === 0 && <div className={styles.message}>
        <Clapperboard size={24} /><h3>{query ? "No matching films" : "The opening credits are rolling."}</h3>
        <p>{query ? "Try a different title or clear your search." : "Films appear here after their rights and playback are verified."}</p>
        {query && <button type="button" onClick={() => setQuery("")}>Clear search</button>}
      </div>}
      {status === "ready" && filtered.length > 0 && <div className={styles.grid}>{filtered.map((movie) => <FilmCard key={movie.id} movie={movie} />)}</div>}
    </section>
    <SeriesRail />
    <section className={styles.promise} id="about">
      <p className={styles.eyebrow}>01 / The promise</p>
      <div><h2>Free to watch should mean <em>free to trust.</em></h2><p>Every film is checked for its source, license and playable video before it reaches the collection.</p></div>
      <ShieldCheck className={styles.promiseIcon} size={35} />
    </section>
    <footer className={styles.footer}><Brand /><span>Unlimited Entertainment. Zero Subscriptions.</span><a href="/discover">Search and filters</a><a href="/my-list">My List</a><a href="/history">Watch history</a><a href="/party">Watch parties</a><a href="#home">Back to top ↑</a></footer>
  </main>;
}
