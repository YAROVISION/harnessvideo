# План інтеграції YAROVISION Vaudio (`VidBee`) у фабрику `Paperclip` + `DeepSeek`

Цей документ описує кроки для підключення **YAROVISION Vaudio (`VidBee`)** як керованого медіасервісу на порту **`27100`** зі своїм спеціалізованим агентом **`agent-vaudio`** у **`Paperclip`** (під керуванням **`DeepSeek`** через адаптер `opencode_local` / `hermes_local`).

Пов’язані документи: [README.md](./README.md) · [architecture.md](./architecture.md) · [components.md](./components.md) · [implementation-plan.md](./implementation-plan.md) · [paperclip-agent-roles.md](./paperclip-agent-roles.md)

---

## 1. Роль Vaudio в архітектурі (`Paperclip` + `DeepSeek`)

**YAROVISION Vaudio** закриває вхідний етап медіапайплайну («зона правди» — завантаження й первинний розбір вхідних медіа):

- Завантаження відео та аудіо з 1000+ сайтів (YouTube, TikTok, Reels, подкасти тощо) з вибором якості/формату та cookies.
- Локальна транскрипція мовлення (100+ мов, діаризація спікерів, експорт `.txt` / `.md` / `.srt`).
- Запуск AI-промптів по готовому транскрипту (резюме, FAQ, тези).

Надалі результати з Vaudio (відео, аудіо, субтитри, транскрипт) передаються через `/data/media` іншим агентам у `Paperclip`: `agent-voicestudio` (озвучка/дубляж), `agent-arcreel` (AI-сцени), `agent-openreel` (NLE-монтаж) або `agent-ffmpeg`.

---

## 2. Що потрібно реалізувати

### Етап 1. Підготовка профілю і `SKILL.md` для `agent-vaudio`

За аналогією з еталонним профілем `.dsh/agents/voicestudio/` підготувати матеріали для **Paperclip Skill Injection**:

1. **`SKILL.md` (`agent-vaudio`):**
   - Адаптувати з `VidBee/.agents/skills/vaudio-user-guide/SKILL.md` під сценарії оркестратора (правила вибору `Auto MP4/MKV` vs `Audio`, збереження у `/data/media/working/...`, використання існуючих субтитрів vs локальної транскрипції).
   - Чітко зафіксувати межу з `agent-voicestudio`: `Vaudio` відповідає за завантаження та первинний розбір вхідних медіа, а `VoiceStudio` — за TTS, дубляж і фінальні субтитри.
2. **Контракт результату в Paperclip Issue:**
   - Повертати структурований результат (`status`, `decisions_made`, `output_paths`, `warnings`, `error`).
   - При проблемі з cookies або доступом повертати `status: "needs_user_input"`, щоб `Paperclip` перевів Issue у стан очікування втручання користувача (`Approval / Input`).
3. **`references/`:**
   - Додати довідник MCP-інструментів Vaudio (51 інструмент: завантаження, черга, транскрипти, промпти, налаштування).

### Етап 2. Реєстрація `agent-vaudio` у `Paperclip` та підключення MCP

1. **Конфігурація агента в `Paperclip` Org Chart:**
   - **Роль:** `agent-vaudio` (підпорядкований Продюсеру / CEO).
   - **Адаптер і модель:** `opencode_local` (або `hermes_local`) із **`deepseek-flash` / `deepseek-chat`** (`https://api.deepseek.com`).
   - **Доступ до ФС:** читання `/data/media/inbox`, `/data/media/working`; запис у `/data/media/working`, `/data/media/tmp`.
2. **Підключення MCP-сервера `vaudio`:**
   - **macOS:** підключення до хостового Desktop MCP за адресою `http://host.docker.internal:27100/mcp` (або `http://127.0.0.1:27100/mcp` при локальному запуску адаптера) із передачею заголовка авторизації (`VIDBEE_AUTOMATION_TOKEN` / handshake).
   - **Linux:** підключення до Docker-сервісу `vaudio` у внутрішній мережі `control-net` (`http://vaudio:27100/mcp` або через Wake Router).
3. **Маршрутизація в Продюсері / CEO:**
   - Додати правило в системний промпт Продюсера: будь-які задачі з посиланнями на зовнішні відео/аудіо («завантаж відео», «витягни звук/текст із посилання», «зроби дубляж відео з YouTube») спершу оформлювати як підзадачу для `agent-vaudio`.

### Етап 3. Інтеграція з Scale-to-Zero (`mcp-docker-ops` / `Host Lifecycle Helper`)

1. **На macOS (`Host Lifecycle Helper :3999`):**
   - Додати запуск/зупинку `Vaudio` (в `--background` режимі) до allowlist `scripts/macos/host-lifecycle-helper.py`.
   - Налаштувати Wake Router у `mcp-docker-ops`: перед викликом `agent-vaudio` перевіряти `/ready` на `:27100`, за потреби автоматично стартувати додаток і чекати готовності.
   - Налаштувати **Idle Reaper**: завершувати процес після таймауту простою, якщо немає активних завантажень у черзі.
2. **На Linux (`compose.linux.yml`):**
   - Додати сервіс `vaudio` зі спільним томом `/data/media` та `restart: "no"`.
   - Зареєструвати контейнер у `tecnativa/docker-socket-proxy` allowlist (start/stop/status) та `ON_DEMAND_SERVICES`.

### Етап 4. Спільні міжсервісні сценарії (Workflows у `Paperclip`)

1. **Завантаження + Транскрипт + Тези:** `agent-vaudio` завантажує відео → транскрибує → повертає шлях і вижимку в Issue.
2. **Відео з YouTube → Локальний дубляж:** `agent-vaudio` (завантаження + транскрипт у `/data/media/working`) → `agent-voicestudio` (синтез голосу + `.srt`) → `agent-openreel` / `agent-ffmpeg` (зведення аудіодоріжки з відео в `/data/media/outbox`) → `agent-qa` → `Approval`.

### Етап 5. Верифікація

- Запустити `agent-vaudio` через Issue у **`Paperclip`** на реальному посиланні.
- Перевірити автоматичне пробудження (Wake-on-Demand) та засинання (Idle Reaper) на цільовій ОС.
- Перевірити передачу файлів із `/data/media/working` до `agent-voicestudio` та `agent-openreel` без ручного копіювання.
