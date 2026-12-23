"""Запуск на хосте. Рабочая БД используется только для чтения."""
import subprocess
from pathlib import Path
from uuid import uuid4

compose = ["docker", "compose", "exec", "-T"]
db = compose + ["db"]
name = "test_bikes_" + uuid4().hex[:12]


def sql(database, script):
    subprocess.run(db + ["psql", "-Xq", "-v", "ON_ERROR_STOP=1", "-U", "postgres", "-d", database],
                   input=script.encode(), check=True)


sql("bikes", r"""
BEGIN;
\i /sql/quality.sql
ROLLBACK;
""")
subprocess.run(db + ["createdb", "-U", "postgres", name], check=True)
try:
    sql(name, r"""
    ALTER DEFAULT PRIVILEGES REVOKE EXECUTE ON FUNCTIONS FROM PUBLIC;
    \i /sql/schema.sql
    \i /sql/logic.sql
    INSERT INTO customers(name,phone) VALUES ('Анна','+79001111111'),('Олег','+79002222222'),
        ('Ника','+79003333333'),('Дима','+79004444444');
    \i /sql/migration.sql
    INSERT INTO stations(name,address) VALUES ('Парк','ул. Мира'),('Метро','ул. Ленина'),('Тест','пл. Ленина');
    INSERT INTO models(name,kind) VALUES ('Тест','city');
    INSERT INTO bikes(code,model_id,station_id) SELECT 'TEST-'||i,1,1 FROM generate_series(1,8) i;
    INSERT INTO tariffs(name,unlock_fee,per_minute) VALUES ('Тестовый',10,2);
    INSERT INTO trips(customer_id,bike_id,tariff_id,start_station_id,end_station_id,started_at,ended_at)
    VALUES (1,1,1,1,2,'2024-12-31 23:55+03','2025-01-01 00:05+03'),
           (2,1,1,2,1,'2025-02-02 12:00+03','2025-02-02 12:24:01+03');
    \i /sql/views.sql
    \i /sql/indexes.sql
    \i /sql/grants.sql
    -- Повторное применение к заполненной БД сохраняет строки и права.
    \i /sql/migration.sql
    \i /sql/grants.sql
    DO $$ BEGIN
        ASSERT (SELECT count(*) FROM customers) = 4;
        ASSERT (SELECT sum(amount) FROM payments) = 90;
    END $$;
    """)
    sql(name, Path("tests/concurrency.sql").read_text(encoding="utf-8"))
    subprocess.run(compose + ["-e", "PGDATABASE=" + name, "api", "python",
                              "-m", "unittest", "discover", "-v", "-s", "tests"], check=True)
    sql(name, """
    DO $$ BEGIN
      ASSERT (SELECT count(*) FROM payments) = (SELECT count(*) FROM trips WHERE ended_at IS NOT NULL);
      ASSERT (SELECT count(*) FROM audit_log WHERE entity='trips' AND operation='INSERT')
              = (SELECT count(*) FROM trips);
      ASSERT EXISTS (SELECT FROM audit_log WHERE entity='repairs' AND operation='UPDATE'
                     AND old_data->>'closed_at' IS NULL AND new_data->>'closed_at' IS NOT NULL);
    END $$;
    REFRESH MATERIALIZED VIEW CONCURRENTLY daily_sales;
    DO $$ BEGIN
      ASSERT (SELECT sum(revenue) FROM daily_sales) = (SELECT sum(amount) FROM payments);
    END $$;
    SELECT 'Аудит и обновление витрины проверены' AS result;
    """)
finally:
    subprocess.run(db + ["dropdb", "-U", "postgres", name], check=True)
