# Архітектура домашнього відеосервера

Система побудована як модульний стек у **Docker Compose** (зі спільною базою `docker-compose.yml` та платформеними оверлеями **`compose.linux.yml`** і **`compose.macos.yml`**), де головний **Оркестратор у DeepSeek Harness (`dsh`)** працює в режимі **Always-On Core**, автоматично вмикає й вимикає важкі медіаконтейнери (**Scale-to-Zero / On-Demand**) та делегує задачі ізольованим **субагентам сервісів** (`ctx.subagents`, `@deepseek-ai/dsh-subagent-dsh-sdk`), кожен із яких відповідає за свій сервіс (**ArcReel**, **OpenReel Video**, **YAROVISION voice**, **Upscayl**, **FFmpeg** або інфраструктуру) і самостійно обирає спосіб його використання.

## Загальна схема компонентів

```mermaid
flowchart TD
    user["Користувач (Телефон / Мобільний інтернет)"]
    tg_cloud["Telegram Bot API (Хмара)"]
    llm_api["Хмарні LLM API (Оркестратор + Субагенти)"]
    remote_gw["Шлюз доступу (Tailscale або cloudflared + Access)"]

    subgraph host["Ноутбук (Linux або macOS)"]
        subgraph control["Always-On Core: Оркестратор та Інфраструктура (~300-500 МБ RAM)"]
            dsh["dsh Оркестратор (Telegram + dsh web + ctx.subagents)"]
            mcp_mem["MCP Memory (server-memory / Cognee)"]
            mcp_ops["MCP docker-ops (Lifecycle + Wake Router + Idle Reaper)"]
            proxy["tecnativa/docker-socket-proxy (allowlist start/stop/status)"]
            docker_sock["Хостовий /var/run/docker.sock (тільки для proxy)"]
        end

        subgraph subagents["Ефемерні субагенти сервісів (dsh-sdk: AGENT.md + SKILL.md, 0 МБ RAM у простої)"]
            ag_arcreel["agent-arcreel (AI-студія)"]
            ag_voicestudio["agent-voicestudio (Голос / Дубляж)"]
            ag_upscayl["agent-upscayl (Апскейл 4x / EXIF)"]
            ag_openreel["agent-openreel (NLE-монтаж)"]
            ag_ffmpeg["agent-ffmpeg (Кодеки / Прев'ю)"]
            ag_ops["agent-ops (Логи / Здоров'я / Чистка)"]
        end

        subgraph video_docker["On-Demand / Scale-to-Zero: Медіасервіси в Docker (restart: no)"]
            arcreel["ArcReel (FastAPI + Worker + FFmpeg + MCP :1241)"]
            voicestudio_docker["YAROVISION voice (Docker CUDA/ROCm або CPU :3900)"]
            upscayl_linux["Upscayl Worker (Linux Vulkan CLI :3910) [Варіант Linux]"]
            w_ffmpeg["worker-ffmpeg (монтаж, перекодування, прев'ю)"]
            w_extra["Інші сервіси (ComfyUI / майбутні воркери)"]
            openreel_linux["OpenReel Desktop (Linux: Xvfb + GPU) [Варіант Linux]"]
        end

        subgraph macos_host["Нативні сервіси хоста [Варіант macOS]"]
            host_helper["Host Lifecycle Helper :3999 (allowlist start/stop) [опційно]"]
            openreel_mac["OpenReel Desktop (macOS Metal + HTTP MCP)"]
            voicestudio_mac["YAROVISION voice (macOS MLX/MPS + MCP :3900) [опційно нативно]"]
            upscayl_mac["Upscayl Native CLI (macOS MoltenVK/Metal :3910)"]
            beszel_mac["beszel-agent (нативні температури Apple Silicon)"]
        end

        subgraph state_mon["Always-On: Стан та моніторинг"]
            redis["Redis (черга воркерів + gpu:mutex + last_active_at)"]
            sqlite["SQLite WAL (історія завдань + аудит-лог делегувань)"]
            dashboard["FastAPI Дашборд (енергостани, субагенти, черги)"]
            beszel_hub["Beszel Hub + (на Linux) Docker beszel-agent"]
        end

        media_vol["Спільне сховище (/data/media)"]
    end

    user -->|"Текст / Голос / Прев'ю"| tg_cloud
    tg_cloud <-->|"Long-polling (вихідний HTTPS)"| dsh
    dsh <-->|"Планування / Синтез"| llm_api
    subagents <-->|"Рішення по сервісу"| llm_api

    user -->|"VPN або HTTPS Access"| remote_gw
    remote_gw --> dashboard
    remote_gw --> dsh
    remote_gw --> arcreel
    remote_gw --> beszel_hub

    dsh <-->|"MCP stdio/HTTP"| mcp_mem
    dsh <-->|"start/stop сервісів перед делегуванням"| mcp_ops

    dsh <-->|"TaskBrief -> SubagentResult"| ag_arcreel
    dsh <-->|"TaskBrief -> SubagentResult"| ag_voicestudio
    dsh <-->|"TaskBrief -> SubagentResult"| ag_upscayl
    dsh <-->|"TaskBrief -> SubagentResult"| ag_openreel
    dsh <-->|"TaskBrief -> SubagentResult"| ag_ffmpeg
    dsh <-->|"TaskBrief -> SubagentResult"| ag_ops

    ag_arcreel <-->|"Streamable-HTTP MCP (через Wake Router)"| arcreel
    ag_voicestudio <-->|"MCP / API [Linux / CPU]"| voicestudio_docker
    ag_voicestudio <-->|"HTTP MCP via host.docker.internal [macOS]"| voicestudio_mac
    ag_upscayl <-->|"MCP / CLI [Linux]"| upscayl_linux
    ag_upscayl <-->|"HTTP MCP via host.docker.internal [macOS]"| upscayl_mac
    ag_openreel <-->|"HTTP MCP [Linux]"| openreel_linux
    ag_openreel <-->|"HTTP MCP via host.docker.internal [macOS]"| openreel_mac
    ag_ffmpeg <-->|"Завдання та статус черги"| redis
    ag_ops <-->|"Діагностика / Чистка tmp"| mcp_ops

    arcreel -->|"Локальний TTS (/v1/audio/speech)"| voicestudio_docker
    arcreel -.->|"Локальний TTS via host.docker.internal [macOS]"| voicestudio_mac

    mcp_ops -->|"start / stop / status (allowlist)"| proxy
    mcp_ops -.->|"start / stop нативних додатків [macOS]"| host_helper
    host_helper -.-> openreel_mac
    host_helper -.-> voicestudio_mac
    host_helper -.-> upscayl_mac
    dashboard -->|"Статус + ручний Wake/Sleep"| proxy
    proxy --- docker_sock

    redis <--> w_ffmpeg
    redis <--> w_extra
    dashboard <--> redis
    dashboard --> sqlite
    beszel_mac -.->|"Метрики хоста [macOS]"| beszel_hub

    arcreel --- media_vol
    voicestudio_docker --- media_vol
    voicestudio_mac --- media_vol
    upscayl_linux --- media_vol
    upscayl_mac --- media_vol
    w_ffmpeg --- media_vol
    w_extra --- media_vol
    openreel_linux --- media_vol
    openreel_mac --- media_vol
```

