# Домашній відеосервер на ноутбуці — Специфікація та план реалізації

Ця директорія містить архітектурну специфікацію, опис компонентів і поетапний план реалізації домашнього відеосервера на базі ноутбука під керуванням **ієрархічної мультиагентної системи в DeepSeek Harness (`dsh`)**: головний **Оркестратор** делегує задачі ефемерним **спеціалізованим субагентам сервісів** (`ctx.subagents`, де кожен агент відповідає за свій сервіс, знає принцип його роботи та сам приймає технічні рішення), із довготривалою **MCP-пам'яттю**, режимом **Scale-to-Zero** та підтримкою **двох варіантів платформи: Linux і macOS**.

## Концепція системи (3 рівні + Scale-to-Zero)

Уся система працює за принципом **Scale-to-Zero (On-Demand Container Lifecycle)**: постійно запущений лише легкий **Always-On Core** (~300–500 МБ RAM, ~0% GPU), а всі важкі медіа-контейнери за замовчуванням **вимкнені (`0` МБ RAM/VRAM, `0%` CPU)** і автоматично вмикаються оркестратором лише тоді, коли приходить відповідна задача, та вимикаються після завершення або по таймауту простою.

1. **Рівень керування (`DeepSeek Harness`: Оркестратор → субагенти сервісів + `MCP Memory` + `docker-socket-proxy` — Always-On):**
   - **Головний Оркестратор (`dsh-orchestrator`)** працює в Docker на Node.js 24.9+, спілкується з користувачем через Telegram (`long-polling`) та `dsh web` (за `Tailscale` / `Cloudflare Access`), тримає довготривалий контекст через **MCP Memory** (`@modelcontextprotocol/server-memory` або `Cognee`) і керує життєвим циклом контейнерів через **`mcp-docker-ops`** (Lifecycle Controller + Wake Router + Idle Reaper поверх `tecnativa/docker-socket-proxy`).
   - **Спеціалізовані субагенти сервісів (1 сервіс = 1 агент-експерт через `ctx.subagents` / `@deepseek-ai/dsh-subagent-dsh-sdk`):** запускаються ефемерно в ізольованих дочірніх процесах лише на час підзадачі (`0` МБ RAM у простої). Кожен субагент (`agent-arcreel`, `agent-openreel`, `agent-voicestudio`, `agent-upscayl`, `agent-ffmpeg`, `agent-ops`) має власний `AGENT.md`, `SKILL.md` і `profile.cordis.yml` із доступом **лише до свого сервісу**, знає його внутрішню архітектуру й сам вирішує, як оптимально виконати задачу (модель, пресет, кодек, параметри VRAM).
   - **Мозок агентів:** хмарні OpenAI-сумісні LLM API (сильніша reasoning-модель для Оркестратора/`agent-arcreel`, швидка й дешева для вузьких виконавців), щоб не витрачати VRAM ноутбука.
