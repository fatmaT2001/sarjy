-- Users created before the profile trigger existed have no profile row.
insert into public.profiles (id, display_name)
select id, coalesce(raw_user_meta_data ->> 'name', raw_user_meta_data ->> 'full_name')
from auth.users
where id not in (select id from public.profiles);
