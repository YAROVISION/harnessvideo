# Архітектура домашньої фабрики відеорілсів (`Paperclip` + `DeepSeek`)

Система побудована як модульна гібридна платформа: **`Paperclip`** виступає головним оркестратором (control plane), **`DeepSeek`** виконує головних агентів (Продюсера та спеціалізованих агентів сервісів через адаптери `opencode_local` / `hermes_local` / `claude_local`), а медіасервіси працюють у режимі **Scale-to-Zero (On-Demand)** поверх спільного сховища `/data/media` (у Docker Compose з оверлеями `compose.linux.yml` / `compose.macos.yml` та нативно на хості для Apple Silicon).

Пов’язані документи: [README.md](./README.md) · [components.md](./components.md) · [implementation-plan.md](./implementation-plan.md) · [paperclip-agent-roles.md](./paperclip-agent-roles.md) · [paperclip-evaluation.md](./paperclip-evaluation.md)

---

## Загальна схема компонентів

```mermaid
flowchart TD
    user["Користувач (Браузер / Телефон)"]
    tg_cloud["Telegram Bot API (Хмара)"]
    ds_api["DeepSeek API (deepseek-v4-pro / deepseek-flash)"]
    vlm_api["VLM API (Gemini / GPT-6 Astra — опціонально для QA)"]
    remote_gw["Шлюз доступу (Tailscale або cloudflared + Access)"]

    subgraph host["Ноутбук (Linux або macOS)"]
        subgraph control["Always-On Core: Оркестрація Paperclip + Життєвий цикл"]
            paperclip["Paperclip Server + React UI (Org Chart, Issues, Routines, Budgets, Approvals)"]
            tg_bot["Telegram Bridge (long-polling, прев'ю <= 48 МБ, inline Approvals)"]
            mcp_ops["mcp-docker-ops (Wake Router + Idle Reaper + Thermal/Disk Guard)"]
            proxy["tecnativa/docker-socket-proxy (allowlist start/stop/status)"]
            docker_sock["Хостовий /var/run/docker.sock (тільки для proxy)"]
            redis["Redis (gpu:mutex + last_active_at + черга FFmpeg)"]
        end

        subgraph agents["Агенти Paperclip (адаптери opencode_local / hermes_local / claude_local + SKILL.md)"]
            ag_ceo["Продюсер / CEO (DeepSeek Pro / Reasoner)"]
            ag_vaudio["agent-vaudio (deepseek-flash)"]
            ag_voicestudio["agent-voicestudio (deepseek-flash)"]
            ag_arcreel["agent-arcreel (deepseek-flash)"]
            ag_openreel["agent-openreel (deepseek-flash)"]
            ag_ffmpeg["agent-ffmpeg / детермінований адаптер"]
            ag_upscayl["agent-upscayl [post-MVP] (deepseek-flash)"]
            ag_qa["agent-qa [опціонально] (VLM)"]
        end

        subgraph video_docker["On-Demand / Scale-to-Zero: Медіасервіси в Docker (restart: no)"]
            arcreel["YAROVISION Art / YV Art (FastAPI + Worker + MCP :1241)"]
            vaudio_linux["Vaudio / VidBee (:27100) [Варіант Linux]"]
            voicestudio_docker["YAROVISION voice (:3900) [Linux CUDA/ROCm або macOS CPU]"]
            upscayl_linux["Upscayl Worker (:3910) [Linux Vulkan, post-MVP]"]
            w_ffmpeg["worker-ffmpeg (монтаж, субтитри, прев'ю)"]
            openreel_linux["YAROVISION Reels / openreel (Xvfb + GPU) [Варіант Linux]"]
        end

        subgraph macos_host["Нативні сервіси хоста [Варіант macOS]"]
            host_helper["Host Lifecycle Helper :3999 (allowlist start/stop)"]
            vaudio_mac["Vaudio / VidBee Desktop MCP (:27100)"]
            voicestudio_mac["YAROVISION voice (macOS MLX/MPS + MCP :3900)"]
            openreel_mac["YAROVISION Reels / OpenReel Desktop (macOS Metal + HTTP MCP)"]
            upscayl_mac["Upscayl CLI (MoltenVK/Metal :3910) [post-MVP]"]
            beszel_mac["beszel-agent (температури Apple Silicon)"]
        end

        subgraph mon["Моніторинг заліза [post-MVP]"]
            beszel_hub["Beszel Hub + (на Linux) Docker beszel-agent"]
        end

        media_vol["Спільне сховище (/data/media: inbox, working, outbox, tmp)"]
    end

    user -->|"Текст / Голос / Прев'ю"| tg_cloud
    tg_cloud <-->|"Long-polling (вихідний HTTPS)"| tg_bot
    tg_bot <-->|"Issues / Approvals / Статус"| paperclip
    user -->|"VPN або HTTPS Access"| remote_gw
    remote_gw --> paperclip
    remote_gw --> arcreel
    remote_gw --> beszel_hub

    paperclip <-->|"Issues / Checkout / Approvals / Skills"| agents
    ag_ceo <-->|"Планування / Сценарій"| ds_api
    ag_vaudio <--> ds_api
    ag_voicestudio <--> ds_api
    ag_arcreel <--> ds_api
    ag_openreel <--> ds_api
    ag_upscayl <--> ds_api
    ag_qa <-->|"Перевірка кадрів і звуку"| vlm_api

    paperclip <-->|"start/stop сервісів або Wake Router"| mcp_ops
    ag_vaudio <-->|"MCP :27100 (через Wake Router)"| vaudio_linux
    ag_vaudio <-->|"HTTP MCP via host.docker.internal:27100 [macOS]"| vaudio_mac
    ag_arcreel <-->|"Streamable-HTTP MCP :1241"| arcreel
    ag_voicestudio <-->|"MCP :3900 [Linux / CPU]"| voicestudio_docker
    ag_voicestudio <-->|"HTTP MCP via host.docker.internal:3900 [macOS]"| voicestudio_mac
    ag_openreel <-->|"HTTP MCP [Linux]"| openreel_linux
    ag_openreel <-->|"HTTP MCP via host.docker.internal [macOS]"| openreel_mac
    ag_upscayl <-->|"MCP :3910 [Linux]"| upscayl_linux
    ag_upscayl <-->|"HTTP MCP via host.docker.internal:3910 [macOS]"| upscayl_mac
    ag_ffmpeg <-->|"Черга завдань"| redis

    arcreel -->|"Локальний TTS (/v1/audio/speech)"| voicestudio_docker
    arcreel -.->|"Локальний TTS via host.docker.internal [macOS]"| voicestudio_mac

    mcp_ops -->|"start / stop / status (allowlist)"| proxy
    mcp_ops -.->|"start / stop нативних додатків [macOS]"| host_helper
    host_helper -.-> vaudio_mac
    host_helper -.-> openreel_mac
    host_helper -.-> voicestudio_mac
    host_helper -.-> upscayl_mac
    proxy --- docker_sock

    redis <--> w_ffmpeg
    beszel_mac -.->|"Метрики хоста [macOS]"| beszel_hub

    vaudio_linux --- media_vol
    vaudio_mac --- media_vol
    arcreel --- media_vol
    voicestudio_docker --- media_vol
    voicestudio_mac --- media_vol
    upscayl_linux --- media_vol
    upscayl_mac --- media_vol
    w_ffmpeg --- media_vol
    openreel_linux --- media_vol
    openreel_mac --- media_vol
```

