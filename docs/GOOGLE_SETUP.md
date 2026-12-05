# Connect Gmail, Google Drive and YouTube (optional, free, ~10 minutes)

OCEAN talks to Google with **your own** free Google Cloud project, so your data never passes through anyone else's
app. You do this once.

## 1. Gemini API key (required for OCEAN itself)

1. Open **https://aistudio.google.com/apikey** and sign in.
2. **Create API key** → copy it.
3. Start OCEAN → Settings (⚙) → paste the key → **Save**. It is stored sealed with Windows DPAPI.

The free tier is enough for daily personal use. If you hit "quota exceeded", wait a minute (per-minute limit) or
until the next day, or enable billing on the key for higher limits.

## 2. Google Cloud project (only for Gmail / Drive / YouTube)

1. Open **https://console.cloud.google.com/** → project picker → **New project** → name it `OCEAN` → Create.
2. **APIs & Services → Library** → enable what you want:
   - **Gmail API** — read, send, reply, drafts
   - **Google Drive API** — upload, download, share
   - **YouTube Data API v3** — your channel, comments, uploads
   - **YouTube Analytics API** — watch time, views, subscribers gained
3. **APIs & Services → OAuth consent screen** (Google Auth Platform):
   - User type **External** → app name `OCEAN`, your email as support + developer contact → Save.
   - **Audience → Test users → Add users** → add **your own Google account(s)**.
4. **APIs & Services → Credentials → Create credentials → OAuth client ID**
   - Application type: **Desktop app** → name `OCEAN desktop` → Create → **Download JSON**.
5. Save that file as:

   ```
   %USERPROFILE%\.ocean\google_client_secret.json
   ```

## 3. Sign in

- **Gmail + Drive:** say *"connect my Google account"* (or *"Google connect karo"*). A browser tab opens → choose your
  account → **Allow**. You'll see "OCEAN is connected".
- **YouTube:** say *"YouTube connect karo"*. Pick the Google account **and the channel** → **Allow**.

> While the consent screen is in **Testing** mode Google expires the sign-in after **7 days**. OCEAN will tell you
> "login expired" — just say *connect* again. To avoid this, publish the consent screen (Audience → Publish app);
> for personal use Google does not require verification, you will only see an "unverified app" notice.

## 4. More than one YouTube channel

Create `%USERPROFILE%\.ocean\youtube_channels.json` (copy [youtube_channels.example.json](youtube_channels.example.json)):

```json
{
  "main":   {"name": "My main channel", "token": "main.json",   "analytics": "main.json",
             "aliases": ["mera channel", "my channel", "main"]},
  "gaming": {"name": "My gaming channel", "token": "gaming.json", "analytics": "gaming.json",
             "aliases": ["gaming", "game wala"]}
}
```

Restart OCEAN, then say *"gaming channel connect karo"* once for each channel. Now *"gaming channel ke views
batao"* works. Tokens are saved in `%USERPROFILE%\.ocean\youtube\`.

## What OCEAN asks Google for

| Feature | Scopes |
|---|---|
| Gmail | `gmail.modify`, `gmail.send` |
| Drive | `drive` |
| YouTube | `youtube`, `youtube.upload`, `youtube.force-ssl`, `yt-analytics.readonly` |

You can remove access any time at **https://myaccount.google.com/permissions**.
