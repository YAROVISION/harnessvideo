# Поетапний план реалізації (Phase 0 – Phase 6: Linux та macOS)

План розрахований на інкрементальну реалізацію: після кожної фази стек запускається й перевіряється на реальних тестах. Для кожної фази наведено окремі інструкції під **Варіант Linux** та **Варіант macOS**.
План розрахований на інкрементальну реалізацію: після кожної фази стек запускається й перевіряється на реальних тестах. Для кожної фази наведено окремі інструкції під **Варіант Linux** та **Варіант macOS**, із базовим принципом **Scale-to-Zero** (важкі медіасервіси вимкнені, коли не використовуються).
План розрахований на інкрементальну реалізацію: після кожної фази стек запускається й перевіряється на реальних тестах. Для кожної фази наведено окремі інструкції під **Варіант Linux** та **Варіант macOS** із базовим принципом **Scale-to-Zero** (важкі медіасервіси вимкнені, коли не використовуються) та ієрархією **Оркестратор → субагенти сервісів (`ctx.subagents`)**.

---

## Phase 0: Підготовка ноутбука та хостового середовища

**Ціль:** Підготувати ноутбук до стабільної фонової роботи, перевірити Docker-рантайм, доступ до GPU/сенсорів і створити дерево директорій даних.
**Ціль:** Підготувати ноутбук до стабільної фонової роботи, перевірити Docker-рантайм, доступ до GPU/Vulkan/сенсорів і створити дерево директорій даних.

### Варіант Linux (підготовка хоста)

1. Налаштувати живлення та закриту кришку в `/etc/systemd/logind.conf`:
   - `HandleLidSwitch=ignore`, `HandleLidSwitchExternalPower=ignore` (лише при підключеному живленні), виконати `systemctl restart systemd-logind`.
2. Встановити **Docker Engine** та **Docker Compose v2** (нативно, без Docker Desktop).
3. Налаштувати GPU passthrough:
   - Для NVIDIA: драйвер хоста + `nvidia-container-toolkit`, перевірити `nvidia-smi` у тестовому контейнері.
   - Для Intel/AMD: перевірити наявність `/dev/dri/renderD128` та права групи `render`/`video`.
4. Налаштувати GPU і Vulkan passthrough:
5. Налаштувати GPU і Vulkan passthrough:
   - Для NVIDIA: драйвер хоста + `nvidia-container-toolkit` + підтримка Vulkan ICD у контейнері (`nvidia-smi` та `vulkaninfo --summary`).
   - Для Intel/AMD: перевірити наявність `/dev/dri/renderD128`, права групи `render`/`video` та Mesa Vulkan (`vulkan-tools`).
6. Встановити `lm-sensors` (`sensors-detect`) для зчитування температур CPU/материнської плати.
7. Встановити `lm-sensors` (`sensors-detect`) для зчитування температур CPU/материнської плати.

### Варіант macOS (підготовка хоста)

1. Налаштувати живлення, щоб MacBook не засинав під час рендеру:
   - `sudo pmset -c disablesleep 1` (або фоновий `caffeinate -dimsu` під час роботи стеку) при живленні від адаптера; забезпечити вільне відведення тепла.