2. **Рівень медіасервісів (`ArcReel` + `OpenReel Video` + `VoiceStudio` + `Upscayl` + `FFmpeg` + нові сервіси — On-Demand / Scale-to-Zero, `restart: "no"`):**
   - **`ArcReel/ArcReel`** — Docker-native AI-відеостудія (FastAPI + React 19 + черга `GenerationWorker` + FFmpeg + `pyJianYingDraft`, порт `1241`) із вбудованим **Streamable-HTTP MCP-сервером** (`server/remote_mcp.py`).
   - **`Augani/openreel-video`** — NLE-відеоредактор (CapCut/Premiere-альтернатива) з локальним **HTTP MCP-сервером** (`apps/desktop`) та headless CLI (`packages/agent-runner`). На **Linux** запускається у Docker (`Xvfb` + GPU), на **macOS** — нативно на хості (Apple Silicon Metal/VideoToolbox) із підключенням `dsh` через `host.docker.internal`.
   - **`YAROVISION voice` (ex-`VoiceStudio`)** — локальна альтернатива ElevenLabs (власна збірка з `../voicestudio/deploy/Dockerfile`, образ `yarovision-voice:local`, порт `3900`, внутрішній сервіс `voicestudio` та змінні `OMNIVOICE_*`) для озвучки, клонування й дизайну голосу в 646 мовах, відеодубляжу (Demucs + WhisperX + діаризація), транскрипції, аудіокниг M4B та виробничих інструментів (Preflight, Delivery Packages, Batch-звіти, Revision History) **on-demand (за потребою)**. Має вбудований **MCP-сервер** (27 інструментів на `/mcp`) і drop-in API OpenAI/ElevenLabs, що дозволяє `ArcReel` використовувати його як безкоштовний локальний TTS, а агенту — розшифровувати голос і робити субтитри без окремого `worker-transcribe`.
   - **`upscayl/upscayl`** — локальний AI-апскейлер зображень і кадрів на базі **Real-ESRGAN / NCNN Vulkan** (`upscayl-bin` + 7 вбудованих 4× моделей + `exiftool`, headless-воркер на порту `3910`, Scale-to-Zero) для збільшення роздільної здатності обкладинок, референсів, ключових кадрів `ArcReel` та пакетів кадрів із `worker-ffmpeg` без Electron-вікна.
   - **Допоміжні й нові Docker-сервіси** (`worker-ffmpeg`, опціонально `worker-comfyui` і будь-які майбутні сервіси за стандартом: *контейнер + спільний `/data/media` + MCP/API + `SKILL.md`*).
3. **Рівень моніторингу та віддаленого доступу (`Beszel` + `FastAPI` дашборд + `Tailscale` / `Cloudflare Tunnel`):**
   - **Beszel** збирає реальні температури CPU/GPU/SoC, VRAM, RAM і стан SSD (на Linux — агент у Docker; на macOS — нативний `beszel-agent` на хості).
   - Власний **`FastAPI` дашборд** показує статуси контейнерів, живий прогрес черг рендеру, логи викликів `dsh` та кнопки ручного перезапуску.
   - Доступ поза домом — через `Tailscale` або `Cloudflare Tunnel + Access`.

## Навігація по документах

