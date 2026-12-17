# Creator Studio

Sign in and open `/studio` to submit a creator application. A catalog operator can approve or reject it at `/admin/creators`. Approval grants the creator role to an eligible account. Creators can edit their profiles and drafts, select a language and license, and declare their rights using the official source, license, attribution and evidence references.

Upload a finished MP4 up to 256 MiB. Optional artwork must be a non-interlaced RGB or RGBA PNG up to 1600 × 2400 and 2 MiB, covered by the same rights declaration and attribution. Cinevora validates and strips PNG metadata. Other visitors can access the media and poster only after publication.

Submit the draft for review. The operator checks the declaration, source, rights evidence, and artwork before approving. Approval queues a background FFprobe check. The worker checks the file checksum, duration, streams and codecs. Start the worker with the same database and media configuration as the API.

```powershell
uv run --project backend python -m app.media.worker
```

After processing, an operator can use the protected preview. To record independent browser playback locally, take the SHA-256 digest from the moderation queue and run the review test with the same database and media configuration. Stop any server already occupying the test's ports first.

```powershell
$env:CINEVORA_REVIEW_LOCAL_ASSET = "<asset-sha256>"
Push-Location frontend
npx playwright test --config playwright.external.config.ts blender.spec.ts
Pop-Location
uv run --project backend python backend/scripts/record_creator_playback.py <submission-id> <playback-evidence-path> --reviewer <operator-email>
```

Use an independently generated report from the operator's browser test. The command binds the report to the submitted file, measured duration and dimensions. Publishing is a separate operator action and requires current rights, source and browser playback evidence.

Creators can withdraw titles from the catalog. Deleting a creator account also withdraws its titles. Analytics show saved viewing records and completed records. This workflow accepts finished MP4s. It does not yet create adaptive renditions or provide timed-text upload. Uploads and their database are excluded from Git.
