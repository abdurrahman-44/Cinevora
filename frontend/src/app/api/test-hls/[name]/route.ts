import { readFile } from "node:fs/promises";
import { join } from "node:path";

export const runtime = "nodejs";

export async function GET(_: Request, { params }: { params: Promise<{ name: string }> }) {
  if (process.env.NODE_ENV !== "development") return new Response(null, { status: 404 });
  const { name } = await params;
  if (!/^(?:(?:master|low|high|audio_en|audio_ta|subs)\.m3u8|(?:low|high|audio_en|audio_ta)_(?:init|\d{3})\.m4s|subtitles\.vtt)$/.test(name)) {
    return new Response(null, { status: 404 });
  }
  try {
    const content = await readFile(join(process.cwd(), "tests", "fixtures", "hls", name));
    const type = name.endsWith(".m3u8") ? "application/vnd.apple.mpegurl" : name.endsWith(".vtt") ? "text/vtt" : "video/mp4";
    return new Response(content, { headers: { "Content-Type": type, "Cache-Control": "no-store" } });
  } catch {
    return new Response(null, { status: 404 });
  }
}
