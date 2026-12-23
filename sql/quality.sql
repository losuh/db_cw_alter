-- Метрики только для исторического сезона, вне зависимости от новых операций.
CREATE TEMP VIEW season AS SELECT * FROM ride_details
WHERE started_at >= '2025-04-01 00:00+03' AND started_at < '2025-10-01 00:00+03';
SELECT count(*) AS rides, count(DISTINCT customer_id) AS riders,
       count(DISTINCT bike_id) AS bikes, count(DISTINCT (origin,destination)) AS routes,
       min(minutes), max(minutes), count(DISTINCT amount) AS prices, sum(amount) AS revenue
FROM season;
SELECT extract(isodow FROM started_at)>=6 AS weekend,count(*),round(avg(minutes),1) AS minutes
FROM season GROUP BY 1 ORDER BY 1;
DO $$
BEGIN
    ASSERT NOT EXISTS (
        SELECT FROM bikes b WHERE (b.station_id IS NULL) <>
          EXISTS (SELECT FROM trips t WHERE t.bike_id=b.id AND t.ended_at IS NULL)
    ), 'Станция велосипеда не соответствует активной поездке';
    ASSERT NOT EXISTS (
        SELECT FROM repairs r JOIN trips t USING (bike_id)
        WHERE r.closed_at IS NULL AND t.ended_at IS NULL
    ), 'Велосипед одновременно в ремонте и аренде';
    ASSERT NOT EXISTS (
        SELECT FROM trips t LEFT JOIN payments p ON p.trip_id=t.id
        JOIN tariffs f ON f.id=t.tariff_id
        WHERE t.ended_at IS DISTINCT FROM p.paid_at
           OR p.amount IS DISTINCT FROM f.unlock_fee +
              f.per_minute * ceil(extract(epoch FROM t.ended_at-t.started_at)/60)
    ), 'Сумма или время платежа не соответствуют поездке';
    ASSERT (SELECT count(*)>=1000 AND count(DISTINCT tariff_id)=3
        AND count(DISTINCT customer_id)>=150 AND count(DISTINCT (origin,destination))>=35
        AND count(DISTINCT amount)>80 AND count(amount)=count(*) FROM season);
    ASSERT (SELECT avg(minutes) FILTER (WHERE extract(isodow FROM started_at)>=6)
        > 2*avg(minutes) FILTER (WHERE extract(isodow FROM started_at)<6) FROM season);
    ASSERT (SELECT count(*) FILTER (WHERE extract(month FROM started_at)=7)
        > 2*count(*) FILTER (WHERE extract(month FROM started_at)=4) FROM season);
    ASSERT NOT EXISTS (
        SELECT FROM (
            SELECT *,lag(ended_at) OVER w AS prev_end, lag(end_station_id) OVER w AS prev_station,
                   lag(ended_at) OVER (PARTITION BY customer_id ORDER BY started_at) AS prev_customer
            FROM season WINDOW w AS (PARTITION BY bike_id ORDER BY started_at)
        ) t WHERE prev_end>started_at OR prev_customer>started_at OR prev_station<>start_station_id
    );
END $$;
