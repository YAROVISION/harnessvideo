# Домашня фабрика відеорілсів на ноутбуці — Специфікація та план реалізації

Ця директорія містить узгоджену архітектурну специфікацію, опис компонентів, матрицю ролей і поетапний план реалізації домашньої фабрики відеорілсів на базі ноутбука під керуванням **`Paperclip`** (головний оркестратор) та **`DeepSeek`** (основний LLM-рушій для головних агентів):

- **`Paperclip`** закриває рівень оркестрації (Org Chart, Issues з атомарним checkout, Routines & Schedules, Budget & Cost Controls, Approvals / Review Gates, React UI та Runtime Skill Injection).
- **`DeepSeek`** виконує головних агентів: Продюсера / Оркестратора (через `claude_local` з Anthropic-сумісним ендпоінтом або `opencode_local`) та вузьких сервісних агентів (`agent-vaudio`, `agent-voicestudio`, `agent-arcreel`, `agent-openreel`, `agent-ffmpeg`, `agent-upscayl` через `opencode_local` / `hermes_local` на швидкій моделі `deepseek-flash` / `deepseek-chat`).
- Усі важкі медіасервіси працюють за принципом **Scale-to-Zero (On-Demand)** із **`gpu:mutex`**, спільним сховищем **`/data/media`** та підтримкою **Linux** і **macOS (Apple Silicon)**.

---

## Навігація по документах (`harness/spec/`)

| Документ | Призначення |
| :--- | :--- |
| **[README.md](./README.md)** | Огляд концепції (`Paperclip` + `DeepSeek` + Scale-to-Zero), структура проєкту, порівняння Linux vs macOS та матриця рішень |
| **[architecture.md](./architecture.md)** | Схема компонентів (Mermaid), ієрархія `Paperclip → DeepSeek-агенти`, цикл Scale-to-Zero, мережева сегментація, безпека й термозахист |
| **[components.md](./components.md)** | Специфікація `Paperclip` + адаптерів `DeepSeek`, `mcp-docker-ops`, медіасервісів (`Vaudio`, `VoiceStudio`, `ArcReel`, `OpenReel`, `Upscayl`, `FFmpeg`), `Beszel` і віддаленого доступу |
| **[implementation-plan.md](./implementation-plan.md)** | Поетапний план реалізації (**Phase 0 – Phase 6**) з **MVP-першим підходом**, гілками Linux/macOS, ADR та матрицею ризиків |
| **[paperclip-evaluation.md](./paperclip-evaluation.md)** | Архітектурна оцінка переходу з початкового `dsh` на `Paperclip`, закриття інфраструктурних задач і критичні ризики |
| **[paperclip-agent-roles.md](./paperclip-agent-roles.md)** | Оргструктура агентів у `Paperclip`, вибір адаптерів (`opencode_local`, `hermes_local`, `claude_local`, `codex_local`) і розподіл моделей `DeepSeek` |
| **[paperclip-vs-gpt6-astra.md](./paperclip-vs-gpt6-astra.md)** | Порівняння підходів: чиста підписка GPT-6 Astra vs фабрика `Paperclip + DeepSeek + локальні сервіси` |
| **[vaudio-integration-plan.md](./vaudio-integration-plan.md)** | План підключення `YAROVISION Vaudio (VidBee)` на порту `27100` як `agent-vaudio` у `Paperclip` |
| **[api-keys-setup-guide.md](./api-keys-setup-guide.md)** | Покрокова інструкція з підключення API-ключів `OpenRouter` (для `YAROVISION Art`) та `GPT-6 Astra` (для `Paperclip`) |

---

## Концепція системи (3 рівні + Scale-to-Zero)

Уся система працює за принципом **Scale-to-Zero (On-Demand Lifecycle)**: постійно запущений лише легкий **Always-On Core** (~300–600 МБ RAM, ~0% GPU), а всі важкі медіасервіси за замовчуванням **вимкнені (`0` МБ RAM/VRAM, `0%` CPU)** і автоматично вмикаються перед виконанням задачі та вимикаються після завершення або по таймауту простою.

