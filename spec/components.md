# Специфікація компонентів системи

Цей документ описує контракти кожного рівня фабрики відеорілсів: оркестратор **`Paperclip`**, виконання головних агентів на **`DeepSeek`**, керування життєвим циклом **`mcp-docker-ops`**, медіасервіси (**`YAROVISION Vaudio`**, **`YAROVISION voice`**, **`YAROVISION Art`**, **`YAROVISION Reels`**, **`Upscayl`**, **`FFmpeg`**), моніторинг **`Beszel`** та віддалений доступ.

Пов’язані документи: [README.md](./README.md) · [architecture.md](./architecture.md) · [implementation-plan.md](./implementation-plan.md) · [paperclip-agent-roles.md](./paperclip-agent-roles.md) · [vaudio-integration-plan.md](./vaudio-integration-plan.md)

---

## Рівень 1: Оркестратор `Paperclip` та головні агенти на `DeepSeek`

### 1.1 Платформа оркестрації (`Paperclip`) та адаптери

**`Paperclip`** замінює самописний `dsh`-оркестратор, SQLite-чергу, крон-скрипти та окремий FastAPI-дашборд. Ключові підсистеми:

- **Org Chart:** ієрархія **Продюсер / Оркестратор (CEO)** → **Сервісні агенти** → **`agent-qa`**.
- **Issues з атомарним checkout та послідовними залежностями (`blockedByIssueIds`):** гарантує, що два агенти не візьмуть один ролик одночасно, а важкі етапи виконуються строго по черзі (`Vaudio` -> `VoiceStudio` -> `YAROVISION Art` -> `YAROVISION Reels`) за правилом `1 важкий сервіс = 1 момент часу`.
- **Routines & Schedules:** автоматичний запуск пачок рілсів за розкладом.
- **Budget & Cost Controls:** ліміти витрат і хард-стопи по кожному агенту.
- **Approvals / Review Gates:** обов’язкове ручне підтвердження перед публікацією чи деструктивними діями.
- **Skill Studio / Runtime Skill Injection:** підключення існуючих `SKILL.md` (зокрема з `.dsh/agents/*/SKILL.md`) без переписування коду оркестратора.

**Адаптери запуску агентів у `Paperclip`:**

1. **`opencode_local` / `hermes_local` (основний вибір для сервісних агентів):**
   - Нативно працюють через OpenAI Chat Completions (`https://api.deepseek.com`), безпосередньо сумісні з **DeepSeek** (`deepseek-flash` / `deepseek-chat`).
   - Вміють працювати з локальними MCP-серверами, читати `SKILL.md` і виконувати файлові операції в `/data/media`.
2. **`claude_local` або `opencode_local` (для головного Продюсера / CEO):**
   - Для роботи виключно на **DeepSeek** `claude_local` підключається до Anthropic-сумісного ендпоінту `https://api.deepseek.com/anthropic` (`deepseek-v4-pro` / `deepseek-reasoner`), або ж використовується `opencode_local` із потужнішою моделлю DeepSeek.
   - За наявності підписки Claude або ChatGPT/Codex (`codex_local` / **GPT-6 Astra**) їх можна підставити на рівень CEO або `agent-qa` без зміни медіасервісів.
3. **HTTP / Webhook або MCP-адаптер (для детермінованих задач):**
   - Для операцій без потреби в LLM (`Host Lifecycle Helper :3999`, шаблони `FFmpeg`) вигідніше викликати MCP або HTTP-ендпоінт напряму без витрат токенів.

### 1.2 Скіли агентів та стандарт підключення нового сервісу

Профілі агентів базуються на `SKILL.md` (готові напрацювання з `.dsh/agents/voicestudio/` переносяться у Paperclip майже напряму):

```text
.dsh/
├── agents/                  # Профільні інструкції сервісів (джерело для Paperclip Skill Injection)
│   ├── vaudio/              # SKILL.md + references/ (51 MCP-інструмент Vaudio)
│   ├── voicestudio/         # Вже готовий профіль: AGENT.md + SKILL.md + references/
│   ├── arcreel/             # SKILL.md (режими, cost_estimation, GenerationWorker)
│   ├── openreel/            # SKILL.md (таймлайн, MCP / agent-runner)
│   ├── upscayl/             # SKILL.md (7+ моделей, -t VRAM, EXIF) [post-MVP]
│   └── ffmpeg/              # SKILL.md (фільтри, NVENC/VideoToolbox, прев'ю <= 48 МБ)
└── skills/                  # Наскрізні сценарії для Оркестратора та агентів
    └── court-decision-reel/ # Тригер судового рішення: хук -> TTS (9ff711cb) -> Art -> Reels -> аутро lexis.blog
```

