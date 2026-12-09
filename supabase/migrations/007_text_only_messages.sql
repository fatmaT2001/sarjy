-- Messages hold only what the user and Sarjy said; tool calls stay inside each agent run.
-- The summary columns from 006 stay.
delete from public.messages where role = 'tool';
alter table public.messages drop column if exists payload;
alter table public.messages drop constraint if exists messages_role_check;
alter table public.messages add constraint messages_role_check check (role in ('user', 'assistant'));
