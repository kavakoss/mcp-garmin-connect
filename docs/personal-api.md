# Personal API and hybrid mode

`mcp-garmin-connect` can read Garmin data in two ways: through Garmin's official
Personal API, or through the older email and password sign-in of the
`garminconnect` package. This page covers the official API and the hybrid mode
that uses both.

| | `personal` (official) | `unofficial` (email and password) |
|---|---|---|
| Sign-in | API key, exchanged for a 24-hour access token | Garmin login with cached tokens |
| Stability | Documented endpoints, with rate limits | Can break when Garmin changes its login |
| Sleep, HRV, resting HR, stress, Body Battery, HR zones, activities, splits | Yes | Yes |
| Weight, SpO2, hydration, steps, fitness age | Yes | Not offered by this server |
| Original activity file (`.FIT`), with `download_activity_file` | Yes | Not offered by this server |
| Training status, training load, training readiness | No | Yes |
| VO2 Max, race predictions, cycling FTP | No | Yes |
| Personal records | No | Yes |
| Writing to Garmin (workouts, courses) | No | Not offered by this server |

> Since October 2026 Garmin strips some fields it computes (VO2 Max, recovery
> time, performance condition) from files delivered through its API, so a `.FIT`
> fetched with `download_activity_file` is not byte-identical to a manual
> download from Garmin Connect.

## 1. Create a key

