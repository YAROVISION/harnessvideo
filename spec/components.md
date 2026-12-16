# Специфікація компонентів системи

Цей документ описує контракти кожного рівня, систему скілів `DeepSeek Harness`, підключення медіасервісів (**ArcReel**, **OpenReel Video**, **VoiceStudio**, **Upscayl**, **FFmpeg** та нових контейнерів), а також відмінності конфігурації для **Linux** і **macOS**.

---

## Рівень 1: Агентський harness (`DeepSeek Harness / @deepseek-ai/dsh`)

### 1.1 Рантайм та плагіни Cordis (`Orchestrator` + `ctx.subagents`)

- **Образ / середовище:** Node.js 24.9+ у Docker-контейнері (головний **Оркестратор** Always-On + `dsh web`).
- **Модель («мозок»):** хмарні OpenAI-сумісні API (DeepSeek API, OpenRouter, Gemini). Оркестратору та складним агентам (`agent-arcreel`, `agent-openreel`) можна призначити сильнішу reasoning-модель, а вузьким виконавцям (`agent-upscayl`, `agent-ffmpeg`, `agent-ops`) — швидку й дешеву модель через `profile.cordis.yml`. Локальна VRAM не витрачається.
- **Ключові модулі:**
  - **`@deepseek-ai/dsh-subagent-dsh-sdk` (`ctx.subagents`):** запускає спеціалізованих агентів сервісів як ефемерні ізольовані дочірні процеси (`subagent` / `workflow`), повертаючи Оркестратору лише структурований підсумок.
  - `@deepseek-ai/dsh-skill` + `@deepseek-ai/dsh-skill-filesystem` — ліниве завантаження `SKILL.md` / `AGENT.md`.
  - `@deepseek-ai/dsh-mcp-client` — підключення зовнішніх MCP-серверів і пам'яті (`stdio` або Streamable-HTTP/HTTP) із іменами `mcp__<server>__<tool>`.
  - Перевірений Telegram-плагін (`dsh-telegram-channel` / `dsh-im`) із білим списком `security.allowedChatIds`.

### 1.2 Профілі агентів (`.dsh/agents/`), скіли та стандарт підключення нового сервісу

Кожен сервіс має власного ізольованого субагента в `.dsh/agents/<service>/`, тоді як `.dsh/skills/` зберігає кроссервісні пайплайни Оркестратора:

```text
.dsh/
├── agents/
│   ├── arcreel/          # AGENT.md (роль) + SKILL.md (знання ArcReel) + profile.cordis.yml (лише MCP ArcReel)
│   ├── openreel/         # AGENT.md + SKILL.md (таймлайн/MCP/CLI OpenReel) + profile.cordis.yml
│   ├── voicestudio/      # AGENT.md + SKILL.md (рушії TTS/дубляж/STT/ліцензії) + profile.cordis.yml
│   ├── upscayl/          # AGENT.md + SKILL.md (7 моделей, -t VRAM, EXIF) + profile.cordis.yml
│   ├── ffmpeg/           # AGENT.md + SKILL.md (фільтри, NVENC/VideoToolbox, прев'ю) + profile.cordis.yml
│   └── ops/              # AGENT.md + SKILL.md (діагностика логів/сенсорів/чистка) + profile.cordis.yml
└── skills/
    └── media-pipeline/SKILL.md  # Оркестраторний скіл: координація кількох субагентів під складну задачу
```

**Стандарт підключення будь-якого нового сервісу в майбутньому (6 кроків під Scale-to-Zero + субагент):**

