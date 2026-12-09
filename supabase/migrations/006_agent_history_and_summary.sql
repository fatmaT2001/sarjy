-- The agent's history keeps tool calls and results; the chat UI shows only user and assistant text.
alter table public.messages drop constraint if exists messages_role_check;
alter table public.messages add constraint messages_role_check check (role in ('user', 'assistant', 'tool'));
alter table public.messages add column if not exists payload jsonb;

-- Older messages are folded into the summary; the agent loads only the ones after summarized_until.
alter table public.conversations add column if not exists summary text not null default '';
alter table public.conversations add column if not exists summarized_until timestamptz;
