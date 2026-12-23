# EXPLAIN (ANALYZE, BUFFERS) на 100000 поездках

Медиана пяти запусков после одного прогрева. Время выполнения без планирования.
Буферы local относятся к временной таблице. Числа взяты из корневого узла медианного плана.

| Опыт | План | Время, мс | Буферы |
|---|---|---:|---|
| До / История клиента | Seq Scan | 3.439 | local hit=935 |
| До / История велосипеда | Seq Scan | 3.567 | local hit=935 |
| До / Выезды со станции за сутки | Seq Scan | 3.697 | local hit=935 |
| До / Добавление 1000 строк | Insert | 1.382 | local hit=3541 dirtied=10 written=20 |
| После / История клиента | Index Scan | 0.030 | local hit=13 |
| После / История велосипеда | Index Scan | 0.021 | local hit=14 |
| После / Выезды со станции за сутки | Bitmap Heap Scan | 0.015 | local hit=4 |
| После / Добавление 1000 строк | Insert | 4.314 | local hit=12529 dirtied=10 written=10 |

## До / История клиента

```sql
SELECT * FROM trips WHERE customer_id=5 ORDER BY started_at DESC, id LIMIT 20;
```

```text
Limit  (cost=2217.20..2217.25 rows=20 width=44) (actual time=3.431..3.433 rows=20 loops=1)
  Buffers: local hit=935
  ->  Sort  (cost=2217.20..2220.22 rows=1210 width=44) (actual time=3.431..3.432 rows=20 loops=1)
        Sort Key: started_at DESC, id
        Sort Method: top-N heapsort  Memory: 27kB
        Buffers: local hit=935
        ->  Seq Scan on trips  (cost=0.00..2185.00 rows=1210 width=44) (actual time=0.012..3.352 rows=1200 loops=1)
              Filter: (customer_id = 5)
              Rows Removed by Filter: 98800
              Buffers: local hit=935
Planning Time: 0.022 ms
Execution Time: 3.439 ms
```

## До / История велосипеда

```sql
SELECT * FROM trips WHERE bike_id=15 ORDER BY started_at DESC, id LIMIT 20;
```

```text
Limit  (cost=2234.49..2234.54 rows=20 width=44) (actual time=3.559..3.560 rows=20 loops=1)
  Buffers: local hit=935
  ->  Sort  (cost=2234.49..2239.14 rows=1860 width=44) (actual time=3.559..3.559 rows=20 loops=1)
        Sort Key: started_at DESC, id
        Sort Method: top-N heapsort  Memory: 27kB
        Buffers: local hit=935
        ->  Seq Scan on trips  (cost=0.00..2185.00 rows=1860 width=44) (actual time=0.004..3.473 rows=1755 loops=1)
              Filter: (bike_id = 15)
              Rows Removed by Filter: 98245
              Buffers: local hit=935
Planning Time: 0.023 ms
Execution Time: 3.567 ms
```

## До / Выезды со станции за сутки

```sql
SELECT * FROM trips WHERE start_station_id=2 AND started_at>='2025-07-14 00:00+03' AND started_at<'2025-07-15 00:00+03' ORDER BY started_at DESC, id LIMIT 20;
```

```text
Limit  (cost=2685.08..2685.09 rows=6 width=44) (actual time=3.690..3.691 rows=5 loops=1)
  Buffers: local hit=935
  ->  Sort  (cost=2685.08..2685.09 rows=6 width=44) (actual time=3.690..3.690 rows=5 loops=1)
        Sort Key: started_at DESC, id
        Sort Method: quicksort  Memory: 25kB
        Buffers: local hit=935
        ->  Seq Scan on trips  (cost=0.00..2685.00 rows=6 width=44) (actual time=0.190..3.688 rows=5 loops=1)
              Filter: ((started_at >= '2025-07-14 00:00:00+03'::timestamp with time zone) AND (started_at < '2025-07-15 00:00:00+03'::timestamp with time zone) AND (start_station_id = 2))
              Rows Removed by Filter: 99995
              Buffers: local hit=935
Planning Time: 0.030 ms
Execution Time: 3.697 ms
```

## До / Добавление 1000 строк

```sql
INSERT INTO trips
SELECT id+100000,customer_id,bike_id,tariff_id,start_station_id,end_station_id,
       started_at+interval '1 year',ended_at+interval '1 year'
FROM trips WHERE id<=1000;
```

```text
Insert on trips  (cost=0.29..50.82 rows=0 width=0) (actual time=1.374..1.374 rows=0 loops=1)
  Buffers: local hit=3541 dirtied=10 written=20
  ->  Index Scan using trips_pkey on trips trips_1  (cost=0.29..50.82 rows=1021 width=44) (actual time=0.008..0.292 rows=1000 loops=1)
        Index Cond: (id <= 1000)
        Buffers: local hit=14
Planning Time: 0.027 ms
Execution Time: 1.382 ms
```

