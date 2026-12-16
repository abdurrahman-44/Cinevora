"use client";

import { useState } from "react";
import { TitleCard, useViewerProfile } from "@/components/DiscoveryCards";
import styles from "@/components/discovery.module.css";
import { accountRequest, jsonRequest } from "@/lib/account";
import type { FinderResult } from "@/lib/discovery";

type Turn = { query: string; result: FinderResult };
const examples = ["Find a relaxing animated movie", "Science fiction under 30 minutes", "Show me a family-friendly movie"];

export default function FinderPage() {
  const { profileId, ready } = useViewerProfile();
  const [query, setQuery] = useState("");
  const [turns, setTurns] = useState<Turn[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  async function submit() {
    const text = query.trim();
    if (!text || busy) return;
    setBusy(true); setError("");
    try {
      const result = await accountRequest<FinderResult>("/discovery/finder", jsonRequest("POST", {
        query: text, context: turns.slice(-3).map((turn) => turn.query), profile_id: profileId,
      }));
      setTurns((previous) => [...previous, { query: text, result }]); setQuery("");
    } catch { setError("The finder could not reach the catalog. Try again or check your profile access."); }
    finally { setBusy(false); }
  }
  return <main className={styles.page}>
    <header className={styles.header}><a href="/">CINEVORA</a><nav><a href="/discover">Search</a> · <a href="/my-list">My List</a></nav></header>
    <section className={styles.content}><p className={styles.kicker}>Conversational discovery</p><h1>Movie finder</h1>
      <p className={styles.intro}>Describe what you want to watch, then refine the request. Results come only from the verified catalog.</p>
      {turns.length === 0 && <div className={styles.examples}>{examples.map((example) => <button className={styles.outline} type="button" key={example} onClick={() => setQuery(example)}>{example}</button>)}</div>}
      <div className={styles.conversation} aria-live="polite">{turns.map((turn, index) => <article className={styles.turn} key={`${index}-${turn.query}`}>
        <p className={styles.question}>{turn.query}</p><p className={styles.message}>{turn.result.message}</p>
        {turn.result.items.length > 0 && <div className={styles.results}>{turn.result.items.map((item) => <TitleCard key={item.id} item={item} />)}</div>}
        <p className={styles.credit}>Search interpretation: {turn.result.mode === "ollama" ? "local model" : "catalog rules"}</p>
      </article>)}</div>
      <form className={styles.query} onSubmit={(event) => { event.preventDefault(); void submit(); }}>
        <input aria-label="Describe a movie" placeholder="Describe a movie or refine your request…" value={query} maxLength={500} onChange={(event) => setQuery(event.target.value)} />
        <button className={styles.action} disabled={!ready || busy || !query.trim()}>{busy ? "Searching…" : "Find movies"}</button>
      </form>
      {turns.length > 0 && <button className={styles.outline} type="button" onClick={() => { setTurns([]); setQuery(""); setError(""); }}>Start over</button>}
      {error && <p role="alert" className={styles.error}>{error}</p>}
    </section>
  </main>;
}