---

## Ієрархічна мультиагентна модель (`Paperclip` → `DeepSeek`-агенти)

Замість одного перевантаженого агента або самописного оркестратора використовується нативна для **`Paperclip`** оргструктура (**Org Chart**), де **кожен сервіс має одного вузького агента-експерта**:

1. **Головний Продюсер / Оркестратор (CEO в `Paperclip`):**
   - Працює на моделі **`deepseek-v4-pro` / `deepseek-reasoner`** (адаптер `claude_local` через `https://api.deepseek.com/anthropic` або `opencode_local`; за наявності підписки може використовуватись Claude або GPT-6 Astra).
   - Отримує бізнес-ціль від користувача (або за розкладом **Routines**), створює дерево **Issues** у `Paperclip`, контролює ліміти бюджету та приймає фінальне рішення перед `Approval`.
   - **Не знає** низькорівневих прапорців FFmpeg, моделей TTS чи таймлайнів OpenReel — формує лише мету й обмеження (`TaskBrief`).

2. **Спеціалізовані агенти сервісів (виконуються на `DeepSeek`):**
   - Працюють через адаптер **`opencode_local`** або **`hermes_local`** (OpenAI Chat Completions `https://api.deepseek.com`) на швидкій та дешевій моделі **`deepseek-flash` / `deepseek-chat`**, що дає економію в 10–20× на рутинних викликах MCP.
   - Інструкції беруться з `SKILL.md` (у т.ч. перенесених із `.dsh/agents/*/SKILL.md` через **Skill Studio / Runtime Skill Injection** у `Paperclip`).
   - Жорстка «зона правди» кожного агента (щоб уникнути дублювання функцій):
     - **`agent-vaudio`:** завантаження відео/аудіо з 1000+ сайтів, cookies, первинна транскрипція і тези (`:27100`).
     - **`agent-voicestudio`:** озвучка (TTS), клонування голосу, дубляж (`Demucs` + `WhisperX`) і `.srt` субтитри (`:3900`).
     - **`agent-arcreel` (`YAROVISION Art`):** AI-генерація візуалу та сцен, оцінка вартості (`cost_estimation`), черга `GenerationWorker` (`:1241`).
     - **`agent-openreel` (`YAROVISION Reels`):** фінальний багатодоріжковий NLE-монтаж, накладання субтитрів та експорт у `/data/media/outbox`.
     - **`agent-ffmpeg`:** детерміноване перекодування, нарізка та стиснення прев’ю (або HTTP/MCP-адаптер без LLM-витрат).
     - **`agent-upscayl` *(post-MVP)*:** 4× апскейл обкладинок і ключових кадрів (`:3910`).
     - **`agent-qa` *(опціонально)*:** мультимодальна перевірка 4–6 ключових кадрів, читабельності субтитрів і звуку перед `Approval` у `Paperclip`.

