"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { useParams } from "next/navigation";
import { accountRequest, api, ApiError, jsonRequest, sessionAccount } from "@/lib/account";
import { useViewerProfile } from "@/components/DiscoveryCards";
import { isHlsSource, useHlsPlayback } from "@/components/useHlsPlayback";
import styles from "../party.module.css";

type RoomState = {
  type: "state"; code: string; movie_id: string; title: string; playback_url: string;
  attribution: string; license_url: string; license_type: string; duration: number;
  position: number; playing: boolean; revision: number; member_id: string; host: boolean; muted: boolean;
  members: { id: string; name: string; host: boolean; muted: boolean }[];
  chat: { id: string; name: string; text: string }[];
};
type Command = { type: "play" | "pause" | "leave" | "end" }
  | { type: "seek"; position: number } | { type: "chat"; text: string }
  | { type: "mute" | "unmute" | "kick"; member_id: string };

function socketUrl(code: string) {
  const url = new URL(`${api}/api/v1/parties/${code}/socket`, window.location.href);
  url.protocol = url.protocol === "https:" ? "wss:" : "ws:";
  return url.toString();
}

export default function PartyRoom() {
  const { code } = useParams<{ code: string }>();
  const { profileId, ready } = useViewerProfile();
  const [room, setRoom] = useState<RoomState | null>(null);
  const [joined, setJoined] = useState(false);
  const [status, setStatus] = useState<"checking" | "join" | "connecting" | "connected" | "closed">("checking");
  const [message, setMessage] = useState("");
  const [chat, setChat] = useState("");
  const [busy, setBusy] = useState(false);
  const socket = useRef<WebSocket | null>(null);
  const leaving = useRef(false);
  const validCode = /^[A-Za-z0-9_-]{16}$/.test(code);

  useEffect(() => {
    if (!ready || !profileId || !validCode) return;
    let cancelled = false;
    const controller = new AbortController();
    accountRequest<RoomState>(`/parties/${code}`, { signal: controller.signal }).then((result) => {
      if (!cancelled) { setRoom(result); setJoined(true); }
    }).catch((error: unknown) => {
      if (cancelled) return;
      setStatus("join");
      if (!(error instanceof ApiError) || ![401, 403, 404].includes(error.status)) {
        setMessage(error instanceof Error ? error.message : "Could not open the room.");
      }
    });
    return () => { cancelled = true; controller.abort(); };
  }, [code, profileId, ready, validCode]);

  useEffect(() => {
    if (!joined) return;
    let disposed = false;
    let failures = 0;
    let timer: number | undefined;
    leaving.current = false;
    const connect = async () => {
      if (disposed) return;
      setStatus("connecting");
      try {
        if (!(await sessionAccount())) {
          setStatus("closed"); setMessage("Sign in again to reconnect."); return;
        }
      } catch {
        if (!disposed) schedule();
        return;
      }
      if (disposed) return;
      const connection = new WebSocket(socketUrl(code));
      socket.current = connection;
      connection.onmessage = (event: MessageEvent<string>) => {
        const payload = JSON.parse(event.data) as RoomState | { type: "error"; message: string };
        if (payload.type === "error") { setMessage(payload.message); return; }
        failures = 0;
        setStatus("connected");
        setRoom(payload);
      };
      connection.onclose = (event) => {
        if (disposed) return;
        if (event.code === 1000 || event.code === 4403 || leaving.current) {
          setStatus("closed"); setMessage(event.reason || "You disconnected from the room."); return;
        }
        schedule();
      };
    };
    function schedule() {
      failures += 1;
      if (failures > 5) { setStatus("closed"); setMessage("The room could not reconnect."); }
      else { setStatus("connecting"); timer = window.setTimeout(() => void connect(), Math.min(10_000, failures * 1000)); }
    }
    void connect();
    return () => {
      disposed = true;
      window.clearTimeout(timer);
      socket.current?.close();
      socket.current = null;
    };
  }, [code, joined]);

  async function join() {
    if (!profileId || busy) return;
    setBusy(true); setMessage("");
    try {
      await accountRequest(`/parties/${code}/join`, jsonRequest("POST", { profile_id: profileId }));
      setJoined(true);
    } catch (error) { setMessage(error instanceof Error ? error.message : "Could not join."); }
    finally { setBusy(false); }
  }
  function send(command: Command) {
    if (socket.current?.readyState !== WebSocket.OPEN) return;
    setMessage("");
    if (command.type === "leave" || command.type === "end") leaving.current = true;
    socket.current.send(JSON.stringify(command));
  }
  async function copyInvite() {
    try { await navigator.clipboard.writeText(window.location.href); setMessage("Invite link copied."); }
    catch { setMessage(`Share room code ${code}.`); }
  }
  const connected = status === "connected";
  return <main className={styles.page}>
    <header><a href="/party">← Watch parties</a><h1>{room?.title ?? "Private watch party"}</h1></header>
    {!validCode && <p role="alert">This invite code is invalid.</p>}
    {ready && !profileId && <p><a href="/account">Sign in and select a profile</a> to join.</p>}
    {message && <p role="status">{message}</p>}
    {ready && profileId && validCode && status === "join" &&
      <button disabled={busy} onClick={() => void join()}>Join room</button>}
    {status === "connecting" && <p role="status">Connecting to room…</p>}
    {status === "closed" && <a href="/party">Return to watch parties</a>}
    {room && status !== "closed" && <div className={styles.grid}>
      <section>
        <RoomPlayer room={room} connected={connected} send={send} />
        <p>{room.attribution} · <a href={room.license_url}>{room.license_type}</a></p>
        <div className={styles.buttons}><button onClick={() => void copyInvite()}>Copy invite</button>
          <span>Room code <code>{code}</code></span>
          <button disabled={!connected} onClick={() => send({ type: room.host ? "end" : "leave" })}>
            {room.host ? "End room" : "Leave room"}
          </button>
        </div>
      </section>
      <aside className={styles.aside}>
        <h2>Participants</h2>
        <ul>{room.members.map((member) => <li key={member.id}>
          {member.name}{member.host ? " (host)" : ""}
          {room.host && !member.host && <div className={styles.buttons}>
            <button disabled={!connected} onClick={() => send({ type: member.muted ? "unmute" : "mute", member_id: member.id })}>
              {member.muted ? "Unmute" : "Mute"} {member.name}
            </button>
            <button disabled={!connected} onClick={() => send({ type: "kick", member_id: member.id })}>Remove {member.name}</button>
          </div>}
        </li>)}</ul>
        <h2>Chat</h2>
        <ol className={styles.chat} role="log" aria-label="Room messages">
          {room.chat.map((entry) => <li key={entry.id}><strong>{entry.name}</strong> {entry.text}</li>)}
        </ol>
        <form className={styles.buttons} onSubmit={(event) => {
          event.preventDefault();
          if (connected && chat.trim() && !room.muted) { send({ type: "chat", text: chat }); setChat(""); }
        }}>
          <label>Message<input disabled={room.muted || !connected} value={chat} maxLength={400}
            onChange={(event) => setChat(event.target.value)} /></label>
          <button disabled={!connected || room.muted || !chat.trim()}>Send</button>
        </form>
      </aside>
    </div>}
  </main>;
}

