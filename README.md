![mcp-garmin-connect](https://raw.githubusercontent.com/kavakoss/mcp-garmin-connect/main/docs/assets/banner.svg)

[![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![PyPI](https://img.shields.io/pypi/v/mcp-garmin-connect)](https://pypi.org/project/mcp-garmin-connect/)
[![MCP](https://img.shields.io/badge/MCP-compatible-6D28D9)](https://modelcontextprotocol.io/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://github.com/kavakoss/mcp-garmin-connect/blob/main/LICENSE)
[![CI](https://github.com/kavakoss/mcp-garmin-connect/actions/workflows/ci.yml/badge.svg)](https://github.com/kavakoss/mcp-garmin-connect/actions/workflows/ci.yml)

This is a small program that runs on your computer and lets Claude, or another AI app that supports MCP, read your own Garmin Connect data: sleep, HRV, stress, activities, training load and more.

Once it is connected, you can ask things like:

- "How did I sleep this week, and is my HRV back to normal?"
- "My legs feel tired. Easy day or intervals?"
- "Go through my last long run lap by lap. Where did my heart rate drift?"
- "How has my monthly running distance changed since summer?"

## Try it without a Garmin account

![A terminal session in which an AI assistant checks Garmin recovery data through mcp-garmin-connect](https://raw.githubusercontent.com/kavakoss/mcp-garmin-connect/main/docs/assets/demo.gif)

Demo mode serves fictional sample data and needs no credentials. The recording above uses it. With [uv](https://docs.astral.sh/uv/getting-started/installation/) installed, this is the command to give your MCP client:

```bash
uvx mcp-garmin-connect serve --demo
```

## Install

The steps below use a Garmin Personal API key. You create it yourself at <https://connect.garmin.com/app/settings/personalApiToken>. Garmin shows it once, so copy it right away.

### Claude Desktop

On Windows and macOS:

1. Download `mcp-garmin-connect-<version>.mcpb` from the [latest release](https://github.com/kavakoss/mcp-garmin-connect/releases/latest) (0.5.0 or newer).
2. Double-click the file, or open **Settings > Extensions > Advanced settings > Install Extension** and select it.
3. Paste your Garmin Personal API key when asked. Claude Desktop stores it as a sensitive value.
4. Start a new chat and ask "How did I sleep this week?"

The extension uses the official Garmin API only, so it has no training status, training load, readiness, VO2 Max, race predictions or personal records. To get those, use the [manual setup](https://github.com/kavakoss/mcp-garmin-connect/blob/main/docs/clients/README.md#claude-desktop-manual-setup) with the `hybrid` or `unofficial` mode below.

### Claude Code

Install [uv](https://docs.astral.sh/uv/getting-started/installation/), then run this with your own key:

```bash
claude mcp add garmin --scope user -e GARMIN_PERSONAL_API_KEY=your-key-here -- uvx mcp-garmin-connect serve
```

Start a new session and run `/mcp` to see whether `garmin` is connected.

### Other clients

The [client guide](https://github.com/kavakoss/mcp-garmin-connect/blob/main/docs/clients/README.md) has steps for Codex, Gemini CLI, Cursor, VS Code, Zed, Continue, opencode and Hermes, for Claude Desktop on Windows with the server inside WSL, and for the HTTP transport.

The server is local. It works in desktop apps and terminal clients on the same computer, not in Claude on the web or on your phone, which can only use [remote servers](https://github.com/kavakoss/mcp-garmin-connect/blob/main/docs/clients/README.md#claude-on-the-web-or-phone).

## Choose a Garmin backend

| | `personal` | `unofficial` | `hybrid` |
|---|---|---|---|
| Sign-in | Personal API key | Garmin email and password | Both |
| Sleep, HRV, resting HR, stress, Body Battery, HR zones, activities, splits | Yes | Yes | Yes |
| Weight, SpO2, hydration, steps, fitness age, original `.FIT` files | Yes | No | Yes |
| Training status and load, readiness, VO2 Max, race predictions, cycling FTP, personal records | No | Yes | Yes |
| Stability | API documented by Garmin, with rate limits | Can break when Garmin changes its login | If one backend fails a request, shared data comes from the other |
| Pick it if | You want the simplest setup | You cannot create an API key | You want everything |

Set the mode with `GARMIN_AUTH_MODE`. The default, `auto`, uses `personal` when an API key is set and `unofficial` otherwise. In `hybrid` mode both backends run in one process, and `get_full_snapshot` labels each section with the backend that supplied it. Setup and routing: [Personal API and hybrid mode](https://github.com/kavakoss/mcp-garmin-connect/blob/main/docs/personal-api.md).

## Tools

There are 24 tools and 4 prompt templates (`recovery_check`, `weekly_training_review`, `activity_analysis`, `race_plan_context`). Tools marked P need the Personal API key; those marked U need the email and password sign-in.

| Tool | What it returns |
|---|---|
| **Daily health** | |
| `get_recovery` | Today's recovery: HRV, sleep, Body Battery and resting HR, plus readiness and training status (U) |
| `get_sleep` | Sleep per day: hours, score, bedtime, wake time and minutes in each stage |
| `get_resting_heart_rate` | Resting HR per day, with 7-day and 30-day averages |
| `get_hrv_history` | HRV per night, against a baseline for the period |
| `get_stress` | Stress per day: average, maximum and minutes at each level |
| `get_body_battery_range` | Body Battery per day: charged, drained, highest, lowest |
| `get_health_summary` | Recovery, sleep, resting HR and stress in one call |
| **Activities** | |
| `get_recent_activities` | Activity list by number of days or by start and end date |
| `get_activity_detail` | One activity, with training effect |
| `get_activity_splits` | Laps with pace, HR, cadence and elevation, plus HR drift |
| `download_activity_file` | Saves the original file (a ZIP with the `.FIT`) to your disk (P) |
| **Training and fitness** | |
| `get_running_summary` | Runs in a period: distance, average pace, longest and fastest |
| `get_monthly_running_stats` | Running totals per month |
| `get_recent_load` | Sessions, distance and time per sport |
| `get_training_load` | Garmin's acute and chronic training load (U) |
| `get_fitness` | VO2 Max, cycling FTP and race predictions (U) |
| `get_personal_records` | Personal records (U) |
| `get_zones` | Heart-rate zones and thresholds |
| **Body** | |
| `get_body_composition` | Weight, BMI, body fat, muscle and water (P) |
| `get_spo2` | Blood oxygen per day (P) |
| `get_hydration` | Logged fluid intake per day (P) |
| `get_steps_history` | Steps per day against your goal (P) |
| `get_fitness_age` | Fitness age and actual age (P) |
| **Everything** | |
| `get_full_snapshot` | Health, activities, load and fitness in one large answer |

What a tool can return also depends on your watch. Missing values are `null`, and an `errors` list names any Garmin endpoint that failed.

## How it compares

Two other Garmin servers are worth a look. This is based on their READMEs and source code in December 2026.

- [Taxuspt/garmin_mcp](https://github.com/Taxuspt/garmin_mcp) signs in with email and password and has many more tools (166). It is the better choice if you want to create and schedule workouts, edit activities, log food, analyse cycling power, or run in Docker.
- [indaco/garmin-personal-mcp](https://github.com/indaco/garmin-personal-mcp) uses the official API only and is read-only. It is the better choice if you want training dashboards, strength sets with reps and weight, or a remote server that you host yourself for Claude on the web and phone.

This server can use the official and the unofficial backend in one process, and its demo mode answers with sample data without any credentials. We found neither in the other two, although garmin-personal-mcp has an online demo of its dashboard.

## Privacy and safety

- As an MCP server it contacts only Garmin. What the tools return goes to your AI app, and from there to the provider of its model.
- It changes nothing in your Garmin account. The only tool that writes anything is `download_activity_file`, which saves a file to your disk.
- Sign-in tokens are cached in `~/.garminconnect`. Treat that folder, your API key and any `.env` file like passwords.
- The HTTP transport has **no authentication**. Keep it on `127.0.0.1` and never expose it to the internet as it is.

## Troubleshooting

- **The server does not start, or `uvx` is not found:** desktop apps often have a different `PATH` from your terminal. Use the [full path to `uvx`](https://github.com/kavakoss/mcp-garmin-connect/blob/main/docs/clients/README.md#if-the-server-does-not-start).
- **"Garmin rejected the Personal API key":** keys expire after 30 to 365 days. Create a new one, then replace it in your client's settings.
- **"Garmin authentication failed":** check the email and password, then run `uvx mcp-garmin-connect login` in a terminal. It asks for the MFA code if you use one.
- **"Garmin rate-limited the request":** wait a few minutes. If it keeps happening, lower the [concurrency settings](https://github.com/kavakoss/mcp-garmin-connect/blob/main/docs/configuration.md#cache-and-request-limits).
- **"personal api required", or a value is always `null`:** the active backend does not have that data. See the [table above](#choose-a-garmin-backend).
- **You are on an old version:** `uvx` keeps using the version it downloaded first. Run `uvx mcp-garmin-connect@latest tools` once, then restart your client.

## Documentation

- [Client setup](https://github.com/kavakoss/mcp-garmin-connect/blob/main/docs/clients/README.md): every client, Windows paths, WSL and HTTP
- [Personal API and hybrid mode](https://github.com/kavakoss/mcp-garmin-connect/blob/main/docs/personal-api.md): keys, routing, endpoints and rate limits
- [Configuration](https://github.com/kavakoss/mcp-garmin-connect/blob/main/docs/configuration.md): all environment variables
- [Field units](https://github.com/kavakoss/mcp-garmin-connect/blob/main/docs/field-units.md): the unit of each field, and how date windows work
- [Provider demo agents](https://github.com/kavakoss/mcp-garmin-connect/blob/main/docs/provider-agents.md): ask questions from the terminal through an LLM API
- [Development](https://github.com/kavakoss/mcp-garmin-connect/blob/main/docs/development.md): source setup, tests, caching and concurrency
- [Changelog](https://github.com/kavakoss/mcp-garmin-connect/blob/main/CHANGELOG.md)

## Disclaimer

This project is not affiliated with or endorsed by Garmin. The `unofficial` and `hybrid` modes use the community `garminconnect` package and Garmin Connect endpoints that are not a public API, so sign-in or data access can stop working without notice. Nothing here is medical advice.

## License and credits

[MIT License](https://github.com/kavakoss/mcp-garmin-connect/blob/main/LICENSE). Made by [kavakoss](https://github.com/kavakoss). Inspired by [Jack-Abyss/claude-garmin](https://github.com/Jack-Abyss/claude-garmin), with a clean-room implementation focused on LLM-agnostic MCP usage.