3. **Робочий потік через `Paperclip` Issues:**
   - Атомарний checkout у `Paperclip` гарантує, що два агенти не візьмуть один ролик одночасно.
   - Усі артефакти передаються без копіювання через `/data/media/{inbox,working,outbox,tmp}`.
   - Кожен агент фіксує результат у коментарях/артефактах Issue (`status`, `decisions_made`, `output_paths`, `warnings`), після чого передає естафету наступному агенту або на `Approval Gate`.

### Приклад виконання мультикрокової задачі

1. Користувач створює Issue (або запускається `Routine`): *«Завантаж референс із YouTube, зроби дубляж українською, згенеруй нові вставки й змонтуй фінальний рілс»*.
2. **Продюсер (CEO на `DeepSeek`)** декомпозує задачу на підзадачі (Issues) у `Paperclip` і послідовно запускає їх із урахуванням `gpu:mutex`:
   - `agent-vaudio` (пробудження `:27100`) → завантажує відео та транскрипт у `/data/media/working/`.
   - `agent-voicestudio` (пробудження `:3900`) → генерує українську озвучку та `.srt` субтитри.
   - `agent-arcreel` / `agent-openreel` → генерують візуал, зводять доріжки й рендерять фінал у `/data/media/outbox/`.
   - `agent-qa` → перевіряє ключові кадри й звук, після чого Issue переходить у **`Approval`** для підтвердження користувачем.

---

## Архітектура Scale-to-Zero (On-Demand Lifecycle)

Щоб ноутбук у простої залишався тихим, холодним і не витрачав RAM/VRAM на невикористовувані студії й AI-моделі, стек розділений на два класи:

| Клас | Сервіси | Політика запуску | Ресурси в простої |
| :--- | :--- | :--- | :--- |
| **Always-On Core** | `Paperclip`, `telegram-bot`, `docker-socket-proxy`, `mcp-docker-ops`, `redis`, `beszel-hub`, `tailscale`/`cloudflared` | `restart: unless-stopped` (або системний сервіс хоста) | ~300–600 МБ RAM, ~0% CPU/GPU |
| **On-Demand / Scale-to-Zero** | `vaudio`, `voicestudio`, `arcreel`, `openreel-desktop` *(Linux)*, `worker-upscayl` *(Linux)*, `worker-ffmpeg`, `worker-comfyui` | **`restart: "no"`** (або запуск через `host-lifecycle-helper.py` на macOS) | **`0` МБ RAM, `0` МБ VRAM, `0%` CPU** |

