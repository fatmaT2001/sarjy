# Setting up Supabase

Supabase gives Sarjy its sign-in (Google, and email and password) and its Postgres database.
Follow the steps in order. Each step says where to click and what to type.

**You need:**

- A Supabase account: https://supabase.com/dashboard
- The app's public address. Here: `https://sarjy-voice-fatma.vercel.app`.
- A Google Cloud project with an OAuth client of type **Web application**, for Google sign-in.
- Access to Vercel and the LiveKit CLI (`lk`).

---

## Part 1: The project

### Step 1: Create the project

1. In the Supabase dashboard, click **New project**.
2. Fill in:

   | Field | Value |
   |---|---|
   | Name | `sarjy` |
   | Database password | a strong password; save it, it goes into `DATABASE_URL` later |
   | Region | **Central EU (Frankfurt)**, next to the Vercel region `fra1` |

3. Click **Create new project** and wait until it is ready.

### Step 2: Create the tables

1. Open **SQL Editor**, then **New query**.
2. Paste the contents of each file in `supabase/migrations/` and click **Run**, one file at a time,
   **in order**:

   | File | What it does |
   |---|---|
   | `001_initial_schema.sql` | Profiles, conversations and messages; a profile for every new user |
   | `002_row_level_security.sql` | Each user reaches only their own rows |
   | `003_authenticated_api_grants.sql` | Lets signed-in users use those tables |
   | `004_drop_langgraph_thread_id.sql` | Removes an unused column |
   | `005_backfill_profiles.sql` | Profiles for users created before the trigger |
   | `006_agent_history_and_summary.sql` | The running summary of long conversations |
   | `007_text_only_messages.sql` | Messages hold only what was said |
   | `008_calendar.sql` | The calendar's `events` table and each user's timezone |
   | `009_google_connections.sql` | Google tokens, readable only by the backend |
   | `010_tasks.sql` | Tasks next to events |

3. Open **Table Editor** and check that `profiles`, `conversations`, `messages`, `events` and
   `google_connections` are listed.

---

## Part 2: Sign-in

### Step 3: Turn on email sign-in

1. Go to **Authentication**, then **Sign In / Providers**.
2. Check that **Email** is enabled.

### Step 4: Turn on Google sign-in

1. In **Authentication**, then **Sign In / Providers**, open **Google**.
2. Copy the **Callback URL (for OAuth)** shown there. It looks like
   `https://<project-ref>.supabase.co/auth/v1/callback`.
3. In the Google Cloud Console, go to **Google Auth Platform**, then **Clients**, and click the
   OAuth client's **name**.
4. Under **Authorized JavaScript origins**, add:
   ```
   http://localhost:3000
   ```
   ```
   https://sarjy-voice-fatma.vercel.app
   ```
5. Under **Authorized redirect URIs**, add the Supabase callback URL from point 2. Click **Save**.
6. On the same client page, copy the **Client ID** and **Client secret**.
7. Back in Supabase's **Google** provider, turn it on, paste the **Client ID** and
   **Client secret**, and click **Save**.

The Google client's **Authorized redirect URIs** now hold the Supabase callback for sign-in. The
Google Calendar callback (`/api/google/callback`) is added to the same list in
[`GOOGLE_SETUP.md`](GOOGLE_SETUP.md).

### Step 5: Set the app's addresses

Supabase sends users back only to addresses on this list.

1. Go to **Authentication**, then **URL Configuration**.
2. **Site URL:**
   ```
   https://sarjy-voice-fatma.vercel.app
   ```
3. Under **Redirect URLs**, click **Add URL** and add both:
   ```
   https://sarjy-voice-fatma.vercel.app/auth/callback
   ```
   ```
   http://localhost:3000/auth/callback
   ```
4. Click **Save**.

### Step 6: Check the token signing key

The backend checks each user's token itself, with Supabase's public keys, and expects the
**ES256** algorithm.

1. Go to **Project Settings**, then **JWT Keys**.
2. Check that the **current key** is an **ECC (P-256)** key. If it is a legacy shared secret
   (HS256), create a new ECC (P-256) key and rotate to it.

---

## Part 3: The keys

### Step 7: Copy the values

| Value | Where |
|---|---|
| Project URL | **Project Settings**, then **Data API** (`https://<project-ref>.supabase.co`) |
| Publishable (anon) key | **Project Settings**, then **API Keys** |
| Database URL | **Connect** button at the top of the dashboard, then **Transaction pooler** (port `6543`). Replace `[YOUR-PASSWORD]` with the password from Step 1 |

Use the **transaction pooler** address: the API runs on Vercel's serverless functions, and the code
is set up for it (no client-side pool, no cached prepared statements).

Never use the **service role** (secret) key in Sarjy, and never paste it into a chat or a committed
file. Sarjy needs only the publishable key and the database URL.

### Step 8: Put them in place

Paste each value **once**, with no spaces before or after it.

**Frontend, `frontend/.env.local`:**
```
NEXT_PUBLIC_SUPABASE_URL=<project url>
NEXT_PUBLIC_SUPABASE_ANON_KEY=<publishable key>
NEXT_PUBLIC_API_URL=http://localhost:8000
```

**Backend, `backend/.env`:**
```
DATABASE_URL=<transaction pooler url>
SUPABASE_URL=<project url>
SUPABASE_ANON_KEY=<publishable key>
```

**Vercel:** in **Settings**, then **Environment Variables**, add:

| Name | Value |
|---|---|
| `NEXT_PUBLIC_SUPABASE_URL` | the project URL |
| `NEXT_PUBLIC_SUPABASE_ANON_KEY` | the publishable key |
| `DATABASE_URL` | the transaction pooler URL |
| `SUPABASE_URL` | the project URL |
| `SUPABASE_ANON_KEY` | the publishable key |

Do not add `NEXT_PUBLIC_API_URL` on Vercel: there the API is on the same domain. Then go to
**Deployments**, open the **⋯** menu on the latest one, and click **Redeploy**.

**LiveKit (the voice worker),** from `backend/`:
```bash
lk agent update-secrets --secrets DATABASE_URL=<transaction pooler url> --secrets SUPABASE_URL=<project url> --secrets SUPABASE_ANON_KEY=<publishable key>
```
