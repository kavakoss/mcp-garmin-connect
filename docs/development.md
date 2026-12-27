# Development

## Run from source

You need [uv](https://docs.astral.sh/uv/) and Python 3.11 or newer.

```bash
git clone https://github.com/kavakoss/mcp-garmin-connect
cd mcp-garmin-connect
uv sync
cp .env.example .env      # Windows PowerShell: Copy-Item .env.example .env
```

Put your credentials in `.env` ([Configuration](configuration.md)), or set `GARMIN_DEMO=1` to work with sample data. Then:

```bash
uv run garmin-mcp login                  # email and password only: one-time login, with MFA
uv run garmin-mcp personal-api --check   # official API only: token and a sample of each endpoint
uv run garmin-mcp doctor --live          # configuration and live sign-in
uv run garmin-mcp tools                  # all tools and prompts as JSON
uv run garmin-mcp serve                  # MCP server over stdio
uv run garmin-mcp serve --transport http --port 8765   # http://127.0.0.1:8765/mcp
```

`garmin-mcp` and `mcp-garmin-connect` are the same command. To use the checkout in a client, see [From a source checkout](clients/README.md#from-a-source-checkout).

## Demo mode

`serve --demo` or `GARMIN_DEMO=1` replaces the Garmin client with fixed, fictional data. No credentials are read and Garmin is not contacted, which makes it useful for tests, screenshots and trying a client. [demo/README.md](../demo/README.md) describes how the GIF in the main README is recorded.

## Test

```bash
uv run ruff check .
uv run pytest
```

The tests use mocked Garmin responses. CI runs them on Linux with Python 3.11, 3.12 and 3.13, and on Windows with Python 3.12.

The live tests use your real account and never run in CI:

```bash
GARMIN_LIVE_TEST=1 uv run pytest tests/live
```

```powershell
$env:GARMIN_LIVE_TEST = "1"
uv run pytest tests/live
```

## Adding a tool or a field

- Tools are registered in `TOOL_SPECS` in `src/mcp_garmin_connect/tools.py`. Update the tool table and the count in the main README.
- Each output field has a row in [Field units](field-units.md). Add one for a new field.
- Missing values stay `null`. Do not replace them with `0` or an estimate.

## Caching and concurrency

- **One cache per endpoint.** Sleep, stress, resting HR, HRV and activity responses are cached by day or page and shared by all tools, so `get_full_snapshot` does not fetch the same data twice. Entries live for `GARMIN_CACHE_TTL_SECONDS`.
- **One request per key.** If two tool calls need the same missing entry, one asks Garmin and the other waits for its result.
- **Failures.** A failed daily, activity-list or profile endpoint is removed from the cache and tried again on the next call. A few single lookups (activity detail, splits, race predictions, cycling FTP, personal records and fitness age) keep the empty result until the cache entry expires.
- **Limit on parallel requests.** Tool calls to Garmin share one semaphore (`GARMIN_MAX_CONCURRENCY`). The official API has a second, lower limit (`GARMIN_PERSONAL_MAX_CONCURRENCY`) and [fetches ranges in batches](personal-api.md#rate-limits-and-batching).
- **Visible partial failures.** When an optional endpoint fails, the tool still answers and adds an `errors` list with the source and the exception. Sign-in and rate-limit errors stop the call instead; in `get_full_snapshot` they stop only the section that needed the data.
