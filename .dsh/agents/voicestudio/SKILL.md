---
name: yarovision-voice
description: Complete operational skill for controlling YAROVISION voice (TTS, 646-language voice cloning, voice design, video dubbing, ASR transcription, longform/M4B audiobooks, projects, preflight, delivery packages, batch reports, and revision history) via MCP and REST APIs.
---

# YAROVISION voice — Subagent Skill

Use this skill when operating **YAROVISION voice** (port `3900`, service `voicestudio`) as an on-demand voice, audio, dubbing, transcription, and studio-project engine.

## Mandatory Operating Rules

1. **Always check health first:** Call `check_health` before running heavy generation, cloning, or dubbing jobs. On cold start, wait for `/health` (`start_period` up to `120–180s` if models are warming up).
2. **Never pull base64 audio into LLM context:** Require `OMNIVOICE_MCP_OUTPUT_MODE=files` and `OMNIVOICE_MCP_BASE_PATH=/data/media` (or `${DATA_ROOT}/media` on native macOS). All `audio_path`, `ref_audio_path`, and `media_path` arguments must resolve inside `OMNIVOICE_MCP_BASE_PATH`.
3. **Respect platform acceleration (`PLATFORM`):**
   - **Linux (`compose.linux.yml`):** Docker CUDA/ROCm (`yarovision-voice:local`); coordinate heavy `Demucs` + `WhisperX` dubbing jobs with `gpu:mutex`.
   - **macOS (`compose.macos.yml` + Host):** Prefer native macOS backend on `http://host.docker.internal:3900` for **Apple Silicon `MLX-Audio` / `MLX Whisper` / `MPS`**; use Docker CPU (`KittenTTS` / `sherpa-onnx`) only as fallback.
4. **Non-blocking job polling:** `start_dub_prep` returns `job_id` and `task_id` immediately. Poll `get_job_status(task_id)` or `list_jobs(status="running")` instead of blocking.
5. **License & safety gate:** Before generating commercial audio, verify model weights license (e.g., `CC-BY-NC` forbids commercial use). If a task conflicts with a license or lacks required reference audio, stop and return `status: "needs_user_input"`.

## Task Routing Table

| Goal | Primary MCP Tools / REST Endpoints | Reference |
| :--- | :--- | :--- |
| Text-to-Speech (TTS) | `list_voices`, `list_languages`, `generate_speech` (or `POST /v1/audio/speech`) | [engines-and-models.md](references/engines-and-models.md) |
| Zero-shot Voice Cloning | `clone_voice(ref_audio_path=...)` -> `generate_speech(profile_id=...)` | [engines-and-models.md](references/engines-and-models.md) |
| Voice Design from Text | `describe_voice` -> `design_voice` -> `generate_speech(profile_id=...)` | [engines-and-models.md](references/engines-and-models.md) |
| Audio / Voice Transcription | `transcribe(audio_path=...)` (or `POST /v1/audio/transcriptions`) | [engines-and-models.md](references/engines-and-models.md) |
| Video Dubbing (Multi-speaker) | `start_dub_prep(media_path=...)` -> `get_job_status(task_id)` -> `list_dub_history` | [dubbing-and-longform.md](references/dubbing-and-longform.md) |
| Projects & Preflight | `list_projects`, `get_project`, `POST /api/projects/{id}/preflight` | [projects-pro-workflows.md](references/projects-pro-workflows.md) |
| Delivery Packages | `export_delivery_package` | [projects-pro-workflows.md](references/projects-pro-workflows.md) |
| Batch Automation & Reports | `list_batch_presets`, `create_batch_report` | [projects-pro-workflows.md](references/projects-pro-workflows.md) |
| Project Revision History | `list_project_revisions`, `create_project_revision`, `compare_project_revisions`, `restore_project_revision` | [projects-pro-workflows.md](references/projects-pro-workflows.md) |
| Auth, Docker, Diagnostics | `check_health`, `list_engines`, `list_jobs`, `GET /api/jobs?status=running` | [api-mcp-and-ops.md](references/api-mcp-and-ops.md) |