2. Встановити **OrbStack** *(рекомендовано: менше споживання RAM/CPU та швидкий доступ до файлів)* або Docker Desktop.
3. Встановити **Homebrew** та базові нативні утиліти (`ffmpeg`, `beszel-agent`, за потреби `macmon` для температур SoC).
4. Встановити **OrbStack** *(рекомендовано: менше споживання RAM/CPU, динамічне повернення пам'яті та швидкий доступ до файлів)* або Docker Desktop.
5. Встановити **Homebrew** та нативні хостові інструменти (`ffmpeg`, `exiftool`, `beszel-agent`, за потреби `macmon` для температур SoC), а також нативний **`upscayl-bin`** (або Upscayl.app із бінарником усередині Resources) для Apple Silicon Metal/MoltenVK.
6. Перевірити доступність `host.docker.internal` із тестового контейнера та виділити в налаштуваннях OrbStack/Docker Desktop безпечний ліміт RAM (50–60% від загальної Unified Memory).
7. Встановити **OrbStack** *(рекомендовано: менше споживання RAM/CPU, динамічне повернення пам'яті та швидкий доступ до файлів)* або Docker Desktop.
8. Встановити **Homebrew** та нативні хостові інструменти (`ffmpeg`, `exiftool`, `beszel-agent`, за потреби `macmon` для температур SoC), а також нативний **`upscayl-bin`** (або Upscayl.app із бінарником усередині Resources) для Apple Silicon Metal/MoltenVK.
9. Перевірити доступність `host.docker.internal` із тестового контейнера та виділити в налаштуваннях OrbStack/Docker Desktop безпечний ліміт RAM (50–60% від загальної Unified Memory).

### Спільні артефакти та верифікація

- Створити структуру `/data/media/{inbox,working,outbox,tmp}`, `/data/arcreel`, `/data/voicestudio`, `/data/memory`, `/data/db`, `/data/backups` (на macOS — наприклад, `~/video-server-data/...`, прив'язану через `DATA_ROOT` у `.env`).
- Створити структуру `/data/media/{inbox,working,outbox,tmp}`, `/data/arcreel`, `/data/voicestudio`, `/data/models/upscayl`, `/data/memory`, `/data/db`, `/data/backups` (на macOS — наприклад, `~/video-server-data/...`, прив'язану через `DATA_ROOT` у `.env`).
- Створити `.env` з `.env.example`, а також скрипти `scripts/linux/check-host.sh` та `scripts/macos/check-host.sh`.
- **Verification:** `docker compose version` повертає v2; тестовий скрипт перевірки хоста підтверджує відсутність сну, вільне місце > 50 ГБ і працездатність сенсорів температури.
- **Verification:** `docker compose version` повертає v2; тестовий скрипт перевірки хоста підтверджує відсутність сну, вільне місце > 50 ГБ, працездатність сенсорів температури та Vulkan/MoltenVK GPU.

---

## Phase 1: Базовий каркас Docker Compose, оверлеї та безпека

## Phase 1: Базовий каркас Docker Compose, оверлеї, безпека та Scale-to-Zero

**Ціль:** Підняти базову мережеву інфраструктуру, ізольований проксі Docker API та сховище стану.
**Ціль:** Підняти базову мережеву інфраструктуру, ізольований проксі Docker API, сховище стану та реєстр On-Demand сервісів.

**Спільні задачі:**

1. Створити базовий `docker-compose.yml` із 4 мережами (`socket-proxy-net`, `control-net`, `worker-net`, `edge-net`).
2. Додати **`tecnativa/docker-socket-proxy`**:
3. Створити базовий `docker-compose.yml` із 4 мережами (`socket-proxy-net`, `control-net`, `worker-net`, `edge-net`), розділивши сервіси на:
4. Створити базовий `docker-compose.yml` із 4 мережами (`socket-proxy-net`, `control-net`, `worker-net`, `edge-net`), розділивши сервіси на:
5. Створити базовий `docker-compose.yml` із 4 мережами (`socket-proxy-net`, `control-net`, `worker-net`, `edge-net`), розділивши сервіси на:
   - **Always-On Core** (`restart: unless-stopped`): `docker-socket-proxy`, `mcp-docker-ops`, `redis`, `dashboard`, `beszel-hub`, `dsh`, `mcp-memory`.
   - **On-Demand / Scale-to-Zero** (**`restart: "no"`**): `arcreel`, `voicestudio`, `worker-ffmpeg` (+ `openreel-desktop` на Linux, `worker-comfyui`).
6. Налаштувати **`tecnativa/docker-socket-proxy`**:
   - **On-Demand / Scale-to-Zero** (**`restart: "no"`**): `arcreel`, `voicestudio`, `worker-ffmpeg` (+ `worker-upscayl` та `openreel-desktop` на Linux, `worker-comfyui`).
7. Налаштувати **`tecnativa/docker-socket-proxy`**:
8. Налаштувати **`tecnativa/docker-socket-proxy`**:
   - Монтування `/var/run/docker.sock:/var/run/docker.sock:ro`.
   - Прапори: `CONTAINERS=1`, `INFO=1`, `PING=1`, `POST=1`; усі небезпечні (`EXEC`, `VOLUMES`, `NETWORKS`, `SYSTEM`, `PRIVILEGED`, `BUILD`) = `0`.
9. Додати **`redis`** (`appendonly yes`) та ініціалізувати схему **SQLite (WAL)** у `services/common/` (`jobs`, `agent_audit_log`, `hardware_alerts`).
10. Додати глобальну ротацію логів (`json-file`, `max-size: 10m`, `max-file: 3`).

- Прапори: `CONTAINERS=1`, `INFO=1`, `PING=1`, `POST=1` (тільки `start`/`stop`/`restart` для allowlist-реєстру `ON_DEMAND_SERVICES`); усі небезпечні (`EXEC`, `VOLUMES`, `NETWORKS`, `SYSTEM`, `PRIVILEGED`, `BUILD`) = `0`.

 1. Додати **`redis`** (`appendonly yes`, зберігає `last_active_at`, `gpu:mutex`, прапори `stop_after_job`) та ініціалізувати схему **SQLite (WAL)** у `services/common/` (`jobs`, `agent_audit_log`, `hardware_alerts`).
 2. Описати конфігурацію реєстру **`ON_DEMAND_SERVICES`** (`idle_timeout_min`, `gpu_exclusive`, `health_url`, `busy_check_url`, cold-start таймаут).
 3. Додати глобальну ротацію логів (`json-file`, `max-size: 10m`, `max-file: 3`).
 4. Додати **`redis`** (`appendonly yes`, зберігає `last_active_at`, `gpu:mutex`, прапори `stop_after_job`) та ініціалізувати схему **SQLite (WAL)** у `services/common/` (`jobs`, `agent_audit_log`, `hardware_alerts`).
 5. Описати конфігурацію реєстру **`ON_DEMAND_SERVICES`** (`idle_timeout_min`, `gpu_exclusive`, `health_url`, `busy_check_url`, cold-start таймаут; для `worker-upscayl`: `idle_timeout_min = 5`, `gpu_exclusive = true`).
 6. Додати глобальну ротацію логів (`json-file`, `max-size: 10m`, `max-file: 3`).
 7. Додати **`redis`** (`appendonly yes`, зберігає `last_active_at`, `gpu:mutex`, прапори `stop_after_job`) та ініціалізувати схему **SQLite (WAL)** у `services/common/` (`jobs`, `agent_audit_log`, `hardware_alerts`).
 8. Описати конфігурацію реєстру **`ON_DEMAND_SERVICES`** (`idle_timeout_min`, `gpu_exclusive`, `health_url`, `busy_check_url`, cold-start таймаут; для `worker-upscayl`: `idle_timeout_min = 5`, `gpu_exclusive = true`).
 9. Додати глобальну ротацію логів (`json-file`, `max-size: 10m`, `max-file: 3`).

### Варіант Linux (`compose.linux.yml`)

- Налаштувати права доступу UID/GID (`PUID`/`PGID`) на том `DATA_ROOT`.
- Запустити: `docker compose -f docker-compose.yml -f compose.linux.yml up -d`.
- Створити всі сервіси, але запустити в активному режимі лише Always-On Core; On-Demand контейнери створити без старту (`docker compose -f docker-compose.yml -f compose.linux.yml create` або запуск Core-профілю).
- Налаштувати права доступу UID/GID (`PUID`/`PGID`) на том `DATA_ROOT`, задати `PLATFORM=linux`.
- Створити всі сервіси, але запустити в активному режимі лише Always-On Core; On-Demand контейнери створити без старту (`docker compose -f docker-compose.yml -f compose.linux.yml create`).

### Варіант macOS (`compose.macos.yml`)

- Додати `extra_hosts: ["host.docker.internal:host-gateway"]` для сервісів рівня керування та моніторингу.
- Додати `extra_hosts: ["host.docker.internal:host-gateway"]` для сервісів рівня керування та моніторингу, задати `PLATFORM=macos`.
- Перевірити шлях до `/var/run/docker.sock` (в OrbStack / Docker Desktop сокет прокидається стандартно, але в Docker Desktop іноді потрібен шлях до `~/.docker/run/docker.sock` через змінну `DOCKER_SOCK_PATH` у `.env`).
- Запустити: `docker compose -f docker-compose.yml -f compose.macos.yml up -d`.
- Створити On-Demand контейнери з `restart: "no"`, щоб у простої OrbStack споживав мінімум RAM.

**Verification:**

- `docker-socket-proxy` та `redis` у статусі `healthy`.
- Запит `GET /containers/json` до проксі з `socket-proxy-net` повертає `200 OK`, а `POST /exec` чи `GET /volumes` — `403 Forbidden`.
- `docker-socket-proxy` та `redis` у статусі `healthy`, а On-Demand контейнери перебувають у стані `Created` / `Exited` (`0` МБ RAM/VRAM).
- Запит `GET /containers/json` до проксі з `socket-proxy-net` повертає `200 OK`, `POST /containers/<id>/start` і `/stop` працюють через проксі, а `POST /exec` чи `GET /volumes` — `403 Forbidden`.

---

## Phase 2: Підключення медіасервісів (`ArcReel`, `OpenReel Video`, `VoiceStudio`, `FFmpeg`)

## Phase 2: Підключення медіасервісів (`ArcReel`, `OpenReel`, `VoiceStudio`, `Upscayl`, `FFmpeg`)

**Ціль:** Розгорнути та перевірити всі цільові медіасервіси, перш ніж підключати до них AI-агента.
**Ціль:** Розгорнути та перевірити всі цільові медіасервіси в режимі cold-start / graceful-stop, перш ніж підключати до них AI-агента.
**Ціль:** Розгорнути та перевірити всі цільові медіасервіси в режимі cold-start / graceful-stop, перш ніж підключати до них субагентів.

### 2.1 Розгортання `ArcReel/ArcReel` (порт `1241`)

### 2.1 Розгортання `ArcReel/ArcReel` (порт `1241`, Scale-to-Zero)

- Підключити `ArcReel` до `docker-compose.yml` у мережі `control-net` та `edge-net`, змонтувати `/data/arcreel` і `/data/media`.
- Підключити `ArcReel` до `docker-compose.yml` (`restart: "no"`) у мережі `control-net` та `edge-net`, змонтувати `/data/arcreel` і `/data/media`.
- Задати змінні в `.env`: `AUTH_USERNAME`, `AUTH_PASSWORD`, `AUTH_TOKEN_SECRET`, згенерувати `arc-*` API-ключ для MCP (`server/remote_mcp.py`).
- **Варіант Linux:** у `compose.linux.yml` передати офіційні параметри для `bubblewrap` (`cap_add: [NET_ADMIN]` та seccomp/apparmor профіль).
- **Варіант macOS:** у `compose.macos.yml` перевірити роботу `bwrap` усередині Linux-VM (OrbStack зазвичай дозволяє user namespaces; якщо виникає помилка `bwrap` у VM, активувати конфіг запуску без вкладеної `bwrap`-пісочниці в межах контейнера).

### 2.2 Розгортання `Augani/openreel-video`

### 2.2 Розгортання `Augani/openreel-video` (Scale-to-Zero)

- **Варіант Linux (`compose.linux.yml`):**
  - Зібрати `services/workers/openreel-linux/Dockerfile` (Node.js + `pnpm` + Electron + `Xvfb` + `ffmpeg`, `shm_size: "2gb"`, прокид `/dev/dri` або NVIDIA GPU).
  - Зібрати `services/workers/openreel-linux/Dockerfile` (`restart: "no"`, Node.js + `pnpm` + Electron + `Xvfb` + `ffmpeg`, `shm_size: "2gb"`, прокид `/dev/dri` або NVIDIA GPU).
  - Увімкнути HTTP MCP-сервер на `OPENREEL_MCP_PORT` та збереження токена у спільний read-only том для `dsh`.
  - Увімкнути HTTP MCP-сервер на `OPENREEL_MCP_PORT` та збереження токена у спільний read-only том для субагента `agent-openreel`.
  - Опціонально додати CLI-раннер `packages/agent-runner` як легкий fallback без `Xvfb`.
- **Варіант macOS (`compose.macos.yml` + Host):**
  - Запустити **OpenReel Desktop нативно на macOS** (повноцінний Apple Silicon WebGPU/Metal/VideoToolbox + AudioUnit).
  - Запустити **OpenReel Desktop нативно на macOS** (повноцінний Apple Silicon WebGPU/Metal/VideoToolbox + AudioUnit), а для автоматичного вмикання/вимикання його оркестратором підготувати опціональний allowlist-скрипт `scripts/macos/host-lifecycle-helper.py` (`127.0.0.1:3999` + Bearer-токен).
  - Переконатися, що HTTP MCP-сервер слухає локально та записує конфіг у `~/.openreel/mcp-endpoint.json`; примонтувати `~/.openreel:ro` у контейнер `dsh` та адресувати через `http://host.docker.internal:${OPENREEL_MCP_PORT}`.

### 2.3 Розгортання `debpalash/VoiceStudio` (порт `3900`, on-demand)

### 2.3 Розгортання `debpalash/VoiceStudio` (порт `3900`, Scale-to-Zero)

- Додати сервіс `voicestudio` (`ghcr.io/debpalash/voicestudio:latest`) у `docker-compose.yml` (опціонально під профілем `--profile voice` або з on-demand стартом через `mcp-docker-ops`), підключити `control-net` та томи `/data/voicestudio:/app/omnivoice_data` і `/data/media:/data/media`.
- Додати сервіс `voicestudio` (`ghcr.io/debpalash/voicestudio:latest`, `restart: "no"`) у `docker-compose.yml`, підключити `control-net` та томи `/data/voicestudio:/app/omnivoice_data` і `/data/media:/data/media`.
- Задати змінні: `OMNIVOICE_API_KEY`, `OMNIVOICE_MCP_OUTPUT_MODE=files`, `OMNIVOICE_MCP_BASE_PATH=/data/media` (телефонію Twilio `3950` не відкривати).
- Підключити `VoiceStudio` у налаштуваннях `ArcReel` як локальний OpenAI-сумісний TTS-провайдер (`/v1/audio/speech`).
- Підключити `VoiceStudio` у налаштуваннях `ArcReel` як локальний OpenAI-сумісний TTS-провайдер (`/v1/audio/speech` через Wake Router).
- **Варіант Linux (`compose.linux.yml`):** передати `--gpus all` (CUDA) або ROCm-пристрій; координувати важкі задачі дубляжу (`Demucs`/`WhisperX`) через `gpu:mutex`.
- **Варіант macOS (`compose.macos.yml` / Host):** обрати або Docker CPU-режим для легких TTS-задач, або нативний запуск `VoiceStudio` на хості macOS (Apple Silicon `MLX-Audio` / `MLX Whisper` / `MPS`) із підключенням `dsh` та `ArcReel` через `http://host.docker.internal:3900`.

### 2.4 Допоміжний `worker-ffmpeg` (і стандарт підключення інших воркерів)

### 2.4 Розгортання `upscayl/upscayl` (headless `upscayl-bin` worker, порт `3910`, Scale-to-Zero)

- **Варіант Linux:** Docker-контейнер із `h264_nvenc` / `h264_vaapi`, парсингом `-progress pipe:1`, генерацією Telegram-прев'ю (`<= 48 МБ`) та `gpu:mutex` у Redis; опціонально профіль `--profile ai` (`worker-comfyui`).
- **Варіант macOS:** Docker-контейнер `worker-ffmpeg` на CPU (`libx264`) для фонових задач **плюс** опціональний нативний Python-демон на хості для `h264_videotoolbox`, що бере задачі з того ж Redis на `127.0.0.1:6379`.
- Замість важкого Electron GUI реалізувати легкий headless HTTP/MCP-воркер поверх `upscayl-bin` + 7 вбудованих 4× моделей + `exiftool` (підтримка `upscale_image`, `double_upscale`, `batch_upscale`, налаштування тайлів `-t` і TTA `-x`).
- Змонтувати `/data/media` та `/data/models/upscayl` (кастомні `.param`/`.bin` моделі).
- **Варіант Linux (`compose.linux.yml`):** зібрати контейнер `worker-upscayl` (`services/workers/upscayl/Dockerfile`, `restart: "no"`) з Linux-бінарником `upscayl-bin` і прокиданням Vulkan GPU (`/dev/dri` або NVIDIA Vulkan ICD), без Electron і `Xvfb`; координувати через `gpu:mutex`.
- **Варіант macOS (`compose.macos.yml` + Host):** запускати нативний **`upscayl-bin`** на хості macOS (Apple Silicon **Metal / MoltenVK**) за тонким host-воркером на `127.0.0.1:3910`, яким керує `scripts/macos/host-lifecycle-helper.py` через `host.docker.internal:3910` (або одноразовим запуском CLI на запит).

### 2.5 Допоміжний `worker-ffmpeg` (і стандарт підключення інших воркерів)

- **Варіант Linux:** Docker-контейнер із `restart: "no"`, `h264_nvenc` / `h264_vaapi`, парсингом `-progress pipe:1`, генерацією Telegram-прев'ю (`<= 48 МБ`) та `gpu:mutex` у Redis; опціонально профіль `--profile ai` (`worker-comfyui`).
- **Варіант macOS:** Docker-контейнер `worker-ffmpeg` (`restart: "no"`) на CPU (`libx264`) для фонових задач **плюс** опціональний нативний Python-демон на хості для `h264_videotoolbox`, що бере задачі з того ж Redis на `127.0.0.1:6379`.

**Verification:**

- `ArcReel` відкривається на `127.0.0.1:1241`, Streamable-HTTP MCP-ендпоінт відповідає на запит із `Bearer arc-...`.
- Кожен On-Demand сервіс (`arcreel`, `voicestudio`, `openreel-desktop`, `worker-ffmpeg`) коректно проходить цикл **cold start (`docker start` → `healthy`)** і **graceful stop (`docker stop -t 30`)** без пошкодження SQLite чи завислих процесів.
- Кожен On-Demand сервіс (`arcreel`, `voicestudio`, `worker-upscayl`, `openreel-desktop`, `worker-ffmpeg`) коректно проходить цикл **cold start (`docker start` → `healthy`)** і **graceful stop (`docker stop -t 30`)** без пошкодження SQLite чи завислих процесів.
- `ArcReel` після старту відкривається на `127.0.0.1:1241`, Streamable-HTTP MCP-ендпоінт відповідає на запит із `Bearer arc-...`.
- `OpenReel` MCP відповідає зі сторони Docker-контейнера (на Linux — по `http://openreel-desktop:...`, на macOS — по `http://host.docker.internal:...`).
- `VoiceStudio` відповідає на `check_health` через MCP, генерує тестову озвучку у `/data/media/tmp/` і транскрибує тестовий аудіофайл; `ArcReel` бачить його як локальний TTS.
- `Upscayl` виконує 4× апскейл та Double Upscayl тестового кадру з `/data/media/inbox/` на Vulkan (Linux) або MoltenVK (macOS), зберігає EXIF через `exiftool` і не падає з `Invalid GPU`.
- `worker-ffmpeg` успішно перекодовує тестовий ролик із `inbox/` в `outbox/` і створює прев'ю в `tmp/`.

---

## Phase 3: Розгортання `DeepSeek Harness (dsh)`, скілів `SKILL.md`, пам'яті та Telegram

## Phase 3: Розгортання `DeepSeek Harness`, ієрархії субагентів, пам'яті та Telegram

**Ціль:** Підняти єдиний агентський мозок, який пам'ятає контекст, читає скіли сервісів і керує всім стеком із телефона.
**Ціль:** Підняти єдиний Always-On агентський мозок, який пам'ятає контекст, читає скіли сервісів і автономно керує всіма Docker-контейнерами з телефона.
**Ціль:** Підняти Always-On Оркестратора з пам'яттю та ефемерними спеціалізованими субагентами (`ctx.subagents`), де кожен субагент знає принцип роботи свого сервісу й самостійно вирішує, як виконати делеговану задачу.

**Задачі:**

1. Створити сервіс **`dsh`** (Node.js 24.9+, `@deepseek-ai/dsh`), прив'язати `dsh web` до `127.0.0.1:3080` / `edge-net` (без публічного пробросу портів).
1. Створити Always-On сервіс **`dsh`** (Node.js 24.9+, `@deepseek-ai/dsh`), прив'язати `dsh web` до `127.0.0.1:3080` / `edge-net` (без публічного пробросу портів).
1. Підключити в `config/dsh/cordis.yml` хмарний LLM API (DeepSeek / OpenRouter / Gemini) та пакет скілів (`@deepseek-ai/dsh-skill-filesystem`).
1. Написати скіли в `.dsh/skills/`:
   - `arcreel/SKILL.md` (створення проєкту, оцінка вартості, запуск генерацій, фінальний рендер);
   - `openreel/SKILL.md` (імпорт кліпів, правка таймлайну, експорт через HTTP MCP / `agent-runner`);
   - `voicestudio/SKILL.md` (озвучка, клонування голосу, відеодубляж, транскрибація, M4B; увімкнення/перевірка здоров'я контейнера `voicestudio` on-demand перед викликом);
   - `docker-ops/SKILL.md` (перевірка здоров'я, логів, безпечний рестарт, очищення `tmp`);
   - `ffmpeg/SKILL.md` (перекодування, субтитри, прев'ю).
1. Реалізувати **`services/mcp-docker-ops/`** (Python MCP-сервер поверх `docker-socket-proxy`, Redis, SQLite та сенсорів температури, включаючи дозвіл на старт/стоп `voicestudio` за потребою).
1. Налаштувати `config/dsh/mcp.yml`: підключити `arcreel`, `openreel`, `voicestudio`, `docker-ops` та **`memory`** (`@modelcontextprotocol/server-memory` або `Cognee` з томом `/data/memory`).
1. Підключити Telegram-плагін (`allowedChatIds`) + обробку голосових повідомлень (розшифровка через `VoiceStudio` або хмарний STT) і автоматичне надсилання відео-прев'ю.
1. Зафіксувати платформений доступ у `compose.linux.yml` (внутрішні Docker URL) та `compose.macos.yml` (`host.docker.internal` + `~/.openreel:ro` для `OpenReel`).
1. Написати скіли в `.dsh/skills/` з обов'язковими кроками `start_service` / `stop_service`:
1. Написати скіли в `.dsh/skills/` з обов'язковими кроками `start_service` / `stop_service`:
   - `arcreel/SKILL.md` (старт `arcreel`, оцінка вартості, запуск генерацій, фінальний рендер, `stop_service(stop_after_job=True)`);
   - `openreel/SKILL.md` (старт `openreel`, імпорт кліпів, правка таймлайну, експорт через HTTP MCP / `agent-runner`, зупинка);
   - `voicestudio/SKILL.md` (старт `voicestudio`, озвучка, клонування голосу, відеодубляж, транскрибація, M4B, зупинка після завершення);
   - `upscayl/SKILL.md` (старт `upscayl`, вибір 4×/Double/пакетного режиму й моделі, налаштування `-t` для VRAM, збереження EXIF, зупинка);
   - `docker-ops/SKILL.md` (енергостани `get_services_power_state`, логи, безпечний рестарт, очищення `tmp`);
   - `ffmpeg/SKILL.md` (старт `worker-ffmpeg`, перекодування, субтитри, прев'ю, автозупинка).
1. Реалізувати **`services/mcp-docker-ops/`** як Always-On сервіс із трьома модулями:
1. Реалізувати **`services/mcp-docker-ops/`** як Always-On сервіс із трьома модулями:
1. Створити Always-On сервіс **`dsh`** (Node.js 24.9+, `@deepseek-ai/dsh` + `@deepseek-ai/dsh-subagent-dsh-sdk`), прив'язати `dsh web` до `127.0.0.1:3080` / `edge-net` (без публічного пробросу портів).
1. Налаштувати в `config/dsh/cordis.yml` хмарні маршрути LLM (сильніша reasoning-модель для Оркестратора й `agent-arcreel`/`agent-openreel`, швидка модель для `agent-upscayl`/`agent-ffmpeg`/`agent-ops`), Telegram-плагін (`allowedChatIds`) і реєстрацію `ctx.subagents`.
1. Створити 6 ізольованих профілів субагентів у `.dsh/agents/` (`AGENT.md` + `SKILL.md` + `profile.cordis.yml`), прописавши в кожному принцип роботи сервісу, правила прийняття технічних рішень, контракт `TaskBrief` → `SubagentResult` та обмежений список дозволених MCP-інструментів:
   - `arcreel/` (режими `Narration`/`Drama`/`Ad`, кошторис, активи, рендер MP4/`Jianying`);
   - `openreel/` (таймлайн, переходи, колір, вибір `apps/desktop` MCP vs `agent-runner` CLI);
   - `voicestudio/` (вибір TTS/ASR-рушія під мову й ОС `PLATFORM`, відеодубляж `Demucs+WhisperX`, M4B, перевірка ліцензій, `files` mode);
   - `upscayl/` (вибір із 7+ моделей під тип зображення, `Double Upscayl`, підбір `-t` під VRAM, збереження EXIF);
   - `ffmpeg/` (вибір кодека `NVENC`/`VideoToolbox`/`libx264`, фільтрів, прев'ю `<= 48 МБ`, покадрова зв'язка з `upscayl`);
   - `ops/` (діагностика логів, Thermal/Disk Guard, безпечна чистка `tmp/`).
1. Створити кроссервісний скіл Оркестратора `.dsh/skills/media-pipeline/SKILL.md` (правила розбиття складних задач на підзадачі, керування `start_service`/`stop_service` та обробка `needs_user_input`).
1. Реалізувати **`services/mcp-docker-ops/`** як Always-On сервіс із трьома модулями:
   - MCP-інструменти (`start_service`, `stop_service`, `get_services_power_state`, `list_containers`, `get_container_logs`, `restart_service`, `get_hardware_health`, `get_queue_status`, `cleanup_temp_files`) поверх `docker-socket-proxy` (та `host-lifecycle-helper.py` на macOS);
   - **Wake-on-Demand Router** (проксує MCP/HTTP-виклики на вимкнені `arcreel` / `voicestudio` / `openreel`, будить їх автоматично і чекає `/health`);
   - **Wake-on-Demand Router** (проксує MCP/HTTP-виклики на вимкнені `arcreel` / `voicestudio` / `upscayl` / `openreel`, будить їх автоматично і чекає `/health`);
   - **Idle Auto-Stop Reaper** (кожні 60 с перевіряє `last_active_at` + `busy_check` і присипляє простоюючі контейнери).
1. Налаштувати `config/dsh/mcp.yml`: підключити `arcreel`, `openreel`, `voicestudio` (через Wake Router), `docker-ops` та **`memory`** (`@modelcontextprotocol/server-memory` або `Cognee` з томом `/data/memory`).
1. Підключити Telegram-плагін (`allowedChatIds`) + сповіщення про cold start («Запускаю VoiceStudio...»), розшифровку голосових (хмарний STT fallback коли `voicestudio` спить, або локально) та автоматичне надсилання відео-прев'ю.
1. Зафіксувати платформений доступ у `compose.linux.yml` (внутрішні Docker URL) та `compose.macos.yml` (`host.docker.internal` + `~/.openreel:ro` + опціональний `host-lifecycle-helper.py`).
1. Налаштувати `config/dsh/mcp.yml`: підключити `arcreel`, `openreel`, `voicestudio`, `upscayl` (через Wake Router), `docker-ops` та **`memory`** (`@modelcontextprotocol/server-memory` або `Cognee` з томом `/data/memory`).
1. Підключити Telegram-плагін (`allowedChatIds`) + сповіщення про cold start («Запускаю сервіс...»), розшифровку голосових (хмарний STT fallback коли `voicestudio` спить, або локально) та автоматичне надсилання відео/фото-прев'ю.
1. Зафіксувати платформений доступ у `compose.linux.yml` (внутрішні Docker URL) та `compose.macos.yml` (`host.docker.internal` + `~/.openreel:ro` + опціональний `host-lifecycle-helper.py`).
1. Налаштувати `config/dsh/mcp.yml`: підключити Оркестратору `docker-ops` та **`memory`** (`@modelcontextprotocol/server-memory` або `Cognee` з томом `/data/memory`), а субагентам — прив'язки **лише** до відповідного сервісного MCP (`arcreel`, `openreel`, `voicestudio`, `upscayl` через Wake Router).
1. Налаштувати в Telegram сповіщення про делегування та cold start («Запускаю сервіс...»), розшифровку голосових (хмарний STT fallback коли `voicestudio` спить, або локально) та автоматичне надсилання відео/фото-прев'ю.
1. Передати змінну **`PLATFORM=linux`** (`compose.linux.yml`) або **`PLATFORM=macos`** (`compose.macos.yml`) у середовище `dsh` і субагентів, щоб вони коректно обирали апаратні бекенди своєї ОС.

- **Verification:**
  - Команда в Telegram «Створи короткий ролик в ArcReel за сценарієм...» автоматично підвантажує `.dsh/skills/arcreel/SKILL.md`, викликає `mcp__arcreel__*` і запускає задачу.
  - Команда «Озвуч або переклади це відео іншим голосом» підвантажує `.dsh/skills/voicestudio/SKILL.md`, за потреби підіймає `voicestudio` і повертає шлях до аудіо/дубльованого відео без base64-сміття в контексті.
  - Команда «Перевір статус контейнерів і температуру» викликає `mcp__docker_ops__*` без прямого доступу до `docker.sock`.
  - У простої всі медіасервіси вимкнені (`docker ps` показує лише Always-On Core, `0` МБ VRAM зайнято).
  - Команда в Telegram «Озвуч або переклади це відео іншим голосом» підвантажує `.dsh/skills/voicestudio/SKILL.md`, автоматично **без підтвердження** підіймає контейнер `voicestudio`, виконує задачу, надсилає результат і повертає шлях без base64-сміття.
  - Після закінчення задачі (або через `IDLE_TIMEOUT_MIN` у простої) `voicestudio` автоматично вимикається і звільняє RAM/VRAM.
  - Команда в Telegram «Створи короткий ролик в ArcReel...» підіймає `arcreel` через `start_service`/Wake Router, запускає рендер і не зупиняє його, доки `busy_check == true`.
  - Після перезапуску контейнера `dsh` агент пам'ятає назву поточного проєкту та налаштування користувача завдяки `mcp-memory`.
**Verification:**

- У простої всі медіасервіси вимкнені (`docker ps` показує лише Always-On Core, `0` МБ VRAM зайнято).
- Команда в Telegram «Збільш це фото в 4 рази моделлю ultrasharp» підвантажує `.dsh/skills/upscayl/SKILL.md`, автоматично **без підтвердження** підіймає `upscayl`, повертає покращене зображення та вимикає сервіс після простою.
- Команда «Озвуч або переклади це відео іншим голосом» підвантажує `.dsh/skills/voicestudio/SKILL.md`, автоматично підіймає `voicestudio`, виконує задачу та повертає шлях без base64-сміття.
- Команда «Створи короткий ролик в ArcReel...» підіймає `arcreel` через `start_service`/Wake Router, запускає рендер і не зупиняє його, доки `busy_check == true`.
- Після перезапуску контейнера `dsh` агент пам'ятає назву поточного проєкту та налаштування користувача завдяки `mcp-memory`.
- У простої всі медіасервіси та субагенти вимкнені (`docker ps` показує лише Always-On Core, `0` МБ VRAM зайнято).
- Складна команда в Telegram (*«Покращ обкладинку 4×, озвуч сценарій чоловічим голосом і змонтуй ролик»*) змушує Оркестратора:
  1. по черзі розбудити `upscayl` → `voicestudio` → `arcreel`/`worker-ffmpeg`;
  2. делегувати кожну підзадачу профільному субагенту (`agent-upscayl` сам обрав модель і `-t`, `agent-voicestudio` сам обрав TTS-рушій, `agent-ffmpeg` обрав кодек під `PLATFORM`);
  3. отримати `SubagentResult` із заповненим `decisions_made`, надіслати прев'ю в Telegram і приспати контейнери після завершення.
- Субагент `agent-upscayl` не має доступу до інструментів `mcp-docker-ops` чи `ArcReel` (ізоляція прав).
- Після перезапуску контейнера `dsh` Оркестратор пам'ятає назву поточного проєкту та налаштування користувача завдяки `mcp-memory`.

---

## Phase 4: Моніторинг заліза та вебдашборд стану

**Ціль:** Бачити температури ноутбука, навантаження GPU/CPU, черги `ArcReel`/`worker-ffmpeg` і дії агента з телефона в реальному часі.
**Ціль:** Бачити температури ноутбука, навантаження GPU/CPU, енергостан контейнерів, черги рендерів і дії агента з телефона в реальному часі.
**Ціль:** Бачити температури ноутбука, навантаження GPU/CPU, енергостан контейнерів, активних субагентів, черги рендерів і журнал рішень із телефона в реальному часі.

### Варіант Linux (моніторинг)

- Запустити `beszel-hub` і `beszel-agent` у Docker (`compose.linux.yml`) із монтуванням `/sys`, `/proc`, `/var/run/docker.sock:ro` та доступом до `nvidia-smi`.

### Варіант macOS (моніторинг)

- Запустити `beszel-hub` у Docker; **`beszel-agent`** встановити нативно на macOS (`brew install beszel-agent` / `launchd`), вказавши адресу `127.0.0.1:<BESZEL_PORT>`, щоб агент зчитував реальну температуру SoC, RAM і SSD MacBook.

### Спільний кастомний дашборд (`services/dashboard/`)

- Реалізувати `FastAPI` + `WS /ws/live` + адаптивний мобільний фронтенд:
  - картки стану контейнерів (`dsh`, `arcreel`, `voicestudio`, `openreel`, `worker-ffmpeg`, `redis`) із кнопками рестарту / старту on-demand;
  - картки стану контейнерів (`dsh`, `arcreel`, `voicestudio`, `openreel`, `worker-ffmpeg`, `redis`) з відображенням енергостану (`Sleeping / Starting / Running / Stopping`), зворотним відліком до авто-сну та ручними кнопками `Wake / Sleep / Restart` (`POST /api/services/{name}/start`, `/stop`, `/restart`);
  - картки стану сервісів (`dsh`, `arcreel`, `voicestudio`, `upscayl`, `openreel`, `worker-ffmpeg`, `redis`) з відображенням енергостану (`Sleeping / Starting / Running / Stopping`), зворотним відліком до авто-сну та ручними кнопками `Wake / Sleep / Restart` (`POST /api/services/{name}/start`, `/stop`, `/restart`);
  - віджет здоров'я заліза (температура, диск `/data`, індикатор Thermal Guard);
  - об'єднана черга завдань (`ArcReel GenerationWorker` + `worker-ffmpeg`) з прогресом `%`;
  - об'єднана черга завдань (`ArcReel GenerationWorker` + `worker-ffmpeg` + `Upscayl`) з прогресом `%`;
  - стрічка аудит-логу останніх дій `dsh` та швидкі посилання на `dsh web`, `ArcReel UI` і `VoiceStudio UI`.
  - стрічка аудит-логу делегувань (`Оркестратор → субагент → decisions_made`) та швидкі посилання на `dsh web`, `ArcReel UI` і `VoiceStudio UI`.
- (Опціонально) Профіль `--profile ops`: `Homepage` + `Uptime Kuma`.

**Verification:**

- У `Beszel` відображаються реальні температури хоста (GPU/CPU на Linux або Apple Silicon SoC на macOS).
- Під час активного рендеру прогрес-бар у `FastAPI` дашборді оновлюється по WebSocket без перезавантаження сторінки.
- Під час активного рендеру чи апскейлу прогрес-бар та енергостан сервісу в `FastAPI` дашборді оновлюються по WebSocket без перезавантаження сторінки.
- Під час активного рендеру чи апскейлу прогрес-бар, активний субагент (`decisions_made`) та енергостан сервісу в `FastAPI` дашборді оновлюються по WebSocket без перезавантаження сторінки.

---

## Phase 5: Віддалений доступ із телефона поза домом

**Ціль:** Безпечно відкривати `dashboard`, `dsh web`, `ArcReel UI` та `Beszel` з мобільного інтернету без пробросу портів на роутері.
**Ціль:** Безпечно відкривати `dashboard`, `dsh web`, `ArcReel UI`, `VoiceStudio UI` та `Beszel` з мобільного інтернету без пробросу портів на роутері.

### Варіант Linux (віддалений доступ)

- **Спосіб А (Tailscale):** у `compose.linux.yml` підняти контейнер `tailscale` у `edge-net` (`NET_ADMIN`, `/dev/net/tun`) і відкрити сервіси лише в приватному tailnet.
- **Спосіб Б (Cloudflare Tunnel):** підняти `cloudflared` у `edge-net` + увімкнути **Cloudflare Access** (email OTP / SSO) перед `dsh web` і дашбордом.

### Варіант macOS (віддалений доступ)

- **Спосіб А (Tailscale):** використовувати нативний **Tailscale.app** на macOS + `tailscale serve` (проксіює локально прив'язані порти `dashboard`, `dsh web`, `arcreel`, `beszel` лише у ваш tailnet, без відкриття в LAN).
- **Спосіб А (Tailscale):** використовувати нативний **Tailscale.app** на macOS + `tailscale serve` (проксіює локально прив'язані порти `dashboard`, `dsh web`, `arcreel`, `voicestudio`, `beszel` лише у ваш tailnet, без відкриття в LAN).
- **Спосіб Б (Cloudflare Tunnel):** підняти `cloudflared` у Docker (`compose.macos.yml`) + **Cloudflare Access** (працює однаково з Linux).

**Verification:**

- Із телефона через мобільний інтернет (Wi-Fi вимкнено) відкриваються дашборд, `dsh web`, `ArcReel` і (за потреби) `VoiceStudio UI`.
- Із неавторизованого пристрою або без VPN/Access сервіси недоступні (закрито).

---

## Phase 6: Гарденінг, термозахист, бекапи та експлуатація

**Ціль:** Захистити ноутбук від перегріву, переповнення SSD та втрати контексту агента при збоях.

**Задачі:**

1. **Thermal Guard:**
   - *Linux:* автоматична пауза нових завдань у черзі при GPU > 85°C або CPU > 90°C + кулдаун до < 75°C + алерт у Telegram.
   - *macOS:* пауза при високому thermal pressure / перегріві SoC за даними нативного агента + алерт у Telegram.
2. **Disk Space Guard:** при залишку < 15 ГБ на `/data` — автоочищення `tmp/` і блокування нових рендерів з алертом.
3. **Єдиний бекап (`scripts/backup-db.sh`):** щоденне резервне копіювання `SQLite` (`ArcReel`, `VoiceStudio`, `dashboard`), профілів голосів (`/data/voicestudio/profiles`), `/data/memory/` (пам'ять агента), `.dsh/skills/` та `config/dsh/` у `/data/backups` (ротація 7 останніх копій).
4. **Стрес-тест і відновлення:** перевірка поведінки після раптового рестарту живлення (`restart: unless-stopped`, відновлення черги `ArcReel` через `RestartRecovery`, скидання протухлого `gpu:mutex` по TTL).
5. **Стрес-тест Scale-to-Zero і відновлення:**
6. **Єдиний бекап (`scripts/backup-db.sh`):** щоденне резервне копіювання `SQLite` (`ArcReel`, `VoiceStudio`, `dashboard`), профілів голосів (`/data/voicestudio/profiles`), кастомних моделей (`/data/models/upscayl`), `/data/memory/` (пам'ять агента), `.dsh/skills/` та `config/dsh/` у `/data/backups` (ротація 7 останніх копій).
7. **Стрес-тест Scale-to-Zero і відновлення:**
8. **Єдиний бекап (`scripts/backup-db.sh`):** щоденне резервне копіювання `SQLite` (`ArcReel`, `VoiceStudio`, `dashboard`), профілів голосів (`/data/voicestudio/profiles`), кастомних моделей (`/data/models/upscayl`), `/data/memory/` (пам'ять Оркестратора), `.dsh/agents/`, `.dsh/skills/` та `config/dsh/` у `/data/backups` (ротація 7 останніх копій).
9. **Стрес-тест Scale-to-Zero, ізоляції субагентів і відновлення:**
   - Перевірка після перезавантаження хоста: автоматично підіймається **лише Always-On Core**, а всі важкі медіаконтейнери (`restart: "no"`) залишаються вимкненими до першої команди.
   - Тест `busy_check`: Idle Auto-Stop Reaper **не зупиняє** `arcreel`/`worker-ffmpeg`/`voicestudio` під час активного рендеру чи генерації.
   - Тест `gpu_exclusive`: при запиті на другий важкий GPU-сервіс (наприклад, `worker-comfyui` після простою `voicestudio`) перший автоматично вимикається перед стартом другого.
   - Тест `busy_check`: Idle Auto-Stop Reaper **не зупиняє** `arcreel`/`worker-ffmpeg`/`voicestudio`/`worker-upscayl` під час активного рендеру, дубляжу чи пакетного апскейлу.
   - Тест `gpu_exclusive`: при запиті на другий важкий GPU-сервіс (наприклад, `worker-upscayl` чи `worker-comfyui` після простою `voicestudio`) перший автоматично вимикається перед стартом другого.
   - Тест ізоляції прав: субагент `agent-upscayl` не може викликати інструменти `mcp-docker-ops` чи інших сервісів.
   - Відновлення черги `ArcReel` (`RestartRecovery`) і скидання протухлого `gpu:mutex` по TTL.

**Verification:**

- Імітація перегріву ставить чергу на паузу і надсилає сповіщення в Telegram.
- Після примусового рестарту хоста або Docker усі сервіси автоматично підіймаються, `dsh` зберігає пам'ять про проєкти, а виклик резервного скрипту створює валідний архів.
- Після примусового рестарту хоста підіймаються лише Always-On контейнери (`dsh`, `mcp-docker-ops`, `redis`, `dashboard`), `dsh` зберігає пам'ять про проєкти, а виклик резервного скрипту створює валідний архів.
- Активний рендер не переривається Idle Reaper-ом, а через `IDLE_TIMEOUT_MIN` після завершення контейнер сам засинає.
- Активний рендер/апскейл не переривається Idle Reaper-ом, а через `IDLE_TIMEOUT_MIN` після завершення сервіс сам засинає.

---

## Architecture Decision Records (ADR)

| ID | Рішення | Обраний варіант | Причина вибору |
| :--- | :--- | :--- | :--- |
| **ADR-001** | Агентський harness | **`DeepSeek Harness (dsh)` + `.dsh/skills/*/SKILL.md`** | Нативні скіли з lazy loading і MCP дозволяють додавати нові Docker-сервіси без переписування коду агента |
| **ADR-002** | Пам'ять агента | **Сесії `dsh` + зовнішній `MCP Memory` (`server-memory` / `Cognee`)** | Агент пам'ятає поточні проєкти, пресети й артефакти між перезапусками та сесіями |
| **ADR-001** | Агентський harness | **`DeepSeek Harness (dsh)` + `.dsh/agents/` + `SKILL.md`** | Нативні субагенти (`ctx.subagents`) та скіли дозволяють масштабувати нові Docker-сервіси без розростання контексту й коду ядра |
| **ADR-002** | Пам'ять агента | **Сесії Оркестратора + зовнішній `MCP Memory` (`server-memory` / `Cognee`)** | Оркестратор пам'ятає проєкти й пресети між перезапусками, не забруднюючи контекст трейсами субагентів |
| **ADR-003** | Основна AI-відеостудія | **`ArcReel/ArcReel` у Docker (порт `1241`)** | Docker-native, має вбудований Streamable-HTTP MCP (`server/remote_mcp.py`), контроль витрат і FFmpeg-рендер |
| **ADR-004** | Відеоредактор `OpenReel` | **Linux: Docker (`Xvfb` + GPU) / macOS: нативний хост + `host.docker.internal`** | На macOS Docker VM не дає GPU passthrough для Electron/WebGPU/Metal, тому гібридна схема через HTTP MCP дає максимальну швидкість |
| **ADR-005** | Безпека Docker | **`mcp-docker-ops` → `tecnativa/docker-socket-proxy`** | Захищає хост від root-доступу; `dsh` ніколи не отримує сирий `/var/run/docker.sock` і довільний docker-exec |
| **ADR-006** | Платформені оверлеї | **`docker-compose.yml` + `compose.linux.yml` / `compose.macos.yml`** | Один спільний репозиторій і однакові скіли агента працюють на обох ОС із урахуванням GPU, сенсорів і мережі |
| **ADR-007** | Локальний голос, дубляж і STT | **`debpalash/VoiceStudio` (порт `3900`, on-demand)** | Замінює платні ElevenLabs/OpenAI Audio та окремий `worker-transcribe`; має вбудований MCP і drop-in API для `ArcReel`; на Linux у Docker з GPU, на macOS — Docker CPU або нативно з MLX/MPS |
| **ADR-006** | Платформені оверлеї | **`docker-compose.yml` + `compose.linux.yml` / `compose.macos.yml`** | Один спільний репозиторій і однакові субагенти працюють на обох ОС із урахуванням `PLATFORM=linux\|macos` |
| **ADR-007** | Локальний голос, дубляж і STT | **`debpalash/VoiceStudio` (порт `3900`, Scale-to-Zero)** | Замінює платні ElevenLabs/OpenAI Audio та окремий `worker-transcribe`; має вбудований MCP і drop-in API для `ArcReel`; на Linux у Docker з GPU, на macOS — Docker CPU або нативно з MLX/MPS |
| **ADR-008** | Керування життєвим циклом контейнерів | **Scale-to-Zero (`restart: "no"`) + Wake Router + Idle Reaper у `mcp-docker-ops`** | Важкі сервіси витрачають `0` МБ RAM/VRAM у простої, автоматично вмикаються під задачу без ручного SSH і гарантовано вимикаються по `busy_check == false` + таймауту |
| **ADR-009** | Локальний AI-апскейлер зображень | **Headless `upscayl-bin` + `exiftool` (порт `3910`, без Electron GUI)** | Уникає накладних витрат Electron/`Xvfb`; на Linux працює у легкому Docker-контейнері з Vulkan GPU, на macOS — нативно на хості через Apple Silicon Metal/MoltenVK |
| **ADR-010** | Ієрархія мультиагентності | **Оркестратор → Service Specialist Subagents (`@deepseek-ai/dsh-subagent-dsh-sdk`)** | Кожен сервіс має профільного агента-експерта (`AGENT.md` + `SKILL.md`), який сам обирає параметри сервісу, ізолює свій контекст і права, та працює лише на час задачі |

---

## Матриця ризиків та мітигацій

| Ризик | Важливість | ОС | Мітигація |
| :--- | :--- | :--- | :--- |
| **Відсутність автентифікації в `dsh web` (порт `3080`)** | Критичний | Обидві | Ніколи не публікувати порт назовні; доступ лише через `Tailscale` або `Cloudflare Access` |
| **Шкідливі/неперевірені Cordis-плагіни в `dsh`** | Високий | Обидві | Використовувати лише перевірені офіційні/аудовані пакети з фіксованими версіями |
| **Зациклення або перевитрата токенів при делегуванні субагентам** | Середній | Обидві | Ліміт `max_steps` і таймаут на субагента в `profile.cordis.yml`, дешевша модель для вузьких виконавців (`upscayl`, `ffmpeg`), повернення лише стислого `SubagentResult` |
| **Відмова `bubblewrap` (`bwrap`) усередині Docker на macOS** | Середній | macOS | Перевірити user namespaces в OrbStack або запускати `ArcReel` у `compose.macos.yml` без вкладеної `bwrap`-пісочниці |
| **Повільний рендер `OpenReel` через відсутність GPU у Docker VM** | Високий | macOS | На macOS не пхати `OpenReel` у Docker — запускати нативно на хості з підключенням `dsh` через `host.docker.internal` |
| **`Invalid GPU` або відсутність Vulkan у `Upscayl` всередині macOS Docker VM** | Високий | macOS | На macOS запускати `upscayl-bin` нативно на хості (MoltenVK/Metal) через `host.docker.internal:3910`, а не в Linux VM |
| **VRAM OOM при великих картинках в `Upscayl`** | Середній | Обидві | Використання параметра розміру тайлів `-t` (наприклад, `128` або `64`) та координація через `gpu:mutex` |
| **VRAM OOM при великих картинках в `Upscayl`** | Середній | Обидві | Автопідбір параметра розміру тайлів `-t` (`128` / `64`) субагентом `agent-upscayl` та координація через `gpu:mutex` |
| **Неправдиві або відсутні температури в Docker на macOS** | Середній | macOS | Ставити `beszel-agent` нативно на хост macOS (Homebrew/launchd), а не в Linux-VM |
| **Перегрів ноутбука та VRAM OOM** | Високий | Обидві | Хмарна LLM (`0` VRAM), `gpu:mutex=1` на Linux, ліміт RAM Docker VM на macOS, Thermal Guard із автопаузою черги |
| **Переповнення SSD медіафайлами й логами** | Високий | Обидві | Ротація логів (`10m x 3`), TTL-очищення `tmp/`, Disk Space Guard (блок черги при < 15 ГБ) |
| **Конкуренція за VRAM при `VoiceStudio` (`Demucs`/`WhisperX`)** | Високий | Linux | On-demand режим (`--profile voice`), вивантаження моделей у простої та координація через `gpu:mutex` |
| **Конкуренція за VRAM при `VoiceStudio` (`Demucs`/`WhisperX`)** | Високий | Linux | Scale-to-Zero режим (`restart: "no"`), вивантаження моделей у простої та координація через `gpu:mutex` |
| **Роздування контексту LLM або ліцензійний ризик `VoiceStudio`** | Середній | Обидві | Обов'язковий `OMNIVOICE_MCP_OUTPUT_MODE=files` (ніякого base64 в контекст), `OMNIVOICE_MCP_BASE_PATH=/data/media` та перевірка ліцензій ваг моделей (`CC-BY-NC` тощо) |
| **Роздування контексту LLM або ліцензійний ризик `VoiceStudio`** | Середній | Обидві | Обов'язковий `OMNIVOICE_MCP_OUTPUT_MODE=files` (ніякого base64 в контекст), `OMNIVOICE_MCP_BASE_PATH=/data/media` та перевірка ліцензій ваг моделей (`CC-BY-NC`) субагентом `agent-voicestudio` |
| **Пошкодження SQLite чи переривання рендеру при автовимкненні** | Високий | Обидві | Обов'язковий `busy_check` перед будь-яким авто-стопом, graceful `SIGTERM` (`t=30`), `force=True` тільки за кнопкою підтвердження |
| **Зависання MCP або таймаут через cold start вимкненого контейнера** | Середній | Обидві | **Wake-on-Demand Router** у `mcp-docker-ops`, таймаут очікування `/health` (`120 с`) і миттєве сповіщення в Telegram «Запускаю сервіс...» |
