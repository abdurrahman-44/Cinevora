# External media verification report

Updated: 2026-12-15

## Published local source: Big Buck Bunny

- [Official Blender video](https://video.blender.org/videos/watch/6402b77c-b61f-4a06-96ca-c8420a2becf4), 240p MP4; [project license](https://peach.blender.org/about/), [CC BY 3.0](https://creativecommons.org/licenses/by/3.0/). Attribution: © copyright 2008, Blender Foundation / www.bigbuckbunny.org.
- The official release's complete credit scroll and license notice were inspected in the downloaded copy. The locally stored asset has SHA-256 `1205ef87258e5f324d2c089a8b1d9287111bf9441810e750fbb2eedcca53d25a`; the file is excluded from Git.
- Pinned HTTPS range retrieval and FFprobe passed: 52,991,998 bytes, H.264/AAC, 426×240, 634.667 seconds. The database records the original URL and checksum.
- [Browser evidence](verification/big-buck-bunny-240-browser.json) records Edge/Chromium decoding, playback, a middle seek, pause/resume, and a seek near the end through the Cinevora review player. The public catalog and watch page also passed with review access disabled, including a byte-range response and a 70% seek.
- Published in the local SQLite database only. A fresh deployment needs its own media and database provisioning and current review. Remote 480p playback stalled on seek, and remote 240p playback stalled near the end in one run; the local copy avoids those delivery failures.

## Separate Wikimedia Commons candidate

## Candidate

- Title/file: Big Buck Bunny alt.webm
- Source page: [Wikimedia Commons file page](https://commons.wikimedia.org/wiki/File:Big_Buck_Bunny_alt.webm)
- Rights reference: [Blender Foundation project page](https://peach.blender.org/about/) identifies the Peach film as CC BY 3.0; the Commons file page records Blender Foundation as author and CC BY 3.0.
- Playback endpoint: Wikimedia Commons `upload.wikimedia.org` WebM file. It has not been stored in the Cinevora catalog database.
- Publication state: **Not imported; not published; not eligible to watch.**

## Checks actually run

| Check | Result | Evidence |
| --- | --- | --- |
| Commons metadata API | Passed | Returned title, 2008 date, license `CC BY 3.0`, license URL, Blender Foundation holder/attribution, and direct HTTPS file URL. |
| HTTP byte range | Passed | One-byte request returned `206 Partial Content`, `Content-Type: video/webm`, `Accept-Ranges: bytes`, and `Content-Range: bytes 0-0/93192761`. |
| Pinned transport and FFprobe CLI | Passed for technical source checks | `backend/scripts/verify_commons_source.py --allow-temporary-copy` pinned HTTPS requests to a public DNS answer, rejected redirects, downloaded 93,192,761 bytes to a bounded temporary file, ran FFprobe 9.1 locally with network protocols disabled, then removed the file. FFprobe reported VP9 video, Opus audio, 1280×720, and 596.501 seconds. |
| Browser metadata and frame decode | Passed for initial playback | In-app browser reported 596.501 seconds, 1280×720, `readyState=4`; a decoded film frame was visible. Playback time advanced from about 40.8 to 62.6 seconds. |
| Pause and resume | Passed initially | Pause set `paused=true`; playback resumed with `paused=false`. |
| Seek to about 4:58 | **Incomplete / failed to resume** | The playhead moved to 298.25 seconds and the browser reported the full 0–596.501 second seekable range. After 8 seconds it remained at 298.25 with `readyState=1`, buffered data still only 0–102.709 seconds, and a visible loading spinner. No media error was reported. |
| Cinevora app playback and progress persistence | Not run for this candidate | The candidate is not in the app database. The local synthetic player test below does not establish playback for this source. |
| Evidence persistence in Cinevora | Not run for this candidate | Internal services and tables now record rights, technical, and browser checks, but the candidate has not been imported or recorded. There is no authenticated operator workflow yet. |
| Rights approval recorded in app | Not run | Rights evidence is documented above, but no reviewer approval is stored. |

## Decision

Keep this source unpublished. The source passed the one-byte range and FFprobe checks, and initial browser playback advanced. However, a seek to a distant point did not resume in the browser session, no rights approval or verification record is stored in Cinevora, and playback through the Cinevora application has not been tested. Internal evidence-recording services are now available, but this candidate has not been imported or reviewed. The seek result may reflect the source or this browser session; it is not treated as a passed check.

## Local player smoke test (separate from catalog media)

The test fixture is generated synthetic footage and is not a movie source or catalog record. The development-only `/playback-test` page serves it through `/api/test-media`; that API route returns 404 when `NODE_ENV` is production.

| Check | Result | Evidence |
| --- | --- | --- |
| Fixture file | Passed | FFprobe: H.264 video, AAC audio, 320×180, 20.000 seconds; file size 509,551 bytes. |
| Development route and byte range | Passed | `/playback-test` returned HTTP 200. The range-enabled endpoint returned HTTP 206 and `video/mp4`; the E2E suite checks a one-byte range on the final fixture. The production server returned 404 for both test routes. |
| Browser metadata and decoded frame | Passed | Playwright/Edge observed duration 20 seconds, 320×180, no media error, and non-black decoded canvas pixels. |
| Playback, pause, and resume | Passed | Playback time advanced; pause set `paused=true`; play resumed and advanced time again. The E2E test also saved a browser-local checkpoint, reloaded, displayed Resume, and restored the saved time. |
| Seeking and controls | Passed | Accessible seek slider reached 19.75 seconds and returned to 0; forward/rewind changed position by 10 seconds; playback speed changed to 1.5×. |
| Playwright suite | Passed | `npm run test:e2e`: **2 passed** on 2026-12-15. |
| App playback of the Commons candidate / DB progress sync | Not run | This candidate remains unapproved. Progress currently stays in browser local storage and does not sync across devices. |

## Synthetic HLS playback

The development-only HLS fixture uses locally generated video, sine-wave audio, and a WebVTT cue. Playwright confirmed playback, a change between 90p and 180p, loading the second audio rendition, and a decoded subtitle cue. The complete browser suite passed **3 tests**. The production build returned 404 for the HLS test page and endpoint.

The backend verifier checks every referenced resource of supported finite, unencrypted HLS playlists using allowlisted pinned HTTPS. It probes local samples of video and audio renditions and checks WebVTT headers. It rejects live streams, encryption, byte ranges, unknown tags, and redirects. It limits playlists, segments, sample sizes, and elapsed time. The backend suite passed **33 tests**, including FFprobe on local synthetic samples and migration checks. No external HLS source has been verified.

To inspect a licensed source, configure `MEDIA_ALLOWED_HOSTS` and `FFPROBE_PATH`, then run `uv run --project backend python backend/scripts/verify_hls_source.py <https-url> --allow-temporary-copy` from the repository root. The command does not import or publish media. Only permit temporary samples when the license allows them.
