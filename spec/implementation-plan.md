# Поетапний план реалізації (`Paperclip` + `DeepSeek`, Phase 0 – Phase 6)

План побудований інкрементально з фокусом на **швидкий MVP**: спочатку підіймається мінімальний наскрізний конвеєр (**`Paperclip` + `DeepSeek` + `Vaudio` + `VoiceStudio` + `ArcReel` / `OpenReel` + `agent-qa`**), а після перших 10 стабільних рілсів підключаються `Upscayl`, `Beszel`, `Cognee` та `ComfyUI`. Для кожної фази вказано окремі кроки під **Варіант Linux** та **Варіант macOS**, із базовим принципом **Scale-to-Zero**.

Пов’язані документи: [README.md](./README.md) · [architecture.md](./architecture.md) · [components.md](./components.md) · [paperclip-evaluation.md](./paperclip-evaluation.md) · [paperclip-agent-roles.md](./paperclip-agent-roles.md) · [vaudio-integration-plan.md](./vaudio-integration-plan.md)

---

## Phase 0: Підготовка ноутбука та хостового середовища

**Ціль:** Підготувати ноутбук до стабільної фонової роботи, перевірити Docker-рантайм, доступ до GPU/сенсорів і створити дерево директорій даних.

### Варіант Linux (підготовка хоста)

1. Налаштувати живлення та закриту кришку в `/etc/systemd/logind.conf`:
   - `HandleLidSwitch=ignore`, `HandleLidSwitchExternalPower=ignore` (лише від розетки), виконати `systemctl restart systemd-logind`.
2. Встановити **Docker Engine**, **Docker Compose v2**, Node.js 22+ / `pnpm` (для `Paperclip` та локальних адаптерів).
3. Налаштувати GPU і Vulkan passthrough:
   - Для NVIDIA: драйвер хоста + `nvidia-container-toolkit` + підтримка Vulkan ICD (`nvidia-smi` та `vulkaninfo --summary`).
   - Для Intel/AMD: `/dev/dri/renderD128`, права групи `render`/`video`, Mesa Vulkan (`vulkan-tools`).
4. Встановити `lm-sensors` (`sensors-detect`) для зчитування температур CPU/плати.

### Варіант macOS (підготовка хоста)

1. Налаштувати живлення, щоб MacBook не засинав під час рендеру:
   - `sudo pmset -c disablesleep 1` (або фоновий `caffeinate -dimsu`) при живленні від адаптера; забезпечити вільний відвід тепла.
