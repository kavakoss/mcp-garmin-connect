# Configuration

All settings are environment variables. Set them in your client's configuration (see [Client setup](clients/README.md)), in your shell, or in a `.env` file when you run from source.

## Where a `.env` file is read from

The server looks for `.env` in the folder of its own source code and in the folders above it, not in the folder you start it from.

- **From a source checkout:** put `.env` in the root of the checkout. Start from [`.env.example`](../.env.example).
- **With `uvx`:** a `.env` file in your current folder is not read. Use real environment variables, or the `env` block of your client.

A variable that is already set in the environment wins over the same variable in `.env`.

## Backend and sign-in

| Variable | Default | Purpose |
|---|---|---|
| `GARMIN_AUTH_MODE` | `auto` | `auto`, `personal` (official API), `unofficial` (email and password) or `hybrid` (both). `auto` means `personal` when an API key is set, otherwise `unofficial`. `serve --auth-mode` overrides it for one run |
| `GARMIN_PERSONAL_API_KEY` | not set | Key for the official API, from [Garmin Connect settings](https://connect.garmin.com/app/settings/personalApiToken) |
| `GARMIN_EMAIL` | not set | Garmin Connect email, for `unofficial` and `hybrid` |
| `GARMIN_PASSWORD` | not set | Garmin Connect password, for `unofficial` and `hybrid` |
| `GARMIN_TOKEN_STORE` | `~/.garminconnect` | Folder for the login tokens of the email and password sign-in |
| `GARMIN_DEMO` | not set | `1`, `true`, `yes` or `on` serves fictional sample data, like `serve --demo` |

## Official API

| Variable | Default | Purpose |
|---|---|---|
| `GARMIN_PERSONAL_TOKEN_CACHE` | `~/.garminconnect/personal_api_token.json` | File for the 24-hour access token, created with mode `0600` |
| `GARMIN_PERSONAL_BASE_URL` | `https://personal.connectapi.garmin.com` | API host |
| `GARMIN_PERSONAL_TIMEOUT_SECONDS` | `20` | Timeout for each request |
| `GARMIN_PERSONAL_MAX_CONCURRENCY` | `2` | Requests to the official API at the same time |
| `GARMIN_PERSONAL_BATCH_DAYS` | `28` | Days fetched in one request for sleep, HRV, resting HR and stress. Stress is capped at 28 and the others at 30, so a higher value has no effect. Older days cost one request each |
| `GARMIN_PERSONAL_BATCH_TTL_SECONDS` | `900` | How long those batches stay in memory |

The reasons for these limits are in [Rate limits and batching](personal-api.md#rate-limits-and-batching).

## Cache and request limits

| Variable | Default | Purpose |
|---|---|---|
| `GARMIN_CACHE_TTL_SECONDS` | `120` | How long an endpoint response is reused. `0` turns reuse off |
| `GARMIN_MAX_CONCURRENCY` | `6` | Garmin requests at the same time, over both backends |

If Garmin rate-limits you, lower `GARMIN_MAX_CONCURRENCY` to `3` for the email and password sign-in, or `GARMIN_PERSONAL_MAX_CONCURRENCY` to `1` for the official API.

## Tool limits

These are the highest values a tool accepts. They are read once, when the server starts.

| Variable | Default | Applies to |
|---|---|---|
| `GARMIN_MAX_DAYS_HEALTH` | `30` | `days` in all daily health and body tools: sleep, resting HR, stress, HRV history, Body Battery, health summary, body composition, SpO2, hydration and steps |
| `GARMIN_MAX_DAYS_ACTIVITIES` | `365` | `days` in activity, load and running tools, and the windows of `get_full_snapshot` |
| `GARMIN_MAX_ACTIVITY_LIMIT` | `200` | Activities returned by one call |

Lookback windows never go beyond 365 days, even with a higher value. For older activities, see [Activity windows](field-units.md#activity-windows).

## Provider demo agents

Only the `garmin-mcp ask` command uses these. See [Provider demo agents](provider-agents.md).

| Provider | Key | Model (default) | Base URL (default) |
|---|---|---|---|
| DeepSeek | `DEEPSEEK_API_KEY` | `DEEPSEEK_MODEL` (`deepseek-v4-pro`) | `DEEPSEEK_BASE_URL` (`https://api.deepseek.com`) |
| OpenAI | `OPENAI_API_KEY` | `OPENAI_MODEL` (`gpt-5`) | `OPENAI_BASE_URL` (`https://api.openai.com/v1`) |
| Claude | `ANTHROPIC_API_KEY` | `ANTHROPIC_MODEL` (`claude-sonnet-5`) | `ANTHROPIC_BASE_URL` (`https://api.anthropic.com`) |
| OpenRouter | `OPENROUTER_API_KEY` | `OPENROUTER_MODEL` (`google/gemini-3-flash-preview`) | `OPENROUTER_BASE_URL` (`https://openrouter.ai/api/v1`) |
| Gemini | `GEMINI_API_KEY` | `GEMINI_MODEL` (`gemini-3.6-flash`) | `GEMINI_BASE_URL` (`https://generativelanguage.googleapis.com/v1beta`) |

## Check your configuration

```bash
garmin-mcp doctor           # what is set, without contacting Garmin
garmin-mcp doctor --live    # also signs in to Garmin
```

With `uvx`, write `uvx mcp-garmin-connect doctor`. The command sees the variables of your terminal, not those in your client's configuration.
