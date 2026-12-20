begin;

alter table public.listings add column lost_at timestamptz
    check (isfinite(lost_at) and lost_at <= now());
alter table public.sightings
    add column allow_future boolean not null default false,
    add column photo_embedding jsonb,
    add constraint future_photos check (
        (not allow_future and photo_embedding is null) or
        (allow_future and source_type = 'homepage_ai' and photo_embedding is not null
         and jsonb_typeof(photo_embedding) = 'array' and jsonb_array_length(photo_embedding) = 384)
    );
create index recent_photos on public.sightings(species, seen_at)
    where allow_future and source_type = 'homepage_ai';
create index suggestion_recipients on public.match_suggestions(sighting_id);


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
         location_note, comment, contact, photo_path, allow_future, photo_embedding)
    values ('homepage_ai', report->>'species', (report->>'lat')::float8,
            (report->>'lng')::float8, (report->>'seen_at')::timestamptz,
            (report->>'seen_at_approx')::boolean, report->>'location_note',
            report->>'comment', report->>'contact', report->>'photo_path',
            coalesce((report->>'allow_future')::boolean,false),
            nullif(report->'photo_embedding','null'::jsonb))
    returning * into observation;

    with active as (
        select l.id, c.score
        from jsonb_to_recordset(candidates) as c(id integer, score float8)
        join public.listings l on l.id = c.id
        where l.status = 'active' and l.species = observation.species
          and (l.lost_at is null or l.lost_at <= observation.seen_at)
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
-- Serialize competing listings on the observation, including the total recipient cap.
create function public.suggest_recent(target integer, observation integer, score float8)
returns boolean language plpgsql security invoker set search_path = '' as $$
declare
    s public.sightings;
    l public.listings;
begin
    select * into s from public.sightings where id = observation and allow_future
        and source_type = 'homepage_ai' and seen_at >= now() - interval '168 hours'
        for update;
    if not found then return false; end if;
    select * into l from public.listings where id = target and status = 'active'
        and species = s.species and lost_at <= s.seen_at for share;
    if not found then return false; end if;
    if (sin(radians(l.area_lat-s.lat)/2)^2 +
        cos(radians(l.area_lat))*cos(radians(s.lat))*sin(radians(l.area_lng-s.lng)/2)^2)
        > sin(5.0/12742)^2 then return false; end if;
    if (select count(*) from public.match_suggestions where sighting_id = s.id) >= 3
        then return false; end if;
    insert into public.match_suggestions(listing_id, sighting_id, similarity_score)
        values(l.id, s.id, score) on conflict (listing_id,sighting_id) do nothing;
    return found;
end;
$$;
revoke all on function public.suggest_recent(integer,integer,float8) from public, anon, authenticated;
grant execute on function public.suggest_recent(integer,integer,float8) to service_role;
notify pgrst, 'reload schema';
commit;
