begin;

create table public.listings (
    id integer generated always as identity primary key,
    public_slug text not null unique,
    owner_token text not null unique,
    species text not null check (species in ('cat', 'dog')),
    title text,
    description text not null check (btrim(description) <> ''),
    photo_path text not null check (photo_path ~ '^[0-9a-f]{32}\.jpg$'),
    photo_embedding jsonb check (jsonb_array_length(photo_embedding) = 384),
    area_lat double precision not null check (area_lat between -90 and 90),
    area_lng double precision not null check (area_lng between -180 and 180),
    search_radius_km double precision not null default 5.0 check (search_radius_km = 5),
    status text not null default 'active' check (status in ('active', 'closed')),
    created_at timestamptz not null default now()
);

create table public.sightings (
    id integer generated always as identity primary key,
    listing_id integer references public.listings,
    source_type text not null,
    species text not null check (species in ('cat', 'dog')),
    lat double precision not null check (lat between -90 and 90),
    lng double precision not null check (lng between -180 and 180),
    location_note text,
    seen_at timestamptz not null check (isfinite(seen_at) and seen_at <= now()),
    seen_at_approx boolean not null default false,
    photo_path text check (photo_path ~ '^[0-9a-f]{32}\.jpg$'),
    contact text,
    comment text,
    created_at timestamptz not null default now(),
    check ((source_type = 'direct_link' and listing_id is not null)
        or (source_type = 'homepage_ai' and listing_id is null and photo_path is not null))
);
create index sightings_listing_time on public.sightings (listing_id, seen_at desc);

-- Serialize direct reports with closing the search.
create function public.check_direct_sighting() returns trigger
language plpgsql set search_path = '' as $$
begin
    if not exists (select 1 from public.listings
                   where id = new.listing_id and species = new.species
                     and status = 'active' for share) then
        raise exception 'Listing unavailable' using errcode = '23514';
    end if;
    return new;
end;
$$;
create trigger direct_sighting before insert on public.sightings
    for each row when (new.source_type = 'direct_link')
    execute function public.check_direct_sighting();

create table public.match_suggestions (
    id integer generated always as identity primary key,
    sighting_id integer not null references public.sightings,
    listing_id integer not null references public.listings,
    similarity_score double precision not null,
    owner_verdict text not null default 'pending'
        check (owner_verdict in ('pending', 'possible', 'not_mine')),
    created_at timestamptz not null default now(),
    unique (listing_id, sighting_id)
);

create table public.events (
    id integer generated always as identity primary key,
    event_name text not null,
    payload_json text not null check (
        jsonb_typeof(payload_json::jsonb) = 'object'
        and not (payload_json::jsonb ?| array['contact', 'owner_token'])
    ),
    created_at timestamptz not null default now()
);

alter table public.listings enable row level security;
alter table public.sightings enable row level security;
alter table public.match_suggestions enable row level security;
alter table public.events enable row level security;
revoke all on public.listings, public.sightings, public.match_suggestions, public.events
    from public, anon, authenticated;
grant select, insert, update on public.listings, public.sightings, public.match_suggestions
    to service_role;
grant insert, select on public.events to service_role;

insert into storage.buckets (id, name, public) values ('photos', 'photos', false)
on conflict (id) do update set public = false;
create policy protect_pawtrail_photos on storage.objects as restrictive
    for all to anon, authenticated
    using (bucket_id <> 'photos') with check (bucket_id <> 'photos');

commit;
