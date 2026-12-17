# Administration

Create an administrator using the interactive command in the README. Sign in and open `/admin` from the account link. All API operations enforce permissions on the server; mutations also require a trusted browser origin.

The overview counts actual users, published titles, verification states, viewing records and queued jobs. Recorded position seconds are the sum of saved positions, not a measurement of total watch time. User suspension revokes sessions. Only an account with role management permission may change roles or manage privileged accounts; operators cannot change their own administrative access.

The catalog view edits metadata, records rights reviews with the operator identity and notes, disables sources, and queues checks. The Blender importer accepts only individually curated official videos and imports them for review. Importing or recording a rights review alone never publishes a title. Local asset ingestion and independent browser playback evidence are described in [local media](local-media.md).

The worker checks due verified sources and retries failures with backoff. Remote checks require explicit permission for a temporary copy and an allowlisted host. A failed check removes the title from the public catalog. The jobs view shows failures and attempts; a successful retry does not automatically republish the title. Review the source and its browser evidence before restoring publication.

Platform settings control the home brand, featured titles and maintenance mode. Maintenance blocks catalog and media access while keeping sign-in and the administration portal available. Changes and source checks are recorded in the audit log.
