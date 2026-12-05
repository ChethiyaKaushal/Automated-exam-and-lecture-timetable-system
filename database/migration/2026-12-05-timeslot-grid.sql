-- Timeslot grid migration (PostgreSQL). Run ONCE by hand, BEFORE starting the new backend:
--   psql -d <database> -f database/migration/2026-12-05-timeslot-grid.sql
--
-- What it does (one transaction, all or nothing):
--   1. Creates the university-wide holiday table.
--   2. Keeps the old exam-period holidays: a weekday inside an EXAM period that has no slots today was
--      skipped as a holiday when the period was created, so it is saved as a MANUAL holiday.
--   3. Merges duplicate slots (same date + start time from overlapping periods) into the lowest id and
--      repoints event_slot, venue_availability and staff_availability to it.
--   4. Detaches timeslot from calendar_period: drops the old unique key and the NOT NULL on period_id,
--      adds the unique key (date, start_time). The period_id column itself is kept for now (unused);
--      drop it later with the last statement at the bottom once everything is checked.
--   5. Fills the 06:00-21:00 grid for the dates of every existing period (the backend's daily job
--      fills today .. today + 6 months by itself when it starts).
-- Existing timeslot ids do not change (except merged duplicates), so drafts and events keep working.

BEGIN;

-- 1. Holiday table (same as HolidayEntity).
CREATE TABLE IF NOT EXISTS holiday (
    holiday_id BIGSERIAL PRIMARY KEY,
    date       DATE        NOT NULL,
    name       VARCHAR(255),
    source     VARCHAR(16) NOT NULL,
    CONSTRAINT uk_holiday_date UNIQUE (date)
);

-- 2. Old exam-period holidays.
INSERT INTO holiday (date, name, source)
SELECT DISTINCT d::date, NULL, 'MANUAL'
FROM calendar_period p
CROSS JOIN LATERAL generate_series(p.starting_date, p.end_date, interval '1 day') AS d
WHERE upper(p.period_type) = 'EXAM'
  AND extract(isodow FROM d) BETWEEN 1 AND 5
  AND EXISTS (SELECT 1 FROM timeslot t WHERE t.period_id = p.period_id)
  AND NOT EXISTS (SELECT 1 FROM timeslot t WHERE t.period_id = p.period_id AND t.date = d::date)
ON CONFLICT (date) DO NOTHING;

-- 3. Merge duplicate slots.
CREATE TEMP TABLE slot_merge ON COMMIT DROP AS
SELECT t.timeslot_id AS old_id, k.keep_id
FROM timeslot t
JOIN (
    SELECT date, start_time, min(timeslot_id) AS keep_id
    FROM timeslot
    GROUP BY date, start_time
    HAVING count(*) > 1
) k ON k.date = t.date AND k.start_time = t.start_time
WHERE t.timeslot_id <> k.keep_id;

-- Rows that would clash with a row already on the kept slot are removed first.
DELETE FROM event_slot es USING slot_merge m
WHERE es.timeslot_id = m.old_id
  AND EXISTS (SELECT 1 FROM event_slot x WHERE x.event_id = es.event_id AND x.timeslot_id = m.keep_id);
UPDATE event_slot es SET timeslot_id = m.keep_id FROM slot_merge m WHERE es.timeslot_id = m.old_id;

DELETE FROM venue_availability va USING slot_merge m
WHERE va.timeslot_id = m.old_id
  AND EXISTS (SELECT 1 FROM venue_availability x WHERE x.venue_id = va.venue_id AND x.timeslot_id = m.keep_id);
UPDATE venue_availability va SET timeslot_id = m.keep_id FROM slot_merge m WHERE va.timeslot_id = m.old_id;

DELETE FROM staff_availability sa USING slot_merge m
WHERE sa.timeslot_id = m.old_id
  AND EXISTS (SELECT 1 FROM staff_availability x WHERE x.lecturer_id = sa.lecturer_id AND x.timeslot_id = m.keep_id);
UPDATE staff_availability sa SET timeslot_id = m.keep_id FROM slot_merge m WHERE sa.timeslot_id = m.old_id;

DELETE FROM timeslot t USING slot_merge m WHERE t.timeslot_id = m.old_id;

-- 4. Detach from calendar_period.
ALTER TABLE timeslot DROP CONSTRAINT IF EXISTS uk_timeslot_period_date_slot;
ALTER TABLE timeslot ALTER COLUMN period_id DROP NOT NULL;
DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'uk_timeslot_date_start') THEN
        ALTER TABLE timeslot ADD CONSTRAINT uk_timeslot_date_start UNIQUE (date, start_time);
    END IF;
END $$;

-- 5. 06:00-21:00 grid for the dates of every existing period.
INSERT INTO timeslot (date, start_time, end_time, timeslot)
SELECT d::date,
       time '06:00' + s * interval '30 minutes',
       time '06:00' + (s + 1) * interval '30 minutes',
       to_char(time '06:00' + s * interval '30 minutes', 'HH24:MI')
FROM (SELECT DISTINCT d
      FROM calendar_period p
      CROSS JOIN LATERAL generate_series(p.starting_date, p.end_date, interval '1 day') AS d
      WHERE p.starting_date IS NOT NULL AND p.end_date IS NOT NULL) days
CROSS JOIN generate_series(0, 29) AS s
ON CONFLICT (date, start_time) DO NOTHING;

COMMIT;

-- LATER, after checking everything works (separate, by hand):
-- ALTER TABLE timeslot DROP COLUMN period_id;
