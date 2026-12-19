# Архитектурная записка — Где видели питомца

**Объём прототипа:** P1 (наблюдение по ссылке на приватную карту) + P2 (фото с главной и подсказки «Возможное совпадение»).  
**Ограничения среды:** команда 2 человека, расчётная ёмкость прототипа 50–100 пользователей, доступность из РФ без VPN, бюджет жетонов новизны ≤ 3.

---

## 1. Выбранный стек и обоснование

Python 3.11+, FastAPI, Jinja2, HTML/CSS, ванильный JS, локальный Leaflet с тайлами OpenStreetMap и Pillow. DINOv2 Small работает внутри Docker Space. Данные и фотографии хранятся в Supabase Free.

[Hugging Face Spaces CPU Basic](https://huggingface.co/docs/hub/spaces-overview) предоставляет 2 vCPU и 16 ГБ RAM с временным диском. Запускать один процесс Uvicorn на 0.0.0.0:7860. Для Supabase использовать HTTPS. Сервис может [засыпать](https://huggingface.co/docs/hub/spaces-gpus) после 48 часов простоя. Доступность из РФ и ёмкость на 50–100 пользователей требуют проверки.

---

## 2. Компоненты и маршруты системы

```mermaid
flowchart TB
    subgraph Client["Браузер (смартфон / ПК)"]
        UI["5 веб-экранов (Jinja2 + JS)\nГлавная / Создание / Публичная / P2 / Кабинет"]
        MAP["Локальный Leaflet + тайлы OSM"]
    end

    subgraph Server["Единый процесс FastAPI"]
        API["Маршруты, валидация, защита логов\n(/, /listings/new, /p/{slug}, /report, /manage/{token})"]
        GEO["Гео-фильтр Haversine\n(active + species + ≤ 5 км)"]
        AI["Модуль ИИ-подбора P2\nDINOv2 Small на CPU"]
        IMG["Обработка фото (Pillow)\nJPEG ≤ 1280 px + очистка EXIF"]
    end

    subgraph Storage["Supabase Free по HTTPS"]
        DB[("PostgreSQL Data API")]
        FS[("Storage, приватный бакет photos")]
    end

    UI <--> API
    MAP <--> UI
    API --> IMG --> FS
    API <--> DB
    API --> GEO --> AI --> DB
```

| Компонент | Ответственность |
|---|---|
| **Веб-слой (`app/main.py`, `templates/`)** | Отдаёт 5 страниц (`index.html`, `create.html`, `public_listing.html`, `report_found.html`, `manage.html`), валидирует формы P1/P2, выставляет `Referrer-Policy: no-referrer` на `/manage/*`, маскирует `/manage/<redacted>` в access-логах и разграничивает публичную обложку (`/p/{slug}/photo`) и приватную выдачу фото очевидцев (`/manage/{token}/sightings/{id}/photo`). |
| **Фронтенд и карта (`static/vendor/`, `static/map.js`, `static/sighting_form.js`, `static/manage.js`)** | Локальный бандл Leaflet + тайлы OSM (дефолтный центр из конфига `DEFAULT_MAP_LAT/LNG/ZOOM`), клиентская валидация до отправки (чтобы не терять выбранный файл фото при ошибке), пресеты времени + ручная дата/время, защита от двойного клика. |
| **Хранение (`app/db.py`, `app/storage.py`)** | Supabase PostgreSQL для 4 таблиц (`listings`, `sightings`, `match_suggestions`, `events`) и сжатие фото через Pillow (`ImageOps.exif_transpose`, удаление EXIF/GPS, JPEG ≤ 1280 px под `uuid4().hex + ".jpg"`). |
| **Подбор P2 (`app/matcher.py`)** | Гео-фильтр (`active` + совпадение `species` + Haversine ≤ `5 км`) и выбранный в `ADR-04` алгоритм сравнения. |

---

## 3. Сценарии взаимодействия (P1 и P2)

```mermaid
sequenceDiagram
    participant O as Владелец
    participant W as Очевидец (браузер)
    participant S as FastAPI + Supabase
    participant M as Модуль подбора P2

    rect rgb(240, 248, 255)
    Note over O,S: P1 — наблюдение по публичной ссылке
    O->>S: POST /listings (фото без EXIF, вид, приметы, точка пропажи)
    S-->>O: Выдаёт /p/{public_slug} и приватную /manage/{owner_token}
    W->>S: GET /p/{public_slug} (точки и фото очевидцев скрыты)
    W->>S: POST /p/{public_slug}/sightings (точка + дата/время + опц. фото/контакт)
    S-->>W: Подтверждение отправки
    O->>S: GET /manage/{owner_token} (Referrer-Policy: no-referrer) → карта, список, приватные фото
    end

    rect rgb(245, 250, 240)
    Note over W,M: P2 — фото с главной страницы без ссылки
    W->>S: POST /sightings/photo (фото + вид + точка + дата/время)
    S->>M: Отбор active-объявлений того же вида в радиусе 5 км + сравнение фото
    M-->>S: Максимум топ-3 кандидата выше порога (или пусто / ошибка)
    S-->>W: Подтверждение / «Среди активных объявлений совпадений пока не найдено»
    S-->>O: На /manage/{owner_token} появляется «Возможное совпадение» (ручная оценка)
    end
```

---

## 4. Модель данных и диагностические события

Сущности выведены напрямую из шагов P1 и P2 — без таблицы `users` (`ADR-02`) и без сущностей P3:
- **Создание объявления (P1, шаг 1)** → `listings` (единый радиус `5.0` км).
- **Отправка наблюдения по ссылке (P1, шаги 2–4)** → `sightings` (`listing_id` заполнен, `source_type = 'direct_link'`, `species` наследуется от объявления).
- **Наблюдение с главной + подбор (P2)** → `sightings` (`listing_id = NULL`, `source_type = 'homepage_ai'`, обязательные `species` и `photo_path`) + записи в `match_suggestions` со статусом ручной оценки владельца (`owner_verdict`).
- **Диагностика пилота** → таблица `events` (без `owner_token` и поля `contact`).

```mermaid
erDiagram
    listings ||--o{ sightings : "прямые наблюдения (P1)"
    listings ||--o{ match_suggestions : "кандидат (P2)"
    sightings ||--o{ match_suggestions : "подсказка (P2)"

    listings {
        int id PK
        varchar public_slug UK "публичная ссылка /p/{slug}"
        varchar owner_token UK "приватный ключ /manage/{token}"
        varchar species "cat | dog"
        varchar title "кличка / заголовок (опционально)"
        text description "приметы"
        varchar photo_path "ключ объекта в Storage"
        jsonb photo_embedding "384 числа, NULL до расчёта"
        float area_lat "широта пропажи"
        float area_lng "долгота пропажи"
        float search_radius_km "единый радиус 5.0 км"
        varchar status "active | closed"
        timestamptz created_at
    }

    sightings {
        int id PK
        int listing_id FK "nullable для P2"
        varchar source_type "direct_link | homepage_ai"
        varchar species "cat | dog (обязательно)"
        float lat "широта наблюдения"
        float lng "долгота наблюдения"
        varchar location_note "ориентир текстом (опционально)"
        timestamptz seen_at "дата и время наблюдения (не в будущем)"
        bool seen_at_approx "флаг примерного времени"
        varchar photo_path "опционально в P1, обязательно в P2"
        varchar contact "опциональный контакт очевидца"
        text comment "опциональный комментарий (направление, поведение)"
        timestamptz created_at
    }

    match_suggestions {
        int id PK
        int sighting_id FK
        int listing_id FK
        float similarity_score "оценка сходства"
        varchar owner_verdict "pending | possible | not_mine"
        timestamptz created_at
    }

    events {
        int id PK
        varchar event_name "название события"
        text payload_json "JSON без owner_token и контактов"
        timestamptz created_at
    }
```

### События под критерии успеха (`events`)

Пишутся в Supabase PostgreSQL (строго без `owner_token` и поля `contact`) для замеров учебного пилота:

| Событие | Момент фиксации | Ключевые поля (`payload_json`) | Критерий из `spec.md` |
|---|---|---|---|
| `listing_created` | Опубликовано объявление (`POST /listings`) | `listing_id`, `species`, `search_radius_km` | База активных поисков и база теста P2 |
| `sighting_form_opened` | Открыта форма P1 (`GET /p/{slug}`) или P2 (`GET /report`) | `source_type`, `listing_id` (nullable) | Доля дошедших до отправки |
| `sighting_submitted` | Принято наблюдение (P1 или P2) | `sighting_id`, `source_type`, `species`, `has_photo`, `seen_at_approx`, `client_duration_ms` (опц., JS), `client_validation_errors` (опц., JS) | **P1. Полнота** (2 из 2 учебных сценариев, включая отправку без фото) |
| `owner_map_opened` | Открыт/обновлён кабинет `/manage/{owner_token}` | `listing_id`, `sightings_count`, `matches_count` | **P1. Скорость разбора** *(фиксирует момент старта; время до верного ответа засекается секундомером)* |
| `ai_match_evaluated` | Завершён ИИ-подбор в P2 | `sighting_id`, `species`, `geo_candidates_count`, `matched_listing_ids`, `top_score`, `latency_ms`, `error` (nullable) | **P2. Пригодность** (`≥ 8/10` верных + учёт всех лишних уведомлений по 20 фото) |
| `match_verdict_set` | Владелец нажал «Похоже на моего» / «Не мой» | `match_id`, `listing_id`, `verdict` | Ручной контроль без авто-закрытия |

---

## 5. Реестр архитектурных решений (ADR)

| ADR | Решение | Статус |
|---|---|---|
| [ADR-01](adr/adr-01-stack-and-maps.md) | Монолитный FastAPI + ванильный JS + локальный Leaflet (OpenStreetMap) и 5 экранов | Принято |
| [ADR-02](adr/adr-02-link-based-access-and-privacy.md) | Доступ по двум ссылкам без регистрации + защита фото, логов и `Referer` | Принято |
| [ADR-03](adr/adr-03-supabase.md) | Supabase PostgreSQL и приватный Storage | Принято |
| [ADR-04](adr/adr-04-p2-geo-and-photo-matching.md) | Гео-фильтр 5 км + DINOv2 Small на CPU | Принято |

---

## 6. Ограничения при росте

1. Следить за квотами Supabase, очередью запросов на CPU и задержкой пробуждения. При перегрузке сохранить доступ к P1 и возвращать временную ошибку P2.

2. **Публичные тайлы OSM (`ADR-01`):** при массовой посещаемости `tile.openstreetmap.org` ограничит запросы → переход на коммерческий тайл-провайдер или Яндекс Карты JS API.
3. **Потеря приватной ссылки и отсутствие push-уведомлений (`ADR-02`):** за рамками учебного пилота владельцам понадобятся уведомления в Telegram/email и механизм восстановления доступа.
4. **Линейный перебор кандидатов P2 (`ADR-04`):** при тысячах активных объявлений в мегаполисе перебор эмбеддингов замедлится → векторный индекс (`pgvector`) и двухступенчатый отбор.

---

## 7. Обязательные проверки до основной разработки

В обоих наборах (для настройки и для итоговой проверки) среди 10 фото с парой и среди 10 фото без пары представлены и кошки, и собаки. Фото кошки сравнивается только с объявлениями о кошках, фото собаки — только с объявлениями о собаках.

1. **Калибровочный спайк P2 ([ADR-04](adr/adr-04-p2-geo-and-photo-matching.md)):** проверить DINOv2 Small на отдельном калибровочном наборе `10 + 10` (на базе ≥ 10 активных объявлений того же вида, что и животное на проверяемом фото, не пересекающемся с контрольным набором пилота), зафиксировать верные совпадения, все лишние уведомления и пиковый RAM, зафиксировать порог.
2. **Мобильный Leaflet и загрузка фото ([ADR-01](adr/adr-01-stack-and-maps.md), [ADR-03](adr/adr-03-supabase.md)):** проверить на iOS Safari и Android Chrome локальный Leaflet без VPN, постановку маркера касанием, сохранение фото при ошибке валидации и обработку форматов камеры (включая HEIC).
3. **Бесплатный деплой.** До публикации проверить доступ из РФ без VPN, запуск модели, доступ к Supabase, сохранность данных и приватность после пересборки Space.
