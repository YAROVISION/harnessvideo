# Video Dubbing and Longform / Audiobooks Reference

## Video Dubbing Pipeline (`start_dub_prep`)

1. **Ingest & Separation:** Call `start_dub_prep(media_path=...)` (path must be inside `OMNIVOICE_MCP_BASE_PATH`). It streams the media file, extracts audio, and optionally separates vocals from background music/SFX using **Demucs**.
2. **Non-blocking Polling:** `start_dub_prep` returns `job_id` and `task_id` immediately. Poll `get_job_status(task_id)` or `list_jobs(status="running")` until `status` is `"done"` or `"failed"`.
3. **Alignment, Diarization & Translation:** `WhisperX` aligns timestamps, diarization assigns speakers, and translation uses the configured LLM provider (including **DeepSeek** `deepseek-flash` / `deepseek-v4-pro` via `DEEPSEEK_API_KEY`).
4. **History:** Call `list_dub_history` to inspect the 30 most recent dubbing jobs.

## Longform & M4B Audiobooks

- Use `generate_speech` with `paragraph_gap_ms` (0–5000) and `trim_engine_silence` for natural chapter pacing.
- Longform projects support chapter markers, content-addressed segment caching, and two-pass ACX loudness mastering in the backend/UI.
- When delivering final audio for video assembly (`ArcReel`, `OpenReel`, or `worker-ffmpeg`), write outputs into `/data/media/working/` or `/data/media/outbox/` using `OMNIVOICE_MCP_OUTPUT_MODE=files`.
