# External media verification report

Updated: 2026-12-15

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
| Cinevora app playback and progress persistence | Not run | The candidate is not in the app database and the Cinevora playback/progress path is not implemented. |
| Evidence persistence in Cinevora | Not run for this candidate | Internal services and tables now record rights, technical, and browser checks, but the candidate has not been imported or recorded. There is no authenticated operator workflow yet. |
| Rights approval recorded in app | Not run | Rights evidence is documented above, but no reviewer approval is stored. |

## Decision

Keep this source unpublished. The source passed the one-byte range and FFprobe checks, and initial browser playback advanced. However, a seek to a distant point did not resume in the browser session, no rights approval or verification record is stored in Cinevora, and playback through the Cinevora application has not been tested. Internal evidence-recording services are now available, but this candidate has not been imported or reviewed. The seek result may reflect the source or this browser session; it is not treated as a passed check.
