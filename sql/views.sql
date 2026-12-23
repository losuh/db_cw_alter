CREATE VIEW fleet AS
SELECT b.*, m.name AS model, m.kind, s.name AS station,
       CASE WHEN b.station_id IS NULL THEN 'rented'
            WHEN r.id IS NOT NULL THEN 'repair' ELSE 'available' END AS status
FROM bikes b JOIN models m ON m.id=b.model_id
LEFT JOIN stations s ON s.id=b.station_id
LEFT JOIN repairs r ON r.bike_id=b.id AND r.closed_at IS NULL;

CREATE VIEW ride_details AS
SELECT t.*, c.name AS customer, b.code, f.name AS tariff, s.name AS origin,
       e.name AS destination, p.amount,
       ceil(extract(epoch FROM t.ended_at-t.started_at)/60)::int AS minutes
FROM trips t JOIN customers c ON t.customer_id=c.id
JOIN bikes b ON t.bike_id=b.id JOIN tariffs f ON t.tariff_id=f.id
JOIN stations s ON t.start_station_id=s.id
LEFT JOIN stations e ON t.end_station_id=e.id
LEFT JOIN payments p ON p.trip_id=t.id;

CREATE MATERIALIZED VIEW daily_sales AS
SELECT (paid_at AT TIME ZONE 'Europe/Moscow')::date AS day,
       count(*) AS rides, sum(amount) AS revenue
FROM payments GROUP BY 1;
CREATE UNIQUE INDEX daily_sales_day ON daily_sales(day);