1. **Рівень керування (`Paperclip` + `DeepSeek`-агенти + `mcp-docker-ops` — Always-On Core):**
   - **Оркестратор (`Paperclip` Server + React UI):** керує оргструктурою (Org Chart), чергою задач (**Issues** з атомарним checkout), розкладами (**Routines**), лімітами бюджету (**Budget Controls**) та ручним затвердженням перед публікацією (**Approvals / Review Gates**).
   - **Telegram-бот (`services/telegram-bot/` — Always-On Bridge до `Paperclip`):** працює через `long-polling` без відкритих портів (з `TELEGRAM_ALLOWED_CHAT_IDS`), приймає текст/посилання/голосові `.ogg`, створює Issues у `Paperclip`, надсилає відео-прев'ю (`<= 48 МБ`) та дає inline-кнопки для `Approval`.
   - **Головні агенти на базі `DeepSeek`:**
     - **Продюсер / Оркестратор (CEO):** адаптер `opencode_local` або `claude_local` (`https://api.deepseek.com/anthropic`), модель `deepseek-v4-pro` / `deepseek-reasoner` (або опціонально Claude / GPT-6 Astra). Планує пайплайн, створює підзадачі (Issues) і контролює бюджет.
     - **Сервісні агенти (`agent-vaudio`, `agent-voicestudio`, `agent-arcreel`, `agent-openreel`, `agent-ffmpeg`, post-MVP `agent-upscayl`):** адаптер `opencode_local` або `hermes_local` (`https://api.deepseek.com`), модель `deepseek-flash` / `deepseek-chat`. Кожен агент отримує власний `SKILL.md` і доступ лише до свого MCP/CLI.
     - **QA-агент (`agent-qa`, опціонально):** мультимодальна VLM-перевірка ключових кадрів, читабельності субтитрів і звуку перед фінальним `Approval` у Paperclip.
   - **Керування життєвим циклом (`mcp-docker-ops` + `Host Lifecycle Helper`):** на Linux вмикає/вимикає Docker-контейнери через `tecnativa/docker-socket-proxy` (Wake Router + Idle Reaper); на macOS додатково керує нативними хост-сервісами (`Vaudio`, `VoiceStudio MLX`, `OpenReel Desktop`, `upscayl-bin`) через `host-lifecycle-helper.py` (`127.0.0.1:3999`).

2. **Рівень медіасервісів (`Vaudio` + `VoiceStudio` + `ArcReel` + `OpenReel` + `Upscayl` + `FFmpeg` — On-Demand / Scale-to-Zero):**
   - **`YAROVISION Vaudio` (`VidBee`, порт `27100`)** — вхідний етап: завантаження відео/аудіо з 1000+ сайтів (YouTube, TikTok, Reels) із cookies, первинна транскрипція та вижимка через MCP (51 інструмент).
   - **`YAROVISION voice` (ex-`VoiceStudio`, порт `3900`)** — озвучка, zero-shot клонування голосу (646 мов), відеодубляж (`Demucs` + `WhisperX` + діаризація), `.srt` субтитри, аудіокниги M4B та Pro-експорт (`27` MCP-інструментів на `/mcp` + drop-in API OpenAI/ElevenLabs для `ArcReel`).
   - **`YAROVISION Art` (`YV Art`, ex-`ArcReel`, порт `1241`)** — AI-відеостудія (розкадровка, генерація сцен, черга `GenerationWorker`, FFmpeg / `pyJianYingDraft`, Streamable-HTTP MCP `server/remote_mcp.py`).
   - **`YAROVISION Reels` (`YV Reels`, ex-`OpenReel Video`)** — NLE-відеоредактор для фінального монтажу, субтитрів і експорту в `/data/media/outbox` (HTTP MCP `apps/desktop` та CLI `packages/agent-runner`). На Linux — Docker (`Xvfb` + GPU); на macOS — нативно на хості (Metal/VideoToolbox).
   - **`upscayl/upscayl` (`upscayl-bin`, порт `3910`, post-MVP)** — headless AI-апскейлер 4× (Real-ESRGAN / NCNN Vulkan на Linux або MoltenVK/Metal на macOS) для обкладинок і кадрів.
   - **`worker-ffmpeg` / `worker-comfyui`** — детермінований рендер, нарізка, вшивання субтитрів і генерація прев'ю (викликається як MCP/HTTP/Redis-інструмент без зайвих витрат LLM-токенів).

3. **Рівень моніторингу та віддаленого доступу (`Beszel` + `Tailscale` / `Cloudflare Tunnel`):**
   - **Paperclip React UI** повністю замінює самописний вебдашборд черг, логів запусків, оргструктури та витрат LLM.
   - **Beszel** збирає реальні температури CPU/GPU/SoC, VRAM, RAM і стан SSD (на Linux — агент у Docker; на macOS — нативний `beszel-agent` на хості).
   - Віддалений доступ із телефона поза домом — через `Tailscale` або `Cloudflare Tunnel + Access`.

---

## Пропонована структура репозиторію

