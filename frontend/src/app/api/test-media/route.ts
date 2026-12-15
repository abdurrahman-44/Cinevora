import { readFile, stat } from "node:fs/promises";
import { join } from "node:path";

export const runtime = "nodejs";

export async function GET(request: Request) {
  if (process.env.NODE_ENV !== "development") return new Response(null, { status: 404 });

  const fixturePath = join(process.cwd(), "tests", "fixtures", "playback-smoke.mp4");
  const fileInfo = await stat(fixturePath);
  const range = request.headers.get("range");
  const match = range?.match(/^bytes=(\d*)-(\d*)$/);
  if (range && !match) return new Response(null, { status: 416, headers: { "Content-Range": `bytes */${fileInfo.size}` } });

  const suffixLength = match && !match[1] ? Number(match[2]) : null;
  const start = match ? (match[1] ? Number(match[1]) : Math.max(fileInfo.size - (suffixLength ?? 0), 0)) : 0;
  const requestedEnd = match && match[1] && match[2] ? Number(match[2]) : fileInfo.size - 1;
  if (
    start >= fileInfo.size
    || !Number.isSafeInteger(start)
    || !Number.isSafeInteger(requestedEnd)
    || (suffixLength !== null && (!Number.isSafeInteger(suffixLength) || suffixLength <= 0))
    || requestedEnd < start
  ) {
    return new Response(null, { status: 416, headers: { "Content-Range": `bytes */${fileInfo.size}` } });
  }
  const end = Math.min(requestedEnd, fileInfo.size - 1);
  const content = await readFile(fixturePath);
  const headers = new Headers({
    "Accept-Ranges": "bytes",
    "Cache-Control": "no-store",
    "Content-Type": "video/mp4",
    "Content-Length": String(end - start + 1),
  });
  if (match) headers.set("Content-Range", `bytes ${start}-${end}/${fileInfo.size}`);
  return new Response(content.subarray(start, end + 1), { status: match ? 206 : 200, headers });
}
