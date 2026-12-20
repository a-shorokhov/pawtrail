-- Read-only. Replace NULL with the actual public launch time, e.g.
-- TIMESTAMPTZ '2026-12-21 12:00:00+03'. No rows means the start time is missing or in the future.
WITH period AS (
    SELECT NULL::timestamptz AS started, now() AS finished
), published AS (
    SELECT id FROM public.listings, period
    WHERE created_at >= started AND created_at < finished
), reports AS (
    SELECT listing_id, source_type FROM public.sightings, period
    WHERE created_at >= started AND created_at < finished
), direct AS (
    SELECT DISTINCT listing_id FROM reports
    WHERE source_type = 'direct_link' AND listing_id IN (SELECT id FROM published)
)
SELECT started, finished,
    (SELECT count(*) FROM published) AS listings_created,
    (SELECT count(*) FROM reports WHERE source_type = 'direct_link') AS direct_reports,
    (SELECT count(*) FROM direct) AS new_listings_with_reports,
    round(100.0 * (SELECT count(*) FROM direct)
          / NULLIF((SELECT count(*) FROM published), 0), 1) AS percent_with_reports,
    (SELECT count(*) FROM reports WHERE source_type = 'homepage_ai') AS photo_reports,
    (SELECT count(*) FROM public.events
     WHERE created_at >= started AND created_at < finished
       AND event_name = 'sighting_form_opened'
       AND payload_json::jsonb->>'source_type' = 'direct_link') AS card_opens
FROM period WHERE started < finished;