### Як працює цикл «вимкнений → увімкнувся під задачу → вимкнувся»

1. **Явне керування або Wake-on-Demand Router:**
   - Перед викликом MCP-інструменту сервісу `mcp-docker-ops` (або його **Wake-on-Demand Router**) перевіряє готовність `/health` / `/ready`.
   - Якщо сервіс зупинений — перевіряється `gpu:mutex` у Redis (за потреби зупиняється інший простоюючий `gpu_exclusive` сервіс), виконується старт контейнера (через `docker-socket-proxy`) або нативного додатку macOS (через `Host Lifecycle Helper :3999`), очікується `healthy` і оновлюється `last_active_at`.
2. **Idle Auto-Stop Reaper:**
   - Фоновий цикл у `mcp-docker-ops` кожні 60 секунд перевіряє активні On-Demand сервіси.
   - Якщо `now - last_active_at > IDLE_TIMEOUT_MIN` **І** `busy_check == false` (немає активних завантажень `Vaudio`, активних задач `VoiceStudio /api/jobs?status=running` чи рендерів `ArcReel`), сервіс автоматично зупиняється (`SIGTERM`, таймаут 30 с).
3. **Особливості Linux vs macOS:**
   - **Linux:** усі важкі сервіси є Docker-контейнерами з `restart: "no"`.
   - **macOS (Apple Silicon):** Docker-контейнери керуються так само, а важкі нативні сервіси (`Vaudio`, `VoiceStudio MLX`, `OpenReel Desktop`, `upscayl-bin`) запускаються й зупиняються через **`Host Lifecycle Helper`** (`127.0.0.1:3999` + Bearer-токен + жорсткий allowlist), щоб не втрачати доступ до Apple Metal / MLX / VideoToolbox.

---

## Схема Compose-оверлеїв: Linux vs macOS

1. **Спільна база (`docker-compose.yml`):**
   - `docker-socket-proxy`, `mcp-docker-ops`, `redis`, `beszel-hub`, а також On-Demand контейнери `arcreel` (`:1241`), `voicestudio` (`:3900`), `worker-ffmpeg`.
   - `Paperclip` і локальні адаптери (`opencode_local`, `hermes_local`, `claude_local`) запускаються на хості (або в окремому контейнері з доступом до `control-net` / `host.docker.internal` та `/data/media`).
2. **Оверлей Linux (`compose.linux.yml`):**
   - Додає GPU passthrough (`--gpus all` / `/dev/dri`) для `voicestudio`, `worker-ffmpeg`, `worker-upscayl` (Vulkan), `openreel-desktop` (`Xvfb`) та `worker-comfyui`.
   - Додає `vaudio` у мережі `control-net` (`restart: "no"`).
   - Запускає `beszel-agent` і `tailscale`/`cloudflared` у Docker.
3. **Оверлей macOS (`compose.macos.yml`):**
   - Додає `extra_hosts: ["host.docker.internal:host-gateway"]` для доступу контейнерів (`arcreel`, `mcp-docker-ops`) до нативних хост-сервісів:
     - `Vaudio` (`host.docker.internal:27100`),
     - `VoiceStudio MLX` (`host.docker.internal:3900`),
     - `OpenReel Desktop` (`host.docker.internal:${OPENREEL_MCP_PORT}`),
     - `upscayl-bin` (`host.docker.internal:3910`),
     - `Host Lifecycle Helper` (`host.docker.internal:3999`).
   - Вимикає важкі GPU-контейнери в Docker VM; `beszel-agent` і `Tailscale.app` працюють нативно на macOS.

---

## Мережева сегментація

| Мережа | Налаштування | Учасники | Призначення |
| :--- | :--- | :--- | :--- |
| `socket-proxy-net` | `internal: true` | `docker-socket-proxy`, `mcp-docker-ops` | Закрита шина Docker API; агенти й воркери не мають прямого доступу до сокета |
| `control-net` | bridge | `mcp-docker-ops`, `arcreel`, `voicestudio`, `vaudio` *(Linux)*, `worker-upscayl` *(Linux)*, `openreel-desktop` *(Linux)*, `redis`, `beszel-hub` | Оркестрація, MCP-виклики, локальний TTS-трафік, керування життєвим циклом |
| `worker-net` | `internal: true` | `worker-ffmpeg`, `worker-comfyui`, `redis` | Воркери отримують завдання з Redis і пишуть у `/data/media`; ізольовані від `docker-socket-proxy` |
| `edge-net` | bridge | `tailscale` / `cloudflared`, `paperclip`, `arcreel`, `voicestudio`, `beszel-hub` | Єдиний контрольований контур для віддаленого доступу з телефона |

