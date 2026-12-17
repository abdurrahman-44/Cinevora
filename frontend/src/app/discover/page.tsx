"use client";

import { posterSrc } from "@/lib/artwork";

import { type FormEvent, useCallback, useEffect, useMemo, useState } from "react";
import { ArrowUpRight, Clapperboard, Search, SlidersHorizontal } from "lucide-react";
import { AccountLink } from "@/components/AccountLink";
import { useAccount } from "@/components/AppProviders";
import { useProfileSelection } from "@/lib/account";
import styles from "./discover.module.css";

type ContentType = "all" | "film" | "series";
type SortKey = "relevance" | "title" | "year_desc" | "year_asc" | "duration_asc" | "duration_desc";
type Filters = {
  content_type: ContentType;
  genre: string;
  language_code: string;
  year_from: string;
  year_to: string;
  min_runtime: string;
  max_runtime: string;
  sort: SortKey;
};
type SearchItem = {
  id: string; kind: "film" | "series"; title: string; description: string;
  release_year: number | null; genres: string[]; language_code: string | null;
  duration_seconds: number | null; content_rating: string | null; poster_url: string | null;
  license_type: string | null; license_url: string | null; rights_holder: string | null;
  attribution: string | null; cast: string[]; directors: string[];
};
type SearchResponse = { items: SearchItem[]; total: number; offset: number; limit: number };
type Options = {
  genres: string[]; languages: { code: string; name: string }[];
  year_min: number | null; year_max: number | null; runtime_max_minutes: number | null;
};
type Suggestion = { id: string; kind: "film" | "series"; title: string };

const api = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";
const pageSize = 24;
const defaults: Filters = {
  content_type: "all", genre: "", language_code: "", year_from: "", year_to: "",
  min_runtime: "", max_runtime: "", sort: "relevance",
};

function queryString(filters: Filters, query: string, profileId: string | null, offset: number) {
  const params = new URLSearchParams();
  if (query) params.set("q", query);
  params.set("content_type", filters.content_type);
  for (const key of ["genre", "language_code", "year_from", "year_to", "min_runtime", "max_runtime"] as const) {
    const value = filters[key];
    if (value) params.set(key, value);
  }
  params.set("sort", filters.sort);
  params.set("offset", String(offset));
  params.set("limit", String(pageSize));
  if (profileId) params.set("profile_id", profileId);
  return params;
}

function recentStorageKey(accountId: string | undefined, profileId: string | null) {
  return `cinevora.recent-searches.${accountId ?? "guest"}.${profileId ?? "default"}`;
}