1. Log in to [Garmin Connect](https://connect.garmin.com) in a browser.
2. Open <https://connect.garmin.com/app/settings/personalApiToken>.
3. Select **Create Key**, accept the terms and choose an expiry (30, 90, 180 or 365 days).
4. Copy the key immediately: Garmin shows it **once**. Treat it like a password.

There is no application or approval step. You can revoke or replace a key on the
same page.

## 2. Configure

```env
GARMIN_AUTH_MODE=personal
GARMIN_PERSONAL_API_KEY=your-key-here
```

Set these in your [client's configuration](clients/README.md), or in the `.env`
file of a source checkout. Never commit the key. The key alone is enough: the
default mode, `auto`, uses the official API when a key is set.

`GARMIN_AUTH_MODE` choices:

- `auto` (default): use `personal` when a key is present, else `unofficial`.
- `personal`: official API only. Derived metrics come back empty with an
  explanatory `errors` entry.
- `unofficial`: ignore the key and use email and password.
- `hybrid`: run both (see below).

## Hybrid mode: both backends in one process

`GARMIN_AUTH_MODE=hybrid` needs both credential sets and routes every call to the
backend that actually owns that data:

| Reads | Backend |
|---|---|
| sleep, HRV, resting HR, stress, body battery | personal |
| activities, activity detail, splits, activity file (.FIT) | personal |
| weight/body composition, SpO2, hydration, steps, fitness age | personal |
| training status / load, training readiness | unofficial |
| VO2 Max, race predictions, cycling FTP, personal records | unofficial |

If the preferred backend fails for a read that both can answer, the call goes to
the other one. What happens when a sign-in fails:

- **Personal API unavailable at startup** (expired key, or a temporary failure):
  the server keeps running on email and password, and logs a warning. Tools that
  only the Personal API can answer report the reason. After a temporary failure the
  server signs in again by itself, first after 30 seconds and then at intervals of
  up to 15 minutes. It does not retry a rejected key: replace the key and restart.
- **Key rejected while the server is running:** the error is shown, not hidden by a
  fallback, so that you know to replace the key.
- **Email and password login fails at startup:** the server keeps running on the
  Personal API, and logs a warning. Training status and load, readiness, VO2 Max, race
  predictions, FTP and records report the reason. After a temporary failure the server
  tries again by itself, first after 5 minutes (30 after a rate limit) and then at
  intervals of up to an hour, because Garmin blocks frequent logins. It does not send a
  rejected password again: fix the login and restart.
- **Both fail at startup:** every tool reports the error, and the next call tries again.

```env
GARMIN_AUTH_MODE=hybrid
GARMIN_PERSONAL_API_KEY=your-key-here
GARMIN_EMAIL=you@example.com
GARMIN_PASSWORD=your-password
```

The answer shows where the data came from. `get_full_snapshot` adds to each
section a `data_source` (`personal`, `unofficial` or `personal+unofficial`), and to
mixed sections a `source_detail` with the backend of each endpoint. At the top level
it adds `auth_backend`, `section_sources`, and `hybrid_fallbacks`, which lists the
sections that used both backends. Data served from the cache keeps its label. The
other tools do not have these labels.

To use hybrid mode for one run without changing `.env`:

```bash
garmin-mcp serve --auth-mode hybrid
```

## 3. Verify

```bash
garmin-mcp personal-api --check          # token and one sample per core endpoint
garmin-mcp personal-api --refresh-token  # the same, with a new access token
garmin-mcp doctor --live                 # configuration and a live sign-in
```

With `uvx`, write `uvx mcp-garmin-connect` instead of `garmin-mcp`, and set the
variables in your terminal first.

`--check` prints one line per endpoint, so you see at once if your account lacks
some data. It is the best test of the key: in hybrid mode `doctor --live` can still
report success when only the email and password sign-in works.

To inspect a raw payload, for example when Garmin changes a schema:

```bash
garmin-mcp personal-api --probe /sleep-service/sleep/dailySleep --params date=2026-10-26
```

## 4. How auth works

```
POST https://personal.connectapi.garmin.com/personalapitoken-service/personal-api/personal-api-key/token
Authorization: ApiKey <your-key>
→ <JWT, valid 24 hours>      (plain text, not JSON)
```

- No refresh tokens: one hour before a token expires, the server asks for a new
  one.
- The bearer token is cached in `GARMIN_PERSONAL_TOKEN_CACHE`
  (default `~/.garminconnect/personal_api_token.json`, mode `0600`). The cache is
  keyed by a hash of the API key, so a new key never gets the token of an old one.
- A `401` on a data call forces one token refresh and retries once.
- Key expiry produces `PersonalApiAuthError` with a pointer back to the key page.

## 5. Tools and their backend

Only with the Personal API, so in `personal` and `hybrid` mode. In `unofficial`
mode they return `"error": "personal api required"`:

- `get_body_composition`: weight, BMI, body fat/muscle/water
- `get_spo2`: daily blood oxygen
- `get_hydration`: logged fluid intake
- `get_steps_history`: daily steps vs goal
- `get_fitness_age`: Garmin fitness age
- `download_activity_file`: original `.FIT` (in a ZIP) of one activity

Everything else works on both backends, except the derived metrics listed in the
table at the top: on the personal backend those fields come back `null` with an
`errors` entry naming the missing metric, instead of failing the whole call.

## 6. Endpoints used

| Tool(s) | Endpoint |
|---|---|
| sleep, recovery, health summary | `/sleep-service/sleep/dailySleepSummariesByDate?startDate=&endDate=`, single days: `/sleep-service/sleep/dailySleep?date=` |
| HRV, recovery | `/hrv-service/hrv/daily/{start}/{end}`, single days: `/hrv-service/hrv/{date}` |
| resting HR, average and maximum stress | `/usersummary-service/v2/dailysummaries?startDate=&endDate=` |
| stress durations | `/usersummary-service/stats/stress/daily/{start}/{end}` |
| body battery | `/wellness-service/wellness/bodyBattery/reports/daily` |
| activities | `/activitylist-service/activities/search/activities` |
| activity detail | `/activity-service/activity/{id}` |
| splits per km | `/activity-service/activity/{id}/details` (laps rebuilt from the sample stream, because Garmin's own splits endpoint answers 404 on this tier) |
| activity file | `/download-service/files/activity/{id}` |
| weight / body composition | `/weight-service/weight/range/{start}/{end}` |
| SpO2 | `/wellness-service/wellness/daily/spo2acclimation/{date}` |
| hydration | `/usersummary-service/stats/hydration/daily/{start}/{end}` |
| steps | `/usersummary-service/stats/steps/daily/{start}/{end}` |
| fitness age | `/fitnessage-service/fitnessage/v2/{date}` |
| HR zones | `/biometric-service/heartRateZones/v2` |
| profile | `/userprofile-service/userprofile/settings` |

Full reference: <https://developer.garmin.com/gc-developer-program/personal/swagger-docs/>.

## Rate limits and batching

The Personal API has strict rate limits: 12 parallel requests returned `429` with
`Retry-After: 14` (measured on 28 October 2026). The server therefore:

- caps its own concurrency (`GARMIN_PERSONAL_MAX_CONCURRENCY`, default 2);
- waits as long as `Retry-After` asks, up to 30 seconds, and retries twice before
  it reports an error;
- reads **one range per endpoint** instead of one call per day, cached in memory
  for `GARMIN_PERSONAL_BATCH_TTL_SECONDS` (default 900).

Garmin limits how many days one request may cover, and the limit differs per
endpoint. A longer range returns `400`, not a shorter result:

| Endpoint | Verified max |
|---|---|
| `/sleep-service/sleep/dailySleepSummariesByDate` | 31 days |
| `/usersummary-service/stats/stress/daily/{from}/{to}` | 28 days |
| `/usersummary-service/v2/dailysummaries` | 35 days |
| `/hrv-service/hrv/daily/{from}/{to}` | 35 days |

`GARMIN_PERSONAL_BATCH_DAYS` defaults to 28, which fits all four. The server never
asks for more than 28 days of stress or 30 days of the others, even with a higher
value. Days before the window cost one request each.

## Verified response shapes (2026-10-28)

Garmin's Swagger pages describe the fields but not the structure around them. These
are the differences that matter:

| Endpoint | What actually arrives |
|---|---|
| token exchange | **bare JWT string**, `content-type: text/plain` (not JSON) |
| `/usersummary-service/v2/dailysummaries` | `{"data": [{...}]}`; resting HR at `data[0].heartRate.restingValue`, stress at `data[0].stress.{avgLevel,maxLevel}` |
| `/usersummary-service/stats/stress/daily/{d}/{d}` | `[{"values": {...}}]`, durations only, no maximum |
| `/activity-service/activity/{id}/splits` | **404**; `splitSummaries` in the activity payload is a single whole-activity lap |
| `/activity-service/activity/{id}/details` | per-sample stream (`sumDistance`, `sumDuration`, `directHeartRate`, `directDoubleCadence`, `directElevation`); laps are rebuilt from it |
| `/weight-service/weight/range/...` | `dailyWeightSummaries` is empty unless you log weight in Garmin Connect |

Re-check any of these with:

```bash
garmin-mcp personal-api --probe /usersummary-service/v2/dailysummaries \
  --params startDate=2026-10-27,endDate=2026-10-27
```
