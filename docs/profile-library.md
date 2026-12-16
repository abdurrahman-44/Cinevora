# Profile library and playback progress

Each viewer profile has its own My List and playback history. Sign in and select a profile at `/account`, then use a watch or series page to add or remove a film, episode, or series. `/my-list` shows saved titles and `/history` switches between unfinished playback and all activity. History can be removed one title at a time or cleared for the profile. The player can mark a title watched; series pages show episode and season completion.

The player saves authenticated progress to the API at most once every 15 seconds during playback, and flushes on pause, completion, or when the page becomes hidden. The server limits ordinary updates to one per five seconds. A second signed-in device loads the saved position and offers Resume. Guest progress stays in browser storage. Signed-in playback keeps a profile-specific local copy for temporary API failures; a successful API response is authoritative, including when history was cleared.

All library endpoints require an authenticated owner and an unlocked profile. Writes require a trusted Origin. Reads and writes to playable titles use the catalog publication checks and the profile age limit; titles that lose approval or become unavailable disappear from library results. Responses are not cached.

## API

Under `/api/v1/profiles/{profile_id}`:

| Method | Path | Purpose |
| --- | --- | --- |
| GET | `/watchlist?offset=0&limit=24` | Paginated saved titles |
| GET, PUT, DELETE | `/watchlist/{movie_id}` | Inspect, add, or remove a saved title |
| GET, PUT, DELETE | `/series-watchlist/{series_id}` | Inspect, add, or remove a saved series |
| GET | `/series-progress/{series_id}` | Visible episode progress and season completion |
| GET | `/progress?continue_watching=true&offset=0&limit=24` | Paginated progress, optionally unfinished only |
| GET, PUT, DELETE | `/progress/{movie_id}` | Read, save, or remove a title’s progress |
| DELETE | `/progress` | Clear the profile’s history |

Progress writes accept `current_time`, optional `duration`, `completed`, and `flush`. Times are in seconds. A completed item, or one reaching 95% of its duration, is marked complete. `flush` bypasses the ordinary write interval for pause and completion events.
