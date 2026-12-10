# Setting up Google Calendar and Google Tasks

This guide connects Sarjy to Google, so the events Sarjy plans are copied to the user's Google
Calendar and its tasks to Google Tasks. Follow the steps in order. Each step says where to click
and what to type.

**You need:**

- A Google Cloud project with an OAuth client of type **Web application**. The one Sarjy's Google
  sign-in already uses is fine.
- The app's public address. Here: `https://sarjy-voice-fatma.vercel.app`.
- Access to Vercel and the LiveKit CLI (`lk`).

---

## Part 1: Google Cloud Console

Open https://console.cloud.google.com and check the project name in the top bar. Every step below
happens in the project that holds the OAuth client.

### Step 1: Enable the Google Calendar API

1. Go to **APIs & Services**, then **Library**.
2. Search for `Google Calendar API` and open it.
3. Click **Enable**.


### Step 2: Enable the Google Tasks API

1. Back in **Library**, search for `Google Tasks API` and open it.
2. Click **Enable**.


### Step 3: Add the scopes

The scopes are the permissions Google asks the user for.

1. Go to **APIs & Services**, then **OAuth consent screen**. It opens the **Google Auth Platform**
   pages. Click **Data Access** in its left menu.
2. Click **Add or remove scopes**. A panel opens on the right.
3. In **Filter**, choose **Scope**, type `calendar.events`, and pick
   `https://www.googleapis.com/auth/calendar.events`.
   - Tick the row whose scope is `.../auth/calendar.events`.
   - **Not** plain `.../auth/calendar` (full access to the whole calendar), and **not**
     `calendar.events.readonly`.
4. Clear the filter, filter again for `tasks`, and tick `https://www.googleapis.com/auth/tasks`.
   If it isn't listed (the Tasks API from Step 2 may need a page refresh to show up), paste it
   into **Manually add scopes** below the table and click **Add to table**.
5. Click **Update** at the bottom of the panel.
6. Click **Save** at the bottom of the Data Access page. A "Data access changes saved" message
   appears.


### Step 4: Fill in the branding

Google needs this before the app can be published.

1. Go to **Google Auth Platform**, then **Branding**.
2. Fill in:

   | Field | Value |
   |---|---|
   | App name | `Sarjy` |
   | User support email | your email |
   | Application home page | `https://sarjy-voice-fatma.vercel.app` |
   | Application privacy policy link | `https://sarjy-voice-fatma.vercel.app/privacy` |
   | Authorized domains | add `sarjy-voice-fatma.vercel.app` (keep any already there) |
   | Developer contact information | your email |

3. **Leave the logo empty.** Uploading a logo makes Google require verification.
4. Click **Save**.

The privacy link must open before you save: the page is `frontend/app/privacy/page.tsx`, and it is
public (no sign-in needed).


### Step 5: Add the redirect addresses to the OAuth client

Google sends the user back to one of these after they agree. The live one must match
`GOOGLE_REDIRECT_URI` in Vercel (Part 2) exactly, character for character, or Google refuses with
"Error 400: invalid_request".

1. Go to **Google Auth Platform**, then **Clients**.
2. Click the client's **name** (the underlined link), for example **Sarjy Web**. Clicking the
   checkbox only selects it; don't press **Delete**.
3. Under **Authorized redirect URIs** (the lower section, not "Authorized JavaScript origins"),
   click **+ Add URI** and paste:
   ```
   https://sarjy-voice-fatma.vercel.app/api/google/callback
   ```
4. Click **+ Add URI** again and paste:
   ```
   http://localhost:8000/api/google/callback
   ```
5. Keep the Supabase address that is already there (`https://<project>.supabase.co/auth/v1/callback`):
   Google sign-in uses it.
6. Click **Save**. Google says changes can take from 5 minutes to a few hours.


### Step 6: Copy the client ID and secret

1. On the same client page, copy the **Client ID**. It ends in `.apps.googleusercontent.com`.
2. The **Client secret** is shown in full only when it is created. If you no longer have it, it
   is also in Supabase under **Authentication**, then **Providers**, then **Google**. Otherwise,
   click **Add secret** to make a new one.
3. A client secret starts with `GOCSPX-` and is 35 characters long.

Never paste the secret into a chat, an issue, or a committed file.

### Step 7: Publish the app

While the app is in **Testing**, only the emails listed as test users can connect.

1. Go to **Google Auth Platform**, then **Audience**.
2. Click **Publish app**, then **Confirm**.

Publishing does not make anything public: no one's data is shared, and nothing about the app
changes. It only lets Google accounts outside the test list connect their calendar.

Anyone can now connect, after Google's "Google hasn't verified this app" screen: they click
**Advanced**, then **Go to sarjy-voice-fatma.vercel.app (unsafe)**. Up to 100 users can connect
this way. Removing the screen needs Google's verification (owned and verified domains, a demo video,
and a review of days to weeks).

To keep the app in Testing instead, click **+ Add users** under **Test users** and add each
person's Gmail.


---

## Part 2: The keys

The same three values go to three places. Paste each value **once**, with no spaces before or after
it.

### Local backend: `backend/.env`

```
GOOGLE_CLIENT_ID=<client id>
GOOGLE_CLIENT_SECRET=<client secret>
```

Locally, `GOOGLE_REDIRECT_URI` is not needed: it defaults to
`http://localhost:8000/api/google/callback`.

### Vercel (the live API)

In the Vercel project, go to **Settings**, then **Environment Variables**, and add:

| Name | Value |
|---|---|
| `GOOGLE_CLIENT_ID` | the client id |
| `GOOGLE_CLIENT_SECRET` | the client secret |
| `GOOGLE_REDIRECT_URI` | `https://sarjy-voice-fatma.vercel.app/api/google/callback`, exactly the first address from Step 5 |
| `FRONTEND_URL` | `https://sarjy-voice-fatma.vercel.app` (no slash at the end) |

Then go to **Deployments**, open the **⋯** menu on the latest one, and click **Redeploy**. Vercel
reads new variables only in a new deployment.


### LiveKit (the voice worker)

During calls, the voice worker copies changes to Google too. From `backend/`:

```bash
lk agent update-secrets --secrets GOOGLE_CLIENT_ID=<client id> --secrets GOOGLE_CLIENT_SECRET=<client secret>
```

This restarts the worker with the new secrets.