function RoomPlayer({ room, connected, send }: { room: RoomState; connected: boolean; send: (command: Command) => void }) {
  const video = useRef<HTMLVideoElement>(null);
  const [enabled, setEnabled] = useState(false);
  const [muted, setMuted] = useState(true);
  const [error, setError] = useState("");
  const [seek, setSeek] = useState("");
  const src = room.playback_url.startsWith("/") ? `${api}${room.playback_url}` : room.playback_url;
  const onFatal = useCallback(() => setError("This source is unavailable."), []);
  useHlsPlayback(video, src, 0, onFatal);
  const sync = useCallback(() => {
    const media = video.current;
    if (!media || !enabled || media.readyState < HTMLMediaElement.HAVE_METADATA) return;
    if (!connected) { media.pause(); return; }
    if (Math.abs(media.currentTime - room.position) > (room.playing ? 0.9 : 0.25)) media.currentTime = room.position;
    if (room.playing && media.paused) void media.play().catch(() => setEnabled(false));
    if (!room.playing && !media.paused) media.pause();
  }, [connected, enabled, room.playing, room.position]);
  useEffect(sync, [sync]);

  function enablePlayback() {
    const media = video.current;
    if (!media) return;
    if (room.playing) void media.play().then(() => setEnabled(true)).catch(onFatal);
    else setEnabled(true);
  }
  return <>
    <video ref={video} data-testid="party-video" src={isHlsSource(src) ? undefined : src}
      className={styles.video} preload="metadata" playsInline muted={muted} onLoadedMetadata={sync} onError={onFatal} />
    {error && <p role="alert">{error}</p>}
    <div className={styles.buttons}>
      {!enabled && <button disabled={!connected} onClick={enablePlayback}>Enable synchronized playback</button>}
      {enabled && <button onClick={() => setMuted(!muted)}>{muted ? "Unmute my video" : "Mute my video"}</button>}
      {room.host && <button disabled={!connected || !enabled}
        onClick={() => send({ type: room.playing ? "pause" : "play" })}>{room.playing ? "Pause together" : "Play together"}</button>}
      {room.host && <form className={styles.buttons} onSubmit={(event) => {
        event.preventDefault();
        if (seek !== "") send({ type: "seek", position: Number(seek) });
      }}>
        <label>Seek to seconds<input type="number" min={0} max={Math.floor(room.duration)} step="any" required value={seek}
          onChange={(event) => setSeek(event.target.value)} /></label>
        <button disabled={!connected}>Seek together</button>
      </form>}
    </div>
  </>;
}
