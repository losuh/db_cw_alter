"""REST API велопроката. Подключение на один запрос, SQL без ORM."""
import re
from contextlib import contextmanager, closing
from pathlib import Path
from datetime import date
from typing import Annotated, Literal

import psycopg2
from psycopg2.extras import RealDictCursor
from fastapi import FastAPI, HTTPException, Query
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, ValidationError, field_validator

app = FastAPI(title="Велопрокат", version="1.0")


@app.middleware("http")
async def json_charset(request, call_next):
    response = await call_next(request)
    if response.headers.get("content-type") == "application/json":
        response.headers["content-type"] = "application/json; charset=utf-8"
    return response


def db_error(exc):
    if exc.pgcode == "P0001":
        return HTTPException(409, exc.diag.message_primary)
    if exc.pgcode == "P0002":
        return HTTPException(404, "Запись не найдена")
    if exc.pgcode == "23505":
        return HTTPException(409, "Дубликат или уже есть активная операция")
    if exc.pgcode == "23503":
        return HTTPException(409, "Связанная запись отсутствует или ещё используется")
    if exc.pgcode in ("40001", "40P01", "55P03"):
        return HTTPException(409, "Конфликт транзакций. Повторите операцию")
    if exc.pgcode and exc.pgcode[:2] in ("22", "23"):
        return HTTPException(422, "Данные нарушают ограничения базы")
    if isinstance(exc, psycopg2.OperationalError):
        return HTTPException(503, "Нет связи с БД")
    return HTTPException(500, "Ошибка выполнения SQL")


@contextmanager
def transaction():
    # libpq читает PGHOST, PGDATABASE, PGUSER и PGPASSWORD из окружения.
    try:
        with closing(psycopg2.connect(connect_timeout=5)) as conn:
            with conn, conn.cursor(cursor_factory=RealDictCursor) as cur:
                yield cur  # при выходе conn выполняет COMMIT либо ROLLBACK
    except psycopg2.Error as exc:
        raise db_error(exc) from exc


def query(sql, params=(), *, many=False):
    with transaction() as cur:
        cur.execute(sql, params)
        if many:
            return cur.fetchall()
        row = cur.fetchone()
        if row is None:
            raise HTTPException(404, "Запись не найдена")
        return row


INT_MAX = 2**31 - 1
BIGINT_MAX = 2**63 - 1
Id = Annotated[int, Field(gt=0, le=INT_MAX)]
TripId = Annotated[int, Field(gt=0, le=BIGINT_MAX)]


class Body(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True, strict=True)

    @field_validator("*")
    @classmethod
    def valid_text(cls, value):
        if isinstance(value, str) and "\x00" in value:
            raise ValueError("Нулевой символ недопустим в PostgreSQL")
        return value


class Customer(Body):
    name: str = Field(min_length=2, max_length=100)
    phone: str = Field(pattern=r"^\+7[0-9]{10}$")
    blocked: bool = False
    email: str | None = None


class Station(Body):
    name: str = Field(min_length=1)
    address: str = Field(min_length=1)


class Model(Body):
    name: str = Field(min_length=1)
    kind: Literal["city", "electric", "mountain"]


class BikeEdit(Body):
    code: str = Field(pattern="^[A-Z0-9-]{3,20}$")
    model_id: Id


class Bike(BikeEdit):
    station_id: Id


class Tariff(Body):
    name: str = Field(min_length=1)
    unlock_fee: int = Field(ge=0, le=10000)
    per_minute: int = Field(gt=0, le=1000)


def insert(cur, table, data):
    fields = data.model_dump()
    names = ", ".join(fields)
    values = ", ".join(["%s"] * len(fields))
    cur.execute(f"INSERT INTO {table} ({names}) VALUES ({values}) RETURNING *",
                tuple(fields.values()))
    return cur.fetchone()


