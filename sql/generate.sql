-- История фиксирована. Только текущие незавершённые операции получают время запуска.
SELECT setseed(0.42);
INSERT INTO stations(name,address) VALUES
 ('Сокол','Ленинградский проспект, 80'), ('Аэропорт','ул. Черняховского, 2'),
 ('Динамо','Театральная аллея, 1'), ('Парк','ул. Крымский Вал, 9'),
 ('Набережная','Фрунзенская набережная, 16'), ('Университет','ул. Лобачевского, 10'),
 ('Деловой центр','Пресненская набережная, 8'), ('Новая станция','ул. Лесная, 3');
INSERT INTO models(name,kind) VALUES
 ('Stels Pilot','city'),('Eltreco XT','electric'),('Forward Apache','mountain');
INSERT INTO tariffs(name,unlock_fee,per_minute) VALUES
 ('Базовый',30,4),('Длительный',90,2),('Без старта',0,7);
INSERT INTO customers(name,phone)
SELECT (ARRAY['Иван','Юрий','Антон','Олег','Павел','Марк','Илья','Максим','Андрей','Лев',
              'Вера','Анна','Мария','Ирина','Василиса','Полина','Кира','Ольга','Елена','Лидия'])[i%20+1]
    || ' ' || (ARRAY['Попов','Лебедев','Иванов','Шаров','Петров','Морозов','Гусев','Орлов','Соколов','Белов'])[i/20+1]
    || CASE WHEN i%20>=10 THEN 'а' ELSE '' END,
    '+7900'||lpad((i+1)::text,7,'0')
FROM generate_series(0,199) i;
INSERT INTO bikes(code,model_id,station_id)
SELECT 'V-'||lpad(i::text,3,'0'), (i-1)%3+1, (i-1)%6+1 FROM generate_series(1,60) i;

-- На день выбираем уникальные пары клиент/велосипед. Обратная поездка необязательна.
-- Доход и длительность зависят от сезона, цели поездки и времени суток.
WITH days AS (
    SELECT d, date '2025-04-01'+d AS day FROM generate_series(0,182) d
), pairs AS MATERIALIZED (
    SELECT day, b.id AS bike, b.station_id AS home,
           CASE WHEN b.id<=20 THEN 1+(d+b.id-1)%30
                ELSE 31+(d*17+b.id-21)%150 END AS rider,
           extract(isodow FROM day)>=6 AS weekend,
           random() AS demand, random() AS route, random() AS plan,
           random()<0.72 AS round_trip, random()<0.20 AS off_peak
    FROM days CROSS JOIN bikes b WHERE b.id<=56 ORDER BY day,b.id
), outings AS (
    SELECT *,
        CASE WHEN weekend THEN CASE WHEN route<0.6 THEN 4 ELSE 5 END
             WHEN route<0.65 THEN 7 ELSE 1+floor(6*random())::int END AS destination,
        CASE WHEN plan<0.18 THEN 3 WHEN plan<0.35 OR weekend AND plan<0.85 THEN 2 ELSE 1 END AS tariff
    FROM pairs
    WHERE demand < CASE extract(month FROM day)
        WHEN 4 THEN 0.18 WHEN 5 THEN 0.32 WHEN 6 THEN 0.51
        WHEN 7 THEN 0.67 WHEN 8 THEN 0.55 ELSE 0.27 END
), legs AS MATERIALIZED (
    SELECT rider,bike,tariff,
        home,
        CASE WHEN outbound THEN destination ELSE home END AS target,
        day + make_time(CASE WHEN off_peak THEN CASE WHEN outbound THEN 9 ELSE 18 END
                             WHEN weekend THEN CASE WHEN outbound THEN 11 ELSE 15 END
                             WHEN outbound THEN 7 ELSE 17 END,0,0)
             + floor(random()*CASE WHEN off_peak THEN 300 ELSE 105 END)*interval '1 minute' AS departure,
        (CASE WHEN weekend THEN 28+floor(random()*66)
              WHEN outbound THEN 6+floor(random()*19) ELSE 9+floor(random()*29) END)
             * interval '1 minute' AS duration
    FROM outings CROSS JOIN (VALUES(true),(false)) leg(outbound)
    WHERE outbound OR round_trip
)
INSERT INTO trips(customer_id,bike_id,tariff_id,start_station_id,end_station_id,started_at,ended_at)
SELECT rider,bike,tariff,lag(target,1,home) OVER (PARTITION BY bike ORDER BY departure),
       target,departure,departure+duration
FROM legs ORDER BY departure,bike;

UPDATE bikes b SET station_id=last_stop.end_station_id
FROM (SELECT DISTINCT ON (bike_id) bike_id,end_station_id
      FROM trips ORDER BY bike_id,started_at DESC) last_stop
WHERE b.id=last_stop.bike_id;

INSERT INTO repairs(bike_id,reason,opened_at,closed_at,cost)
SELECT i, (ARRAY['Цепь','Замена камеры','Настройка тормозов'])[i%3+1],
       date '2025-10-01'+i, date '2025-10-02'+i, 200+i%7*150
FROM generate_series(1,35) i;
UPDATE customers SET blocked=true WHERE id IN (190,191);
SELECT open_repair(57,'Сломана педаль'), open_repair(58,'Прокол колеса');
SELECT start_trip(181,59,1), start_trip(182,60,2);