---

## Модель безпеки

1. **Ізоляція Docker socket:** `/var/run/docker.sock:ro` монтується виключно в `tecnativa/docker-socket-proxy` (`EXEC=0`, `VOLUMES=0`, `PRIVILEGED=0`, `BUILD=0`). `Host Lifecycle Helper` на macOS слухає лише `127.0.0.1:3999`, вимагає Bearer-токен і приймає тільки allowlist сервісів (`vaudio`, `voicestudio`, `openreel`, `upscayl`).
2. **Найменші привілеї агентів (Least Privilege):** у `Paperclip` кожному сервісному агенту призначається лише його MCP-сервер і дозволені піддиректорії `/data/media`. Секрети (`DEEPSEEK_API_KEY`, `ARCREEL_MCP_KEY`, `OMNIVOICE_API_KEY`, `VIDBEE_AUTOMATION_TOKEN`) передаються через `.env` / налаштування адаптерів Paperclip.
3. **Захист даних і контексту:**
   - `VoiceStudio`: `OMNIVOICE_SERVER_MODE=1`, `OMNIVOICE_MCP_OUTPUT_MODE=files`, `OMNIVOICE_MCP_BASE_PATH=/data/media`, обов’язковий `OMNIVOICE_MCP_ALLOWED_HOSTS` (для `voicestudio:3900` та `host.docker.internal:3900`).
   - `ArcReel`: `AUTH_USERNAME`, `AUTH_PASSWORD`, `AUTH_TOKEN_SECRET`, ключі `arc-*`.
   - `Paperclip` і `ArcReel` відкриваються назовні **лише** через `Tailscale` або `Cloudflare Tunnel + Cloudflare Access`.
4. **Людський контроль (Approval Gates, Budget Controls & Telegram):** у `Paperclip` налаштовуються жорсткі ліміти витрат токенів по агентах і обов’язковий `Approval Gate` перед публікацією чи деструктивними операціями. У `telegram-bot` діє обов’язковий whitelist `TELEGRAM_ALLOWED_CHAT_IDS` (чужі чати відхиляються до звернення в `Paperclip`), а `long-polling` не потребує відкритих вхідних портів.

---

## Керування ресурсами ноутбука та термозахист

| Механізм | Варіант Linux | Варіант macOS |
| :--- | :--- | :--- |
| **Захист VRAM / RAM** | Хмарний `DeepSeek` (`0` МБ VRAM) + `gpu:mutex` у Redis (лише 1 важкий GPU-сервіс одночасно: `VoiceStudio`, `Upscayl`, `FFmpeg NVENC` або `ComfyUI`) | Хмарний `DeepSeek` + ліміт RAM Docker VM (50–60% Unified Memory), щоб нативні `VoiceStudio MLX`, `OpenReel` та `upscayl-bin` не змагалися за пам’ять |
| **Зчитування температур** | `lm-sensors` + `nvidia-smi` через Docker `beszel-agent` і `mcp-docker-ops` | Нативний `beszel-agent` на хості (або `macmon` / `powermetrics`) |
| **Thermal Guard** | Пауза черги при GPU > 85°C або CPU > 90°C + кулдаун 3–5 хв | Пауза черги при `Serious/Critical` thermal pressure |
| **Запобігання сну ноутбука** | `/etc/systemd/logind.conf`: `HandleLidSwitch=ignore` (лише від розетки) | `pmset -c disablesleep 1` або `caffeinate -dimsu` від адаптера |
| **Сховище (`/data/media`)** | Спільний локальний SSD: `inbox/`, `working/`, `outbox/`, `tmp/` (TTL-очищення + блок при < 15 ГБ) | Прямий шлях хоста `~/video-server-data/media` для нативних сервісів (без повільного VirtioFS для 4K) |
