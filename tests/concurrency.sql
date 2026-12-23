-- Только для временной тестовой базы. Рабочие ограничения не отключаются.
-- Обе сессии проверят свободный велосипед до первой записи.
CREATE TABLE demo_rentals (bike_id int, customer_id int);
GRANT SELECT, INSERT ON demo_rentals TO bike_api;

-- Опыт без защиты, порядок команд для двух сессий в test_two_connections:
-- A: BEGIN; SELECT count(*) FROM demo_rentals WHERE bike_id=5;  -- 0
-- B: BEGIN; SELECT count(*) FROM demo_rentals WHERE bike_id=5;  -- 0
-- A: INSERT INTO demo_rentals VALUES (5,3); COMMIT;
-- B: INSERT INTO demo_rentals VALUES (5,4); COMMIT;
-- A: SELECT count(*) FROM demo_rentals WHERE bike_id=5;         -- 2

-- Тот же ресурс с защитой. В рабочей функции есть блокировка строки bikes.
-- A: BEGIN; SELECT start_trip(3,5,1);
-- B: BEGIN; SELECT start_trip(4,5,1);                           -- ждёт A
-- A: COMMIT;                                                   -- B получает отказ
-- B: ROLLBACK;
-- A: SELECT count(*) FROM trips WHERE bike_id=5 AND ended_at IS NULL; -- 1
