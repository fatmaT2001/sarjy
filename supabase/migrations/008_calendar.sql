-- Times are stored in UTC; the user's timezone turns them into local times for the agent and the page.
alter table public.profiles add column if not exists timezone text not null default 'UTC';

create table public.events (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references public.profiles (id) on delete cascade,
  title text not null,
  starts_at timestamptz not null,
  ends_at timestamptz not null,
  all_day boolean not null default false,
  notes text not null default '',
  google_event_id text,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  check (ends_at >= starts_at)
);

create index events_user_starts_idx on public.events (user_id, starts_at);

create trigger events_set_updated_at
  before update on public.events
  for each row execute function public.set_updated_at();

alter table public.events enable row level security;

create policy "Users can read their own events"
  on public.events for select to authenticated
  using ((select auth.uid()) = user_id);

create policy "Users can create their own events"
  on public.events for insert to authenticated
  with check ((select auth.uid()) = user_id);

create policy "Users can update their own events"
  on public.events for update to authenticated
  using ((select auth.uid()) = user_id)
  with check ((select auth.uid()) = user_id);

create policy "Users can delete their own events"
  on public.events for delete to authenticated
  using ((select auth.uid()) = user_id);

grant select, insert, update, delete on table public.events to authenticated;
