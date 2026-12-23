import os
import unittest
from contextlib import closing
from concurrent.futures import ThreadPoolExecutor
from time import sleep

import psycopg2
from fastapi.testclient import TestClient
from api import app, query


class RentalTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        assert os.environ["PGDATABASE"].startswith("test_bikes_")
        cls.api = TestClient(app)

    def call(self, method, path, body=None, status=200):
        response = self.api.request(method, path, json=body)
        self.assertEqual(response.status_code, status, response.text)
        return response.json()

    def rent(self, customer, bike, status=201):
        return self.call("POST", "/trips", {"bike_id": bike, "customer_id": customer,
                                          "tariff_id": 1}, status)

    def test_01_control_reports(self):
        for name in ("monthly", "tariffs", "hours", "economics", "active", "stations", "inactive", "routes"):
            self.call("GET", "/reports/" + name)
        months = self.call("GET", "/reports/monthly")
        self.assertEqual([m["revenue"] for m in months], [30, 60])
        self.assertEqual((months[1]["cumulative"], months[1]["change_pct"]), (90, 100))
        tariff = self.call("GET", "/reports/tariffs")[0]
        self.assertEqual((tariff["rides"], tariff["avg_minutes"], tariff["avg_check"]), (2, 17.5, 45))
        self.assertEqual(self.call("GET", "/reports/economics")[0]["after_repairs"], 90)
        self.assertEqual([r["available"] for r in self.call("GET", "/reports/stations")], [8, 0, 0])
        self.assertEqual([r["id"] for r in self.call("GET", "/reports/inactive")], [3, 4])
        self.assertEqual(self.call("GET", "/customers/1")["phone"], "+79001111111")

    def test_batch_and_validation(self):
        row = {"name": "Анна", "phone": "+79001234567"}
        result = self.call("POST", "/customers/import",
                           [row, row, {}, dict(row, phone="+79001234568")])
        self.assertEqual(len(result["ids"]), 2)
        self.assertEqual([x["row"] for x in result["errors"]], [2, 3])
        self.call("POST", "/customers", dict(row, phone="нет"), 422)
        self.call("DELETE", "/stations/1", status=409)
        self.call("PUT", "/tariffs/1", {"name": "Новый", "per_minute": 4, "unlock_fee": 2}, 409)

    def test_numeric_bounds(self):
        for value in (0, -1, 2**31):
            self.rent(1, value, 422)
            self.call("GET", f"/bikes/{value}", status=422)
            self.call("GET", f"/trips?customer_id={value}", status=422)
            self.call("POST", f"/repairs/{value}/close", {"cost": 0}, 422)
        self.call("GET", f"/bikes/{2**31-1}", status=404)
        self.call("POST", f"/trips/{2**63}/finish", {"station_id": 1}, 422)
        self.call("POST", f"/trips/{2**63-1}/finish", {"station_id": 1}, 409)
        self.call("POST", "/repairs/1/close", {"cost": 2**31}, 422)
        self.call("POST", "/tariffs", {"name": "Х", "per_minute": 1001, "unlock_fee": 0}, 422)
        self.call("POST", "/stations", {"name": "А\x00Б", "address": "Дом"}, 422)
        self.call("GET", f"/customers?offset={2**63}", status=422)

    def test_report_filters(self):
        # Поездка началась в декабре, оплата при возврате прошла в январе.
        january = "?since=2025-01-01&until=2025-02-01"
        self.assertEqual(self.call("GET", "/reports/hours" + january), [])
        self.assertEqual(self.call("GET", "/reports/monthly" + january)[0]["revenue"], 30)
        self.assertEqual(self.call("GET", "/reports/hours?until=2025-01-01")[0]["hour"], 23)
        path = "/reports/monthly?since=2025-02-01&until=2025-03-01"
        month, = self.call("GET", path)
        self.assertEqual((month["revenue"], month["cumulative"], month["change_pct"]), (60, 60, None))
        page = self.call("GET", "/reports/monthly?sort=revenue&order=desc&limit=1&offset=1")
        self.assertEqual(page[0]["revenue"], 30)
        self.assertEqual(self.call("GET", "/reports/tariffs?until=2025-02-02")[0]["rides"], 1)
        self.assertEqual(self.call("GET", "/reports/economics?until=2025-02-01")[0]["revenue"], 30)
        self.assertEqual(self.call("GET", "/reports/hours?since=2025-02-01&until=2025-03-01")[0]["hour"], 12)
        self.assertEqual(self.call("GET", "/reports/stations?station_id=2")[0]["id"], 2)
        self.call("GET", "/reports/monthly?since=2025-03-01&until=2025-03-01", status=422)
        self.call("GET", "/reports/routes?sort=bad", status=422)
        self.call("GET", "/reports/stations?since=2025-01-01", status=422)
        self.call("GET", "/reports/active?station_id=1", status=422)

    def test_crud(self):
        for entity, body, change in (
            ("customers", {"name": "Вера", "phone": "+79111111111"}, {"blocked": True}),
            ("stations", {"name": "Юг", "address": "Площадь"}, {"address": "Театр"}),
            ("tariffs", {"name": "День", "unlock_fee": 7, "per_minute": 1}, {"per_minute": 2}),
            ("models", {"name": "Ветер", "kind": "city"}, {"kind": "electric"}),
            ("bikes", {"code": "NEW-01", "station_id": 1, "model_id": 1}, {"code": "NEW-02"}),
        ):
            path = "/" + entity
            item = self.call("POST", path, body, 201)
            url = f"{path}/{item['id']}"
            self.assertEqual(self.call("GET", url)["id"], item["id"])
            body.pop("station_id", None)
            self.call("PUT", url, body | change)
            saved = self.call("GET", url)
            self.assertTrue(change.items() <= saved.items())
            self.call("DELETE", url)
            self.call("GET", url, status=404)
        rows = self.call("GET", "/bikes?q=TEST&order=desc&offset=1&limit=1")
        self.assertEqual(rows[0]["id"], 7)
        self.call("GET", "/customers?order=invalid", status=422)

    def test_rent_return_rollback(self):
        trip = self.rent(1, 2)["trip_id"]
        # Уже занят клиент. Ошибка уникальности возникает после UPDATE bikes.
        self.rent(1, 3, 409)
        self.assertEqual(self.call("GET", "/bikes/3")["station_id"], 1)
        self.assertFalse(self.call("GET", "/trips?bike_id=3"))
        url = f"/trips/{trip}/finish"
        self.call("POST", url, {"station_id": 9999}, 409)
        self.assertIsNone(self.call("GET", "/trips?bike_id=2")[0]["ended_at"])
        self.assertIsNone(query("SELECT amount FROM ride_details WHERE id=%s", (trip,))["amount"])
        self.assertEqual(self.call("POST", url, {"station_id": 2})["amount"], 12)
        self.assertEqual(self.call("GET", "/bikes/2")["station_id"], 2)
        self.call("POST", url, {"station_id": 2}, 409)

    def test_repair(self):
        body = {"bike_id": 4, "reason": "Прокол"}
        rid = self.call("POST", "/repairs", body, 201)["repair_id"]
        self.rent(2, 4, 409)
        self.call("POST", f"/repairs/{rid}/close", {"cost": 250})
        trip = self.rent(2, 4)["trip_id"]
        self.call("POST", "/repairs", body, 409)
        self.call("POST", f"/trips/{trip}/finish", {"station_id": 1})
        self.assertEqual(self.call("GET", "/repairs?bike_id=4")[0]["cost"], 250)

    def test_role(self):
        self.assertFalse(query("SELECT has_table_privilege('trips','INSERT') AS allowed")["allowed"])
        self.assertFalse(query("SELECT has_table_privilege('audit_log','DELETE') AS allowed")["allowed"])
        with closing(psycopg2.connect()) as conn, conn.cursor() as cur:
            with self.assertRaises(psycopg2.errors.NotNullViolation):
                cur.execute("INSERT INTO bikes(code,model_id) VALUES ('TEST-NULL',1)")
            conn.rollback()
            with self.assertRaises(psycopg2.errors.InsufficientPrivilege):
                cur.execute("UPDATE bikes SET station_id=NULL WHERE id=1")
            conn.rollback()
            with self.assertRaises(psycopg2.errors.InsufficientPrivilege):
                cur.execute("UPDATE customers SET id=DEFAULT WHERE id=1")

    def test_history_and_blocked_customer(self):
        rows = self.call("GET", "/trips?bike_id=1&since=2025-02-01T00:00:00Z&until=2025-03-01T00:00:00Z")
        self.assertEqual([r["id"] for r in rows], [2])
        self.call("GET", "/trips?since=2025-02-01T00:00:00Z&until=2025-01-01T00:00:00Z", status=422)
        body = {"name": "Иван", "phone": "+79112223344", "blocked": True}
        customer = self.call("POST", "/customers", body, 201)
        self.rent(customer["id"], 7, 409)
        self.assertEqual(self.call("GET", "/bikes/7")["status"], "available")

    def test_two_connections(self):
        # Небезопасный вариант только на учебной таблице в отдельной БД.
        with closing(psycopg2.connect()) as a, closing(psycopg2.connect()) as b:
            for conn in (a, b):
                with conn.cursor() as cur:
                    cur.execute("SELECT count(*) FROM demo_rentals WHERE bike_id=5")
                    self.assertEqual(cur.fetchone()[0], 0)
            for conn, customer in [(a, 3), (b, 4)]:
                with conn, conn.cursor() as cur:
                    cur.execute("INSERT INTO demo_rentals VALUES (5,%s)", (customer,))
        self.assertEqual(query("SELECT count(*) AS n FROM demo_rentals WHERE bike_id=5")["n"], 2)
        print("Без защиты: оба клиента увидели свободный велосипед, записано 2 выдачи.")

        for bike, commit in [(5, True), (6, False)]:
            first = psycopg2.connect()
            try:
                cur = first.cursor()
                cur.execute("SELECT start_trip(3,%s,1)", (bike,))
                with ThreadPoolExecutor(1) as pool:
                    second = pool.submit(self.rent, 4, bike, 409 if commit else 201)
                    try:
                        for _ in range(100):
                            waiting = query("""SELECT EXISTS (SELECT FROM pg_stat_activity
                                WHERE %s=ANY(pg_blocking_pids(pid))) AS waiting""",
                                            (first.get_backend_pid(),))["waiting"]
                            if waiting:
                                break
                            sleep(0.02)
                        self.assertTrue(waiting, "Второе соединение не ожидало блокировку")
                    finally:
                        first.commit() if commit else first.rollback()
                    second.result(timeout=5)
                rows = self.call("GET", f"/trips?bike_id={bike}")
                self.assertEqual([r["customer_id"] for r in rows], [3 if commit else 4])
                print("С защитой:", "COMMIT → HTTP 409" if commit else "ROLLBACK → HTTP 201",
                      "— осталась 1 выдача.")
                self.call("POST", f"/trips/{rows[0]['id']}/finish", {"station_id": 1})
            finally:
                first.close()
