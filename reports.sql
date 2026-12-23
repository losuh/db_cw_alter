-- stations
SELECT s.id, s.name, count(f.id) FILTER (WHERE f.status='available') AS available,
       count(f.id) FILTER (WHERE f.status='repair') AS repairing
FROM stations s LEFT JOIN fleet f ON f.station_id=s.id
WHERE (%(station_id)s IS NULL OR s.id=%(station_id)s)
GROUP BY s.id ORDER BY available DESC, s.id;

-- active
SELECT id, customer, code, origin, started_at,
       floor(extract(epoch FROM now()-started_at)/60) AS elapsed_minutes
FROM ride_details WHERE ended_at IS NULL
  AND started_at >= %(since)s::date AND started_at < %(until)s::date
ORDER BY started_at, id;

-- inactive
SELECT c.id, c.name, c.phone FROM customers c
WHERE NOT c.blocked AND NOT EXISTS (
    SELECT FROM trips t WHERE t.customer_id=c.id
      AND t.started_at >= %(since)s::date AND t.started_at < %(until)s::date
)
ORDER BY c.id;

-- routes
WITH counts AS (
    SELECT start_station_id, end_station_id, count(*) AS rides,
           round(avg(minutes),1) AS avg_minutes
    FROM ride_details WHERE ended_at IS NOT NULL AND start_station_id<>end_station_id
      AND started_at >= %(since)s::date AND started_at < %(until)s::date
    GROUP BY start_station_id,end_station_id HAVING count(*)>=3
), ranked AS (
    SELECT *, rank() OVER (PARTITION BY start_station_id ORDER BY rides DESC) AS place
    FROM counts
)
SELECT s.name AS origin, e.name AS destination, rides, avg_minutes, place
FROM ranked JOIN stations s ON s.id=start_station_id JOIN stations e ON e.id=end_station_id
WHERE place<=2 ORDER BY s.id,place,e.id;

-- monthly
WITH months AS (
    SELECT date_trunc('month',day::timestamp)::date AS month,
           sum(rides) AS rides, sum(revenue) AS revenue
    FROM daily_sales WHERE day >= %(since)s::date AND day < %(until)s::date
    GROUP BY 1
), dynamics AS (
    SELECT *, lag(revenue) OVER (ORDER BY month) AS previous,
           sum(revenue) OVER (ORDER BY month) AS cumulative
    FROM months
)
SELECT month, rides, revenue, round(revenue/rides,2) AS avg_check,
       round(100*(revenue-previous)/nullif(previous,0),1) AS change_pct, cumulative
FROM dynamics ORDER BY month;

-- tariffs
SELECT tariff, count(*) AS rides, round(avg(minutes),1) AS avg_minutes,
       round(avg(amount),2) AS avg_check, sum(amount) AS revenue
FROM ride_details WHERE ended_at >= %(since)s::date AND ended_at < %(until)s::date
GROUP BY tariff ORDER BY revenue DESC, tariff;

-- hours
SELECT extract(isodow FROM started_at AT TIME ZONE 'Europe/Moscow')>=6 AS weekend,
       extract(hour FROM started_at AT TIME ZONE 'Europe/Moscow')::int AS hour,
       count(*) AS rides, round(avg(minutes),1) AS avg_minutes
FROM ride_details WHERE ended_at IS NOT NULL
  AND started_at >= %(since)s::date AND started_at < %(until)s::date
GROUP BY 1,2 ORDER BY weekend,rides DESC,hour;

-- economics
WITH income AS (
    SELECT bike_id, sum(amount) AS revenue FROM ride_details
    WHERE ended_at >= %(since)s::date AND ended_at < %(until)s::date GROUP BY bike_id
), costs AS (
    SELECT bike_id, sum(cost) AS repairs FROM repairs
    WHERE closed_at >= %(since)s::date AND closed_at < %(until)s::date GROUP BY bike_id
)
SELECT b.id,b.code,coalesce(i.revenue,0) AS revenue,coalesce(c.repairs,0) AS repair_cost,
       coalesce(i.revenue,0)-coalesce(c.repairs,0) AS after_repairs
FROM bikes b LEFT JOIN income i ON b.id=i.bike_id LEFT JOIN costs c ON b.id=c.bike_id
ORDER BY after_repairs DESC,b.id;