**Стандарт підключення нового медіасервісу (6 кроків під Scale-to-Zero):**

1. Додати сервіс у `docker-compose.yml` (або `compose.linux.yml` / `compose.macos.yml`) у мережу `control-net` із політикою **`restart: "no"`** (або зареєструвати нативний запуск у `host-lifecycle-helper.py` на macOS) та налаштувати `/health`.
2. Примонтувати спільний том `/data/media` (`inbox/`, `working/`, `outbox/`, `tmp/`).
3. Зареєструвати сервіс у таблиці **`ON_DEMAND_SERVICES`** всередині `mcp-docker-ops` (`idle_timeout_min`, `gpu_exclusive`, `health_url`, `busy_check_url`).
4. Підключити MCP/HTTP-інтерфейс сервісу через **Wake Router** у `mcp-docker-ops` (або напряму для адаптера агента).
5. Підготувати `SKILL.md` (зона правди, вибір параметрів, обробка помилок, заборона base64 у контекст).
6. Створити роль у **Paperclip Org Chart** з адаптером `opencode_local` / `hermes_local`, моделлю `deepseek-flash` та прив’язкою лише до свого MCP.

### 1.3 Каталог агентів у `Paperclip` та контракт делегування

Детальний розподіл моделей та адаптерів описано у [paperclip-agent-roles.md](./paperclip-agent-roles.md). Кожен сервісний агент має жорстко закріплену «зону правди»:

| Роль у Paperclip | Адаптер / Модель | Дозволений MCP / API | Зона відповідальності («зона правди») | Відмінності Linux vs macOS (`PLATFORM`) |
| :--- | :--- | :--- | :--- | :--- |
| **Продюсер / CEO** | `claude_local` / `opencode_local` (`deepseek-v4-pro` / `reasoner`) | Paperclip Issues + `mcp-docker-ops` | Ідея, сценарій, декомпозиція в Issues, контроль бюджету, фінальний звіт | Керує пайплайном однаково; передає `PLATFORM` у контекст |
| **`agent-vaudio`** | `opencode_local` / `hermes_local` (`deepseek-flash`) | `mcp__vaudio__*` (`:27100`) | Завантаження медіа з 1000+ сайтів, cookies, первинна транскрипція і тези | Linux — Docker `vaudio`; macOS — нативний Desktop MCP (`host.docker.internal:27100`) |
| **`agent-voicestudio`** | `opencode_local` (`deepseek-flash`) | `mcp__voicestudio__*` (`:3900`) + REST preflight | Озвучка (TTS), клонування (646 мов), дубляж (`Demucs` + `WhisperX`), `.srt` субтитри, M4B | Linux — CUDA/ROCm у Docker; macOS — нативний `MLX-Audio`/`MLX Whisper` (`host.docker.internal:3900`) або CPU Docker |
| **`agent-arcreel`** | `opencode_local` (`deepseek-flash`) | `mcp__arcreel__*` (`:1241`) | AI-генерація сцен і візуалу, `cost_estimation`, `GenerationWorker`, експорт MP4/`Jianying` | Streamable-HTTP MCP на порту `1241` |
| **`agent-openreel`** | `opencode_local` (`deepseek-flash`) | `mcp__openreel__*` / `agent-runner` | Фінальний багатодоріжковий NLE-монтаж, переходи, титри, експорт у `outbox/` | Linux — контейнер `Xvfb`; macOS — нативний `OpenReel Desktop` (`host.docker.internal`) |
| **`agent-ffmpeg`** | `opencode_local` (`deepseek-flash`) або HTTP/MCP | Redis черга `worker-ffmpeg` / CLI | Перекодування, нарізка, вшивання `.srt`, стиснення прев'ю `<= 48 МБ` | Linux — `h264_nvenc`/`vaapi`; macOS — `h264_videotoolbox` (host) або `libx264` |
| **`agent-upscayl`** *(post-MVP)* | `opencode_local` (`deepseek-flash`) | `mcp__upscayl__*` (`:3910`) | 4× апскейл обкладинок і кадрів (7+ моделей, `-t` під VRAM, EXIF) | Linux — Docker Vulkan CLI; macOS — нативний MoltenVK/Metal CLI (`host.docker.internal:3910`) |
| **`agent-qa`** *(опціонально)* | `opencode_local` / `codex_local` (VLM: Gemini / GPT-6 Astra) | Read-only `/data/media/outbox` + `ffmpeg` frame extract | Перевірка 4–6 ключових кадрів, читабельності субтитрів і звуку перед `Approval` | Однаково на обох ОС |
| **`agent-ops`** *(опціонально)* | HTTP / `opencode_local` (`deepseek-flash`) | `mcp__docker_ops__*` | Діагностика логів, Thermal/Disk Guard, чистка `/data/media/tmp` | Linux — `nvidia-smi`/sysfs; macOS — `Beszel` / host-сенсори |

