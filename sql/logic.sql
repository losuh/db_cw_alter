-- Внешние операции выполняются с правами владельца и фиксированным путём поиска.
CREATE FUNCTION start_trip(p_customer int, p_bike int, p_tariff int)
RETURNS bigint LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, public, pg_temp AS $$
DECLARE
    station int;
    trip bigint;
BEGIN
    SELECT station_id INTO STRICT station FROM bikes WHERE id=p_bike FOR UPDATE;
    IF station IS NULL OR EXISTS (SELECT FROM repairs WHERE bike_id=p_bike AND closed_at IS NULL) THEN
        RAISE EXCEPTION 'Велосипед занят или в ремонте';
    END IF;
    PERFORM 1 FROM customers WHERE id=p_customer AND NOT blocked FOR UPDATE;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'Клиент заблокирован или не найден';
    END IF;
    PERFORM 1 FROM tariffs WHERE id=p_tariff FOR SHARE;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'Тариф не найден';
    END IF;
    UPDATE bikes SET station_id=NULL WHERE id=p_bike;
    INSERT INTO trips(customer_id,bike_id,tariff_id,start_station_id,started_at)
    VALUES(p_customer,p_bike,p_tariff,station,clock_timestamp()) RETURNING id INTO trip;
    RETURN trip;
END $$;

CREATE FUNCTION finish_trip(p_trip bigint, p_station int)
RETURNS bigint LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, public, pg_temp AS $$
DECLARE
    bike int;
BEGIN
    UPDATE trips SET ended_at=clock_timestamp(), end_station_id=p_station
    WHERE id=p_trip AND ended_at IS NULL RETURNING bike_id INTO bike;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'Поездка не найдена или уже завершена';
    END IF;
    UPDATE bikes SET station_id=p_station WHERE id=bike;
    RETURN (SELECT amount FROM payments WHERE trip_id=p_trip);
END $$;

-- Закрытие поездки и импорт завершённой истории используют один расчёт.
CREATE FUNCTION charge_trip() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    INSERT INTO payments(trip_id,amount,paid_at)
    SELECT NEW.id, unlock_fee + per_minute *
        ceil(extract(epoch FROM NEW.ended_at - NEW.started_at)/60)::bigint, NEW.ended_at
    FROM tariffs WHERE id=NEW.tariff_id;
    RETURN NEW;
END $$;
CREATE TRIGGER charge AFTER INSERT OR UPDATE OF ended_at ON trips
FOR EACH ROW WHEN (NEW.ended_at IS NOT NULL) EXECUTE FUNCTION charge_trip();

CREATE FUNCTION check_repair() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    PERFORM 1 FROM bikes WHERE id=NEW.bike_id AND station_id IS NOT NULL FOR UPDATE;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'Нельзя ремонтировать отсутствующий или выданный велосипед';
    END IF;
    NEW.opened_at := clock_timestamp();
    RETURN NEW;
END $$;
CREATE TRIGGER before_repair BEFORE INSERT ON repairs
FOR EACH ROW WHEN (NEW.closed_at IS NULL) EXECUTE FUNCTION check_repair();

CREATE FUNCTION open_repair(p_bike int, p_reason text)
RETURNS int LANGUAGE sql SECURITY DEFINER SET search_path = pg_catalog, public, pg_temp AS $$
    INSERT INTO repairs(bike_id,reason) VALUES(p_bike,p_reason) RETURNING id;
$$;
CREATE FUNCTION close_repair(p_id int, p_cost int)
RETURNS int LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, public, pg_temp AS $$
BEGIN
    UPDATE repairs SET closed_at=clock_timestamp(), cost=p_cost
    WHERE id=p_id AND closed_at IS NULL;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'Ремонт не найден или уже закрыт';
    END IF;
    RETURN p_id;
END $$;

CREATE FUNCTION protect_tariff() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF EXISTS (SELECT FROM trips WHERE tariff_id=OLD.id) THEN
        RAISE EXCEPTION 'Тариф уже использован. Создайте новый тариф';
    END IF;
    RETURN NEW;
END $$;
CREATE TRIGGER keep_prices BEFORE UPDATE ON tariffs
FOR EACH ROW EXECUTE FUNCTION protect_tariff();

CREATE FUNCTION audit_change() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    INSERT INTO audit_log(entity,operation,old_data,new_data)
    VALUES (TG_TABLE_NAME,TG_OP,to_jsonb(OLD),to_jsonb(NEW));
    RETURN NULL;
END $$;
CREATE TRIGGER audit_trips AFTER INSERT OR UPDATE OR DELETE ON trips
FOR EACH ROW EXECUTE FUNCTION audit_change();
CREATE TRIGGER audit_repairs AFTER INSERT OR UPDATE OR DELETE ON repairs
FOR EACH ROW EXECUTE FUNCTION audit_change();
