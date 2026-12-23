CREATE INDEX trips_customer_time ON trips(customer_id, started_at DESC);
CREATE INDEX trips_bike_time ON trips(bike_id, started_at DESC);
CREATE INDEX trips_station_time ON trips(start_station_id, started_at);
