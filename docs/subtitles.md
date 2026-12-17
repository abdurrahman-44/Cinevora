# Subtitles

Cinevora accepts UTF-8 WebVTT and SRT through Creator Studio and the administration portal. Each track keeps its source, license, rights holder, and attribution. Uploads are limited to 300 KB. The server validates cue timing, converts SRT to WebVTT, and stores a checksum for the normalized file.

Creators can add subtitle files to a film draft. Catalog operators can upload tracks and review their source, rights, attribution, text, and timing. The operator must record a decision. Only approved tracks on currently playable films appear in the public player. Withdrawing a film also hides its tracks.

On a supported watch page, choose a language under **Catalog subtitles**. The player exposes text size, color, background opacity, and timing offset. It stores these preferences in the current browser for the selected profile. The native video caption track carries WebVTT through playback and seeking. HLS manifests can also supply their own track choices.

## Load the reviewed English Sintel track

The English SRT is linked by [Blender's official Sintel download page](https://durian.blender.org/download/). The [project sharing terms](https://durian.blender.org/sharing/) cover published project data under CC BY 3.0. Cinevora converts the official file to WebVTT and retains the project's attribution.

```powershell
Invoke-WebRequest -Uri "https://durian.blender.org/wp-content/content/subtitles/sintel_en.srt" -OutFile "media/sintel_en.srt"
uv run --project backend python backend/scripts/import_sintel_captions.py media/sintel_en.srt --reviewer "<operator name>" --rights-reviewed
```

The import verifies the exact SRT SHA-256 and requires the matching reviewed 240p Sintel MP4. The SRT, converted captions, and local database remain outside Git. Automated subtitle translation is currently unavailable.