```text
.
├── docker-compose.yml            # Спільна база стеку (Paperclip, ArcReel, Redis, proxy, Beszel Hub)
├── compose.linux.yml             # Linux-оверлей (NVIDIA/VAAPI GPU, OpenReel Xvfb, worker-upscayl, Beszel Agent, Tailscale)
├── compose.macos.yml             # macOS-оверлей (host.docker.internal міст, без GPU VM)
├── .env.example                  # Шаблон змінних середовища (DEEPSEEK_API_KEY, PAPERCLIP_*, MCP токени)
├── spec/                         # Технічна специфікація та план реалізації (8 узгоджених документів)
│   ├── README.md
│   ├── architecture.md
│   ├── components.md
│   ├── implementation-plan.md
│   ├── paperclip-evaluation.md
│   ├── paperclip-agent-roles.md
│   ├── paperclip-vs-gpt6-astra.md
│   └── vaudio-integration-plan.md
├── .dsh/
│   ├── agents/                   # Базові профілі й SKILL.md (переносяться у Paperclip Skill Studio / Runtime)
│   │   └── voicestudio/          # Готовий еталонний профіль (AGENT.md, SKILL.md, references/)
│   └── skills/                   # Кроссервісні скіли пайплайнів
│       └── court-decision-reel/  # Алгоритм створення рілсу за судовим рішенням (+ аутро lexis.blog)
├── config/
│   ├── paperclip/                # Конфігурація адаптерів (opencode_local, claude_local, hermes_local), MCP та ролей
│   ├── beszel/                   # Налаштування Beszel Hub
│   └── cloudflared/              # Конфігурація Cloudflare Tunnel (якщо обрано замість Tailscale)
├── services/
│   ├── common/                   # Спільні схеми завдань, Redis gpu:mutex, політика ON_DEMAND_SERVICES
│   ├── mcp-docker-ops/           # MCP-сервер поверх docker-socket-proxy (Wake Router + Idle Reaper + Thermal Guard)
│   ├── telegram-bot/             # Always-On Telegram Bridge до Paperclip API (Issues, прев'ю <= 48 МБ, Approvals)
│   └── workers/
│       ├── ffmpeg/               # Воркер монтажу, перекодування, прев'ю (або HTTP/MCP-обгортка)
│       ├── upscayl/              # Headless обгортка над upscayl-bin + 7 моделей + exiftool (Linux Docker)
│       ├── comfyui/              # Опціональний GPU-воркер ComfyUI (--profile ai, переважно Linux)
│       └── openreel-linux/       # Dockerfile (Electron + Xvfb + ffmpeg) для Linux-варіанту OpenReel
├── data/                         # Персистентні дані (поза git)
│   ├── media/
│   │   ├── inbox/                # Вхідні медіаматеріали (у т.ч. завантаження з Vaudio)
│   │   ├── working/              # Проміжні файли активного рендеру
│   │   ├── outbox/               # Готові відео та проєкти після QA/Approval
│   │   └── tmp/                  # Тимчасові артефакти й прев'ю (TTL-очищення)
│   ├── paperclip/                # База даних Paperclip (Issues, Org Chart, Routines, Costs, Logs)
│   ├── arcreel/                  # База даних, асети й проєкти ArcReel
│   ├── voicestudio/              # Профілі голосів, кеш моделей, SQLite VoiceStudio
│   ├── models/upscayl/           # Кастомні NCNN моделі (.param / .bin) для Upscayl
│   ├── memory/                   # Довготривала пам'ять (опціонально Cognee / server-memory)
│   └── backups/                  # Локальні резервні копії БД, скілів і конфігурацій
└── scripts/
    ├── linux/
    │   ├── check-host.sh         # Перевірка Docker Engine, NVIDIA/VAAPI GPU, Vulkan, lm-sensors, lid switch
    │   └── install-services.sh   # Підготовка директорій та systemd автозапуску
    ├── macos/
    │   ├── check-host.sh         # Перевірка OrbStack/Docker, Vaudio, OpenReel, VoiceStudio MLX, upscayl-bin
    │   ├── host-lifecycle-helper.py # Allowlist-міст (127.0.0.1:3999) для start/stop нативних macOS-додатків
    │   └── setup-host-agents.sh  # Запуск нативних beszel-agent, Tailscale та caffeinate/pmset
    └── backup-db.sh              # Спільний скрипт резервного копіювання БД Paperclip, сервісів і скілів
```

---

## Зведене порівняння: Варіант Linux vs Варіант macOS