## Complete MCP Tool Inventory (27 Tools)

- **Speech & Voice:** `generate_speech`, `clone_voice`, `describe_voice`, `design_voice`, `list_voices`, `get_voice`, `search_gallery_voices`, `list_personalities`, `list_languages`, `list_engines`
- **ASR & History:** `transcribe`, `list_history`, `get_recent_history`, `get_generation`
- **Dubbing & Jobs:** `start_dub_prep`, `list_dub_history`, `list_jobs`, `get_job_status`, `check_health`
- **Projects & Pro Workflows:** `list_projects`, `get_project`, `export_delivery_package`, `list_batch_presets`, `create_batch_report`, `list_project_revisions`, `create_project_revision`, `compare_project_revisions`, `restore_project_revision`

## Expressive Speech Controls in `generate_speech`

- `format`: `"wav"` (default), `"ogg"`, or `"opus"` (requires `files`/`both` mode + `ffmpeg`).
- `paragraph_gap_ms`: `0–5000` ms pause between paragraphs; `trim_engine_silence`: trims trailing engine silence.
- Inline tags supported in text: `[pause 800ms]`, `[slow]`, `[fast]`, `[emphasis]`, `[spell]`.

---

## Жорстке СТОП-правило (Definition of Done)

- Щойно цільові файли (`voiceover.wav` / `.mp3` та `subtitles.srt`) у `/Volumes/Data/paperclipai/harness/data/media/working/<ISSUE_ID>/` створені та непусті (`test -s`), **ЗАБОРОНЕНО**:
  - робити `take 2`, тестувати інші моделі чи перевіряти код;
  - **перечитувати весь `subtitles.srt` у контекст або звіряти/редагувати окремі слова** (це викликає нескінченні міркування!).
- Для фінального звіту виконай лише 2 короткі команди: `ffprobe` (тривалість `voiceover.wav`) та `tail -n 6 subtitles.srt` (таймкод `lexis.blog`), **негайно** додай коментар зі шляхами й таймкодом, переведи Issue у `done` і заверши роботу.

---

## Профіль максимальної якості озвучки за замовчуванням

- **Еталонний голос (Default Voice Profile):** `profile_id: "9ff711cb"` (**«Тетяна Коваль (Еталон)»**, `language: "uk"`, `kind: "clone"`), створений із референсу Vaudio (`/Volumes/Data/paperclipai/harness/data/voicestudio/reference_vaudio.wav`). Використовуй цей `profile_id` за замовчуванням для всіх українських рілсів, якщо користувач не вказав іншого диктора.
- **Рушій синтезу (TTS):** завжди використовуй **`omnivoice`** (`k2-fsa/OmniVoice` на Apple Silicon MPS / CUDA) — **заборонено** перемикатися на спрощені/легкі рушії (`KittenTTS`, `sherpa-onnx`).
- **Аудіоформат:** первинний майстер-файл зберігай у нестиснутому **`48 kHz WAV`** (`voiceover.wav`) для монтажу + `voiceover.mp3` для швидкого прев'ю.
- **Субтитри (ASR):** завжди використовуй **`mlx-community/whisper-large-v3-mlx`** (`word_timestamps=True`, `language="uk"`) на `POST /v1/audio/transcriptions` для найточнішого таймінгу `.srt`.

### Особливості для судових рішень (`court-decision-reel`)
- Переконайся, що фінальна фраза *«Усі ці судові рішення ви можете знайти на сайті lexis.blog»* чітко озвучена без обрізання, а її таймкод початку зафіксований у `subtitles.srt` та коментарі до Issue (щоб `YAROVISION Art` / `YAROVISION Reels` точно підставили заставку `lexis.blog`).
