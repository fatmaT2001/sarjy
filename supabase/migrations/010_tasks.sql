-- A task is something to get done on a day: stored as one all-day event, with a done state.
alter table public.events
  add column kind text not null default 'event' check (kind in ('event', 'task')),
  add column done boolean not null default false,
  add constraint events_task_is_all_day check (kind = 'event' or all_day);