## Ієрархічна мультиагентна модель (Orchestrator → Service Subagents)

Замість одного «перевантаженого» агента, який тримає в одному контексті сотні прапорців від усіх сервісів, використовується нативна для **`DeepSeek Harness`** дворівнева схема на базі **`ctx.subagents` (`@deepseek-ai/dsh-subagent-dsh-sdk`)**:

1. **Головний Оркестратор (`dsh-orchestrator`, Always-On):**
   - Спілкується з користувачем у Telegram і `dsh web`, звертається до **`mcp-memory`** і координує життєвий цикл контейнерів через **`mcp-docker-ops`**.
   - **Не знає** дрібних API-деталей кожного відеосервісу — він формує **мету й обмеження** (`TaskBrief`) і делегує крок профільному субагенту.
2. **Спеціалізовані субагенти сервісів (1 сервіс = 1 агент-експерт, ефемерні):**
   - Живуть у `.dsh/agents/<service>/` (`AGENT.md` + `SKILL.md` + `profile.cordis.yml`).
   - Кожен субагент підіймається як ізольований дочірній процес `dsh-sdk` **лише на час виконання своєї підзадачі** (`0` МБ RAM у простої, окремий чистий контекст, жодного засмічення пам'яті Оркестратора проміжними логами й ретраями).
   - **Повна автономія всередині свого сервісу:** субагент сам вирішує, яку модель обрати в `Upscayl`, який рушій (`OmniVoice` / `KittenTTS` / `MLX-Audio`) кращий у `YAROVISION voice`, який режим (`Narration`/`Drama`/`Ad`) і бюджет оптимальний в `ArcReel`, чи який кодек (`NVENC` / `VideoToolbox` / `libx264`) застосувати в `FFmpeg`.
   - Після завершення субагент повертає Оркестратору лише структурований `SubagentResult` (`status`, `decisions_made`, `output_paths`, `preview_path`, `cost`, `warnings`).

### Приклад виконання мультикрокової задачі

1. Користувач у Telegram просить: *«Покращ обкладинку 4×, озвуч сценарій чоловічим голосом і збери фінальний ролик»*.
2. **Оркестратор** читає контекст проєкту з `mcp-memory`, складає план із 3 кроків і будить потрібні сервіси по черзі (з урахуванням `gpu_exclusive`):
   - `start_service("upscayl")` → делегує `agent-upscayl` (сам обирає `ultrasharp-4x`, `-t 128`, зберігає EXIF) → `stop_service("upscayl")`.
   - `start_service("voicestudio")` → делегує `agent-voicestudio` (сам обирає модель озвучки під мову та ОС) → `stop_service("voicestudio")`.
   - `start_service("arcreel")` або `worker-ffmpeg` → делегує `agent-arcreel` / `agent-ffmpeg` (зводять аудіо + відео + обкладинку, генерують прев'ю `<= 48 МБ`) → `stop_service(..., stop_after_job=True)`.
3. **Оркестратор** зберігає шляхи артефактів у `mcp-memory` і надсилає користувачу прев'ю та короткий звіт.

### Поведінка субагентів на Linux vs macOS

Сам механізм `ctx.subagents` працює **однаково в контейнері `dsh` на обох ОС**, але кожен субагент отримує змінну **`PLATFORM=linux|macos`** у `TaskBrief`:

- На **Linux** `agent-ffmpeg` обирає `h264_nvenc`/`vaapi`, `agent-voicestudio` використовує Docker CUDA/ROCm, `agent-upscayl` запускає Docker Vulkan CLI, `agent-openreel` іде в `openreel-desktop` (`Xvfb`).
- На **macOS** субагенти обирають `h264_videotoolbox`, `MLX-Audio`/`MLX Whisper`, `upscayl-bin` через MoltenVK та нативний `OpenReel Desktop`, звертаючись до них через `host.docker.internal`.

## Архітектура Scale-to-Zero (On-Demand Lifecycle)

Щоб ноутбук у простої залишався тихим, холодним і не витрачав RAM/VRAM на невикористовувані студії й AI-моделі, стек розділений на два класи контейнерів:

| Клас | Сервіси | Політика Compose | Ресурси в простої |
| :--- | :--- | :--- | :--- |
| **Always-On Core** | `dsh`, `docker-socket-proxy`, `mcp-docker-ops`, `mcp-memory`, `redis`, `dashboard`, `beszel-hub` (+ `beszel-agent`), `tailscale`/`cloudflared` | `restart: unless-stopped` | ~300–500 МБ RAM, ~0% CPU/GPU |
| **On-Demand / Scale-to-Zero** | `arcreel`, `voicestudio`, `worker-upscayl` *(Linux)*, `openreel-desktop` *(Linux)*, `worker-ffmpeg`, `worker-comfyui`, інші медіаконтейнери | **`restart: "no"`** (попередньо створені `up --no-start`) | **`0` МБ RAM, `0` МБ VRAM, `0%` CPU** |

### Як працює цикл «вимкнений → увімкнувся під задачу → вимкнувся»

1. **Явне керування агентом (`start_service` / `stop_service`):**
   - Коли надходить команда в Telegram, `dsh` підвантажує відповідний `SKILL.md` і викликає `mcp__docker_ops__start_service(service)`.
   - `mcp-docker-ops` перевіряє пам'ять/VRAM (за потреби спершу зупиняє інший простоюючий сервіс із прапором `gpu_exclusive`), запускає контейнер через `docker-socket-proxy`, чекає `healthy` на `/health`, оновлює `last_active_at` у Redis і передає керування далі.
   - Після завершення задачі агент викликає `stop_service(service)` (або ставить `stop_after_job=True`), що виконує graceful зупинку (`SIGTERM`, таймаут 30 с).
2. **Wake-on-Demand Router (щоб MCP не ламався при вимкнених контейнерах):**
   - Оскільки `arcreel`, `voicestudio` та `openreel-desktop` вимкнені під час запуску `dsh`, пряме MCP-підключення до них при старті дало б `Connection Refused`.
   - Тому у складі Always-On **`mcp-docker-ops`** працює легкий **Wake-on-Demand HTTP/MCP Router**: він приймає запити для `arcreel`/`voicestudio`/`openreel`, якщо цільовий сервіс у стані `stopped` — автоматично піднімає його (cold start 3–30 с), дочекається `healthy`, проксує запит і оновлює `last_active_at`.
3. **Idle Auto-Stop Reaper (запобіжник від забутих контейнерів):**
   - Фоновий цикл у `mcp-docker-ops` кожні 60 секунд опитує запущені On-Demand контейнери.
   - Якщо `now - last_active_at > IDLE_TIMEOUT_MIN` (наприклад, 10–15 хв) **І** `busy_check == false` (немає активних рендерів `ArcReel GenerationWorker`, активних задач `YAROVISION voice` у `/api/jobs?status=running` чи задач `worker-ffmpeg`), Reaper автоматично зупиняє контейнер через `SIGTERM`.
4. **Автономність vs підтвердження:**
   - Автоматичне вмикання (`start_service`) та вимикання простоюючого сервісу (`stop_service` при `busy == false`) виконуються **повністю автономно без запиту підтвердження**.
   - Підтвердження кнопкою в Telegram потрібне **лише** при примусовій зупинці (`force=True`) чи перезапуску під час активного рендеру.
5. **Особливості Linux vs macOS:**
   - **Варіант Linux (`compose.linux.yml`):** 100% On-Demand сервісів є Docker-контейнерами з `restart: "no"` — при `stop` миттєво повертається вся RAM і VRAM.
   - **Варіант macOS (`compose.macos.yml` + Host):** Docker-контейнери керуються так само, а **OrbStack** динамічно звільняє RAM Linux-VM. Для нативних macOS-додатків (`OpenReel Desktop`, нативний MLX `VoiceStudio`) опціональний **`Host Lifecycle Helper`** (`127.0.0.1:3999` + Bearer-токен + жорсткий allowlist) дозволяє `mcp-docker-ops` запускати й закривати їх із тією ж командою `start_service` / `stop_service`.

## Схема Compose-оверлеїв: Linux vs macOS

Замість підтримки двох розрізнених конфігурацій використовується **спільний базовий файл `docker-compose.yml`** і платформений оверлей:

1. **Спільна база (`docker-compose.yml`):**
   - **Always-On Core (`restart: unless-stopped`):** `dsh` (DeepSeek Harness із `.dsh/skills/`, `config/dsh/`, `/data/media`, `/data/memory`), `docker-socket-proxy`, `mcp-docker-ops` (Lifecycle Controller + Wake Router + Idle Reaper), `mcp-memory`, `redis`, `dashboard` (FastAPI), `beszel-hub`.
   - **On-Demand сервіси (`restart: "no"`):**
     - `arcreel` (Docker-образ `ArcReel/ArcReel`, порт `1241` лише всередину або на `127.0.0.1`, персистентний том `/data/arcreel` + `/data/media`);
     - `voicestudio` (`YAROVISION voice`, локальна збірка `yarovision-voice:local` із `../voicestudio/deploy/Dockerfile`, порт `3900` лише на `127.0.0.1` / `control-net`, том `/data/voicestudio` + `/data/media`);
     - `worker-ffmpeg` (воркер монтажу/субтитрів/прев'ю).
2. **Оверлей Linux (`compose.linux.yml`):**
   - Додає GPU-ресурси для `voicestudio` (`--gpus all` / CUDA або ROCm), `worker-ffmpeg` та опціонального `worker-comfyui` (`deploy.resources.reservations.devices` для NVIDIA або `devices: ["/dev/dri:/dev/dri"]` для Intel/AMD VAAPI).
   - Додає легкий headless-сервіс `worker-upscayl` (`upscayl-bin` + Vulkan GPU `/dev/dri` або NVIDIA Vulkan ICD, без Electron і `Xvfb`, `restart: "no"`).
   - Додає сервіс `openreel-desktop` на базі `Xvfb` + `shm_size: "2gb"` + GPU.
   - Запускає `beszel-agent` як Docker-контейнер із монтуванням `/var/run/docker.sock:ro`, `/sys`, `/proc` і доступом до `nvidia-smi`.
   - Запускає `tailscale` (або `cloudflared`) у мережі `edge-net` (для `tailscale` із `/dev/net/tun` і `NET_ADMIN`).
   - Налаштовує `ArcReel` зі стандартними прапорами для `bubblewrap` (`NET_ADMIN`, `seccomp`/`apparmor` профіль).
3. **Оверлей macOS (`compose.macos.yml`):**
   - Додає `extra_hosts: ["host.docker.internal:host-gateway"]` у `dsh`, `arcreel`, `dashboard` та `beszel-hub`, щоб контейнери бачили нативні сервіси macOS.
   - Не запускає в Docker важкі GPU-залежні контейнери (`openreel-desktop` і `worker-comfyui`), натомість передає `dsh` адресу нативного `OpenReel Desktop` (`http://host.docker.internal:${OPENREEL_MCP_PORT}`) і монтує `~/.openreel/mcp-endpoint.json:ro` для зчитування актуального bearer-токена.
   - Для **`VoiceStudio`** підтримує два режими: (а) офіційний контейнер у Docker на CPU для легких задач TTS/STT, або (б, рекомендовано для дубляжу/клонування) нативний `VoiceStudio` на macOS з **Apple Silicon MLX/MPS**, до якого `dsh` і `ArcReel` підключаються через `http://host.docker.internal:3900`.
   - Для **`Upscayl`** використовує нативний хостовий **`upscayl-bin`** (Apple Silicon **Metal / MoltenVK** на порту `3910` через `host.docker.internal:3910`, керований `Host Lifecycle Helper` або запуском CLI на запит), оскільки у Linux-VM Docker на macOS немає Vulkan GPU passthrough.
   - Залишає `worker-ffmpeg` у Docker для фонових CPU-операцій (`libx264`) або підключає легкий host-воркер для `h264_videotoolbox` (апаратне кодування Apple Silicon).
   - Для `ArcReel` враховує обмеження Linux-VM на macOS (OrbStack / Docker Desktop): якщо вкладений `bubblewrap` (`bwrap`) блокується політикою user namespaces у VM, застосовується змінна оточення / конфіг без вкладеного `bwrap` (оскільки сам контейнер Docker уже виступає ізоляцією).
   - `beszel-agent` та `Tailscale` працюють нативно на macOS (а не всередині Linux-VM), щоб бачити реальні сенсори температури MacBook і мережеві інтерфейси.

## Мережева сегментація

| Мережа | Налаштування | Учасники | Призначення |
| :--- | :--- | :--- | :--- |
| `socket-proxy-net` | `internal: true` | `docker-socket-proxy`, `mcp-docker-ops`, `dashboard` | Закрита шина Docker API; `dsh` та відеоворкери не мають прямого виходу на сокет |
| `control-net` | bridge | `dsh`, `mcp-docker-ops`, `mcp-memory`, `arcreel`, `voicestudio`, `worker-upscayl` *(Linux)*, `openreel-desktop` *(Linux)*, `dashboard`, `redis`, `beszel-hub` | Оркестрація, MCP-виклики (`arcreel`, `openreel`, `voicestudio`, `upscayl`, `memory`, `docker-ops`), локальний TTS-трафік, читання черги |
| `worker-net` | `internal: true` | `worker-ffmpeg`, `worker-comfyui`, `redis` | Воркери отримують завдання з Redis і пишуть у `/data/media`; ізольовані від `docker-socket-proxy` |
| `edge-net` | bridge | `tailscale` / `cloudflared`, `dashboard`, `dsh`, `arcreel`, `voicestudio`, `beszel-hub` | Єдиний контрольований контур для доступу з телефона (порт на роутері не відкривається) |

## Модель безпеки

1. **`DeepSeek Harness (dsh)` без сирого доступу до хоста та Docker socket:**
   - `/var/run/docker.sock:ro` монтується **виключно** в `tecnativa/docker-socket-proxy`.
   - Проксі дозволяє лише `CONTAINERS=1`, `INFO=1`, `PING=1`, `POST=1` (для `start`/`stop`/`restart` контейнерів виключно зі строгого allowlist `ON_DEMAND_SERVICES` у `mcp-docker-ops`), а `EXEC`, `VOLUMES`, `NETWORKS`, `SYSTEM`, `PRIVILEGED`, `BUILD`, а також створення/видалення контейнерів заборонені.
   - На **macOS** опціональний `Host Lifecycle Helper` слухає лише `127.0.0.1:3999`, вимагає Bearer-токен і приймає тільки фіксований allowlist дій для нативних `OpenReel` / `VoiceStudio` (без довільних shell-команд).
   - Інструменти `dsh` щодо Docker реалізуються не через довільний `bash` у контейнері, а через типізований MCP-сервер `mcp-docker-ops`.
   - **Ізоляція прав між субагентами (Least Privilege):** кожен субагент бачить у своєму `profile.cordis.yml` **лише** MCP/API свого сервісу. Наприклад, `agent-upscayl` не має доступу до `mcp-docker-ops` або `ArcReel`, а запускати й зупиняти контейнери може виключно Оркестратор (або `agent-ops`).
2. **Захист веб-консолі `dsh web`, `ArcReel` та `VoiceStudio`:**
   - `dsh web` (порт `3080`) **не має вбудованої автентифікації**, тому він біндиться виключно на `127.0.0.1` або внутрішню мережу `edge-net` і відкривається назовні **лише** через `Tailscale` (доступний лише вашим пристроям) або `Cloudflare Tunnel + Cloudflare Access` (вхід за email/OTP).
   - `ArcReel` (порт `1241`) має власну auth-конфігурацію (`AUTH_USERNAME`, `AUTH_PASSWORD`, `AUTH_TOKEN_SECRET`) та Bearer-ключі формату `arc-*` для віддаленого Streamable-HTTP MCP.
   - `VoiceStudio` (порт `3900`) захищається обов'язковим `OMNIVOICE_API_KEY` (та заголовком `xi-api-key`/Bearer), файловою пісочницею `OMNIVOICE_MCP_BASE_PATH=/data/media` та режимом `OMNIVOICE_MCP_OUTPUT_MODE=files` (запобігає зливу важких base64-даних у контекст агента); окремий шлюз телефонії Twilio (`3950`) залишається вимкненим.
3. **Гігієна Cordis-плагінів `dsh`:**
   - Усі плагіни в Cordis працюють із правами процесу `dsh`, тому використовуються лише зафіксовані по версії та перевірені пакети (`@deepseek-ai/dsh-mcp-client`, `@deepseek-ai/dsh-skill-filesystem`, перевірений Telegram-плагін).
4. **Контроль у Telegram:**
   - Обов'язковий whitelist `security.allowedChatIds` (чужі чати відхиляються до виклику LLM).
   - Деструктивні дії (перезапуск активного сервісу під час рендеру, видалення файлів, скасування тривалого завдання) вимагають підтвердження кнопкою в Telegram.

## Керування ресурсами ноутбука та термозахист

| Механізм | Варіант Linux | Варіант macOS |
| :--- | :--- | :--- |
| **Захист VRAM / RAM** | Хмарна LLM (`0` МБ VRAM) + `gpu:mutex` у Redis (лише 1 важкий GPU-процес одночасно: `VoiceStudio` Demucs/WhisperX, `Upscayl` Vulkan з керуванням тайлами `-t`, FFmpeg NVENC або ComfyUI) + on-demand старт/вивантаження моделей `VoiceStudio` | Хмарна LLM + обмеження пам'яті Docker VM (50–60% Unified Memory), щоб нативні `OpenReel Desktop`, `VoiceStudio` (MLX) та `upscayl-bin` (MoltenVK) на хості не змагалися за пам'ять |
| **Зчитування температур** | `lm-sensors` (`/sys/class/thermal`) + `nvidia-smi` через Docker `beszel-agent` і `mcp-docker-ops` | Нативний `beszel-agent` на хості (або `macmon` / `powermetrics`) — Docker VM на macOS не бачить реальну температуру SoC |
| **Thermal Guard** | Пауза черги воркерів при GPU > 85°C або CPU > 90°C + кулдаун 3–5 хв + алерт у Telegram | Пауза черги при `Serious/Critical` thermal pressure або високій температурі SoC + алерт у Telegram |
| **Запобігання сну ноутбука** | `/etc/systemd/logind.conf`: `HandleLidSwitch=ignore` та `HandleLidSwitchExternalPower=ignore` (лише від розетки) | `pmset -c disablesleep 1` або обгортка `caffeinate -dimsu` при живленні від адаптера; контроль вентиляції (не накривати клавіатуру, якщо забір повітря зверху) |
| **Сховище (`/data/media`)** | Спільний локальний SSD: `inbox/`, `working/`, `outbox/`, `tmp/` (TTL-очищення + блок черги при < 15 ГБ вільного місця) | Уникати повільного VirtioFS для 4K-монтажу: у **OrbStack** монтувати робочу папку з високою швидкістю I/O, а для нативного `OpenReel Desktop` використовувати прямий шлях хоста `~/video-data/media` |