@app.post("/customers/import", tags=["customers"], summary="Загрузить до 1000 клиентов")
def batch(rows: list[dict]):
    if not 1 <= len(rows) <= 1000:
        raise HTTPException(422, "Ожидается от 1 до 1000 строк")
    ids, errors = [], []
    with transaction() as cur:
        for i, row in enumerate(rows, 1):
            cur.execute("SAVEPOINT item")
            try:
                ids.append(insert(cur, "customers", Customer(**row))["id"])
            except (ValidationError, psycopg2.IntegrityError) as exc:
                cur.execute("ROLLBACK TO SAVEPOINT item")
                detail = exc.errors()[0]["msg"] if isinstance(exc, ValidationError) else db_error(exc).detail
                errors.append({"row": i, "reason": detail})
            cur.execute("RELEASE SAVEPOINT item")
    return {"ids": ids, "errors": errors}


Limit = Query(50, ge=1, le=500)
Offset = Query(0, ge=0, le=BIGINT_MAX)
Order = Literal["asc", "desc"]


def crud(table, schema, edit=None, search="name"):
    # Идентификаторы приходят только из схем и пяти вызовов ниже.
    edit = edit or schema
    source = "fleet" if table == "bikes" else table
    path = "/" + table
    item = path + "/{item_id}"

    @app.get(path, tags=[table], summary=f"Список {table}")
    def listing(q: str = Query("", pattern=r"^[^\x00]*$"), sort: Literal["id", "name"] = "id", order: Order = "asc",
                limit: int = Limit, offset: int = Offset):
        column = "id" if sort == "id" else search
        return query(f"""SELECT * FROM {source} WHERE {search} ILIKE %s
                         ORDER BY {column} {order}, id LIMIT %s OFFSET %s""",
                     (f"%{q}%", limit, offset), many=True)

    @app.get(item, tags=[table], summary=f"Найти запись в {table}")
    def read(item_id: Id):
        return query(f"SELECT * FROM {source} WHERE id=%s", (item_id,))

    @app.post(path, tags=[table], status_code=201, summary=f"Добавить в {table}")
    def create(data: schema):
        with transaction() as cur:
            return insert(cur, table, data)

    @app.put(item, tags=[table], summary=f"Изменить запись в {table}")
    def update(item_id: Id, data: edit):
        fields = data.model_dump()
        assignments = ", ".join(f"{key}=%s" for key in fields)
        return query(f"UPDATE {table} SET {assignments} WHERE id=%s RETURNING *",
                     (*fields.values(), item_id))

    @app.delete(item, tags=[table], summary=f"Удалить из {table}")
    def delete(item_id: Id):
        return query(f"DELETE FROM {table} WHERE id=%s RETURNING id", (item_id,))


crud("customers", Customer)
crud("stations", Station)
crud("models", Model)
crud("tariffs", Tariff)
crud("bikes", Bike, BikeEdit, search="code")


class Start(Body):
    customer_id: Id = Field(examples=[1])
    bike_id: Id = Field(examples=[1])
    tariff_id: Id = Field(examples=[1])


class Return(Body):
    station_id: Id = Field(examples=[2])


class Repair(Body):
    bike_id: Id = Field(examples=[1])
    reason: str = Field(min_length=3, max_length=200, examples=["Прокол камеры"])


class Cost(Body):
    cost: int = Field(ge=0, le=INT_MAX, examples=[350])


@app.post("/trips", tags=["Поездки"], status_code=201, summary="Выдать велосипед")
def start(data: Start):
    return query("SELECT start_trip(%s,%s,%s) AS trip_id",
                 (data.customer_id, data.bike_id, data.tariff_id))


@app.post("/trips/{trip_id}/finish", tags=["Поездки"], summary="Вернуть и оплатить")
def finish(trip_id: TripId, data: Return):
    return query("SELECT finish_trip(%s,%s) AS amount", (trip_id, data.station_id))


@app.get("/trips", tags=["Поездки"], summary="История поездок за период [since, until)")
def history(customer_id: Id | None = None, bike_id: Id | None = None,
            start_station_id: Id | None = None, since: AwareDatetime | None = None,
            until: AwareDatetime | None = None, order: Order = "desc",
            limit: int = Limit, offset: int = Offset):
    if since and until and since >= until:
        raise HTTPException(422, "Конец периода должен быть позже начала")
    filters, params = [], []
    for condition, value in [("customer_id =", customer_id), ("bike_id =", bike_id),
                             ("start_station_id =", start_station_id),
                             ("started_at >=", since), ("started_at <", until)]:
        if value is not None:
            filters.append(condition + " %s")
            params.append(value)
    where = " AND ".join(filters) or "true"
    return query(f"""SELECT * FROM trips WHERE {where}
                     ORDER BY started_at {order}, id LIMIT %s OFFSET %s""",
                 (*params, limit, offset), many=True)


