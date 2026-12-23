GRANT SELECT ON customers, stations, models, bikes, tariffs, trips, repairs,
                fleet, ride_details, daily_sales TO bike_api;
REVOKE INSERT, UPDATE ON customers, stations, models, tariffs FROM bike_api;
GRANT DELETE ON customers, stations, models, tariffs TO bike_api;
GRANT INSERT(name,phone,blocked,email), UPDATE(name,phone,blocked,email) ON customers TO bike_api;
GRANT INSERT(name,address), UPDATE(name,address) ON stations TO bike_api;
GRANT INSERT(name,kind), UPDATE(name,kind) ON models TO bike_api;
GRANT INSERT(name,unlock_fee,per_minute), UPDATE(name,unlock_fee,per_minute) ON tariffs TO bike_api;
GRANT INSERT(code,model_id,station_id), UPDATE(code,model_id), DELETE ON bikes TO bike_api;
GRANT EXECUTE ON FUNCTION start_trip(int,int,int), finish_trip(bigint,int),
    open_repair(int,text), close_repair(int,int) TO bike_api;
