"use client";

import { useEffect, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { accountRequest, api, sessionAccount } from "./account";

export type CaptionTrack = {
  id: string; language_code: string; label: string; source_url: string; license_type: string;
  license_url: string; rights_holder: string; attribution: string;
};

type CaptionSettings = { size: "small" | "normal" | "large"; color: "white" | "yellow" | "cyan"; opacity: number; delay: number };
const defaults: CaptionSettings = { size: "normal", color: "white", opacity: 0.75, delay: 0 };

function parseTime(time: string) {
  const [hour, min, sec] = time.split(":");
  return Number(hour) * 3600 + Number(min) * 60 + Number(sec);
}

function formatTime(seconds: number) {
  const full = Math.max(0, Math.round(seconds * 1000));
  const fraction = full % 1000;
  const time = Math.floor(full / 1000);
  return [Math.floor(time / 3600), Math.floor(time / 60) % 60, time % 60]
    .map((entry) => String(entry).padStart(2, "0")).join(":") + "." + String(fraction).padStart(3, "0");
}

function shiftCaptions(text: string, delay: number) {
  if (!delay) return text;
  const cues = text.trim().split("\n\n").slice(1).flatMap((block) => {
    const [key, ...lines] = block.split("\n");
    const match = /^([\d:.]+) --> ([\d:.]+)$/.exec(key);
    if (!match) return [];
    const start = parseTime(match[1]) + delay;
    const end = parseTime(match[2]) + delay;
    if (end <= 0) return [];
    return [`${formatTime(start)} --> ${formatTime(end)}\n${lines.join("\n")}`];
  });
  return `WEBVTT\n\n${cues.join("\n\n")}\n`;
}

export function useCatalogSubtitles(movieId: string | null, profileId: string | null) {
  const [selected, select] = useState("");
  const [objectUrl, setObjectUrl] = useState<string | null>(null);
  const [settings, setSettings] = useState<CaptionSettings>(defaults);
  const storageKey = `cinevora:captions:${profileId ?? "guest"}`;
  const root = `/movies/${encodeURIComponent(movieId ?? "")}/subtitles`;
  const query = profileId ? `?profile_id=${encodeURIComponent(profileId)}` : "";
  const tracks = useQuery({
    queryKey: ["captions", movieId, profileId], enabled: !!movieId,
    queryFn: async () => {
      const response = await accountRequest<CaptionTrack[]>(`${root}${query}`);
      if (!Array.isArray(response)) throw new Error("Subtitle list is unavailable.");
      return response;
    },
  });
  const track = tracks.data?.find((entry) => entry.id === selected);
  const listing = useQuery({
    queryKey: ["caption-text", movieId, track?.id, profileId], enabled: !!track,
    queryFn: async ({ signal }) => {
      const endpoint = `${api}/api/v1${root}/${track!.id}.vtt${query}`;
      const options = { credentials: "include", cache: "no-store", signal } as const;
      let response = await fetch(endpoint, options);
      if (profileId && response.status === 401 && await sessionAccount()) response = await fetch(endpoint, options);
      if (!response.ok) throw new Error("Subtitle track is unavailable.");
      return response.text();
    },
  });
  useEffect(() => {
    try {
      const data = JSON.parse(window.localStorage.getItem(storageKey) ?? "{}") as Partial<CaptionSettings>;
      setSettings({
        size: data.size && ["small", "normal", "large"].includes(data.size) ? data.size : defaults.size,
        color: data.color && ["white", "yellow", "cyan"].includes(data.color) ? data.color : defaults.color,
        opacity: typeof data.opacity === "number" && data.opacity >= 0 && data.opacity <= 1 ? data.opacity : defaults.opacity,
        delay: typeof data.delay === "number" && Math.abs(data.delay) <= 5 ? data.delay : defaults.delay,
      });
    } catch { setSettings(defaults); }
  }, [storageKey]);
  useEffect(() => {
    if (!listing.data || !track) { setObjectUrl(null); return; }
    const blob = new Blob([shiftCaptions(listing.data, settings.delay)], { type: "text/vtt" });
    const url = URL.createObjectURL(blob);
    setObjectUrl(url);
    return () => URL.revokeObjectURL(url);
  }, [listing.data, track, settings.delay]);
  function update(values: Partial<CaptionSettings>) {
    const next = { ...settings, ...values };
    setSettings(next);
    try { window.localStorage.setItem(storageKey, JSON.stringify(next)); } catch { /* Optional local preferences. */ }
  }
  return { tracks: tracks.data ?? [], track, selected, select, objectUrl, settings, update, error: listing.error };
}