1. Додати сервіс у `docker-compose.yml` (або `compose.linux.yml` / `compose.macos.yml`) у мережу `control-net` із політикою **`restart: "no"`** та налаштувати `/health` (або Docker `healthcheck`).
2. Примонтувати спільний том `/data/media` (щоб сервіси без копіювання читали з `inbox/` і писали в `outbox/`).
3. Зареєструвати сервіс у таблиці **`ON_DEMAND_SERVICES`** всередині `mcp-docker-ops` (ім'я контейнера, порт, `health_url`, `busy_check_url`, `idle_timeout_min`, `gpu_exclusive: true|false`).
4. Підключити MCP/HTTP-інтерфейс сервісу в `config/dsh/mcp.yml` (через **Wake Router** у `mcp-docker-ops` або напряму).
5. Створити виділений профіль субагента `.dsh/agents/<service-name>/`:
   - `AGENT.md` — зона відповідальності, формат `TaskBrief` → `SubagentResult`, критерії автономних рішень;
   - `SKILL.md` — детальний принцип роботи сервісу, вибір моделей/параметрів, обробка помилок;
   - `profile.cordis.yml` — модель LLM, ліміт кроків (`max_steps`) та доступ **виключно** до MCP/API цього сервісу.
6. Додати короткий запис про нового субагента у реєстр делегування Оркестратора. Код ядра `dsh` змінювати не потрібно.

### 1.3 Каталог спеціалізованих субагентів сервісів та контракт делегування

Кожен субагент отримує від Оркестратора **`TaskBrief`** і **самостійно вирішує**, як оптимально виконати задачу засобами свого сервісу (без втручання Оркестратора у низькорівневі параметри).

| Субагент (`ctx.subagents`) | Дозволений MCP / API | Що вирішує самостійно | Відмінності Linux vs macOS (`PLATFORM`) |
| :--- | :--- | :--- | :--- |
| **`agent-arcreel`** | `mcp__arcreel__*` | Вибір режиму (`Narration`/`Drama`/`Ad`), оцінка вартості (`cost_estimation`), робота з активами, `GenerationWorker`, експорт MP4 vs `Jianying` | Однаковий Streamable-HTTP MCP на порту `1241` |
| **`agent-openreel`** | `mcp__openreel__*` / `agent-runner` | Побудова таймлайну, переходи, титри, колір, вибір між `apps/desktop` MCP та headless `agent-runner` | На Linux — контейнер `Xvfb`; на macOS — нативний `OpenReel Desktop` через `host.docker.internal` |
| **`agent-voicestudio`** | `mcp__voicestudio__*` + REST `/api/projects/*/preflight` | Вибір TTS/ASR-рушія (`OmniVoice`, `KittenTTS`, `MLX-Audio`, `WhisperX`), пайплайн дубляжу (`Demucs`), M4B-розділи, Pro-експорт (`export_delivery_package`, `create_batch_report`, `project_revisions`), перевірка ліцензій (`CC-BY-NC`), `OMNIVOICE_MCP_OUTPUT_MODE=files` | На Linux — CUDA/ROCm у Docker (`yarovision-voice:local`); на macOS — нативний `MLX-Audio`/`MLX Whisper` через `host.docker.internal:3900` або CPU Docker |
| **`agent-upscayl`** | `mcp__upscayl__*` | Вибір моделі з 7+ (`ultrasharp-4x`, `digital-art-4x`, `remacri-4x`, `high-fidelity-4x` тощо), `Double Upscayl` vs 1-прохідний, підбір `tileSize -t` під VRAM, `TTA -x`, збереження EXIF | На Linux — Docker Vulkan CLI; на macOS — нативний MoltenVK/Metal CLI через `host.docker.internal:3910` |
| **`agent-ffmpeg`** | Redis черга `worker-ffmpeg` | Підбір фільтрів, пресетів, нарізки, вшивання `.srt`, стиснення прев'ю `<= 48 МБ` для Telegram, покадровий обмін із `agent-upscayl` | На Linux — `h264_nvenc`/`h264_vaapi`; на macOS — `h264_videotoolbox` (host) або `libx264` |
| **`agent-ops`** | `mcp__docker_ops__*` | Аналіз логів збоїв, оцінка Thermal/Disk Guard, рекомендації/очищення `/data/media/tmp` | На Linux — `nvidia-smi`/sysfs; на macOS — `Beszel` / нативні сенсори |

**Контракт делегування (`TaskBrief` → `SubagentResult`):**

```json
// Вхід від Оркестратора (TaskBrief)
{
  "task_id": "task_20261214_213010",
  "platform": "macos | linux",
  "goal": "Покращити обкладинку до 4K без втрати чіткості тексту та зберегти EXIF",
  "input_paths": ["/data/media/inbox/cover_raw.png"],
  "output_dir": "/data/media/working/cover_4k.png",
  "constraints": { "max_vram_mb": 4096, "preserve_exif": true },
  "memory_context": "Стиль каналу: реалістичний контрастний постер"
}

// Відповідь субагента Оркестратору (SubagentResult)
{
  "status": "completed | failed | needs_user_input",
  "decisions_made": [
    "Обрано модель ultrasharp-4x (краща різкість тексту на обкладинках)",
    "Встановлено tileSize -t 128 для безпечної роботи в межах 4 ГБ VRAM",
    "Увімкнено перенесення EXIF через exiftool"
  ],
  "output_paths": ["/data/media/working/cover_4k.png"],
  "preview_path": "/data/media/tmp/cover_4k_preview.jpg",
  "cost": null,
  "warnings": [],
  "error": null
}
```

> **Правило комунікації з користувачем:** субагенти ніколи не пишуть у Telegram напряму. Якщо виникла колізія бюджету (`ArcReel`), обмеження ліцензії (`VoiceStudio`) чи потреба у примусовій зупинці (`force=True`), субагент повертає `status: "needs_user_input"` — і лише Оркестратор запитує підтвердження в користувача.

### 1.4 Пам'ять та збереження контексту (власність Оркестратора)

1. **Контекст поточної сесії:** історія діалогу з користувачем зберігається в сесіях Оркестратора `dsh` на персистентному томі; проміжні технічні трейси лишаються ізольованими всередині ефемерних субагентів.
2. **Довготривала міжсесійна пам'ять (`mcp-memory`):** підключається до Оркестратора в `config/dsh/mcp.yml`:
   - **Швидкий старт:** `@modelcontextprotocol/server-memory` (граф сутностей і зв'язків у `/data/memory/`). Зберігає: активні відеопроєкти, пресети, улюблені голоси/моделі та історію рішень субагентів.
   - **Розширений варіант:** **`Cognee`** (FastAPI + граф знань + векторний пошук із MCP-сервером) — для сотень проєктів і медіа-архівів.

### 1.5 Каталог інструментів `mcp-docker-ops` (Lifecycle Controller + Wake Router + Idle Reaper)

Щоб `dsh` не мав прямого доступу до `/var/run/docker.sock` і не виконував довільних команд Docker на хості, Always-On Python-сервіс `services/mcp-docker-ops/` поєднує 3 функції:

1. **MCP-інструменти життєвого циклу (`start_service`, `stop_service`, `get_services_power_state`)** поверх `tecnativa/docker-socket-proxy` (та на macOS — опціонально поверх `host-lifecycle-helper.py`).
2. **Wake-on-Demand Router:** приймає MCP/HTTP-виклики до вимкнених сервісів (`arcreel`, `voicestudio`, `upscayl`, `openreel`), автоматично викликає `start_service`, чекає `healthy`, проксує запит і оновлює `last_active_at` у Redis.
3. **Idle Auto-Stop Reaper:** фоновий цикл (кожні 60 с), який зупиняє (`SIGTERM`, `t=30`) будь-який On-Demand контейнер, що простоює довше `idle_timeout_min` і має `busy_check == false`.

| MCP-інструмент (`mcp__docker_ops__*`) | Призначення | Безпека / Автономність |
| :--- | :--- | :--- |
| `start_service(service_name, wait_healthy=True, timeout_sec=120)` | Вмикає контейнер із `ON_DEMAND_SERVICES`, за потреби зупиняє інший простоюючий `gpu_exclusive` сервіс, чекає `/health`, оновлює `last_active_at` | **Автономно без підтвердження**; тільки allowlist `ON_DEMAND_SERVICES` |
| `stop_service(service_name, stop_after_job=True, force=False)` | Перевіряє `busy_check`: якщо вільно — graceful stop (`SIGTERM`, `t=30`); якщо зайнято — ставить у чергу автозупинки `stop_after_job=True` | **Автономно у простої**; `force=True` під час активного рендеру потребує підтвердження в Telegram |
| `get_services_power_state` | Повертає енергостан (`running \| starting \| stopping \| stopped`), час простою, таймер до авто-сну, RAM/VRAM | Тільки читання |
| `list_containers` | Статус, uptime, healthcheck усіх контейнерів стеку | Тільки читання через `docker-socket-proxy` |
| `get_container_logs` | Останні `N` рядків логів вказаного сервісу | Без секретів; ліміт до 200 рядків |
| `restart_service` | Перезапуск сервісу з allowlist (`ALLOWED_RESTART_SERVICES`) | Потребує підтвердження в Telegram, якщо йде активний рендер |
| `get_hardware_health` | Температура CPU/GPU/SoC, VRAM, RAM, вільне місце на `/data` | На Linux — sysfs/`nvidia-smi`; на macOS — API `Beszel Hub` / host-сенсорів |
| `get_queue_status` | Список активних і запланованих задач у Redis/SQLite + задачі `ArcReel` | Тільки читання |
| `cleanup_temp_files` | Видалення файлів старше `N` годин у `/data/media/tmp` | Жорстко обмежено папкою `tmp/`, не чіпає `inbox`/`outbox` (потребує підтвердження) |

### 1.6 Інтеграція з Telegram (тільки через Оркестратора)

- **Вхідний канал:** Telegram-плагін `dsh` у режимі `long-polling` з жорстким `security.allowedChatIds`.
- **Сценарії медіасервера, які варто додати до базового Telegram-плагіна (або через `mcp-docker-ops`/sidecar-бота):**
  - **Голосові повідомлення (`.ogg`):** завантаження → транскрибація через **`VoiceStudio`** (або хмарний STT, якщо VoiceStudio вимкнений) → передача розпізнаного тексту в `dsh`.
  - **Доставка відео-прев'ю:** при завершенні рендеру в `ArcReel` / `worker-ffmpeg` нотифікатор генерує стиснене прев'ю (`<= 48 МБ`) та відправляє його в Telegram через `sendVideo`, а не просто текстове повідомлення.

---

## Рівень 2: Відеосервіси та варіанти для Linux і macOS

### 2.1 `ArcReel/ArcReel` (AI-відеостудія, Scale-to-Zero Docker-native)

- **Режим життєвого циклу:** `restart: "no"`, у простої вимкнений (`0` МБ RAM). Cold start ~5–12 с. `busy_check`: опитування активних задач `GenerationWorker` / `final_cut`; рекомендований `idle_timeout_min = 15`.
- **Роль:** створення коротких відео з ідей, сценаріїв, новел чи референсів товару (розкадровка, узгодженість персонажів, генерація кліпів через зовнішні API або ComfyUI, фінальне зведення в MP4 через FFmpeg або експорт чернетки Jianying через `pyJianYingDraft`).
- **Стек у контейнері:** Python 3.12 + FastAPI + Uvicorn (порт `1241`) + React 19 SPA + SQLite/PostgreSQL + `GenerationWorker`.
- **Підключення до `dsh`:**
  - У `ArcReel` вже вбудований stateless **Streamable-HTTP MCP-сервер** (`server/remote_mcp.py`) з Bearer-авторизацією (`arc-*` API-ключ).
  - У `config/dsh/mcp.yml` додається сервер `arcreel`, спрямований через **Wake Router** у `mcp-docker-ops` (`http://mcp-docker-ops:8090/wake/arcreel/mcp`), який автоматично розбудить контейнер `arcreel` при першому виклику і пропустить `Authorization: Bearer ${ARCREEL_MCP_KEY}`.
  - Файл `.dsh/skills/arcreel/SKILL.md` описує послідовність роботи: `start_service("arcreel")` (за потреби), перевірка вартості до старту (`cost_estimation`), вибір режиму (`Narration` / `Drama` / `Ad`), запуск генерацій, перевірка прогресу `GenerationWorker`, фінальний рендер у `/data/media/outbox`, та виклик `stop_service("arcreel", stop_after_job=True)`.
  - Якщо `ArcReel` використовує локальний TTS `VoiceStudio`, `arcreel` звертається до нього через Wake Router (автоматично підійме `voicestudio` на час озвучки й дозволить Reaper приспати його після простою).

**Відмінності розгортання `ArcReel`:**

- **Варіант Linux (`compose.linux.yml`):** запускається за офіційним `deploy/docker-compose.yml` із підтримкою вбудованої пісочниці `bubblewrap` (`cap_add: [NET_ADMIN]` та профіль `seccomp`/`apparmor`), що дозволяє внутрішньому `Claude Agent SDK` ізольовано працювати у worktree.
- **Варіант macOS (`compose.macos.yml`):** контейнери на macOS працюють усередині Linux-VM (OrbStack / Docker Desktop), де вкладені user namespaces для `bwrap` можуть бути обмежені. Тому в `compose.macos.yml` передбачається запуск `ArcReel` або з перевіреним профілем `bwrap` в OrbStack, або в режимі без вкладеної `bwrap`-пісочниці (ізоляцією виступає сам Docker-контейнер).

### 2.2 `Augani/openreel-video` (Нелінійний відеоредактор, Scale-to-Zero)

- **Режим життєвого циклу:** на Linux — Docker-контейнер із `restart: "no"` (`idle_timeout_min = 15`, `gpu_exclusive = true`); на macOS — нативний додаток, який за потреби запускається/закривається через `Host Lifecycle Helper` (`start_service`/`stop_service`).
- **Роль:** багатодоріжковий монтаж уже існуючих чи згенерованих в `ArcReel` кліпів, титри, кольорокорекція, нарізка, аудіоефекти.
- **Поверхні керування для агента:**
  1. HTTP MCP-сервер десктопного застосунку `apps/desktop` (`OPENREEL_MCP_PORT`, bearer-токен у `~/.openreel/mcp-endpoint.json`).
  2. Headless CLI `packages/agent-runner` (для сценарної обробки `.openreel` файлів із `.dsh/skills/openreel/SKILL.md`).

**Відмінності розгортання `OpenReel Video`:**

- **Варіант Linux (`compose.linux.yml`):**
  - Контейнер `openreel-desktop` (`services/workers/openreel-linux/Dockerfile`) з `Xvfb` (віртуальний дисплей), `shm_size: "2gb"`, `ffmpeg` і прокинутим GPU (`/dev/dri` або NVIDIA Vulkan ICD).
  - Працює у фоні без монітора; `dsh` підключається по `http://openreel-desktop:${OPENREEL_MCP_PORT}`.
  - Спрощена альтернатива для слабкого GPU: запускати тільки CLI `packages/agent-runner` у Docker + `worker-ffmpeg` для експорту.
- **Варіант macOS (`compose.macos.yml` + Host):**
  - `OpenReel Desktop` встановлюється **нативно на macOS** (завантажується як Electron-додаток або збірка з репозиторію), щоб отримати нативний доступ до **Apple Silicon Metal / WebGPU / VideoToolbox / AudioUnit** без втрат продуктивності в Linux-VM.
  - Файл `~/.openreel/mcp-endpoint.json` (або директорія `~/.openreel`) монтується в контейнер `dsh` у режимі `:ro`.
  - `dsh` звертається до OpenReel через `http://host.docker.internal:${OPENREEL_MCP_PORT}` із відповідним bearer-токеном.

### 2.3 `YAROVISION voice` (ex-`VoiceStudio`: голос, клонування, відеодубляж, транскрибація, аудіокниги M4B, Pro-експорт — on-demand)

- **Чи працює в Docker:** **Так.** Власна збірка з репозиторію `voicestudio` (`../voicestudio/deploy/Dockerfile`, локальний тег `yarovision-voice:local` або власний GHCR-реєстр; внутрішній сервіс Compose `voicestudio`, том `/app/omnivoice_data` і змінні `OMNIVOICE_*` збережено для сумісності) містить FastAPI-бекенд + React Web UI на порту **`3900`**.
- **Коли агент підключає цей сервіс (on-demand):**
  - Закадровий голос і **zero-shot клонування голосу** в 646 мовах (`OmniVoice`, `CosyVoice 3`, `IndexTTS 2.5`, `KittenTTS`, `MLX-Audio` тощо).
  - **Відеодубляж** (`dub_pipeline.py`): розділення вокалу й фонової музики (`Demucs`), вирівнювання таймкодів (`WhisperX`), діаризація спікерів, переклад (у т.ч. через DeepSeek API), озвучка клонованими голосами та зведення через FFmpeg.
  - **Транскрибація та субтитри** (10 ASR-рушіїв: `WhisperX`, `Faster-Whisper`, `MLX Whisper`, `Parakeet TDT`, `sherpa-onnx`) — для відео та голосових повідомлень у Telegram.
  - **Аудіокниги M4B** із розділами й контент-адресним кешем сегментів.
  - **Виробничі інструменти рівня Pro:** preflight-перевірка проєкту, пакети доставки (`export_delivery_package`), пакетні пресети та звіти (`list_batch_presets`, `create_batch_report`), історія версій проєкту (`list_project_revisions`, `create_project_revision`, `compare_project_revisions`, `restore_project_revision`).
- **Інтерфейси підключення до стеку:**
  1. **Вбудований MCP-сервер (`backend/mcp_server.py`, ендпоінт `/mcp`, 27 інструментів):**
     - *Голос/ASR:* `generate_speech`, `clone_voice`, `describe_voice`, `design_voice`, `transcribe`, `list_voices`, `get_voice`, `search_gallery_voices`, `list_personalities`, `list_languages`, `list_engines`, `list_history`, `get_recent_history`, `get_generation`, `check_health`.
     - *Дубляж і задачі:* `start_dub_prep`, `list_dub_history`, `list_jobs`, `get_job_status`.
     - *Проєкти та Pro-інструменти:* `list_projects`, `get_project`, `export_delivery_package`, `list_batch_presets`, `create_batch_report`, `list_project_revisions`, `create_project_revision`, `compare_project_revisions`, `restore_project_revision` (плюс REST `/api/projects/*/preflight`).
     - **Обов’язкові змінні середовища:**
       - `OMNIVOICE_SERVER_MODE=1` та `OMNIVOICE_API_KEY` (Bearer-авторизація через Docker NAT);
       - `OMNIVOICE_MCP_OUTPUT_MODE=files` (повертає шлях до аудіофайлу у `/data/media`, а не важкий base64 у контекст LLM);
       - `OMNIVOICE_MCP_BASE_PATH=/data/media` (файлова пісочниця; на macOS при нативному запуску — `${DATA_ROOT}/media`);
       - **`OMNIVOICE_MCP_ALLOWED_HOSTS=voicestudio,voicestudio:3900,yarovision-voice,yarovision-voice:3900,host.docker.internal,host.docker.internal:3900`** (критично для DNS-rebinding allowlist FastMCP при запитах із Docker-мережі `control-net` або `host.docker.internal`);
       - `DEEPSEEK_API_KEY`, `DEEPSEEK_MODEL`, `DEEPSEEK_BASE_URL` (для внутрішнього перекладу/очищення тексту всередині `YAROVISION voice`).
  2. **Drop-in сумісні API OpenAI (`/v1/audio/*`) та ElevenLabs (`/elevenlabs`):** `ArcReel` підключає `YAROVISION voice` як локальний TTS-провайдер (`http://voicestudio:3900/v1/audio/speech` на Linux або `http://host.docker.internal:3900/v1/audio/speech` на macOS) із ключем `OMNIVOICE_API_KEY`.
- **Керування життєвим циклом «за потребою» (Scale-to-Zero — основний режим):**
  - За замовчуванням контейнер `voicestudio` має `restart: "no"` і перебуває в стані `stopped` (**`0` МБ RAM, `0` МБ VRAM**). Cold start: ~5–20 с (перше завантаження ваг моделі ~4 ГБ потребує `start_period: 120s–180s`).
  - `busy_check` для Idle Auto-Stop Reaper: перевірка `GET /api/jobs?status=running` (або MCP `list_jobs(status="running")`), щоб не зупинити активний дубляж чи рендер; `idle_timeout_min = 10`, `gpu_exclusive = true` (на Linux).
  - Коли надходить задача озвучки, клонування, дубляжу, транскрибації або `ArcReel` звертається до локального TTS, `dsh` (або **Wake Router** у `mcp-docker-ops`) запускає `voicestudio` через `start_service("voicestudio")` (на Linux із перевіркою `gpu_exclusive`), виконує задачу й викликає `stop_service("voicestudio", stop_after_job=True)` (або його присипляє **Idle Auto-Stop Reaper**).
  - Якщо потрібна миттєва розшифровка коротких голосових у Telegram без очікування 10 с cold start, для них можна опціонально тримати fallback на хмарний STT (коли `voicestudio` спить) і будити локальний `voicestudio` лише для важких аудіо/дубляж-задач.

**Відмінності розгортання `YAROVISION voice`:**

- **Варіант Linux (`compose.linux.yml`):** запускається локально зібраний Docker-образ `yarovision-voice:local` із `--gpus all` (CUDA або ROCm), змонтованими `/data/voicestudio:/app/omnivoice_data` та `/data/media:/data/media`. Важкі пайплайни дубляжу (`Demucs` + `WhisperX`) координуються через `gpu:mutex`, щоб не зіткнутися з `worker-ffmpeg` чи `worker-comfyui`.
- **Варіант macOS (`compose.macos.yml` + Host):**
  - *Варіант B1 (Docker CPU):* локальна Docker-збірка у OrbStack/Docker Desktop на CPU (підходить для легких TTS-рушіїв на кшталт `KittenTTS`/`sherpa-onnx` без налаштування хоста).
  - *Варіант B2 (Нативний хост macOS — рекомендовано для Apple Silicon):* локальний запуск `YAROVISION voice` на macOS (`127.0.0.1:3900` через `uv run uvicorn backend.main:app`) розблоковує **Apple Silicon MLX-Audio, MLX Whisper і MPS**, що прискорює дубляж та клонування в рази; `dsh` і `ArcReel` звертаються до нього через `http://host.docker.internal:3900` (із заданим `OMNIVOICE_MCP_ALLOWED_HOSTS`).

### 2.4 `upscayl/upscayl` (AI-апскейлінг зображень і кадрів на Real-ESRGAN / NCNN Vulkan — Scale-to-Zero)

- **Чому без Electron GUI:** десктопний `Upscayl` є UI-обгорткою над нативним CLI-бінарником **`upscayl-bin`** (`upscayl-ncnn`, Vulkan/NCNN) і `exiftool`. Для агентної автоматизації Electron-вікно не потрібне — достатньо легкої headless Python/HTTP-обгортки на порту **`3910`** поверх `upscayl-bin`.
- **Режим життєвого циклу (Scale-to-Zero):** `restart: "no"`, у простої вимкнений (`0` МБ RAM/VRAM). Cold start ~1–2 с. `busy_check`: наявність активного процесу `upscayl-bin`. Рекомендований `idle_timeout_min = 5`, `gpu_exclusive = true`.
- **Моделі (7 вбудованих 4× + кастомні):**
  - Вбудовані: `upscayl-standard-4x`, `upscayl-lite-4x`, `high-fidelity-4x`, `remacri-4x`, `ultramix-balanced-4x`, `ultrasharp-4x`, `digital-art-4x`.
  - Кастомні `.param` / `.bin` моделі з `/data/models/upscayl/`.
- **Інтерфейси та CLI-можливості:**
  - Експонує MCP-інструменти (`upscale_image`, `double_upscale`, `batch_upscale`, `list_models`, `check_health`) через Wake Router у `mcp-docker-ops`.
  - Підтримує прапорці `upscayl-bin`: `-i` (вхід), `-o` (вихід), `-s` (масштаб), `-m` (шлях до моделей), `-n` (назва моделі), `-g` (GPU ID), `-f` (формат PNG/JPG/WebP), `-w` (фіксована ширина), `-c` (стиснення), **`-t` (tileSize — критично для економії VRAM на ноутбуці)**, `-x` (TTA-режим якості).
  - Парсить `stderr` для трансляції `%` прогресу у Redis/дашборд; за опцією `copyMetadata` переносить EXIF-теги через `exiftool`.
  - **Синергія з відеосервісами:** покращує обкладинки, референси персонажів та ключові кадри розкадровки для `ArcReel`/`OpenReel`, а в парі з `worker-ffmpeg` дозволяє робити AI-апскейл коротких відеокліпів (покадрове розкладання → `batch_upscale` → зворотна збірка зі звуком).

**Відмінності розгортання `Upscayl`:**

- **Варіант Linux (`compose.linux.yml`):** легкий headless Docker-контейнер `worker-upscayl` (`services/workers/upscayl/Dockerfile`) із Linux-бінарником `upscayl-bin`, `exiftool` та прокиданням **Vulkan GPU** (`/dev/dri` + Mesa Vulkan ICD для Intel/AMD або NVIDIA Container Toolkit + Vulkan ICD для NVIDIA) — **без Electron і без `Xvfb`**. Координується з іншими задачами через `gpu:mutex`.
- **Варіант macOS (`compose.macos.yml` + Host):** у Linux-VM Docker на macOS немає Vulkan GPU passthrough (контейнер впаде з `Invalid GPU` або працюватиме на надповільному CPU `lavapipe`). Тому на macOS **`upscayl-bin` запускається нативно на хості** (через **Apple Silicon Metal / MoltenVK** на повній швидкості GPU!) за тонким host-сервісом на `127.0.0.1:3910`, яким `mcp-docker-ops` керує через `host-lifecycle-helper.py` (або запускає одноразовий CLI-процес на задачу — `0` МБ RAM одразу після завершення).

### 2.5 Допоміжні Docker-воркери (`worker-ffmpeg`, `worker-transcribe`, `worker-comfyui` — Scale-to-Zero)

> **Примітка щодо синергії та Scale-to-Zero:** за активного `VoiceStudio` окремий **`worker-transcribe` стає опціональним**. Усі допоміжні воркери також мають `restart: "no"` — `dsh` / диспетчер черги будить `worker-ffmpeg` (або `worker-comfyui`) при появі задачі в Redis і вимикає контейнер після спустошення черги та закінчення `idle_timeout_min` (наприклад, 5 хв для `worker-ffmpeg`).

Уніфікований JSON-контракт для черги Redis/SQLite:

```json
{
  "job_id": "job_20261214_203501_a1b2",
  "type": "ffmpeg_transcode | ffmpeg_cut | ffmpeg_burn_subtitles | transcribe | comfyui_workflow",
  "status": "queued | running | completed | failed | cancelled",
  "progress_pct": 42,
  "input_paths": ["/data/media/inbox/clip_01.mp4"],
  "output_paths": ["/data/media/outbox/clip_01_final.mp4"],
  "preview_path": "/data/media/tmp/clip_01_preview.mp4",
  "params": { "preset": "1080p_h264", "crf": 22 }
}
```

| Воркер | Варіант Linux (`compose.linux.yml`) | Варіант macOS (`compose.macos.yml` / Host) |
| :--- | :--- | :--- |
| **`worker-ffmpeg`** | Контейнер у Docker із апаратним кодуванням (`h264_nvenc` / `h264_vaapi`), парсинг `-progress pipe:1`, `gpu:mutex` у Redis | Контейнер у Docker (`libx264` CPU) для легких задач **або** легкий host-демон на Python + Homebrew `ffmpeg` з `h264_videotoolbox` (Apple Silicon), підключений до Redis |
| **`worker-transcribe`** *(опціонально)* | Контейнер у Docker (`faster-whisper` CUDA + вивантаження моделі при простої), якщо не використовується `VoiceStudio` | Нативний host-демон на **`mlx-whisper`** (Apple Silicon GPU) **або** делегування у `VoiceStudio` / хмарний STT |
| **`worker-comfyui`** | Опціональний контейнер (`--profile ai`) з CUDA GPU passthrough і викликом `/free` після задачі | **У Docker не запускається** (немає CUDA/Metal у Linux VM). За потреби — нативний ComfyUI на macOS (MPS), підключений до `ArcReel` через `http://host.docker.internal:8188` |

---

## Рівень 3: Моніторинг та вебдашборд стану

1. **Beszel (телеметрія заліза в реальному часі):**
   - `beszel-hub` працює в Docker на обох ОС.
   - **Варіант Linux:** `beszel-agent` працює в Docker із монтуванням `/var/run/docker.sock:ro`, `/sys`, `/proc` і `nvidia-smi`.
   - **Варіант macOS:** `beszel-agent` встановлюється **нативно на хості macOS** (Homebrew + `launchd`) і стукається до `beszel-hub` у Docker — тільки так відображаються реальні температури, енергоспоживання та пам'ять MacBook.
2. **Власний `FastAPI` дашборд (`services/dashboard/`):**
   - **REST API:** `/api/health`, `/api/containers`, `/api/hardware`, `/api/jobs` (черги воркерів + статус `ArcReel`), `/api/jobs/{id}/cancel`, `/api/services/{name}/start` (ручний Wake), `/api/services/{name}/stop` (ручний Sleep), `/api/services/{name}/restart`, `/api/agent/logs`.
   - **WebSocket `/ws/live`:** миттєве оновлення `%` рендеру, температур, енергостану (`Sleeping / Starting / Running / Stopping`) та таймерів до авто-сну на екрані телефона.
   - **Мобільний UI:** картки сервісів (`dsh`, `arcreel`, `voicestudio`, `upscayl`, `openreel`, `worker-ffmpeg`) з індикатором енергостану, зворотним відліком до автовимкнення та кнопками `Wake / Sleep / Restart`, індикатори температур і вільного місця на диску, активна черга, журнал делегувань субагентів (`decisions_made`) та швидкі кнопки переходу в `dsh web`, `ArcReel UI` і `VoiceStudio UI`.
3. **Опціональний профіль `--profile ops`:** `Homepage` (єдина стартова панель сервісів) + `Uptime Kuma` (алерти в Telegram при падінні будь-якого вебсервісу).

---

## Рівень 4: Віддалений доступ із телефона поза домом

| Спосіб | Варіант Linux | Варіант macOS | Плюси / Мінуси |
| :--- | :--- | :--- | :--- |
| **1. Tailscale** *(Рекомендовано для старту)* | Контейнер `tailscale` у `edge-net` (`NET_ADMIN`, `/dev/net/tun`) або системний `tailscaled` | Нативний додаток **Tailscale.app** на macOS + команди `tailscale serve` для публікації локальних портів у приватний tailnet | Без домену й без відкритих портів на роутері; повне шифрування; бачать лише ваші пристрої |
| **2. Cloudflare Tunnel (`cloudflared`)** | Контейнер `cloudflared` у `edge-net` | Контейнер `cloudflared` у `edge-net` (працює однаково!) | Доступ із будь-якого браузера по HTTPS (`dash.yourdomain.com`) без VPN на телефоні; обов'язково закрити через **Cloudflare Access** (особливо для `dsh web`) |
| **3. WireGuard + VPS (Traefik)** | WireGuard-клієнт у Docker / хості до VPS | WireGuard-клієнт на macOS до VPS | Повний контроль, але вимагає оренди й підтримки зовнішнього VPS |