export default function DiscoverPage() {
  const account = useAccount();
  const selectionHydrated = useProfileSelection((state) => state.hydrated);
  const selectionOwner = useProfileSelection((state) => state.accountId);
  const storedProfile = useProfileSelection((state) => state.profileId);
  const profileId = selectionOwner === account.data?.id ? storedProfile : null;
  const recentKey = recentStorageKey(account.data?.id, profileId);

  const [query, setQuery] = useState("");
  const [filters, setFilters] = useState<Filters>(defaults);
  const [active, setActive] = useState<{ query: string; filters: Filters } | null>(null);
  const [offset, setOffset] = useState(0);
  const [attempt, setAttempt] = useState(0);
  const [results, setResults] = useState<SearchResponse | null>(null);
  const [options, setOptions] = useState<Options>({
    genres: [], languages: [], year_min: null, year_max: null, runtime_max_minutes: null,
  });
  const [suggestions, setSuggestions] = useState<Suggestion[]>([]);
  const [popular, setPopular] = useState<{ term: string; search_count: number }[]>([]);
  const [recent, setRecent] = useState<string[]>([]);
  const [loading, setLoading] = useState(false);
  const [optionsLoading, setOptionsLoading] = useState(true);
  const [error, setError] = useState(false);

  useEffect(() => {
    const params = new URLSearchParams(window.location.search);
    const initialQuery = params.get("q") ?? "";
    const initialFilters: Filters = {
      content_type: params.get("content_type") === "film" || params.get("content_type") === "series"
        ? params.get("content_type") as ContentType : "all",
      genre: params.get("genre") ?? "",
      language_code: params.get("language_code") ?? "",
      year_from: params.get("year_from") ?? "",
      year_to: params.get("year_to") ?? "",
      min_runtime: params.get("min_runtime") ?? "",
      max_runtime: params.get("max_runtime") ?? "",
      sort: ["title", "year_desc", "year_asc", "duration_asc", "duration_desc"].includes(params.get("sort") ?? "")
        ? params.get("sort") as SortKey : "relevance",
    };
    setQuery(initialQuery);
    setFilters(initialFilters);
    setActive({ query: initialQuery, filters: initialFilters });
  }, []);

  useEffect(() => {
    if (account.isLoading || !selectionHydrated) return;
    let stopped = false;
    setOptionsLoading(true);
    const params = profileId ? `?profile_id=${encodeURIComponent(profileId)}` : "";
    fetch(`${api}/api/v1/search/options${params}`, { credentials: "include" })
      .then((response) => { if (!response.ok) throw new Error("Filter options unavailable"); return response.json() as Promise<Options>; })
      .then((data) => { if (!stopped) setOptions(data); })
      .catch(() => { if (!stopped) setOptions({ genres: [], languages: [], year_min: null, year_max: null, runtime_max_minutes: null }); })
      .finally(() => { if (!stopped) setOptionsLoading(false); });
    return () => { stopped = true; };
  }, [account.isLoading, selectionHydrated, profileId]);

  useEffect(() => {
    if (account.isLoading || !selectionHydrated) return;
    try {
      const saved = JSON.parse(window.localStorage.getItem(recentKey) ?? "[]");
      setRecent(Array.isArray(saved) ? saved.filter((term) => typeof term === "string").slice(0, 8) : []);
    } catch {
      setRecent([]);
    }
  }, [account.isLoading, selectionHydrated, recentKey]);

  useEffect(() => {
    let stopped = false;
    fetch(`${api}/api/v1/search/popular?limit=8`, { credentials: "include" })
      .then((response) => response.ok ? response.json() : [])
      .then((data: { term: string; search_count: number }[]) => { if (!stopped) setPopular(data); })
      .catch(() => { if (!stopped) setPopular([]); });
    return () => { stopped = true; };
  }, []);

  useEffect(() => {
    const value = query.trim();
    if (value.length < 2 || account.isLoading || !selectionHydrated) {
      setSuggestions([]);
      return;
    }
    const controller = new AbortController();
    const timer = window.setTimeout(() => {
      const params = new URLSearchParams({ q: value });
      if (profileId) params.set("profile_id", profileId);
      fetch(`${api}/api/v1/search/suggestions?${params}`, {
        signal: controller.signal, credentials: "include",
      })
        .then((response) => response.ok ? response.json() as Promise<Suggestion[]> : [])
        .then((data) => setSuggestions(data))
        .catch((reason: unknown) => { if (!(reason instanceof Error && reason.name === "AbortError")) setSuggestions([]); });
    }, 250);
    return () => { window.clearTimeout(timer); controller.abort(); };
  }, [query, account.isLoading, selectionHydrated, profileId]);

  useEffect(() => {
    if (!active || account.isLoading || !selectionHydrated) return;
    const controller = new AbortController();
    const params = queryString(active.filters, active.query, profileId, offset);
    setLoading(true);
    setError(false);
    fetch(`${api}/api/v1/search?${params}`, {
      signal: controller.signal, credentials: "include",
    })
      .then((response) => { if (!response.ok) throw new Error("Search unavailable"); return response.json() as Promise<SearchResponse>; })
      .then((data) => { setResults(data); setLoading(false); })
      .catch((reason: unknown) => {
        if (reason instanceof Error && reason.name === "AbortError") return;
        setError(true);
        setLoading(false);
      });
    return () => controller.abort();
  }, [active, offset, attempt, account.isLoading, selectionHydrated, profileId]);

  const writeUrl = useCallback((nextFilters: Filters, nextQuery: string) => {
    const params = queryString(nextFilters, nextQuery, null, 0);
    params.delete("offset");
    params.delete("limit");
    const suffix = params.toString();
    window.history.pushState(null, "", suffix ? `/discover?${suffix}` : "/discover");
  }, []);

  const activate = useCallback((nextQuery: string, nextFilters: Filters) => {
    const value = nextQuery.trim();
    setQuery(value);
    setSuggestions([]);
    setOffset(0);
    setActive({ query: value, filters: nextFilters });
    writeUrl(nextFilters, value);
    if (value) {
      const updated = [value, ...recent.filter((item) => item.toLocaleLowerCase() !== value.toLocaleLowerCase())].slice(0, 8);
      setRecent(updated);
      try { window.localStorage.setItem(recentKey, JSON.stringify(updated)); } catch { /* Recent searches stay optional. */ }
    }
  }, [recent, recentKey, writeUrl]);

  const onSubmit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    activate(query, filters);
  };

  const updateFilter = <K extends keyof Filters>(key: K, value: Filters[K]) => {
    setFilters((current) => ({ ...current, [key]: value }));
  };

  const pages = useMemo(() => Math.max(1, Math.ceil((results?.total ?? 0) / pageSize)), [results?.total]);
  const currentPage = Math.min(pages, Math.floor(offset / pageSize) + 1);

  return <main className={styles.page}>
    <header className={styles.header}>
      <a className={styles.brand} href="/" aria-label="Cinevora home"><img src="/cinevora-mark.svg" alt="" />CINEVORA</a>
      <nav aria-label="Main navigation"><a href="/">Home</a><a href="/#catalog">Collection</a></nav>
      <AccountLink className={styles.account} />
    </header>
    <section className={styles.intro}>
      <p className={styles.eyebrow}>Search and discovery / 02</p>
      <h1>Find a story <em>worth your time.</em></h1>
      <p>Search verified films and series by title, people, genre, language, year, and runtime.</p>
    </section>
    <section className={styles.searchSection} aria-label="Catalog search">
      <form onSubmit={onSubmit} role="search">
        <div className={styles.searchBox}>
          <Search size={20} aria-hidden="true" />
          <input aria-label="Search titles, cast, directors, and keywords" value={query}
            onChange={(event) => setQuery(event.target.value)} placeholder="A title, a filmmaker, a feeling…" />
          {query && <button type="button" onClick={() => { setQuery(""); setSuggestions([]); }}>Clear</button>}
          <button type="submit" className={styles.searchButton}>Search</button>
        </div>
        {suggestions.length > 0 && <ul className={styles.suggestions} role="listbox" aria-label="Search suggestions">
          {suggestions.map((item) => <li key={`${item.kind}-${item.id}`}>
            <button type="button" role="option" onClick={() => activate(item.title, filters)}>
              <span>{item.title}</span><small>{item.kind}</small>
            </button>
          </li>)}
        </ul>}
      </form>
      {(recent.length > 0 || popular.length > 0) && <div className={styles.discoveryTerms}>
        {recent.length > 0 && <div><span>Recent in this profile</span>{recent.map((term) => <button key={term} onClick={() => activate(term, filters)}>{term}</button>)}</div>}
        {popular.length > 0 && <div><span>Popular searches</span>{popular.map(({ term }) => <button key={term} onClick={() => activate(term, filters)}>{term}</button>)}</div>}
      </div>}
    </section>
    <section className={styles.resultsSection} aria-labelledby="filters-title">
      <form className={styles.filters} onSubmit={onSubmit}>
        <div className={styles.filterHeading}><SlidersHorizontal size={19} /><h2 id="filters-title">Refine your search</h2></div>
        <div className={styles.filterGrid}>
          <label>Content type<select aria-label="Content type" value={filters.content_type} onChange={(event) => updateFilter("content_type", event.target.value as ContentType)}>
            <option value="all">Films and series</option><option value="film">Films</option><option value="series">Series</option>
          </select></label>
          <label>Genre<select aria-label="Genre" value={filters.genre} onChange={(event) => updateFilter("genre", event.target.value)}>
            <option value="">Any genre</option>{options.genres.map((genre) => <option key={genre} value={genre}>{genre}</option>)}
          </select></label>
          <label>Language<select aria-label="Language" value={filters.language_code} onChange={(event) => updateFilter("language_code", event.target.value)}>
            <option value="">Any language</option>{options.languages.map((language) => <option key={language.code} value={language.code}>{language.name}</option>)}
          </select></label>
          <label>Sort by<select aria-label="Sort by" value={filters.sort} onChange={(event) => updateFilter("sort", event.target.value as SortKey)}>
            <option value="relevance">Best match</option><option value="title">Title A to Z</option>
            <option value="year_desc">Newest year</option><option value="year_asc">Oldest year</option>
            <option value="duration_asc">Shortest runtime</option><option value="duration_desc">Longest runtime</option>
          </select></label>
          <label>From year<input aria-label="From year" inputMode="numeric" type="number" min={1880} max={2200} value={filters.year_from} onChange={(event) => updateFilter("year_from", event.target.value)} /></label>
          <label>To year<input aria-label="To year" inputMode="numeric" type="number" min={1880} max={2200} value={filters.year_to} onChange={(event) => updateFilter("year_to", event.target.value)} /></label>
          <label>Minimum minutes<input aria-label="Minimum runtime in minutes" type="number" min={0} max={1000} value={filters.min_runtime} onChange={(event) => updateFilter("min_runtime", event.target.value)} /></label>
          <label>Maximum minutes<input aria-label="Maximum runtime in minutes" type="number" min={0} max={1000} value={filters.max_runtime} onChange={(event) => updateFilter("max_runtime", event.target.value)} /></label>
        </div>
        <div className={styles.filterActions}>
          <button type="submit" className={styles.apply}>Apply filters</button>
          <button type="button" className={styles.reset} onClick={() => { setFilters(defaults); activate("", defaults); }}>Reset</button>
          {optionsLoading && <span role="status">Loading available filters…</span>}
        </div>
      </form>
      <div className={styles.resultHeading}>
        <div><p className={styles.eyebrow}>Verified collection</p><h2>{active?.query ? `Results for “${active.query}”` : "Explore the collection"}</h2></div>
        {!loading && results && <p aria-live="polite">{results.total} {results.total === 1 ? "title" : "titles"}</p>}
      </div>
      {loading && <div className={styles.message} role="status">Searching the verified collection…</div>}
      {error && !loading && <div className={styles.message} role="alert"><b>The catalog could not be reached.</b><button onClick={() => setAttempt((value) => value + 1)}>Try again</button></div>}
      {!loading && !error && results?.items.length === 0 && <div className={styles.message}>
        <Clapperboard size={26} /><h3>No matching titles</h3><p>Try another search or broaden one of the filters.</p>
      </div>}
      {!loading && !error && results && results.items.length > 0 && <>
        <div className={styles.grid}>
          {results.items.map((item) => <article className={styles.card} key={`${item.kind}-${item.id}`}>
            <a className={styles.image} href={item.kind === "series" ? `/series/${item.id}` : `/watch/${item.id}`} aria-label={`${item.kind === "series" ? "View series" : "Watch film"}: ${item.title}`}>
              {item.poster_url ? <img src={posterSrc(item.poster_url)} alt="" loading="lazy" /> : <span className={styles.posterFallback}>{item.kind === "series" ? "SERIES" : "CINEVORA"}</span>}
            </a>
            <div className={styles.cardBody}>
              <p className={styles.meta}>{item.kind} {item.release_year ? `· ${item.release_year}` : ""}{item.duration_seconds ? ` · ${Math.round(item.duration_seconds / 60)} min` : ""}</p>
              <h3>{item.title}</h3><p className={styles.description}>{item.description}</p>
              <p className={styles.taxonomy}>{item.genres.join(" · ")}{item.language_code ? ` · ${item.language_code.toUpperCase()}` : ""}</p>
              {item.kind === "film" && item.license_type && item.license_url && <p className={styles.credit}>{item.attribution} · <a href={item.license_url}>{item.license_type}</a></p>}
              <a className={styles.cardLink} href={item.kind === "series" ? `/series/${item.id}` : `/watch/${item.id}`}>
                {item.kind === "series" ? "Explore series" : "Watch film"}<ArrowUpRight size={15} />
              </a>
            </div>
          </article>)}
        </div>
        <nav className={styles.pagination} aria-label="Search results pages">
          <button disabled={offset === 0} onClick={() => setOffset(Math.max(0, offset - pageSize))}>Previous</button>
          <span>Page {currentPage} of {pages}</span>
          <button disabled={offset + pageSize >= results.total} onClick={() => setOffset(offset + pageSize)}>Next</button>
        </nav>
      </>}
    </section>
    <footer className={styles.footer}><a href="/">CINEVORA</a><span>Only titles verified for rights and playback appear here.</span><a href="/account">Your account</a></footer>
  </main>;
}