2. Встановити **OrbStack** *(рекомендовано: менше споживання RAM/CPU, динамічне повернення пам'яті)* або Docker Desktop, а також Node.js 22+ / `pnpm` / `uv`.
3. Встановити **Homebrew** та нативні хостові інструменти (`ffmpeg`, `exiftool`, а для Phase 4+ `beszel-agent`, `macmon`).
4. Перевірити доступність `host.docker.internal` із тестового контейнера та виділити в OrbStack/Docker Desktop безпечний ліміт RAM (50–60% від Unified Memory).

### Спільні артефакти та верифікація

- Створити структуру `/data/media/{inbox,working,outbox,tmp}`, `/data/paperclip`, `/data/arcreel`, `/data/voicestudio`, `/data/models/upscayl`, `/data/memory`, `/data/backups` (на macOS — наприклад, `~/video-server-data/...`, прив'язану через `DATA_ROOT` у `.env`).
- Створити `.env` з `.env.example` (включно з `DEEPSEEK_API_KEY`, `ARCREEL_MCP_KEY`, `OMNIVOICE_API_KEY`, `VIDBEE_AUTOMATION_TOKEN`, `TELEGRAM_BOT_TOKEN`, `TELEGRAM_ALLOWED_CHAT_IDS`), а також `scripts/linux/check-host.sh` та `scripts/macos/check-host.sh`.
- **Verification:** `docker compose version` повертає v2; скрипт перевірки хоста підтверджує відсутність сну, вільне місце > 50 ГБ і працездатність GPU/сенсорів.

---

## Phase 1: Базовий каркас Docker Compose, безпека та Scale-to-Zero

**Ціль:** Підняти базову мережеву інфраструктуру, ізольований проксі Docker API, сховище стану `redis` та реєстр `ON_DEMAND_SERVICES`.

### Спільні задачі

1. Створити базовий `docker-compose.yml` із 4 мережами (`socket-proxy-net`, `control-net`, `worker-net`, `edge-net`), розділивши сервіси на:
   - **Always-On Core** (`restart: unless-stopped`): `docker-socket-proxy`, `mcp-docker-ops`, `telegram-bot`, `redis` (і на Phase 4 `beszel-hub`).
   - **On-Demand / Scale-to-Zero** (**`restart: "no"`**): `arcreel`, `voicestudio`, `worker-ffmpeg` (+ `vaudio`, `openreel-desktop`, `worker-upscayl` у Linux-оверлеї).
2. Налаштувати **`tecnativa/docker-socket-proxy`**:
   - Монтування `/var/run/docker.sock:/var/run/docker.sock:ro`.
   - Прапори: `CONTAINERS=1`, `INFO=1`, `PING=1`, `POST=1` (тільки `start`/`stop`/`restart` для allowlist-реєстру `ON_DEMAND_SERVICES`); усі небезпечні (`EXEC`, `VOLUMES`, `NETWORKS`, `SYSTEM`, `PRIVILEGED`, `BUILD`) = `0`.
3. Додати **`redis`** (`appendonly yes` — зберігає `last_active_at`, `gpu:mutex`, прапори `stop_after_job` і чергу FFmpeg) та глобальну ротацію логів (`json-file`, `max-size: 10m`, `max-file: 3`).
4. Описати реєстр **`ON_DEMAND_SERVICES`** (`idle_timeout_min`, `gpu_exclusive`, `health_url`, `busy_check_url`, cold-start таймаут).

### Варіант Linux (`compose.linux.yml`)

- Налаштувати `PUID`/`PGID` на том `DATA_ROOT`, задати `PLATFORM=linux`.
- Створити On-Demand контейнери без запуску (`docker compose -f docker-compose.yml -f compose.linux.yml create`).

### Варіант macOS (`compose.macos.yml`)

- Додати `extra_hosts: ["host.docker.internal:host-gateway"]`, задати `PLATFORM=macos`.
- Підготувати `scripts/macos/host-lifecycle-helper.py` (`127.0.0.1:3999` + Bearer-токен + allowlist для `vaudio`, `voicestudio`, `openreel`, `upscayl`).
- Створити On-Demand контейнери без запуску.

**Verification:**
- `docker-socket-proxy` та `redis` у статусі `healthy`; On-Demand контейнери перебувають у стані `Created`/`Exited` (`0` МБ RAM/VRAM).
- Запит `GET /containers/json` до проксі повертає `200 OK`, а `POST /exec` чи `GET /volumes` — `403 Forbidden`.

---

## Phase 2: Підключення медіасервісів (MVP-ядро + підготовка Post-MVP)

**Ціль:** Розгорнути та перевірити кожен медіасервіс у режимі cold-start / graceful-stop, перш ніж підключати агентів у `Paperclip`.

### 2.1 `YAROVISION Vaudio` (`VidBee`, порт `27100`, Scale-to-Zero — MVP)

- **Варіант Linux:** додати Docker-сервіс `vaudio` (`restart: "no"`) у `compose.linux.yml` зі спільним томом `/data/media` та токеном `VIDBEE_AUTOMATION_TOKEN`.
- **Варіант macOS:** перевірити нативний Desktop MCP у режимі `--background` (`http://host.docker.internal:27100/mcp` / `/ready`) та додати запуск/зупинку в allowlist `host-lifecycle-helper.py`.

### 2.2 `YAROVISION voice` (ex-`VoiceStudio`, порт `3900`, Scale-to-Zero — MVP)

- Зібрати `yarovision-voice:local` із `../voicestudio/deploy/Dockerfile` (`restart: "no"`), змонтувати `/data/voicestudio:/app/omnivoice_data` і `/data/media:/data/media`.
- Задати змінні: `OMNIVOICE_SERVER_MODE=1`, `OMNIVOICE_API_KEY`, `OMNIVOICE_MCP_OUTPUT_MODE=files`, `OMNIVOICE_MCP_BASE_PATH=/data/media`, **`OMNIVOICE_MCP_ALLOWED_HOSTS=voicestudio,voicestudio:3900,yarovision-voice,yarovision-voice:3900,host.docker.internal,host.docker.internal:3900`**, `DEEPSEEK_API_KEY`, `DEEPSEEK_MODEL`, `DEEPSEEK_BASE_URL`.
- **Варіант Linux:** `--gpus all` (CUDA) або ROCm + `gpu:mutex`.
- **Варіант macOS:** рекомендовано нативний запуск на хості (`127.0.0.1:3900`) для **Apple Silicon MLX-Audio / MLX Whisper / MPS** (або CPU Docker-режим для легких TTS-задач).

### 2.3 `YAROVISION Art` (`YV Art`, ex-`ArcReel`, порт `1241`, Scale-to-Zero — MVP)

- Підключити `ArcReel` (`restart: "no"`) у `control-net` та `edge-net`, змонтувати `/data/arcreel` і `/data/media`.
- Задати `AUTH_USERNAME`, `AUTH_PASSWORD`, `AUTH_TOKEN_SECRET` і Bearer-ключ `arc-*` для `server/remote_mcp.py`.
- Підключити `YAROVISION voice` у налаштуваннях `ArcReel` як локальний OpenAI-сумісний TTS (`/v1/audio/speech`).
- **Linux vs macOS:** на Linux передати `cap_add: [NET_ADMIN]` для `bubblewrap`; на macOS у Linux-VM за потреби вимкнути вкладений `bwrap`.

### 2.4 `YAROVISION Reels` (`YV Reels`, ex-`OpenReel Video`, Scale-to-Zero — MVP)

- **Варіант Linux:** зібрати `services/workers/openreel-linux/Dockerfile` (`restart: "no"`, `Xvfb`, `shm_size: "2gb"`, `ffmpeg`, GPU) або використовувати CLI `packages/agent-runner`.
- **Варіант macOS:** встановити **OpenReel Desktop нативно на macOS** (Metal/WebGPU/VideoToolbox), примонтувати `~/.openreel:ro` для читання bearer-токена, керувати запуском через `host-lifecycle-helper.py :3999`.

### 2.5 `worker-ffmpeg` (Scale-to-Zero — MVP) та `upscayl/upscayl` (порт `3910` — Post-MVP)

- **`worker-ffmpeg`:** на Linux — `h264_nvenc`/`vaapi` у Docker; на macOS — `libx264` у Docker або нативний host-демон із `h264_videotoolbox` (генерація прев'ю `<= 48 МБ`, нарізка кадрів, вшивання `.srt`).
- **`upscayl` *(Post-MVP, після 10 стабільних рілсів)*:** headless HTTP/MCP-воркер на порту `3910` поверх `upscayl-bin` + `exiftool` (Linux — Docker Vulkan GPU; macOS — нативний MoltenVK/Metal через `host-lifecycle-helper.py`).

**Verification:**
- Кожен MVP-сервіс (`vaudio`, `voicestudio`, `arcreel`, `openreel`, `worker-ffmpeg`) коректно проходить цикл **cold start → `/health` → graceful stop (`SIGTERM`, `t=30`)** без пошкодження БД.
- `Vaudio` завантажує тестове відео у `/data/media/working/`; `VoiceStudio` генерує тестову озвучку у `/data/media/tmp/` (`files` mode); `ArcReel` бачить `VoiceStudio` як локальний TTS; `OpenReel` відповідає по HTTP MCP.

---

## Phase 3: Розгортання `Paperclip`, агентів `DeepSeek`, `mcp-docker-ops` та MVP-пайплайну

**Ціль:** Підняти **`Paperclip`** як головного оркестратора, підключити головних агентів на **`DeepSeek`**, налаштувати Wake Router / Idle Reaper і прогнати **1 наскрізний цикл виробництва рілса**.

### Задачі

1. **Розгорнути `Paperclip` (Server + React UI):**
   - Запустити `Paperclip` із персистентним сховищем `/data/paperclip` (на macOS рекомендовано нативно на хості або з доступом до `host.docker.internal` та `/data/media`, щоб `opencode_local`/`claude_local` працювали без зайвих прошарків).
2. **Реалізувати `services/mcp-docker-ops/`:**
   - MCP-інструменти (`start_service`, `stop_service`, `get_services_power_state`, `get_hardware_health`, `cleanup_temp_files`) поверх `docker-socket-proxy` та `host-lifecycle-helper.py`.
   - **Wake-on-Demand Router** (автопробудження `vaudio`, `voicestudio`, `arcreel`, `openreel`, `upscayl` при першому MCP-виклику).
   - **Idle Auto-Stop Reaper** (перевірка `last_active_at` + `busy_check` кожні 60 с і зупинка простоюючих сервісів).
3. **Налаштувати Org Chart та адаптери `DeepSeek` у `Paperclip`:**
   - **Продюсер / Оркестратор (CEO):** `claude_local` (`https://api.deepseek.com/anthropic`) або `opencode_local` із моделлю **`deepseek-v4-pro` / `deepseek-reasoner`** (або опціонально Claude / GPT-6 Astra).
   - **Сервісні агенти (`agent-vaudio`, `agent-voicestudio`, `agent-arcreel`, `agent-openreel`, `agent-ffmpeg`):** адаптер **`opencode_local`** (або `hermes_local`) із `https://api.deepseek.com` та моделлю **`deepseek-flash` / `deepseek-chat`**. Кожному агенту призначити **лише** його MCP-сервер.
   - **`agent-qa` *(опціонально)*:** VLM-модель (Gemini / GPT-6 Astra) для перевірки 4–6 ключових кадрів і звуку перед `Approval`.
4. **Перенести `SKILL.md` у `Paperclip` (Skill Studio / Runtime Skill Injection):**
   - Використати готовий `.dsh/agents/voicestudio/SKILL.md` та створити за його шаблоном `SKILL.md` для `vaudio`, `arcreel`, `openreel`, `ffmpeg` (у т.ч. передаючи `PLATFORM=linux|macos` і жорстку «зону правди»).
5. **Налаштувати Budget Controls, Routines та Approvals у `Paperclip`:**
   - Встановити ліміти витрат DeepSeek-токенів по агентах.
   - Увімкнути обов’язковий **Approval Gate** перед фінальним релізом із `/data/media/outbox/`.
6. **Підключити Telegram-бота (`services/telegram-bot/`):**
   - Налаштувати `long-polling` із whitelist `TELEGRAM_ALLOWED_CHAT_IDS` (без відкриття портів на роутері).
   - Підключити створення **Issues** у `Paperclip` із текстових повідомлень, посилань та голосових `.ogg` (розшифровка через `VoiceStudio` або хмарний STT fallback).
   - Налаштувати надсилання сповіщень про cold start, відео-прев'ю (`<= 48 МБ`) та inline-кнопки **`Approve / Reject`** (через Paperclip Approvals API).

**Verification (MVP Gate — до переходу на Phase 4+):**
- У простої всі медіасервіси вимкнені (`0` МБ VRAM зайнято).
- Команда або голосове повідомлення в Telegram створює Issue у `Paperclip`, чужі `chat_id` відхиляються.
- - Пройдено **1 повний наскрізний цикл у `Paperclip` (послідовно через `blockedByIssueIds`):** *Telegram / Issue → `agent-vaudio` → `agent-voicestudio` → `agent-arcreel` → `agent-openreel` → `agent-qa` → прев'ю `<= 48 МБ` + inline `Approval` у Telegram → готовий рілс у `/data/media/outbox/`*.
- Сервіси автоматично прокинулися через Wake Router, не зупинилися під час `busy_check == true` і заснули після таймауту простою.
- Прогнано серію з **10 стабільних рілсів** (через `Routines` або вручну) із контролем бюджету в Paperclip UI.

---

## Phase 4: Моніторинг заліза (`Beszel`) та Thermal/Disk Guard *(Post-MVP)*

**Ціль:** Бачити реальні температури ноутбука, VRAM/RAM і вільне місце на SSD без розробки окремого дашборда (веб-інтерфейс для задач і логів уже дає `Paperclip React UI`).

### Варіант Linux

- Запустити `beszel-hub` і `beszel-agent` у Docker (`compose.linux.yml`) із `/sys`, `/proc`, `/var/run/docker.sock:ro` та `nvidia-smi`.

### Варіант macOS

- Запустити `beszel-hub` у Docker; **`beszel-agent`** встановити нативно на macOS (`brew install beszel-agent` / `launchd`), щоб зчитувати реальну температуру Apple Silicon SoC.

### Інтеграція з `mcp-docker-ops`

- Підключити **Thermal Guard** (пауза нових задач у черзі при GPU > 85°C / CPU > 90°C на Linux або `Serious/Critical` thermal pressure на macOS) та **Disk Space Guard** (блок при < 15 ГБ вільного місця + автоочищення `tmp/`).

**Verification:**
- У `Beszel` відображаються реальні температури хоста; імітація перегріву ставить чергу на паузу.

---

## Phase 5: Віддалений доступ із телефона поза домом

**Ціль:** Безпечно відкривати **`Paperclip UI`**, **`ArcReel UI`** та **`Beszel`** з мобільного інтернету без пробросу портів на роутері.

- **Варіант Linux:** контейнер `tailscale` у `edge-net` (`NET_ADMIN`, `/dev/net/tun`) **або** `cloudflared` + **Cloudflare Access**.
- **Варіант macOS:** нативний **Tailscale.app** + `tailscale serve` **або** контейнер `cloudflared` + **Cloudflare Access**.

**Verification:**
- Із телефона через мобільний інтернет (Wi-Fi вимкнено) відкриваються `Paperclip UI` і `ArcReel UI`, але з неавторизованого пристрою доступ закритий.

---

## Phase 6: Гарденінг, бекапи, стрес-тести та розширення *(Post-MVP)*

**Ціль:** Захистити дані від збоїв і розширити фабрику додатковими сервісами після стабілізації MVP.

1. **Єдиний бекап (`scripts/backup-db.sh`):** щоденне резервне копіювання БД `Paperclip` (`/data/paperclip`), `ArcReel`, `VoiceStudio` (включно з профілями голосів), `SKILL.md` і конфігів `config/paperclip/` у `/data/backups` (ротація 7 останніх копій).
2. **Стрес-тест Scale-to-Zero і `gpu_exclusive`:**
   - Перевірка рестарту хоста: підіймається лише Always-On Core (`Paperclip`, `mcp-docker-ops`, `redis`, `proxy`), важкі медіасервіси залишаються вимкненими.
   - Перевірка `gpu:mutex`: другий важкий GPU-сервіс автоматично присипляє перший простоюючий сервіс перед стартом.
   - Перевірка ізоляції прав: сервісні агенти мають доступ лише до свого MCP.
3. **Подальше розширення (за потреби після MVP):**
   - Підключення **`agent-upscayl`** (`upscayl-bin`, `:3910`) для 4× апскейлу обкладинок і кадрів.
   - Підключення **`Cognee`** (граф знань + векторний пошук) для сотень проєктів і медіа-архівів.
   - Підключення **`worker-comfyui`** (`--profile ai`) для кастомних генеративних воркфлоу.

---

## Architecture Decision Records (ADR)

| ID | Рішення | Обраний варіант | Причина вибору |
| :--- | :--- | :--- | :--- |
| **ADR-001** | Головний оркестратор | **`Paperclip`** (Org Chart, Issues, Routines, Budgets, Approvals, React UI) | Закриває чергу, дашборд, бюджети й розклади «з коробки», знімаючи тижні розробки самописного `dsh` + FastAPI UI |
| **ADR-002** | LLM-рушій головних агентів | **`DeepSeek`** (`deepseek-v4-pro`/`reasoner` для CEO, `deepseek-flash`/`chat` для сервісів через `opencode_local` / `claude_local`) | Дає економію 10–20× на рутинних викликах MCP без витрати локальної VRAM; нативне підключення через OpenAI/Anthropic-сумісні API |
| **ADR-003** | Вхідний медіасервіс | **`YAROVISION Vaudio` (`VidBee`, порт `27100`)** | Закриває завантаження з 1000+ сайтів з cookies і первинну транскрипцію через 51 MCP-інструмент |
| **ADR-004** | Голос, дубляж і субтитри | **`YAROVISION voice` (ex-`VoiceStudio`, порт `3900`, Scale-to-Zero)** | Замінює платні ElevenLabs/OpenAI Audio; надає 27 MCP-інструментів, 646 мов, дубляж і drop-in API для `ArcReel` |
| **ADR-005** | AI-відеостудія | **`YAROVISION Art` (`YV Art`, ex-`ArcReel`, порт `1241`)** | Docker-native, має Streamable-HTTP MCP (`server/remote_mcp.py`), кошторис `cost_estimation` і FFmpeg-рендер |
| **ADR-006** | Відеоредактор | **`YAROVISION Reels` (`YV Reels`, ex-`OpenReel`): Linux Docker (`Xvfb` + GPU) / macOS нативний хост** | На macOS Docker VM не дає GPU passthrough для Metal/WebGPU, тому гібридна схема через HTTP MCP дає максимальну швидкість |
| **ADR-007** | Безпека Docker та macOS хоста | **`mcp-docker-ops` → `docker-socket-proxy` + `Host Lifecycle Helper :3999`** | Агенти ніколи не отримують сирий `/var/run/docker.sock` чи довільний shell для керування іншими сервісами |
| **ADR-008** | Керування життєвим циклом | **Scale-to-Zero (`restart: "no"`) + Wake Router + Idle Reaper** | Важкі сервіси витрачають `0` МБ RAM/VRAM у простої, автоматично прокидаються під задачу і вимикаються по `busy_check == false` |
| **ADR-009** | Контроль якості відео | **Опціональний `agent-qa` (VLM) + `Approval Gate` у `Paperclip`** | Технічний `exit code 0` не гарантує якості субтитрів і звуку; VLM-перевірка ключових кадрів відсіює брак до релізу |
| **ADR-010** | Порядок впровадження | **MVP-first (спочатку 10 стабільних рілсів, потім `Upscayl`/`Beszel`/`Cognee`)** | Запобігає застряганню в DevOps до отримання першого робочого продукту |

---

## Матриця ризиків та мітигацій

| Ризик | Важливість | ОС | Мітигація |
| :--- | :--- | :--- | :--- |
| **Переускладнення на старті (Over-engineering)** | Високий | Обидві | Суворе дотримання MVP у Phase 2–3 (`Paperclip` + `Vaudio` + `VoiceStudio` + `ArcReel`/`OpenReel`); `Upscayl`/`Beszel`/`Cognee` — тільки після 10 стабільних рілсів |
| **Технічно зібраний ролик із поганим звуком/субтитрами** | Високий | Обидві | Додати `agent-qa` (перевірка 4–6 ключових кадрів VLM-моделлю) + обов'язковий `Approval Gate` у `Paperclip` |
| **Перекриття функцій між `Vaudio`, `VoiceStudio`, `ArcReel`, `OpenReel`** | Середній | Обидві | Жорстка «зона правди» в `SKILL.md` кожного агента (`Vaudio` = завантаження, `VoiceStudio` = голос/дубляж/субтитри, `ArcReel` = AI-сцени, `OpenReel` = фінальний монтаж) |
| **Конкуренція за VRAM / Unified Memory (`Demucs`/`WhisperX`/`OpenReel`)** | Високий | Обидві | Scale-to-Zero (`1 важка модель = 1 момент часу`), `gpu:mutex` у Redis, ліміт RAM Docker VM (50–60%) на macOS |
| **Роздування контексту або блокування `/mcp` у `VoiceStudio`** | Середній | Обидві | Обов'язкові `OMNIVOICE_MCP_OUTPUT_MODE=files`, `OMNIVOICE_MCP_BASE_PATH=/data/media` та `OMNIVOICE_MCP_ALLOWED_HOSTS` |
| **Відмова `bubblewrap` (`bwrap`) у `ArcReel` на macOS** | Середній | macOS | Перевірити user namespaces в OrbStack або запускати `ArcReel` у `compose.macos.yml` без вкладеного `bwrap` |
| **Пошкодження БД чи переривання рендеру при автовимкненні** | Високий | Обидві | Обов'язковий `busy_check` перед авто-стопом, graceful `SIGTERM` (`t=30`), `force=True` тільки через `Approval` |
| **Неавторизований доступ до `Paperclip UI`, `ArcReel UI` чи Telegram-бота** | Критичний | Обидві | Ніколи не відкривати порти веб-інтерфейсів на роутері (лише `Tailscale` / `Cloudflare Access`); у `telegram-bot` — жорсткий whitelist `TELEGRAM_ALLOWED_CHAT_IDS` та `long-polling` |
| **Перегрів ноутбука та переповнення SSD** | Високий | Обидві | Хмарний `DeepSeek` (`0` VRAM), Thermal Guard + Disk Space Guard (< 15 ГБ), ротація логів (`10m x 3`) і TTL-очищення `tmp/` |
