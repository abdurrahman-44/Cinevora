# Recommendations and movie finder

The homepage shows nonempty discovery collections drawn from verified films. Recently added titles use catalog timestamps; trending and popular titles use recorded profile playback; top rated titles use actual profile ratings. Genre, language, runtime, and license determine the other collections. Continue Watching reads the selected profile’s saved progress.

Personalized ranking uses profile genre and language preferences, completed and partial playback, explicit ratings, shared credits and description terms, and aggregate popularity. Each result includes reasons derived from matching data. Item co-watching contributes only after at least five profiles have playback activity and at least three have watched the same pair. No individual viewer identities are returned. Similar titles use the selected title’s metadata.

The finder converts a conversation into catalog filters. The default rule parser recognizes genres, languages, runtime limits, all ages requests, and unwatched requests. It returns only titles passing the publication and age checks. The surprise picker accepts optional genre, language, runtime, and watched filters.

## Optional local model

Set `OLLAMA_URL` to the trusted Ollama service address and `OLLAMA_MODEL` to an installed model name. Leave `OLLAMA_MODEL` empty to use rules only. Cinevora asks the model for structured filter JSON and validates it; explicit rule matches take precedence. Timeouts, invalid responses, and rate limits fall back to rules. The model receives the finder conversation and never supplies playable titles. Configure network access to the service before enabling it.

The integration follows [Ollama’s structured output API](https://docs.ollama.com/capabilities/structured-outputs) and [generate endpoint](https://docs.ollama.com/api/generate). No model is required for normal operation.

## API

Under `/api/v1/discovery`:

| Method | Path | Purpose |
| --- | --- | --- |
| GET | `/rails` | Nonempty homepage collections |
| GET | `/recommendations?profile_id=...&similar_to=...` | Ranked verified films with reasons |
| GET | `/ratings/{movie_id}?profile_id=...` | Aggregate rating and optional own rating |
| POST | `/finder` | Interpret `query` and up to three prior `context` requests |
| POST | `/surprise` | Select a verified title using optional filters |

Use `PUT` or `DELETE /api/v1/profiles/{profile_id}/ratings/{movie_id}` to set or remove a rating from 1 to 5. Profile requests require ownership and PIN access. Finder and surprise requests require a trusted Origin.