**Контракт результату в Paperclip Issue (`TaskBrief` → `SubagentResult`):**

```json
{
  "status": "completed | failed | needs_user_input",
  "decisions_made": [
    "Обрано рушій OmniVoice для української озвучки",
    "Субтитри експортовано у /data/media/working/reel_01.srt"
  ],
  "output_paths": ["/data/media/working/reel_01_voice.wav", "/data/media/working/reel_01.srt"],
  "preview_path": "/data/media/tmp/reel_01_preview.mp4",
  "cost": 0.02,
  "warnings": [],
  "error": null
}
```

### 1.4 Каталог інструментів `mcp-docker-ops` (Lifecycle Controller + Wake Router + Idle Reaper)

Always-On Python-сервіс `services/mcp-docker-ops/` ізолює Paperclip-агентів від сирого `/var/run/docker.sock` і поєднує 3 функції:

1. **Керування життєвим циклом (`start_service`, `stop_service`, `get_services_power_state`)** поверх `tecnativa/docker-socket-proxy` (та на macOS — поверх `host-lifecycle-helper.py :3999`).
2. **Wake-on-Demand Router:** приймає MCP/HTTP-виклики до вимкнених сервісів (`vaudio`, `arcreel`, `voicestudio`, `upscayl`, `openreel`), автоматично викликає `start_service`, чекає `healthy`, проксує запит і оновлює `last_active_at` у Redis.
3. **Idle Auto-Stop Reaper:** фоновий цикл (кожні 60 с), який зупиняє (`SIGTERM`, `t=30`) будь-який On-Demand сервіс, що простоює довше `idle_timeout_min` і має `busy_check == false`.

| Інструмент (`mcp__docker_ops__*`) | Призначення | Безпека / Автономність |
| :--- | :--- | :--- |
| `start_service(service_name, wait_healthy=True, timeout_sec=120)` | Вмикає сервіс із `ON_DEMAND_SERVICES`, за потреби зупиняє інший простоюючий `gpu_exclusive` сервіс, чекає `/health` | **Автономно**; тільки allowlist `ON_DEMAND_SERVICES` |
| `stop_service(service_name, stop_after_job=True, force=False)` | Перевіряє `busy_check`: якщо вільно — graceful stop (`SIGTERM`, `t=30`); якщо зайнято — ставить у чергу `stop_after_job=True` | **Автономно у простої**; `force=True` потребує `Approval` |
| `get_services_power_state` | Повертає енергостан (`running \| starting \| stopping \| stopped`), час простою, таймер до авто-сну | Тільки читання |
| `get_hardware_health` | Температура CPU/GPU/SoC, VRAM, RAM, вільне місце на `/data` | Linux — sysfs/`nvidia-smi`; macOS — `Beszel` / host-сенсори |
| `cleanup_temp_files` | Видалення файлів старше `N` годин у `/data/media/tmp` | Обмежено `tmp/`, не чіпає `inbox`/`outbox` |

### 1.5 Інтеграція з Telegram (`services/telegram-bot/` — Always-On Bridge до `Paperclip`)

Легкий Python/Node-сервіс `services/telegram-bot/` працює у складі Always-On Core як міст між телефоном користувача та API `Paperclip`:

- **Транспорт і безпека:** режим `long-polling` (лише вихідний HTTPS до Telegram Bot API, без відкритих портів на роутері) + жорсткий whitelist `TELEGRAM_ALLOWED_CHAT_IDS` (чужі чати ігноруються до звернення в `Paperclip`).
- **Вхідні команди (текст, посилання, голос `.ogg`):**
  - Текстові запити та посилання на відео автоматично створюють нову **Issue** у `Paperclip` (призначену на Продюсера / CEO).
  - Голосові повідомлення (`.ogg`) розшифровуються через `VoiceStudio` (або хмарний STT fallback, якщо `VoiceStudio` спить) і передаються як текст Issue.
