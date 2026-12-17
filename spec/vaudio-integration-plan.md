# План інтеграції YAROVISION Vaudio (`VidBee`) у проект `harness`

Цей документ описує кроки, які необхідно виконати у проекті **`harness`** (`DeepSeek Harness / dsh`), щоб підключити **YAROVISION Vaudio** як керований медіасервіс зі своїм спеціалізованим субагентом **`agent-vaudio`**.

---

## 1. Роль Vaudio в архітектурі `harness`

**YAROVISION Vaudio** закриває вхідний етап медіапайплайну:

- Завантаження відео та аудіо з 1000+ сайтів (YouTube, TikTok, Reels, подкасти тощо) з вибором якості/формату та cookies.
- Локальна транскрипція мовлення (100+ мов, діаризація спікерів, експорт `.txt` / `.md` / `.srt`).
- Запуск AI-промптів по готовому транскрипту (резюме, FAQ, тези).

Надалі результати з Vaudio (відео, аудіо, субтитри, транскрипт) передаються через `/data/media` іншим субагентам: `agent-voicestudio` (дубляж/TTS), `agent-openreel` (монтаж), `agent-arcreel` або `agent-ffmpeg`.

---

## 2. Що потрібно реалізувати у `harness`

### Етап 1. Створення субагента `.dsh/agents/vaudio/`

За аналогією з `.dsh/agents/voicestudio/` створити ізольованого ефемерного субагента:

1. **`profile.cordis.yml`**:
   - `name: agent-vaudio`
   - Доступ до MCP-інструментів: `mcp__vaudio__*`
   - Доступ до ФС: читання `/data/media/inbox`, `/data/media/working`; запис у `/data/media/working`, `/data/media/outbox`, `/data/media/tmp`.
   - `max_steps` і `timeout_sec` (з урахуванням часу на завантаження великих файлів та локальне ASR).
2. **`AGENT.md`**:
   - Опис зони відповідальності (завантаження медіа, вибір форматів/контейнерів, робота з cookies, локальна транскрипція, AI-обробка тексту).
   - Контракт `TaskBrief` → `SubagentResult` (`status`, `decisions_made`, `output_paths`, `warnings`, `error`).
   - Правило: не писати користувачу в Telegram напряму; при проблемі з cookies/доступом повертати `status: "needs_user_input"`.
3. **`SKILL.md`**:
   - Адаптувати з `VidBee/.agents/skills/vaudio-user-guide/SKILL.md` під сценарії оркестратора (правила вибору `Auto MP4/MKV` vs `Audio`, налаштування папки збереження у `/data/media/working/...`, використання існуючих субтитрів vs локальної транскрипції).
4. **`references/`**:
   - Додати довідник MCP-інструментів Vaudio (51 інструмент: завантаження, черга, транскрипти, промпти, налаштування).

### Етап 2. Підключення MCP та налаштування Оркестратора (`dsh`)

1. **Конфігурація MCP-сервера `vaudio`**:
   - **macOS**: підключення до хостового Desktop MCP за адресою `http://host.docker.internal:27100/mcp` із передачею заголовка авторизації (`VIDBEE_AUTOMATION_TOKEN` / handshake).
   - **Linux**: підключення до Docker-сервісу `vaudio` у внутрішній мережі Compose.
2. **Оновлення головного Оркестратора**:
   - Зареєструвати `agent-vaudio` у `ctx.subagents`.
   - Додати правила маршрутизації в системний промпт Оркестратора: будь-які задачі з посиланнями на зовнішні відео/аудіо ("завантаж відео", "витягни звук/текст із посилання", "зроби дубляж відео з YouTube") спершу делегувати в `agent-vaudio`.

### Етап 3. Інтеграція з Lifecycle Controller (`mcp-docker-ops` / Scale-to-Zero)

1. **На macOS (`Host Lifecycle Helper :3999`)**:
   - Додати запуск/зупинку `Vaudio` (в `--background` режимі) до allowlist `Host Lifecycle Helper`.
   - Налаштувати Wake Router: перед викликом `agent-vaudio` перевіряти `/ready` на `:27100`, за потреби автоматично стартувати додаток і чекати готовності.
   - Налаштувати **Idle Reaper**: завершувати процес після таймауту простою, якщо немає активних завдань у черзі.
2. **На Linux (`compose.linux.yml`)**:
   - Додати сервіс `vaudio` зі спільним volume `/data/media` та `restart: "no"`.
   - Зареєструвати контейнер у `tecnativa/docker-socket-proxy` allowlist (start/stop/status).

### Етап 4. Спільні міжсервісні сценарії (Workflows)

Описати та протестувати типові ланцюжки в Оркестраторі:

1. **Завантаження + Транскрипт + Тези**: `agent-vaudio` завантажує відео → транскрибує → повертає шлях і вижимку.
2. **Відео з YouTube → Локальний дубляж**: `agent-vaudio` (завантаження + субтитри/транскрипт у `/data/media/working`) → `agent-voicestudio` (синтез голосу) → `agent-ffmpeg` / `agent-openreel` (зведення аудіодоріжки з відео в `/data/media/outbox`).

### Етап 5. Верифікація

- Протестувати запуск `agent-vaudio` через `dsh` із Telegram / `dsh web` на реальному `TaskBrief`.
- Перевірити автоматичне пробудження (Wake-on-Demand) та засинання (Idle Reaper) на обох платформах.
- Перевірити передачу файлів із `/data/media/working` до наступного субагента без ручного копіювання.
