const apiUrl = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

export function posterSrc(source: string | null | undefined): string {
  if (!source) return "/poster-fallback.svg";
  return source.startsWith("/api/v1/creators/posters/") ? `${apiUrl}${source}` : source;
}