- **Вихідні сповіщення, прев'ю та Approvals:**
  - Повідомлення про ключові етапи (cold start сервісу, перехід у `Approval`, алерти Thermal/Disk Guard).
  - Доставка стисненого відео-прев'ю (`<= 48 МБ` через `sendVideo`, підготовленого `worker-ffmpeg`) разом із **inline-кнопками `Approve / Reject`**, які викликають `Paperclip` Approvals API (та підтвердження примусових дій `force=True`).

---

## Рівень 2: Медіасервіси та варіанти для Linux і macOS

### 2.1 `YAROVISION Vaudio` (`VidBee`, порт `27100`, Scale-to-Zero)

Детальний план інтеграції наведено у [vaudio-integration-plan.md](./vaudio-integration-plan.md).

- **Роль (вхідний етап):** завантаження відео та аудіо з 1000+ сайтів (YouTube, TikTok, Reels, подкасти) з вибором якості та cookies, первинна локальна транскрипція (100+ мов, діаризація) та AI-тези по транскрипту.
- **Інтерфейс:** **51 MCP-інструмент** на `/mcp` (авторизація через `VIDBEE_AUTOMATION_TOKEN` / handshake). Результати зберігаються у `/data/media/working` для передачі в `VoiceStudio` чи `OpenReel`.
- **Варіант Linux (`compose.linux.yml`):** Docker-сервіс `vaudio` (`restart: "no"`) у мережі `control-net`.
- **Варіант macOS (`compose.macos.yml` + Host):** нативний Desktop MCP у режимі `--background` (`http://host.docker.internal:27100/mcp`), керований через `Host Lifecycle Helper :3999` (перевірка `/ready` перед викликом `agent-vaudio`).

### 2.2 `YAROVISION Art` (`YV Art`, ex-`ArcReel`, порт `1241`, Scale-to-Zero Docker-native)

- **Режим життєвого циклу:** `restart: "no"`, у простої вимкнений (`0` МБ RAM). Cold start ~5–12 с. `busy_check`: опитування активних задач `GenerationWorker` / `final_cut`; `idle_timeout_min = 15`.
- **Роль:** створення коротких відео з ідей, сценаріїв, новел чи референсів (розкадровка, узгодженість персонажів, генерація кліпів, фінальне зведення MP4 або чернетка Jianying через `pyJianYingDraft`).
- **Підключення:** вбудований stateless **Streamable-HTTP MCP-сервер** (`server/remote_mcp.py`, порт `1241`) із Bearer-ключем `arc-*` через Wake Router (`http://mcp-docker-ops:8090/wake/arcreel/mcp`).
- **Локальний TTS:** `ArcReel` підключає `YAROVISION voice` як OpenAI-сумісний TTS (`/v1/audio/speech`).
- **Linux vs macOS:** на Linux працює із `cap_add: [NET_ADMIN]` для `bubblewrap` (`bwrap`); на macOS у Linux-VM за потреби запускається без вкладеної `bwrap`-пісочниці.

### 2.3 `YAROVISION Reels` (`YV Reels`, ex-`OpenReel Video`, Scale-to-Zero)

- **Роль:** фінальний багатодоріжковий NLE-монтаж, титри, переходи, кольорокорекція, вшивання субтитрів та експорт у `/data/media/outbox`.
- **Поверхні керування:** HTTP MCP-сервер `apps/desktop` (`OPENREEL_MCP_PORT`, bearer-токен у `~/.openreel/mcp-endpoint.json`) та headless CLI `packages/agent-runner`.
- **Варіант Linux (`compose.linux.yml`):** контейнер `openreel-desktop` (`services/workers/openreel-linux/Dockerfile`, `restart: "no"`) з `Xvfb`, `shm_size: "2gb"`, `ffmpeg` і GPU (`/dev/dri` або NVIDIA), або CLI `agent-runner`.
- **Варіант macOS (`compose.macos.yml` + Host):** нативний `OpenReel Desktop` на хості (Apple Silicon Metal / WebGPU / VideoToolbox / AudioUnit), керований `Host Lifecycle Helper :3999`, із підключенням по `http://host.docker.internal:${OPENREEL_MCP_PORT}`.

### 2.4 `YAROVISION voice` (ex-`VoiceStudio`, порт `3900`, Scale-to-Zero)

