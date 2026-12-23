# Система велопроката

Учебный проект на FastAPI и PostgreSQL 16. API позволяет выдавать и возвращать велосипеды, регистрировать ремонт и строить отчёты. Данные синтетические, оплата моделируется записью в БД.

## Запуск

Нужны Python 3.10+ и запущенный Docker Desktop. В PyCharm запустите [run.py](run.py) или выберите конфигурацию «Велопрокат». Из корня проекта в терминале выполните `python3 run.py` (Windows — `py run.py`).

Скрипт создаёт `.env` при первом запуске и поднимает API и БД в фоне. Сохраните `.env` вместе с томом данных. Команда `docker compose stop` останавливает сервисы, а `docker compose down -v` удаляет данные.

- [Swagger UI](http://127.0.0.1:8000/docs) · [Парк по станциям](http://127.0.0.1:8000/reports/stations) · [Активные поездки](http://127.0.0.1:8000/reports/active)
- PostgreSQL — `127.0.0.1:5544`, база `bikes`, пользователь `bike_api`, пароль из `API_PASSWORD` в `.env`.

## Пример поездки в Swagger

1. В `GET /bikes` выберите велосипед со статусом `available`.
2. В `POST /trips` отправьте `{"customer_id":1,"bike_id":1,"tariff_id":1}`, подставив выбранный `bike_id`. Сохраните `trip_id` из ответа.
3. В `POST /trips/{trip_id}/finish` укажите этот номер и отправьте `{"station_id":2}`.

## Обслуживание и проверки

Для базы из предыдущей версии примените миграцию и обновите права.

```bash
docker compose exec db psql -U postgres -d bikes -1 -v ON_ERROR_STOP=1 -f /sql/migration.sql -f /sql/grants.sql
```

Чтобы новые оплаты попали в [месячный отчёт](http://127.0.0.1:8000/reports/monthly), обновите снимок.

```bash
docker compose exec db psql -U postgres -d bikes -c "REFRESH MATERIALIZED VIEW CONCURRENTLY daily_sales"
```

- `python3 check.py` проверяет данные, миграцию, API и конкурентную выдачу.
- `python3 benchmark.py 100000` сравнивает производительность до и после индексации. Заранее создайте каталог `docs` для записи `docs/plans.md`.

Проект выполнен одним участником с помощью Codex.
