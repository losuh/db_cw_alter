"""python benchmark.py [число поездок]. Данные живут ровно одно подключение."""
from pathlib import Path
import re
import subprocess
import sys

size = int(sys.argv[1]) if len(sys.argv) > 1 else 100_000
if size < 100_000:
    raise SystemExit("Нужно минимум 100000 строк")

queries = {
    "История клиента": "customer_id=5",
    "История велосипеда": "bike_id=15",
    "Выезды со станции за сутки":
        "start_station_id=2 AND started_at>='2025-07-14 00:00+03' AND started_at<'2025-07-15 00:00+03'",
}
setup = f"""
BEGIN;
CREATE TEMP TABLE trips (LIKE public.trips INCLUDING CONSTRAINTS);
ALTER TABLE pg_temp.trips ADD PRIMARY KEY(id);
WITH source AS (
    SELECT row_number() OVER (ORDER BY id) AS n, *
    FROM public.trips WHERE started_at >= '2025-04-01 00:00+03' AND started_at < '2025-10-01 00:00+03'
), copies AS (
    SELECT i, (i-1)/total AS period, 1+(i-1)%total AS n
    FROM generate_series(1,{size}) i CROSS JOIN (SELECT count(*) AS total FROM source) s
)
INSERT INTO pg_temp.trips
SELECT i, customer_id,bike_id,tariff_id,start_station_id,end_station_id,
       started_at-period*interval '1 year',ended_at-period*interval '1 year'
FROM copies JOIN source USING(n) ORDER BY i;
ANALYZE pg_temp.trips;
"""
commands = [setup]
statements = []
for stage in ("До", "После"):
    if stage == "После":
        commands.append(Path("sql/indexes.sql").read_text(encoding="utf-8"))
    for name, condition in queries.items():
        sql = f"SELECT * FROM trips WHERE {condition} ORDER BY started_at DESC, id LIMIT 20;"
        statements.append(sql)
        commands.append(f"\\echo ### {stage} / {name}")
        commands.append(f"SELECT json_agg(t) FROM ({sql[:-1]}) t;\n\\echo ---plan---")
        # Один прогрев и пять измерений. Сохраняем полные планы.
        commands.extend(["EXPLAIN (ANALYZE, BUFFERS) " + sql] * 6)
    sql = f"""INSERT INTO trips
SELECT id+{size},customer_id,bike_id,tariff_id,start_station_id,end_station_id,
       started_at+interval '1 year',ended_at+interval '1 year'
FROM trips WHERE id<=1000;"""
    statements.append(sql)
    commands.append(f"\\echo ### {stage} / Добавление 1000 строк")
    for _ in range(6):
        commands.extend(["SAVEPOINT batch;", "EXPLAIN (ANALYZE, BUFFERS) " + sql,
                         "ROLLBACK TO batch;", "RELEASE batch;"])
commands.append("ROLLBACK;")
out = subprocess.run(["docker", "compose", "exec", "-T", "db", "psql", "-XqAt",
                      "-U", "postgres", "-d", "bikes", "-v", "ON_ERROR_STOP=1"],
                     input="\n".join(commands), capture_output=True, encoding="utf-8")
if out.returncode:
    raise SystemExit(out.stderr)

plans = out.stdout.split("### ")[1:]
lines = [f"# EXPLAIN (ANALYZE, BUFFERS) на {size} поездках",
         "", "Медиана пяти запусков после одного прогрева. Время выполнения без планирования.",
         "Буферы local относятся к временной таблице. Числа взяты из корневого узла медианного плана.",
         "", "| Опыт | План | Время, мс | Буферы |", "|---|---|---:|---|"]
raw = []
results = {}
for section, sql in zip(plans, statements, strict=True):
    title, body = section.split("\n", 1)
    if sql.startswith("SELECT"):
        rows, body = body.split("---plan---\n", 1)
        if not rows.strip() or rows != results.setdefault(sql, rows):
            raise ValueError(f"Пустой результат или изменились строки после индексации: {title}")
    samples = re.findall(r"(.*?Execution Time: ([0-9.]+) ms)", body, flags=re.S)
    assert len(samples) == 6
    plan, ms = sorted(samples[1:], key=lambda x: float(x[1]))[2]
    node = re.search(r"(Seq Scan|Index Scan|Bitmap Heap Scan|Index Only Scan).*? on trips", plan)
    buffers = re.search(r"Buffers: (.*)", plan)[1]
    label = "Insert" if sql.startswith("INSERT") else node[1] if node else "см. план"
    lines.append(f"| {title} | {label} | {ms} | {buffers} |")
    raw.append(f"## {title}\n\n```sql\n{sql}\n```\n\n```text\n{plan.strip()}\n```\n")
assert len(plans) == 8
summary = "\n".join(lines)
print(summary)
Path("docs/plans.md").write_text(summary + "\n\n" + "\n".join(raw), encoding="utf-8")
