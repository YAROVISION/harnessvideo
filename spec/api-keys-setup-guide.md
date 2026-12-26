# Інструкція з підключення API-ключів і підписок (`OpenRouter`, `GPT-6 Astra`, `Google AI Pro`)

Цей документ описує покроковий порядок підключення API-ключів для генерації динамічного відео в **`YAROVISION Art` (`arcreel`)** та налаштування флагманської моделі для **`producer`** у **`Paperclip`** (через **`GPT-6 Astra`** або підписку **`Google AI Pro`**).

Пов’язані документи: [README.md](./README.md) · [paperclip-agent-roles.md](./paperclip-agent-roles.md) · [paperclip-vs-gpt6-astra.md](./paperclip-vs-gpt6-astra.md) · [implementation-plan.md](./implementation-plan.md)

---

## 1. Розподіл ключів за проєктами

| Ключ / Провайдер | Де прописується | За що відповідає |
| :--- | :--- | :--- |
| **`OpenRouter API Key`** | UI **`YAROVISION Art`** (`http://127.0.0.1:1241`) -> Налаштування провайдерів | Генерація динамічних `.mp4` відеосцен (`OpenRouter Video`: Kling, Veo, Sora, MiniMax Hailuo тощо) |
| **`OPENAI_API_KEY` / `codex_local` / `gemini_local`** | [`harness/.env`](../.env.example) або локальний CLI-логін + агент **`producer`** / **`agent-qa`** у **`Paperclip`** (`:3100`) | Написання сильних хуків/сценаріїв, планування або перевірка кадрів (`QA`) |
| **`DEEPSEEK_API_KEY`** | [`harness/.env`](../.env.example) + сервісні агенти у **`Paperclip`** (`:3100`) | Швидке й дешеве виконання сервісних агентів (`agent-vaudio`, `agent-voicestudio`, `agent-arcreel`, `agent-openreel`) |

---

## 2. Підключення `OpenRouter` у `YAROVISION Art` (`arcreel :1241`)

Оскільки `arcreel` працює в режимі **Scale-to-Zero** (у простої вимкнений), спершу розбудіть його:

1. **Переконайтеся, що проєкт запущено**, та розбудіть `arcreel`:
   ```bash
   curl -s -X POST http://127.0.0.1:8090/services/arcreel/start
   ```
   *(Якщо `arcreel` збирається вперше, дочекайтеся відповіді `{"service":"arcreel","status":"running"}`.)*

2. **Відкрийте веб-інтерфейс `YAROVISION Art`:**
   - Перейдіть на **`http://127.0.0.1:1241`** (логін/пароль задані у `harness/.env` змінними `ARCREEL_AUTH_USERNAME` та `ARCREEL_AUTH_PASSWORD`).