- **[architecture.md](file:///Users/kostantinkrivula/Desktop/harness/spec/architecture.md)** — схема компонентів (Mermaid), архітектура Compose-оверлеїв (`docker-compose.yml` + `compose.linux.yml` / `compose.macos.yml`), мережева сегментація, модель безпеки, термозахист і ресурсні обмеження для Linux і macOS.
- **[components.md](file:///Users/kostantinkrivula/Desktop/harness/spec/components.md)** — специфікація `DeepSeek Harness`, структура `.dsh/skills/*/SKILL.md`, стандарт підключення нових Docker-сервісів, пам'ять агента, інтеграція `ArcReel`, `OpenReel Video` (Linux vs macOS), `YAROVISION voice` (on-demand озвучка, клонування, дубляж, транскрибація, Pro-інструменти, MCP), `Upscayl` (headless `upscayl-bin`), `worker-ffmpeg`, дашборд моніторингу та шлюзи доступу.
- **[implementation-plan.md](file:///Users/kostantinkrivula/Desktop/harness/spec/implementation-plan.md)** — поетапний план реалізації (**Phase 0 – Phase 6**) із явними гілками **Варіант Linux** та **Варіант macOS** на кожному етапі, таблицею ADR та матрицею ризиків.

## Пропонована структура майбутнього репозиторію

```text
.
├── docker-compose.yml            # Спільна база стеку (dsh, ArcReel, Redis, proxy, dashboard, Beszel Hub)
├── compose.linux.yml             # Linux-оверлей (NVIDIA/VAAPI GPU, OpenReel Xvfb, Beszel Agent, Tailscale у Docker)
├── compose.macos.yml             # macOS-оверлей (host.docker.internal міст, налаштування bwrap, без GPU VM)
├── .env.example                  # Шаблон змінних середовища, API-ключів і токенів MCP
├── spec/                         # Технічна специфікація та план реалізації
│   ├── README.md
│   ├── architecture.md
│   ├── components.md
│   └── implementation-plan.md
├── .dsh/
│   ├── agents/                   # Профілі спеціалізованих субагентів сервісів (ctx.subagents / dsh-sdk)
│   │   ├── arcreel/              # AGENT.md + SKILL.md + profile.cordis.yml (лише MCP ArcReel)
│   │   ├── openreel/             # AGENT.md + SKILL.md + profile.cordis.yml (лише OpenReel MCP/CLI)
│   │   ├── voicestudio/          # AGENT.md + SKILL.md + profile.cordis.yml (лише VoiceStudio MCP/API)
│   │   ├── upscayl/              # AGENT.md + SKILL.md + profile.cordis.yml (лише Upscayl MCP/CLI)
│   │   ├── ffmpeg/               # AGENT.md + SKILL.md + profile.cordis.yml (лише worker-ffmpeg/Redis)
│   │   └── ops/                  # AGENT.md + SKILL.md + profile.cordis.yml (лише mcp-docker-ops)
│   └── skills/                   # Спільні кроссервісні скіли Оркестратора (наприклад, мультикрокові пайплайни)
│       └── media-pipeline/SKILL.md # Координація: ArcReel → VoiceStudio → Upscayl → OpenReel/FFmpeg
├── config/
│   ├── dsh/
│   │   ├── cordis.yml            # Налаштування Оркестратора (LLM, Telegram, ctx.subagents, UI)
│   │   └── mcp.yml               # Реєстр MCP-серверів (прив'язується до конкретних субагентів за allowlist)
│   ├── beszel/                   # Налаштування Beszel Hub
│   ├── homepage/                 # Опціональна панель Homepage (--profile ops)
│   └── cloudflared/              # Конфігурація Cloudflare Tunnel (якщо обрано замість Tailscale)
├── services/
│   ├── common/                   # Спільні Pydantic-схеми завдань, SQLite WAL моделі, Redis gpu_mutex
│   ├── mcp-docker-ops/           # Тонкий MCP-сервер поверх docker-socket-proxy та телеметрії заліза
│   ├── dashboard/                # FastAPI бекенд (REST + WebSocket) та мобільний фронтенд
│   └── workers/
│       ├── ffmpeg/               # Воркер монтажу, перекодування, прев'ю
│       ├── upscayl/              # Headless обгортка над upscayl-bin + 7 моделей + exiftool (Linux Docker)
│       ├── transcribe/           # Опціональний воркер Whisper STT / .srt субтитрів
│       ├── comfyui/              # Опціональний GPU-воркер ComfyUI (--profile ai, переважно Linux)
│       └── openreel-linux/       # Dockerfile (Electron + Xvfb + ffmpeg) для Linux-варіанту OpenReel
├── data/                         # Персистентні дані (поза git)
│   ├── media/
│   │   ├── inbox/                # Вхідні медіаматеріали
│   │   ├── working/              # Проміжні файли активного рендеру
│   │   ├── outbox/               # Готові відео та проєкти
│   │   └── tmp/                  # Тимчасові артефакти й прев'ю (TTL-очищення)
│   ├── arcreel/                  # База даних, асети й проєкти ArcReel
│   ├── voicestudio/              # Профілі голосів, кеш моделей, SQLite VoiceStudio
│   ├── models/
│   │   └── upscayl/              # Кастомні NCNN моделі (.param / .bin) для Upscayl
│   ├── memory/                   # Персистентний граф / база довготривалої пам'яті агента
│   ├── db/                       # SQLite (WAL) черги воркерів і аудит-логу
│   └── backups/                  # Локальні резервні копії БД, скілів і конфігурацій
└── scripts/
    ├── linux/
    │   ├── check-host.sh         # Перевірка Docker Engine, NVIDIA/VAAPI GPU, lm-sensors, lid switch
    │   └── install-services.sh   # Підготовка директорій та systemd автозапуску
    ├── macos/
    │   ├── check-host.sh         # Перевірка OrbStack/Docker, OpenReel Desktop MCP, Homebrew-сенсорів
    │   ├── host-lifecycle-helper.py # Опціональний allowlist-міст (127.0.0.1:3999) для start/stop нативних macOS-додатків
    │   └── setup-host-agents.sh  # Запуск нативних beszel-agent, Tailscale та caffeinate/pmset
    └── backup-db.sh              # Спільний скрипт резервного копіювання БД, пам'яті та .dsh/skills
```

## Зведене порівняння: Варіант Linux vs Варіант macOS

| Аспект системи | Варіант Linux (`compose.linux.yml`) | Варіант macOS (`compose.macos.yml` + Host) |
| :--- | :--- | :--- |
| **Docker-рантайм** | Нативний **Docker Engine + Compose v2** (без VM, без оверхеду) | **OrbStack** *(рекомендовано, швидкий і легкий)* або Docker Desktop (Linux VM) |
| **Команда запуску** | `docker compose -f docker-compose.yml -f compose.linux.yml up -d` | `docker compose -f docker-compose.yml -f compose.macos.yml up -d` |
| **DeepSeek Harness (`dsh` + `ctx.subagents`)** | Контейнер у Compose (Node.js 24.9+): Оркестратор Always-On + ефемерні субагенти з `PLATFORM=linux` | Контейнер у Compose (Node.js 24.9+): Оркестратор Always-On + ефемерні субагенти з `PLATFORM=macos` |
| **Субагенти сервісів (`.dsh/agents/*`)** | Знають Linux-інструменти (`NVENC`/`VAAPI`, CUDA, Vulkan `upscayl-bin`, `Xvfb` OpenReel) і звертаються до контейнерів у `control-net` | Знають macOS-інструменти (`VideoToolbox`, `MLX-Audio`/`MLX Whisper`, MoltenVK `upscayl-bin`, нативний `OpenReel`) і ходять через `host.docker.internal` |
| **ArcReel (`port 1241`)** | Повністю в Docker (`bwrap` працює нативно з `NET_ADMIN`/seccomp) | У Docker (перевірити підтримку user namespaces для `bwrap` у VM або вимкнути вкладену пісочницю `bwrap` всередині контейнера) |
| **OpenReel Video** | Контейнер `apps/desktop` з **`Xvfb` + GPU passthrough** (`/dev/dri` або NVIDIA) або CLI `agent-runner` | **Нативно на хості macOS** (`OpenReel Desktop` із повним Metal/WebGPU/VideoToolbox/AU) + підключення `dsh` по HTTP MCP через `host.docker.internal` |
| **`YAROVISION voice` (`voicestudio`, `port 3900`)** | Локальна збірка `yarovision-voice:local` із `../voicestudio/deploy/Dockerfile` у Docker з **CUDA (`--gpus all`)** або **ROCm**; `OMNIVOICE_MCP_ALLOWED_HOSTS` + `OMNIVOICE_SERVER_MODE=1`; запуск on-demand (`restart: "no"`) | **Варіант A:** локальна Docker-збірка на CPU (`lib` / `sherpa-onnx`). **Варіант B *(рекомендовано)*:** нативно на хості macOS (`127.0.0.1:3900`) з **Apple Silicon MLX-Audio / MLX Whisper / MPS** + доступ із Docker через `host.docker.internal:3900` (`OMNIVOICE_MCP_ALLOWED_HOSTS`) |
| **Upscayl (`upscayl-bin`, `port 3910`)** | Легкий headless Docker-контейнер `worker-upscayl` із **Vulkan GPU** (`/dev/dri` або NVIDIA Vulkan ICD), без Electron і `Xvfb`; Scale-to-Zero (`restart: "no"`) | **Нативно на хості macOS** (`upscayl-bin` через **Apple Silicon Metal / MoltenVK** — бо у Linux VM Docker немає Vulkan GPU) + `host-lifecycle-helper.py` на `host.docker.internal:3910` |
| **FFmpeg / ComfyUI** | Контейнери в Docker з апаратним GPU (`NVENC`/`VAAPI`, CUDA); транскрибацію бере на себе `VoiceStudio` | `worker-ffmpeg` у Docker (CPU `libx264`) **або** нативний host-сервіс (Apple Silicon `h264_videotoolbox`) через Redis/HTTP; транскрибацію бере `VoiceStudio` |
| **Моніторинг заліза (`Beszel`)** | `beszel-hub` + `beszel-agent` у Docker із монтуванням `/sys`, `/proc` і `nvidia-smi` | `beszel-hub` у Docker + **нативний `beszel-agent` на macOS** (Homebrew/launchd) для реальних температур MacBook |
| **Термо- та живлення-менеджмент** | `systemd-logind` (`HandleLidSwitch=ignore`) + `lm-sensors` / `nvidia-smi` | `pmset` / `caffeinate` (робота із закритою кришкою від мережі) + `macmon` / `powermetrics` / Beszel |
| **Керування життєвим циклом (Scale-to-Zero)** | Усі важкі сервіси (`arcreel`, `voicestudio`, `openreel-desktop`, `worker-*`) — Docker-контейнери з `restart: "no"`; `mcp-docker-ops` вмикає/вимикає їх через `docker-socket-proxy` (`0` МБ RAM/VRAM у простої) | Docker-контейнери (`arcreel`, `worker-ffmpeg`, CPU `voicestudio`) керуються через `docker-socket-proxy` + OrbStack динамічно повертає RAM; нативні `OpenReel`/MLX `VoiceStudio` — через опціональний `host-lifecycle-helper.py` (`host.docker.internal:3999`) |
| **Віддалений доступ** | Контейнер `tailscale` або `cloudflared` у `edge-net` | Нативний **Tailscale.app** + `tailscale serve` **або** контейнер `cloudflared` у Docker |

## Чекліст відкритих рішень (Decision Matrix)

Перед початком кодування **Phase 1** потрібно зафіксувати 5 параметрів:

| № | Рішення | Варіанти | Рекомендація за замовчуванням |
| :--- | :--- | :--- | :--- |
| 1 | **Цільова ОС ноутбука** | **Linux** (`Ubuntu/Debian`) vs **macOS** (`Apple Silicon`) | Вибрати один із двох оверлеїв (`compose.linux.yml` або `compose.macos.yml`); структура підтримує перенесення між ними |
| 2 | **Набір медіасервісів на старті** | `ArcReel` (AI-студія), `OpenReel Video` (NLE), `VoiceStudio` (голос/дубляж/STT), `Upscayl` (AI-апскейл 4×), `worker-ffmpeg`, `worker-comfyui` | **MVP:** `ArcReel` + `worker-ffmpeg` + `VoiceStudio` + `Upscayl` (усе в режимі Scale-to-Zero); далі підключити `OpenReel` |
| 3 | **Довготривала пам'ять `dsh`** | `@modelcontextprotocol/server-memory` vs **`Cognee`** (граф знань + векторний пошук) | Старт із **`server-memory`** (мінімум RAM і миттєвий сетап); перехід на `Cognee` при зростанні кількості проєктів і медіа-архівів |
| 4 | **Хмарний LLM-провайдер** | DeepSeek API vs **OpenRouter** vs Gemini API (OpenAI-compatible шлюз) | **OpenRouter** або **DeepSeek API** — без локального споживання VRAM і з легким перемиканням моделей |
| 5 | **Віддалений доступ із телефона** | **Tailscale** vs **Cloudflare Tunnel (`cloudflared`) + Access** vs WireGuard + VPS | **Tailscale** для приватного запуску за 5 хв; **Cloudflare Tunnel + Access**, якщо потрібен доступ по власному домену без VPN-клієнта |
