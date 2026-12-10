-- Sarjy's tool calls and their answers behind each reply, so the next message knows what it did.
alter table public.messages add column if not exists steps jsonb not null default '[]'::jsonb;
