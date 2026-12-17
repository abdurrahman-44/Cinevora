# Watch parties

Sign in, select a viewer profile, and open a verified film. Select **Start watch party** and share the invite link or code. Other viewers can join from the link or from **Watch parties**. Each signed-in viewer must select a profile that can access the film.

Select **Enable synchronized playback**. Video starts muted so the browser can follow a shared play command. Each participant controls their own mute setting. The host controls playback, seeks, chat muting, participant removal, and room closure. Participants can chat or leave. Reloading restores the room state for a current member.

Each browser streams the film from its published source. The WebSocket exchanges only room state, commands, and chat. The server checks session validity, profile age and PIN access, and publication evidence during the connection. Rooms expire after four hours and support up to 16 active members. Expired records are cleaned up when rooms are created.

The database stores room state across API workers. Connections read the current state about every 1.5 seconds and correct playback drift. Configure a production reverse proxy to forward WebSocket upgrades at `/api/v1/parties/*/socket`. Keep the frontend origin in `ALLOWED_ORIGINS`.

The live Playwright test uses an isolated database snapshot and the verified Big Buck Bunny MP4. It checks synchronized playback and seeking in two browser sessions, plus chat, reconnection, chat muting and room closure.