## После / История клиента

```sql
SELECT * FROM trips WHERE customer_id=5 ORDER BY started_at DESC, id LIMIT 20;
```

```text
Limit  (cost=2.95..54.21 rows=20 width=44) (actual time=0.018..0.021 rows=20 loops=1)
  Buffers: local hit=13
  ->  Incremental Sort  (cost=2.95..3104.01 rows=1210 width=44) (actual time=0.018..0.019 rows=20 loops=1)
        Sort Key: started_at DESC, id
        Presorted Key: started_at
        Full-sort Groups: 1  Sort Method: quicksort  Average Memory: 26kB  Peak Memory: 26kB
        Buffers: local hit=13
        ->  Index Scan using trips_customer_time on trips  (cost=0.42..3049.59 rows=1210 width=44) (actual time=0.009..0.013 rows=21 loops=1)
              Index Cond: (customer_id = 5)
              Buffers: local hit=13
Planning Time: 0.043 ms
Execution Time: 0.030 ms
```

## После / История велосипеда

```sql
SELECT * FROM trips WHERE bike_id=15 ORDER BY started_at DESC, id LIMIT 20;
```

```text
Limit  (cost=2.53..45.39 rows=20 width=44) (actual time=0.012..0.014 rows=20 loops=1)
  Buffers: local hit=14
  ->  Incremental Sort  (cost=2.53..3988.40 rows=1860 width=44) (actual time=0.012..0.013 rows=20 loops=1)
        Sort Key: started_at DESC, id
        Presorted Key: started_at
        Full-sort Groups: 1  Sort Method: quicksort  Average Memory: 26kB  Peak Memory: 26kB
        Buffers: local hit=14
        ->  Index Scan using trips_bike_time on trips  (cost=0.42..3904.77 rows=1860 width=44) (actual time=0.006..0.009 rows=21 loops=1)
              Index Cond: (bike_id = 15)
              Buffers: local hit=14
Planning Time: 0.029 ms
Execution Time: 0.021 ms
```

## После / Выезды со станции за сутки

```sql
SELECT * FROM trips WHERE start_station_id=2 AND started_at>='2025-07-14 00:00+03' AND started_at<'2025-07-15 00:00+03' ORDER BY started_at DESC, id LIMIT 20;
```

```text
Limit  (cost=27.28..27.29 rows=6 width=44) (actual time=0.007..0.007 rows=5 loops=1)
  Buffers: local hit=4
  ->  Sort  (cost=27.28..27.29 rows=6 width=44) (actual time=0.006..0.007 rows=5 loops=1)
        Sort Key: started_at DESC, id
        Sort Method: quicksort  Memory: 25kB
        Buffers: local hit=4
        ->  Bitmap Heap Scan on trips  (cost=4.49..27.20 rows=6 width=44) (actual time=0.004..0.005 rows=5 loops=1)
              Recheck Cond: ((start_station_id = 2) AND (started_at >= '2025-07-14 00:00:00+03'::timestamp with time zone) AND (started_at < '2025-07-15 00:00:00+03'::timestamp with time zone))
              Heap Blocks: exact=1
              Buffers: local hit=4
              ->  Bitmap Index Scan on trips_station_time  (cost=0.00..4.49 rows=6 width=0) (actual time=0.003..0.003 rows=5 loops=1)
                    Index Cond: ((start_station_id = 2) AND (started_at >= '2025-07-14 00:00:00+03'::timestamp with time zone) AND (started_at < '2025-07-15 00:00:00+03'::timestamp with time zone))
                    Buffers: local hit=3
Planning Time: 0.036 ms
Execution Time: 0.015 ms
```

## После / Добавление 1000 строк

```sql
INSERT INTO trips
SELECT id+100000,customer_id,bike_id,tariff_id,start_station_id,end_station_id,
       started_at+interval '1 year',ended_at+interval '1 year'
FROM trips WHERE id<=1000;
```

```text
Insert on trips  (cost=0.29..52.29 rows=0 width=0) (actual time=4.304..4.304 rows=0 loops=1)
  Buffers: local hit=12529 dirtied=10 written=10
  ->  Index Scan using trips_pkey on trips trips_1  (cost=0.29..52.29 rows=1040 width=44) (actual time=0.009..0.333 rows=1000 loops=1)
        Index Cond: (id <= 1000)
        Buffers: local hit=14
Planning Time: 0.029 ms
Execution Time: 4.314 ms
```