@app.post("/repairs", tags=["Ремонт"], status_code=201, summary="Принять в ремонт")
def repair(data: Repair):
    return query("SELECT open_repair(%s,%s) AS repair_id", (data.bike_id, data.reason))


@app.post("/repairs/{repair_id}/close", tags=["Ремонт"], summary="Завершить ремонт")
def close(repair_id: Id, data: Cost):
    return query("SELECT close_repair(%s,%s) AS repair_id", (repair_id, data.cost))


@app.get("/repairs", tags=["Ремонт"], summary="Список ремонтов")
def repairs(bike_id: Id | None = None, order: Order = "desc",
            limit: int = Limit, offset: int = Offset):
    return query(f"""SELECT * FROM repairs WHERE (%s IS NULL OR bike_id=%s)
                     ORDER BY id {order} LIMIT %s OFFSET %s""",
                 (bike_id, bike_id, limit, offset), many=True)


sql_text = Path(__file__).with_name("reports.sql").read_text(encoding="utf-8")
reports = dict(re.findall(r"-- (\w+)\n([^;]+);", sql_text))
# Первое поле служит для сортировки по умолчанию при указании только order.
report_columns = {
    "stations": ("available", "repairing", "name", "id"),
    "active": ("started_at", "elapsed_minutes", "customer", "code", "origin", "id"),
    "inactive": ("id", "name", "phone"),
    "routes": ("origin", "destination", "place", "rides", "avg_minutes"),
    "monthly": ("month", "revenue", "rides", "avg_check", "change_pct", "cumulative"),
    "tariffs": ("revenue", "tariff", "rides", "avg_minutes", "avg_check"),
    "hours": ("weekend", "hour", "rides", "avg_minutes"),
    "economics": ("after_repairs", "code", "revenue", "repair_cost", "id"),
}


@app.get("/reports/{name}", tags=["Отчёты"], summary="Аналитика и оперативные сводки")
def report(name: Literal["stations", "active", "inactive", "routes", "monthly",
                         "tariffs", "hours", "economics"],
           since: date | None = None, until: date | None = None, station_id: Id | None = None,
           sort: str | None = None, order: Order | None = None,
           limit: int = Limit, offset: int = Offset):
    """stations — парк по станциям, active — активные поездки, inactive — клиенты без поездок,
    routes — лидеры направлений, monthly — месяцы из снимка daily_sales,
    tariffs — тарифы, hours — время спроса, economics — выручка за вычетом ремонтов.

    Период по Москве [since, until), например 2025-06-01 и 2025-09-01.
    active, inactive, routes, hours учитывают время старта поездки.
    monthly, tariffs, economics учитывают оплату при возврате, расходы — закрытие ремонта.
    У stations доступен только фильтр station_id, это текущее состояние.
    Для сортировки укажите имя столбца результата и asc или desc."""
    if since and until and since >= until:
        raise HTTPException(422, "Конец периода должен быть позже начала")
    if name == "stations" and (since or until):
        raise HTTPException(422, "У станций доступен только текущий снимок")
    if station_id is not None and name != "stations":
        raise HTTPException(422, "station_id применяется только к stations")

    sql = reports[name]
    if sort is not None or order is not None:
        columns = report_columns[name]
        if sort is not None and sort not in columns:
            raise HTTPException(422, "Допустимые поля сортировки: " + ", ".join(columns))
        # Сортируем готовый результат, сохраняя ранги и порядок расчёта LAG.
        sql = f"SELECT * FROM ({sql}) r ORDER BY {sort or columns[0]} {order or 'asc'} NULLS LAST, r"
    return query(sql + " LIMIT %(limit)s OFFSET %(offset)s",
                 {"since": since or "-infinity", "until": until or "infinity",
                  "station_id": station_id, "limit": limit, "offset": offset}, many=True)
