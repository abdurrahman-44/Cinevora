export type DiscoveryTitle = {
  id: string; title: string; description: string; release_year: number | null;
  genres: string[]; language_code: string | null; duration_seconds: number | null;
  poster_url: string | null; license_type: string; license_url: string; attribution: string;
  reasons: string[];
};

export type FinderIntent = { genres: string[]; language_code: string | null;
  max_runtime_minutes: number | null; family_friendly: boolean; keywords: string[]; exclude_watched: boolean };
export type FinderResult = { items: DiscoveryTitle[]; intent: FinderIntent; mode: "rules" | "ollama"; message: string };
export type DiscoveryRail = { key: string; title: string; items: DiscoveryTitle[] };
export type RatingSummary = { average: number | null; count: number; yours: number | null };
