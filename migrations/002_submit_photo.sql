begin;

-- Keep the report and its suggestions atomic. Recheck status under the same
-- row lock used by direct reports so a concurrent close cannot slip through.
create or replace function public.submit_photo(report jsonb, candidates jsonb)
returns jsonb language plpgsql security invoker set search_path = '' as $$
declare
    observation public.sightings;
    matched integer[];
begin
    insert into public.sightings
        (source_type, species, lat, lng, seen_at, seen_at_approx,
         location_note, comment, contact, photo_path)
    values ('homepage_ai', report->>'species', (report->>'lat')::float8,
            (report->>'lng')::float8, (report->>'seen_at')::timestamptz,
            (report->>'seen_at_approx')::boolean, report->>'location_note',
            report->>'comment', report->>'contact', report->>'photo_path')
    returning * into observation;

    with active as (
        select l.id, c.score
        from jsonb_to_recordset(candidates) as c(id integer, score float8)
        join public.listings l on l.id = c.id
        where l.status = 'active' and l.species = observation.species
        order by c.score desc, l.id
        limit 3 for share of l
    ), inserted as (
        insert into public.match_suggestions (listing_id, sighting_id, similarity_score)
        select id, observation.id, score from active
        returning listing_id
    )
    select coalesce(array_agg(listing_id), '{}'::integer[]) into matched from inserted;

    return jsonb_build_object('sighting_id', observation.id, 'matched_listing_ids', matched);
end;
$$;

revoke all on function public.submit_photo(jsonb,jsonb) from public, anon, authenticated;
grant execute on function public.submit_photo(jsonb,jsonb) to service_role;
commit;
