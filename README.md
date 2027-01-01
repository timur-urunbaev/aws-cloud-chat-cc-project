# Xop — Spec Kit для CS660

Спецификации для разработки финального проекта CS660 «Localized AI Chat Platform with MCP
Integrations for Uzbek Local Services» (рабочее название продукта **Xop**) в формате
[GitHub Spec Kit](https://github.com/github/spec-kit) (Spec-Driven Development).

Файлы спецификаций написаны **на английском**: так их лучше понимают кодинг-агенты
(Copilot, Claude Code, Cursor), и они сразу подходят для репозитория и отчёта.
Этот README на русском.

## Структура

```text
.specify/memory/constitution.md     # «конституция»: 8 принципов проекта, стек, quality gates
specs/
├── 001-chat-core/                  # чат, SSE-стриминг, LLM-провайдеры и fallback, учёт токенов
│   ├── spec.md  plan.md  tasks.md  data-model.md  quickstart.md
│   └── contracts/ chat-api.openapi.yaml, sse-events.md
├── 002-mcp-services/               # каталог 8 сервисов, реестр MCP, mock MCP-серверы
│   └── contracts/ registry-api.openapi.yaml, mcp-tools.md
├── 003-safe-actions/               # подтверждения, разрешения по сервисам, лимиты, аудит
│   └── contracts/ permissions.md
├── 004-web-ui/                     # веб-клиент по макетам: маскот, подсказки, / и @, настройки
├── 005-aws-platform/               # Terraform, ECS Fargate, CloudFront, RDS, Valkey, CI/CD, мониторинг
│   └── research.md                 # краткая выжимка ADR-1…15 из плана
└── 006-cloud-experiments/          # эксперименты E1–E6
```

Каждая фича: `spec.md` (что и зачем: user stories с приоритетами P1–P3, требования FR-xxx,
критерии успеха SC-xxx), `plan.md` (как: стек, Constitution Check, структура кода),
`tasks.md` (задачи T001… по фазам и user stories, `[P]` = можно параллельно).

## Как пользоваться с Spec Kit

1. Установить CLI: `uv tool install specify-cli`, затем в корне репозитория
   `specify init . --integration claude` (или `copilot`, `cursor` и т. д.).
2. Скопировать поверх `.specify/memory/constitution.md` и папку `specs/` из этого набора.
3. Выбрать активную фичу: Spec Kit берёт её из `.specify/feature.json`
   (или переменной `SPECIFY_FEATURE_DIRECTORY=specs/001-chat-core`).
4. В чате агента по очереди: `/speckit-clarify` (уточнить спорные места) →
   `/speckit-analyze` (проверка согласованности spec/plan/tasks) →
   `/speckit-implement` → `/speckit-converge` (повторять implement/converge до «Converged»).
   Для новых фич: `/speckit-specify` → `/speckit-plan` → `/speckit-tasks`.

## Порядок работ и владельцы

| Веха | Что | Фичи и фазы |
|---|---|---|
| M1 | сообщение → LLM → `estimate_fare` → ответ в облаке, автодеплой | 001 US1, 002 US1, 005 US1–US2 |
| M2 | полный демо-сценарий «плов + такси + оплата», регистрация MCP без передеплоя | 002 US2–US3, 003 US1–US2, 004 US1–US2 |
| M3 | эксперименты, отчёт, слайды | 006, полировка всех фич |

Тимур: 001, 005, 006 (E1, E2, E5, E6). Камилла: 002–004, 006 (E3, E4). Ревью друг у друга.

## Что решено в спецификациях (проверьте)

- 8 сервисов из макетов сведены к 4 mock MCP-серверам: `mcp-taxi` (Yandex Go),
  `mcp-food` (Yandex Eda, Uzum Tezkor), `mcp-billing` (Uzum Bank, Ucell) и
  `mcp-commerce` (Lavka, Dostavka, Uzum Market, приоритет P3). Четвёртый сервер
  не засеян в реестр и регистрируется вживую на защите как демонстрация «подключения без передеплоя».
- Опасные действия (рассрочка, изменение лимитов карты, P2P) по умолчанию выключены в разрешениях.
- Маскот анимируется от первого «busy»-события до начала текста ответа.
- Подсказки в v1 — статический курируемый список, без генерации моделью.