- **Роль:** закадровий голос і **zero-shot клонування** в 646 мовах (`OmniVoice`, `CosyVoice 3`, `IndexTTS 2.5`, `KittenTTS`, `MLX-Audio`), **відеодубляж** (`Demucs` + `WhisperX` + діаризація), `.srt` субтитри, аудіокниги M4B та Pro-експорт (`export_delivery_package`, `create_batch_report`, `project_revisions`, REST `/api/projects/*/preflight`).
- **Вбудований MCP-сервер (`backend/mcp_server.py`, `/mcp`, 27 інструментів) та drop-in API (`/v1/audio/*`, `/elevenlabs`):**
  - Обов’язкові змінні: `OMNIVOICE_SERVER_MODE=1`, `OMNIVOICE_API_KEY`, `OMNIVOICE_MCP_OUTPUT_MODE=files`, `OMNIVOICE_MCP_BASE_PATH=/data/media`, **`OMNIVOICE_MCP_ALLOWED_HOSTS=voicestudio,voicestudio:3900,yarovision-voice,yarovision-voice:3900,host.docker.internal,host.docker.internal:3900`**, а також `DEEPSEEK_API_KEY`, `DEEPSEEK_MODEL`, `DEEPSEEK_BASE_URL`.
  - `busy_check`: `GET /api/jobs?status=running`; `idle_timeout_min = 10`, `gpu_exclusive = true`.
- **Варіант Linux (`compose.linux.yml`):** локальна збірка `yarovision-voice:local` із `../voicestudio/deploy/Dockerfile` (`--gpus all` CUDA або ROCm) + `gpu:mutex`.
- **Варіант macOS (`compose.macos.yml` + Host):** рекомендовано нативний запуск на хості (`127.0.0.1:3900`) для **Apple Silicon MLX-Audio / MLX Whisper / MPS** (під керуванням `Host Lifecycle Helper :3999`), або Docker CPU-режим для легких TTS-задач.

### 2.5 `upscayl/upscayl` (AI-апскейлер 4×, порт `3910`, Scale-to-Zero — post-MVP)

- **Підхід:** легкий headless HTTP/MCP-воркер поверх `upscayl-bin` + 7 вбудованих 4× моделей (`ultrasharp-4x`, `remacri-4x`, `high-fidelity-4x` тощо) + `exiftool`, без Electron GUI. Підключається **після стабілізації MVP**.
- **Варіант Linux:** Docker-контейнер `worker-upscayl` із Vulkan GPU (`/dev/dri` або NVIDIA Vulkan ICD) + `gpu:mutex`.
- **Варіант macOS:** нативний `upscayl-bin` на хості (Apple Silicon **Metal / MoltenVK**) на `127.0.0.1:3910` через `Host Lifecycle Helper :3999`.

### 2.6 Допоміжні воркери (`worker-ffmpeg`, `worker-comfyui` — Scale-to-Zero)

- **`worker-ffmpeg`:** перекодування, нарізка, вшивання `.srt`, стиснення прев'ю `<= 48 МБ` (на Linux — `h264_nvenc`/`vaapi` у Docker; на macOS — `libx264` у Docker або нативний host-демон із `h264_videotoolbox`). Викликається через Redis/HTTP без витрат LLM-токенів.
- **`worker-comfyui` *(опціонально, `--profile ai`, post-MVP)*:** на Linux у Docker з CUDA; на macOS — нативний ComfyUI (MPS) через `host.docker.internal:8188`.

---

## Рівень 3: Інтерфейс керування (`Paperclip UI`) та моніторинг (`Beszel`)

1. **`Paperclip` React UI (замінює самописний FastAPI-дашборд):**
   - Відображає **Org Chart**, чергу **Issues**, живі логи запусків агентів, витрати **DeepSeek** по агентах, розклади **Routines** та чергу **Approvals**.
2. **`Beszel` (телеметрія заліза в реальному часі — рекомендовано після MVP):**
   - `beszel-hub` працює в Docker на обох ОС.
   - На Linux `beszel-agent` працює в Docker (`/sys`, `/proc`, `nvidia-smi`); на macOS встановлюється **нативно** (Homebrew + `launchd`) для зчитування реальних температур Apple Silicon SoC.

---

## Рівень 4: Віддалений доступ із телефона поза домом

| Спосіб | Варіант Linux | Варіант macOS | Плюси / Мінуси |
| :--- | :--- | :--- | :--- |
| **1. Tailscale** *(Рекомендовано для старту)* | Контейнер `tailscale` у `edge-net` або системний `tailscaled` | Нативний **Tailscale.app** + `tailscale serve` | Без домену й відкритих портів на роутері; доступ лише з ваших пристроїв |
| **2. Cloudflare Tunnel (`cloudflared`)** | Контейнер `cloudflared` у `edge-net` | Контейнер `cloudflared` у `edge-net` | Доступ по HTTPS із будь-якого браузера; обов'язково закрити **Cloudflare Access** |