| Аспект системи | Варіант Linux (`compose.linux.yml`) | Варіант macOS (`compose.macos.yml` + Host) |
| :--- | :--- | :--- |
| **Docker-рантайм** | Нативний **Docker Engine + Compose v2** | **OrbStack** *(рекомендовано)* або Docker Desktop |
| **Команда запуску** | `docker compose -f docker-compose.yml -f compose.linux.yml up -d` | `docker compose -f docker-compose.yml -f compose.macos.yml up -d` |
| **Оркестратор `Paperclip` + `DeepSeek` адаптери** | Нативно на хості або в контейнері (Node.js/pnpm) + локальні CLI-адаптери (`opencode_local` / `hermes_local` / `claude_local`) із `DEEPSEEK_API_KEY` | Нативно на хості macOS (або в Docker) + локальні CLI-адаптери (`opencode_local` / `hermes_local` / `claude_local`), щоб без перешкод працювати з хостовими `SKILL.md`, `/data/media` та MCP |
| **Vaudio (`VidBee`, `port 27100`)** | Docker-сервіс у `control-net` (`restart: "no"`) | Нативний Desktop MCP на хості (`http://host.docker.internal:27100/mcp` + `VIDBEE_AUTOMATION_TOKEN`) під керуванням `Host Lifecycle Helper` |
| **YAROVISION voice (`voicestudio`, `port 3900`)** | Локальна збірка `yarovision-voice:local` із CUDA (`--gpus all`) або ROCm; `OMNIVOICE_MCP_ALLOWED_HOSTS` | **Рекомендовано нативно на хості (`127.0.0.1:3900`)** з **Apple Silicon MLX-Audio / MLX Whisper / MPS** (або CPU Docker-контейнер) |
| **YAROVISION Art (`arcreel`, `port 1241`)** | Повністю в Docker (`bwrap` працює нативно з `NET_ADMIN`/seccomp) | У Docker (без вкладеної `bwrap`-пісочниці в Linux VM, якщо обмежує user namespaces) |
| **YAROVISION Reels (`openreel`)** | Контейнер `apps/desktop` з `Xvfb` + GPU або CLI `agent-runner` | **Нативно на хості macOS** (`OpenReel Desktop` із Metal/WebGPU/VideoToolbox) + HTTP MCP через `host.docker.internal` |
| **Upscayl (`upscayl-bin`, `port 3910`, post-MVP)** | Легкий headless Docker-контейнер `worker-upscayl` із Vulkan GPU (`/dev/dri` / NVIDIA) | **Нативно на хості macOS** (`upscayl-bin` через Apple Silicon Metal / MoltenVK) + `Host Lifecycle Helper` |
| **FFmpeg / ComfyUI** | Контейнери в Docker з `NVENC`/`VAAPI`, CUDA | `worker-ffmpeg` у Docker (CPU `libx264`) або нативний host-воркер (`h264_videotoolbox`) |
| **Моніторинг заліза (`Beszel`)** | `beszel-hub` + `beszel-agent` у Docker (`/sys`, `/proc`, `nvidia-smi`) | `beszel-hub` у Docker + **нативний `beszel-agent` на macOS** (Homebrew/launchd) |
| **Scale-to-Zero** | 100% через `mcp-docker-ops` → `docker-socket-proxy` | Docker-сервіси через `docker-socket-proxy`; нативні сервіси (`Vaudio`, `VoiceStudio MLX`, `OpenReel`, `upscayl-bin`) через `host-lifecycle-helper.py :3999` |
| **Віддалений доступ** | Контейнер `tailscale` або `cloudflared` у `edge-net` | Нативний **Tailscale.app** + `tailscale serve` або контейнер `cloudflared` |

---

## Чекліст відкритих рішень (Decision Matrix)

| № | Рішення | Варіанти | Рекомендація за замовчуванням |
| :--- | :--- | :--- | :--- |
| 1 | **Головний оркестратор** | **`Paperclip`** (Org Chart, Issues, Routines, Approvals, UI) vs самописний `dsh` | **`Paperclip`** — знімає розробку черги, дашборда, бюджетів і кронів |
| 2 | **LLM-рушій головних агентів** | **`DeepSeek`** (`deepseek-v4-pro`/`reasoner` для CEO, `deepseek-flash`/`chat` для сервісів) vs гібрид із Claude / GPT-6 Astra | **DeepSeek API** для всього конвеєра через `opencode_local` / `claude_local` + опціональна мультимодальна модель для `agent-qa` |
| 3 | **Цільова ОС ноутбука** | **Linux** (`Ubuntu/Debian`) vs **macOS** (`Apple Silicon`) | Вибрати один оверлей (`compose.linux.yml` або `compose.macos.yml`); на macOS важкі ML/GPU сервіси працюють нативно на хості |
| 4 | **Обсяг старту (MVP vs Full)** | Повний стек одразу vs **MVP (3–4 сервіси)** | **MVP:** `Paperclip` + `Vaudio` + `VoiceStudio` + `ArcReel`/`OpenReel` + `agent-qa` → після 10 стабільних рілсів підключати `Upscayl`, `Beszel`, `Cognee`, `ComfyUI` |
| 5 | **Віддалений доступ із телефона** | **Tailscale** vs **Cloudflare Tunnel (`cloudflared`) + Access** | **Tailscale** для приватного старту за 5 хв; **Cloudflare Tunnel + Access** для доступу по HTTPS без VPN |
