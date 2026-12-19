# Где видели питомца

[Спецификация](docs/spec.md) · [Архитектура](docs/architecture.md) · [Задачи](docs/tasks.md) · [Разделение работы](two-days.md)

## Договорённости для разработки

- Ветка `owner` отвечает за каркас и кабинет. Ветка `witness` подключает маршруты через `app.witness.router`.
- Формы отправляют `multipart/form-data`. Для объявления используются `species` (`cat` или `dog`), `title`, `description`, `area_lat`, `area_lng`, `photo`.
- Наблюдение содержит `lat`, `lng`, `seen_at` (ISO 8601 с часовым поясом), `seen_at_approx`, `location_note`, `comment`, `contact`, `photo`. Для P1 вид берётся из объявления. Для P2 обязательны вид и фото.
- Предлагаемый интерфейс карты в `app/static/map.js` — экспорт `createMap(element, {center, zoom, onPick})`. Координаты передаются парой `[lat, lng]`. При выборе точки вызывается `onPick(lat, lng)`. Возвращается экземпляр карты Leaflet. Без обработчика карта служит для просмотра.
- Значения центра и масштаба по умолчанию приведены в `.env.example` для Москвы. Секреты задаются только в окружении сервера.

## Локальный запуск

Проверено на Python 3.12. Из корня проекта выполните

```sh
python3.12 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/uvicorn app.main:app --reload
```

`GET /health` проверяет процесс без обращения к внешним системам. Для работы с данными примените `migrations/001_init.sql` однократно в отдельном проекте Supabase и задайте переменные из `.env.example` в окружении процесса. Приложение не читает файл автоматически. Не передавайте ключ браузеру. Порог подбора определяется после калибровки.

```sh
.venv/bin/ruff check app tests
.venv/bin/pytest -q
```
