# Blender catalog review

All sources below are full releases from Blender's official video channel. Cinevora imports them as private candidates. Each playable title uses an unaltered local MP4, with technical evidence and independent playback evidence tied to its checksum. The database and media files stay outside Git.

| Published in the local catalog | License | Rights reference |
| --- | --- | --- |
| Big Buck Bunny | CC BY 3.0 | [Project Peach](https://peach.blender.org/about/) |
| Sintel | CC BY 3.0 | [Project Durian](https://durian.blender.org/about/) |
| Tears of Steel | CC BY 3.0 | [Project Mango](https://mango.blender.org/about/) |
| Elephants Dream | CC BY 2.5 | [Project Orange license and credit terms](https://orange.blender.org/blog/creative-commons-license-2/) |
| Cosmos Laundromat: First Cycle | CC BY 4.0 | [Official full release](https://studio.blender.org/projects/cosmos-laundromat/gallery/?asset=1537) and the CC BY 4.0 card at 12:01 in the selected film |
| Spring | CC BY 4.0 | [Blender Studio Spring](https://studio.blender.org/projects/spring/pages/about/) |
| Coffee Run | CC BY 4.0 | [Blender Studio Coffee Run](https://studio.blender.org/projects/coffee-run/pages/licensing/) |
| Wing It! | CC BY 4.0 | [Blender Studio Wing It!](https://studio.blender.org/projects/wing-it/pages/licensing/) |

The older [Gooseberry project page](https://gooseberry.blender.org/license/) lists CC BY 3.0. Cinevora records the CC BY 4.0 notice in the exact Cosmos Laundromat edition it serves.

Charge, Sprite Fright, Caminandes: Gran Dillama, and Caminandes: Llamigos have candidate records only. The specific release terms are still under review. Their video files were not ingested. The separate Commons Big Buck Bunny candidate remains unavailable following its failed seek test.

## Reproduce the review

Use [local media operations](local-media.md) for the environment and database setup. Run `ingest_blender_candidate.py` with the curated video ID and licensed copy flag. Each film's ID, attribution and preferred source rendition are in [the Blender provider](../backend/app/catalog/providers/blender.py).

For multiple ingested sources, set `CINEVORA_REVIEW_ASSETS` to their comma separated SHA-256 digests. Run the browser verification from `frontend`.

```powershell
npx playwright test --config playwright.external.config.ts local-catalog.spec.ts --output ..\media\review-reports
```

The test confirms decoded frames, advancing playback, seeking at two points, and pause and resume. It saves reports and screenshots to the ignored output directory. Review the source terms and preserved credits for each exact release. Record and publish using the commands in [local media operations](local-media.md).