3. **Додайте провайдера `OpenRouter Video` та модель за замовчуванням:**
   - Відкрийте **Налаштування → Провайдери та моделі (`Settings → Providers & Models`)**.
   - Оберіть вбудований шаблон **`OpenRouter Video`** (`openrouter-video.json`) — або альтернативно `MiniMax Hailuo` / `v2-video-generations`.
   - Вставте ваш **`OPENROUTER_API_KEY`**, збережіть налаштування й натисніть кнопку тесту з’єднання (**Test**).
   - **Додайте й увімкніть конкретні відеомоделі** із каталогу [openrouter.ai/models](https://openrouter.ai/models) та призначте одну з них моделлю за замовчуванням у **`Default models`** для типу `video`:
     - **Практична рекомендація для щоденних рілсів `9:16`:**
       1. **`alibaba/wan-3.0`** *(поставити **за замовчуванням / Default**)* — найкращий баланс ціни й гнучкості (від \$0.03/сек, `480p`/`720p`/`1080p`, тривалість `2–30 с`, `text-to-video` + `image-to-video` + референси).
       2. **`bytedance/seedance-2.0-mini`** (від \$0.03363/сек, контроль `first_frame` + `last_frame`, `4–15 с`) або **`x-ai/grok-imagine-video`** (від \$0.05/сек, підтримка `9:16` і до 7 референсів) — додати як другу ввімкнену модель для сцен, де важливо тримати однакового персонажа/локацію або перехід між кадрами.
       3. *Не ставте за замовчуванням* моделі суто для редагування готового відео (`black-forest-labs/flux-video-edit`, `runway/aleph-2`) — вони не призначені для генерації сцен з нуля.
   - *Важливо:* `agent-arcreel` сам не підбирає модель із загального каталогу OpenRouter «на льоту» — без увімкненої моделі та заданої моделі за замовчуванням генерація не запуститься. Якщо ви додасте кілька моделей, агент працюватиме з моделлю за замовчуванням, а за потреби ви або `producer` зможете явно вказати іншу увімкнену модель у задачі.

4. **Примітка про `arcreel/.env`:**
   - Файл `arcreel/.env` відповідає за технічну конфігурацію самого сервера (порт `1241`, `AUTH_*`, `DATABASE_URL`). Ключі відеопровайдерів краще зберігати саме через налаштування провайдерів у UI `YAROVISION Art`, а не в `arcreel/.env`.

---

## 3. Підключення моделі для `producer` у `harness` та `Paperclip`

Для агента **`producer`** (написання сильних хуків, сценарію та планування) можна обрати **один із трьох варіантів**: підписку **ChatGPT Plus** (`codex_local`), платний **`OPENAI_API_KEY`** або підписку **Google AI Pro** (`gemini_local`).

### Варіант А: Через підписку ChatGPT Plus (\$20/міс) без API-ключа *(рекомендовано для `producer`)*

> **Статус:** `codex` CLI вже встановлено на Mac (`/opt/homebrew/bin/codex`, версія `codex-cli 0.180.0`).

**Що потрібно зробити з вашого боку:**

1. **Авторизуйтеся в терміналі через ChatGPT Plus:**
   Виконайте в терміналі:
   ```bash
   codex login
   ```
   Авторизуйтесь через браузер у своєму акаунті ChatGPT Plus (\$20/міс) — `OPENAI_API_KEY` у такому разі не потрібен.
2. **Перемкніть агента `producer` у `Paperclip` (`http://127.0.0.1:3100`):**
   - Відкрийте `http://127.0.0.1:3100` → **`Агенти` → `producer`** (і за потреби `agent-qa`).
   - Оберіть тип адаптера **`codex_local`** (із `command: "codex"`).
   - Збережіть зміни.
3. **Якщо потрібно перевірити або перевстановити `codex` CLI:**
   ```bash
   which codex && codex --version
   # за потреби: npm install -g @openai/codex
   ```
4. **Обмеження підписки \$20/міс:**
   - На підписці діють квотові вікна, тому **ставте `codex_local` лише на `producer`** (1–2 запити на ролик для сильного хуку й сценарію), а сервісних агентів (`agent-vaudio`, `agent-voicestudio`, `agent-arcreel`, `agent-openreel`) залишайте на **DeepSeek**.
   - Підписка ChatGPT Plus **не надає API-ключ для `YAROVISION Art`** — для відеогенерації в `arcreel` усе одно потрібен `OpenRouter` (або `MiniMax` / `xAI`).

### Варіант Б: Через платний `OPENAI_API_KEY`

1. **Додайте ключ у [`harness/.env`](/Volumes/Data/paperclipai/harness/.env):**
   ```env
   OPENAI_API_KEY=sk-proj-...
   ```
   *(Переконайтеся, що `.env` є у `.gitignore` і ніколи не потрапляє в Git.)*

2. **Підключіть `GPT-6 Astra` в `Paperclip` (`http://127.0.0.1:3100`):**
   - Відкрийте **`http://127.0.0.1:3100` → Агенти** (`producer` та/або `agent-qa`).
   - У налаштуваннях адаптера **`codex_local`** (або OpenAI-сумісного адаптера) додайте **`OPENAI_API_KEY`** у `env` і збережіть зміни.

### Варіант В: Через підписку Google AI Pro без API-ключа (адаптер `gemini_local` + Antigravity `agy acp`)

> **Статус:** налаштовано та перевірено на `producer` (`engine: "acp"` через `/Users/kostantinkrivula/.gemini/bin/agy acp`, Node `v26.15.1`).
> *Примітка:* стандартний `gemini` CLI (`0.74.1`) без `GEMINI_API_KEY` або `GOOGLE_CLOUD_PROJECT` більше не підтримує індивідуальний OAuth (`Login with Google`) і вимагає міграції на **Antigravity**, тому підключення виконано через **`agy acp`**.

**Що потрібно зробити:**

1. **Переконайтеся, що на Mac встановлено Node.js `>= 24.11.0` та авторизований Antigravity:**
   ```bash
   node --version                  # має бути >= v24.11.0 (для ACP у Paperclip)
   /Users/kostantinkrivula/.gemini/bin/agy login
   ```
   *(Якщо ви вже увійшли в **Antigravity IDE** під акаунтом Google AI Pro — `agy` підхопить цю сесію; перевірити можна командою `agy -p "Respond with hello." --output-format json`.)*
2. **Налаштуйте агента `producer` у `Paperclip` (`http://127.0.0.1:3100`):**
   - Відкрийте `http://127.0.0.1:3100` → **`Агенти` → `producer` → `Harness / Runtime`**.
   - Оберіть:
     - `Harness`: **`Gemini CLI`** (`gemini_local`)
     - `Execution engine`: **`Default (ACP)`** (`engine: "acp"`)
     - `Model`: **`auto`**
   - У конфігурації адаптера (`adapterConfig` / `Advanced`) задайте:
     - `command`: **`/Users/kostantinkrivula/.gemini/bin/agy`**
     - `agentCommand`: **`/Users/kostantinkrivula/.gemini/bin/agy acp`**
   - Збережіть зміни та за потреби перезапустіть `Paperclip` (якщо оновлювали Node.js).
   - *Примітка:* у `Test your agent` попередження `No Gemini ACP credentials were detected` є очікуваним, оскільки `Paperclip` шукає `GEMINI_API_KEY`, тоді як `agy acp` працює через OAuth-сесію Antigravity.
3. **Обмеження підписки Google AI Pro:**
   - Ставте `gemini_local` (`agy acp`) **лише на `producer`** (1–2 запити на ролик), а сервісних агентів (`agent-vaudio`, `agent-voicestudio`, `agent-arcreel`, `agent-openreel`) залишайте на **DeepSeek**, щоб не витрачати квоти підписки.
   - Підписка Google AI Pro (і веб-інструмент **Google Flow**) **не надає API-ключ для `YAROVISION Art`** — для автоматичної відеогенерації в `arcreel` усе одно потрібен **`OpenRouter`** (або інший платний відео-API).

### Рекомендований баланс (гібрид)
- **`producer`** (та опціонально **`agent-qa`**) → **`gemini_local`** (підписка Google AI Pro) **або** **`GPT-6 Astra`** (`codex_local` через підписку \$20 або `OPENAI_API_KEY`).
- **`agent-vaudio`**, **`agent-voicestudio`**, **`agent-arcreel`**, **`agent-openreel`** → **`DeepSeek`** (`deepseek-chat` — дешеве й швидке керування локальними сервісами).
- **Відеогенерація в `YAROVISION Art`** → **`OpenRouter Video`**.

---

## 4. Швидка перевірка після налаштування

1. Перевірте в UI `YAROVISION Art` (`:1241`), що тестова генерація короткого відеокліпу `9:16` повертає `.mp4` файл (а не лише статичний PNG).
2. Запустіть тестову задачу в Telegram (наприклад, на основі судового рішення — активується скіл [`court-decision-reel`](../.dsh/skills/court-decision-reel/SKILL.md)).
3. Переконайтеся, що `producer` сформував сильний хук на перші 4 с, `agent-voicestudio` озвучив еталонним голосом `9ff711cb`, `agent-arcreel` згенерував динамічні `.mp4` сцени, а `agent-openreel` зібрав фінальний ролик із заставкою `lexis.blog` у кінці.
