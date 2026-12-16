"use client";

import { useEffect, useState } from "react";
import { ArrowUpRight, TvMinimalPlay } from "lucide-react";
import styles from "@/app/home.module.css";
import { useAccount } from "@/components/AppProviders";
import { useProfileSelection } from "@/lib/account";

type Season = { id: string; number: number; title: string; episode_count: number };
type Series = { id: string; title: string; description: string; release_year: number | null; genres: string[]; seasons: Season[] };
const api = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

export function SeriesRail() {
  const [items, setItems] = useState<Series[]>([]);
  const account = useAccount();
  const hydrated = useProfileSelection((state) => state.hydrated);
  const owner = useProfileSelection((state) => state.accountId);
  const selectedId = useProfileSelection((state) => state.profileId);
  const profileId = owner === account.data?.id ? selectedId : null;
  useEffect(() => {
    if (account.isLoading || !hydrated) return;
    const controller = new AbortController();
    const query = profileId ? `?profile_id=${encodeURIComponent(profileId)}` : "";
    fetch(`${api}/api/v1/series${query}`, { signal: controller.signal, credentials: "include" }).then((response) => {
      if (!response.ok) throw new Error("Series unavailable"); return response.json() as Promise<Series[]>;
    }).then(setItems).catch((error: unknown) => {
      if (!(error instanceof Error && error.name === "AbortError")) setItems([]);
    });
    return () => controller.abort();
  }, [account.isLoading, hydrated, profileId]);
  if (!items.length) return null;
  return <section className={styles.series} aria-labelledby="series-title">
    <div className={styles.sectionHead}><div><p className={styles.eyebrow}>Episodic stories</p><h2 id="series-title">Made to <em>unfold.</em></h2></div></div>
    <div className={styles.seriesGrid}>{items.map((series) => <article className={styles.seriesCard} key={series.id}>
      <div className={styles.seriesIcon}><TvMinimalPlay size={26} /></div><p className={styles.cardMeta}>{series.release_year ?? "Open series"} · {series.genres.join(" / ") || "Independent"}</p>
      <h3>{series.title}</h3><p className={styles.cardDescription}>{series.description}</p>
      <a className={styles.cardLink} href={`/series/${series.id}`}>{series.seasons.reduce((sum, season) => sum + season.episode_count, 0)} verified episodes <ArrowUpRight size={14} /></a>
    </article>)}</div>
  </section>;
}
