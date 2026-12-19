# AGENTS.md — Где видели питомца

Контекст и решения: [spec.md](docs/spec.md), [architecture.md](docs/architecture.md), [plan.md](docs/plan.md), [tasks.md](docs/tasks.md), `docs/adr/`.

## Команды
- Установка (после S1-1): `python3 -m venv .venv && .venv/bin/pip install -r requirements.txt`
- Запуск локально: `.venv/bin/uvicorn app.main:app --reload`
- Проверка кода: `.venv/bin/ruff check app tests`

## Тесты
- Прогон всех тестов (начиная с S1-2): `.venv/bin/pytest -q`
- Точечный тест: `.venv/bin/pytest tests/test_p1_api.py -q`

## Структура
- `app/` — FastAPI (`main.py`, `db.py`, `storage.py`, `matcher.py`), `templates/`, `static/` (включая локальный Leaflet в `static/vendor/`)
- `migrations/` — схема PostgreSQL и RLS. Фотографии хранятся в Supabase Storage. Настройки окружения перечислены в ADR-03 и ADR-04.
- `tests/` — автотесты P1/P2; `spikes/` — одноразовые спайки Этапа 0

## Стиль кода
- Python 3.11+, явные типы, Supabase Data API по HTTPS только с сервера. Подбор через DINOv2 Small на CPU без платных API.

## Git
- После каждого небольшого законченного шага делай отдельный коммит и сразу отправляй его в текущую ветку на GitHub, даже внутри одной задачи. Сохраняй ID задачи в сообщении, например `S1-2: add P1 sighting API`.
- Перед коммитом: `.venv/bin/ruff check app tests`, а начиная с `S1-2` — `.venv/bin/pytest -q`.

## Границы
- **Всегда:** валидировать точку и дату/время (не в будущем); удалять EXIF/GPS и сжимать фото через Pillow; выставлять `Referrer-Policy: no-referrer` на `/manage/*`; маскировать `/manage/<redacted>` в access-логах; сохранять введённые поля и выбранное фото при ошибке; писать события в `events` без `owner_token` и `contact`.
- **Сначала спроси:** менять схему таблиц в PostgreSQL, добавлять зависимости, менять радиус 5 км, порог ИИ-подбора или статус `ADR-04`, выходить за рамки P1 + P2.
- **Никогда:** не открывать бакет photos публично; не отдавать точки и фото очевидцев по `/p/{public_slug}`; не логировать `owner_token` и `contact`; не закрывать объявление автоматически по результату ИИ; не коммитить `data/` и секреты.
