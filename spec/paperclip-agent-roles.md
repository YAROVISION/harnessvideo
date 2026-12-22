# Рекомендовані ролі агентів, адаптери та моделі для фабрики відеорілсів у Paperclip

Документ описує розподіл ролей у **`Paperclip`** (головний оркестратор) із **`DeepSeek`** як основним LLM-рушієм для головних агентів, які керують локальними медіасервісами (`YAROVISION Vaudio`, `YAROVISION voice`, `YAROVISION Art`, `YAROVISION Reels`, `FFmpeg`, post-MVP `Upscayl`).

Пов’язані документи: [README.md](./README.md) · [architecture.md](./architecture.md) · [components.md](./components.md) · [implementation-plan.md](./implementation-plan.md) · [paperclip-evaluation.md](./paperclip-evaluation.md) · [paperclip-vs-gpt6-astra.md](./paperclip-vs-gpt6-astra.md) · [vaudio-integration-plan.md](./vaudio-integration-plan.md)

У `Paperclip` роль «керівника сервісу» складається з двох частин:

1. **Рантайму (адаптера)**, який вміє працювати з файлами, CLI та MCP.
2. **Моделі (мозку)**, яка приймає рішення на основі `SKILL.md` і `TaskBrief`.

---

## 1. Вибір адаптера (`harness`) для агентів у `Paperclip`

1. **Основний вибір для сервісних агентів — `OpenCode` (`opencode_local`) або `Hermes` (`hermes_local`)**
   - У `Paperclip` саме `opencode_local` і `hermes_local` нативно працюють через OpenAI Chat Completions (`chat`), тому **безпосередньо сумісні з DeepSeek (`https://api.deepseek.com`)** та OpenRouter.
   - Вони легкі, вміють працювати з MCP-серверами (`Vaudio :27100`, `VoiceStudio :3900`, `ArcReel :1241`, `OpenReel`, `Upscayl :3910`), читати інструкції `SKILL.md` і виконувати локальні команди з файлами в `/data/media`.
   - **Кого на них призначити:** `agent-vaudio`, `agent-voicestudio`, `agent-arcreel`, `agent-openreel`, `agent-ffmpeg`, `agent-upscayl` *(post-MVP)*.

2. **Для головного Оркестратора / Продюсера (CEO) — `claude_local` або `opencode_local` на `DeepSeek` (або опціонально `codex_local` / Claude)**
   - **Базова схема на DeepSeek:** `claude_local` сумісний із `https://api.deepseek.com/anthropic` (`messages`), або ж можна використати `opencode_local` із потужнішою моделлю DeepSeek (`deepseek-v4-pro` / `deepseek-reasoner`). Вони планують багатокрокові пайплайни, створюють дерево **Issues** у `Paperclip`, контролюють бюджет і пишуть сценарії/хуки для рілсів.
   - За наявності підписки **Claude** або **ChatGPT / Codex (GPT-6 Astra)** можна опціонально поставити `claude_local` або `codex_local` на рівень CEO чи QA без зміни решти інфраструктури.

3. **Для детермінованих системних задач (`worker-ffmpeg`, вмикання/вимикання сервісів) — `HTTP / Webhook` або MCP-інструмент**
   - Не кожен сервіс потребує LLM. Якщо `Host Lifecycle Helper` (`:3999`) / `mcp-docker-ops` підіймає/зупиняє сервіс або `FFmpeg` склеює фінал за шаблоном — вигідніше винести це як **MCP-інструмент** або **HTTP-адаптер** без витрат токенів.

---

## 2. Рекомендована оргструктура агентів у `Paperclip`

| Роль у Paperclip | Адаптер | Модель | За що відповідає |
| :--- | :--- | :--- | :--- |
| **Продюсер / Оркестратор (CEO)** | `claude_local` / `opencode_local` *(опц. `codex_local`)* | **`deepseek-v4-pro` / `deepseek-reasoner`** *(опц. GPT-6 Astra)* | Ідея, сценарій, декомпозиція в Issues, контроль бюджету, фінальний звіт |
| **`agent-vaudio`** *(MVP)* | `opencode_local` / `hermes_local` | **`deepseek-flash` / `deepseek-chat`** | `YAROVISION Vaudio`: завантаження відео з YouTube/Reels/TikTok та первинний транскрипт через MCP (`:27100`) у `/data/media` |
| **`agent-voicestudio`** *(MVP)* | `opencode_local` | **`deepseek-flash` / `deepseek-chat`** | `YAROVISION voice`: озвучка, клонування, дубляж, `.srt` субтитри через MCP (`:3900`) |
| **`agent-arcreel`** *(MVP)* | `opencode_local` | **`deepseek-flash` / `deepseek-chat`** | `YAROVISION Art` (`YV Art`): AI-генерація сцен і візуалу через MCP (`:1241`) |
| **`agent-openreel`** *(MVP)* | `opencode_local` | **`deepseek-flash` / `deepseek-chat`** | `YAROVISION Reels` (`YV Reels`): фінальний NLE-монтаж, накладання субтитрів і рендер у `outbox/` |
| **`agent-ffmpeg`** *(MVP)* | HTTP/MCP або `opencode_local` | Без LLM або **`deepseek-flash`** | Перекодування, нарізка, генерація прев'ю `<= 48 МБ` |
| **`agent-upscayl`** *(post-MVP)* | `opencode_local` | **`deepseek-flash` / `deepseek-chat`** | 4× AI-апскейл обкладинок і кадрів через MCP (`:3910`) |
| **`agent-qa`** *(опціонально)* | `opencode_local` / `codex_local` | **Мультимодальна (Gemini / GPT-6 Astra)** | Перевірка 4–6 ключових кадрів і звуку перед фінальним `Approval` |

---

## Чому такий розподіл оптимальний

- **Економія в 10–20 разів:** ~80% рутинних викликів MCP виконують дешеві й швидкі агенти на `deepseek-flash` із чіткими інструкціями `SKILL.md`, а сильніша reasoning/VLM-модель залучається лише на рівні **Продюсера** та **QA**.
- **Проста заміна:** у `Paperclip` кожному агенту можна змінити модель або адаптер без переписування самих медіасервісів.
