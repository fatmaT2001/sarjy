-- Holds a Google refresh token. RLS with no policies and no grants: only the backend reads it.
create table public.google_connections (
  user_id uuid primary key references public.profiles (id) on delete cascade,
  refresh_token text not null,
  calendar_id text not null default 'primary',
  connected_at timestamptz not null default now()
);

alter table public.google_connections enable row level security;
