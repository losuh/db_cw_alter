-- Версия 2. Старые клиенты сохраняют телефон и могут позже добавить почту.
ALTER TABLE customers ADD COLUMN IF NOT EXISTS email text UNIQUE
    CHECK (email ~ '^[^@[:space:]]+@[^@[:space:]]+[.][^@[:space:]]+$');

-- Версия 3. При создании велосипед обязан находиться на станции.
-- Позднее снять его со станции может только функция выдачи.
CREATE OR REPLACE FUNCTION require_initial_station() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    IF NEW.station_id IS NULL THEN
        RAISE EXCEPTION 'Для нового велосипеда нужна станция' USING ERRCODE = '23502';
    END IF;
    RETURN NEW;
END $$;

CREATE OR REPLACE TRIGGER bike_registration BEFORE INSERT ON bikes
FOR EACH ROW EXECUTE FUNCTION require_initial_station();
