# Client setup

How to connect `mcp-garmin-connect` to Claude Desktop, Claude Code and other MCP clients.

| You use | Go to |
|---|---|
| Claude Desktop | [The extension](#claude-desktop-extension), or the [manual setup](#claude-desktop-manual-setup) for training status, VO2 Max and race predictions |
| Claude Desktop on Windows, with your tools in WSL | [Server inside WSL](#claude-desktop-on-windows-server-inside-wsl) |
| Claude Code | [Claude Code](#claude-code) |
| Codex, Gemini CLI, Cursor, VS Code, Zed, Continue, opencode, Hermes | [Other clients](#other-clients) |
| A client that only takes a URL | [HTTP transport](#http-transport) |
| Claude in a browser or on your phone | [Not supported, and why](#claude-on-the-web-or-phone) |

What was tested: the server command in this guide was run over stdio with the MCP Python SDK, in demo mode, directly and through `wsl.exe`. The settings for each client follow that client's own documentation as of December 2026; they were not run in every client.

## Before you start

For everything except the Claude Desktop extension, install [uv](https://docs.astral.sh/uv/) first. It downloads the server, and Python if you need it.

| System | Install uv |
|---|---|
| Windows | `winget install --id=astral-sh.uv -e` |
| macOS | `brew install uv` |
| Linux, macOS | `curl -LsSf https://astral.sh/uv/install.sh \| sh` |

Then run this once in a terminal. It downloads the server, so that the first start in your client is fast, and prints the list of tools:

```bash
uvx mcp-garmin-connect tools
```

### Credentials

Pick a [backend](../../README.md#choose-a-garmin-backend) and set these variables in your client's configuration:

| Mode | Variables |
|---|---|
| Official API (simplest) | `GARMIN_PERSONAL_API_KEY` |
| Email and password | `GARMIN_EMAIL`, `GARMIN_PASSWORD` |
| Both | `GARMIN_AUTH_MODE=hybrid` and all three above |

Create the API key at <https://connect.garmin.com/app/settings/personalApiToken>. Garmin shows it once.

Email and password also need a one-time login in a terminal, because an MCP client cannot ask you for an MFA code.

macOS, Linux and WSL:

```bash
export GARMIN_EMAIL=you@example.com
read -rs GARMIN_PASSWORD && export GARMIN_PASSWORD   # type the password, then Enter
uvx mcp-garmin-connect login
```

Windows PowerShell:

```powershell
$env:GARMIN_EMAIL = "you@example.com"
$env:GARMIN_PASSWORD = Read-Host "Garmin password"
uvx mcp-garmin-connect login
```

The login tokens are saved in `~/.garminconnect` (`C:\Users\you\.garminconnect` on Windows). The server still needs the email and password at every start, so keep both in the client configuration.

Most client configuration files store these values as plain text. Do not commit or share a file that has your key or password in it.

## Claude Desktop: extension

The extension is for Windows and macOS. On Linux, use the [manual setup](#claude-desktop-manual-setup).

1. Create a Garmin Personal API key (link above).
2. Download `mcp-garmin-connect-<version>.mcpb` from the [releases page](https://github.com/kavakoss/mcp-garmin-connect/releases), version 0.5.0 or newer.
3. Install it in one of these ways:
   - Double-click the file.
   - Drag it into the Claude Desktop window.
   - Open **Settings > Extensions > Advanced settings > Install Extension** and select the file. In some versions the page is under **Settings > Desktop app**, with a **Manage** button next to **Extensions**.
4. Paste the API key when Claude Desktop asks for it. It is the only setting, and Claude Desktop stores it as a sensitive value.
5. Start a new chat and ask "How did I sleep this week?"

If something does not work:

- **Claude does not see the Garmin tools:** open the extension's settings and check that it is switched on. Some versions leave it off after the installation, even with the key filled in.
- **You replaced an expired key:** quit Claude Desktop completely and start it again.
- **The first start is slow:** Claude Desktop downloads Python and the dependencies once. That can take a minute.
- **The installation fails on Windows on ARM:** some versions could not download uv there. Run `winget install --id=astral-sh.uv -e`, restart Claude Desktop and try again.
- **There is no Extensions entry in the settings:** your organization may have turned extensions off.

The extension always uses the official API (`GARMIN_AUTH_MODE=personal`). It has no training status, training load, readiness, VO2 Max, race predictions, cycling FTP or personal records. If you need those, use the manual setup instead of the extension, not next to it, so that Claude does not see every tool twice.

When you ask Claude to save an activity file, the extension puts it in your Downloads folder unless you name a full path. With the manual setup, always name a full path, for example `C:\Users\you\Documents\run.zip`. Otherwise the file goes to the folder that the server was started in.

## Claude Desktop: manual setup

1. Install uv and prepare your credentials as described in [Before you start](#before-you-start).
2. In Claude Desktop, open **Settings > Developer > Edit Config**. This opens `claude_desktop_config.json`:

   | System | Usual location |
   |---|---|
   | Windows | `%APPDATA%\Claude\claude_desktop_config.json` |
   | Windows, packaged app | `%LOCALAPPDATA%\Packages\Claude_...\LocalCache\Roaming\Claude\claude_desktop_config.json` |
   | macOS | `~/Library/Application Support/Claude/claude_desktop_config.json` |
   | Linux | `~/.config/Claude/claude_desktop_config.json` |

   Prefer the **Edit Config** button to opening the path by hand: it opens the file that your version really reads.
3. Add the `garmin` entry. If the file already has an `mcpServers` block, add only the `garmin` part to it.

   ```json
   {
     "mcpServers": {
       "garmin": {
         "command": "uvx",
         "args": ["mcp-garmin-connect", "serve"],
         "env": {
           "GARMIN_AUTH_MODE": "hybrid",
           "GARMIN_PERSONAL_API_KEY": "your-key-here",
           "GARMIN_EMAIL": "you@example.com",
           "GARMIN_PASSWORD": "your-password"
         }
       }
     }
   }
   ```

   For the official API only, keep just `GARMIN_PERSONAL_API_KEY`. For email and password only, keep just `GARMIN_EMAIL` and `GARMIN_PASSWORD`.
4. Quit Claude Desktop completely, including the icon in the system tray or menu bar, and start it again.

### If the server does not start

Desktop apps often do not have the same `PATH` as your terminal, so `uvx` may not be found. Find its full path and use that as `command`:

| System | Find it | Typical result |
|---|---|---|
| Windows (PowerShell) | `(Get-Command uvx).Source` | `C:\Users\you\.local\bin\uvx.exe` |
| macOS, Linux | `which uvx` | `/Users/you/.local/bin/uvx` |

In JSON, write each Windows backslash twice:

```json
"command": "C:\\Users\\you\\.local\\bin\\uvx.exe"
```

For anything else, look at the logs. The file for this server is `mcp-server-garmin.log`, in `%APPDATA%\Claude\logs` on Windows, `~/Library/Logs/Claude` on macOS and `~/.config/Claude/logs` on Linux.

## Claude Desktop on Windows, server inside WSL

Use this if uv, your credentials or a source checkout already live in WSL. If they do not, run the server on Windows: it is simpler.

> Partly tested: a Windows process started the server through `wsl.exe` with a variable passed by `WSLENV`, and it answered tool calls over stdio. It has not been tested from Claude Desktop itself.

1. In WSL, find the full path with `which uvx`, for example `/home/you/.local/bin/uvx`. The full path is needed because `wsl.exe` does not start a login shell.
2. In PowerShell, list your distribution names with `wsl.exe -l -q`.
3. Add this to `claude_desktop_config.json`, with your own distribution name and path:

   ```json
   {
     "mcpServers": {
       "garmin": {
         "command": "wsl.exe",
         "args": ["-d", "Ubuntu", "--", "/home/you/.local/bin/uvx", "mcp-garmin-connect", "serve"],
         "env": {
           "GARMIN_PERSONAL_API_KEY": "your-key-here",
           "WSLENV": "GARMIN_PERSONAL_API_KEY"
         }
       }
     }
   }
   ```

`WSLENV` is required. Windows does not pass environment variables into WSL unless they are listed there, separated by colons. For hybrid mode:

```json
"WSLENV": "GARMIN_AUTH_MODE:GARMIN_PERSONAL_API_KEY:GARMIN_EMAIL:GARMIN_PASSWORD"
```

With a source checkout in WSL you can leave out `env` and keep the credentials in the checkout's `.env` file:

```json
"args": ["-d", "Ubuntu", "--", "/home/you/.local/bin/uv", "--directory", "/home/you/mcp-garmin-connect", "run", "garmin-mcp", "serve"]
```

The login for email and password must also be done inside WSL, because the tokens are saved in the WSL home folder.

## Claude Code

```bash
claude mcp add garmin --scope user -e GARMIN_PERSONAL_API_KEY=your-key-here -- uvx mcp-garmin-connect serve
```

`--scope user` makes the server available in all your projects. Without it, only the current project has it. Everything after `--` is the command that starts the server.

Hybrid mode:

```bash
claude mcp add garmin --scope user \
  -e GARMIN_AUTH_MODE=hybrid \
  -e GARMIN_PERSONAL_API_KEY=your-key-here \
  -e GARMIN_EMAIL=you@example.com \
  -e GARMIN_PASSWORD=your-password \
  -- uvx mcp-garmin-connect serve
```

Demo data, no credentials:

```bash
claude mcp add garmin-demo -- uvx mcp-garmin-connect serve --demo
```

Check it with `claude mcp list`, or with `/mcp` inside a session. Remove it with `claude mcp remove garmin`. Secrets typed on the command line can stay in your shell history.

## Other clients

All of these run the same command, `uvx mcp-garmin-connect serve`. The examples use the official API key. For another mode, change the variables as described in [Credentials](#credentials).

### Any client with an `mcpServers` block

```json
{
  "mcpServers": {
    "garmin": {
      "command": "uvx",
      "args": ["mcp-garmin-connect", "serve"],
      "env": { "GARMIN_PERSONAL_API_KEY": "your-key-here" }
    }
  }
}
```

### Cursor

Put the block above in `~/.cursor/mcp.json` for all projects, or in `.cursor/mcp.json` for one project.

### VS Code (Copilot)

Put the block above in `~/.copilot/mcp-config.json` for all workspaces, and add `"type": "stdio"` and `"tools": ["*"]` to the `garmin` entry.

### Codex CLI

```bash
codex mcp add garmin --env GARMIN_PERSONAL_API_KEY=your-key-here -- uvx mcp-garmin-connect serve
```

Codex waits 10 seconds for a server to start. If the first start takes longer, set `startup_timeout_sec = 60` under `[mcp_servers.garmin]` in `~/.codex/config.toml`.

### Gemini CLI

```bash
gemini mcp add -s user -e GARMIN_PERSONAL_API_KEY=your-key-here garmin uvx mcp-garmin-connect serve
```

### Zed

Add this to your Zed settings, or use **Settings > AI > MCP Servers > Add Server**:

```json
{
  "context_servers": {
    "garmin": {
      "command": "uvx",
      "args": ["mcp-garmin-connect", "serve"],
      "env": { "GARMIN_PERSONAL_API_KEY": "your-key-here" }
    }
  }
}
```

### Continue

Create `.continue/mcpServers/garmin.yaml` in your workspace. Continue uses MCP servers only in agent mode.

```yaml
name: Garmin
version: 0.0.1
schema: v1
mcpServers:
  - name: garmin
    command: uvx
    args:
      - mcp-garmin-connect
      - serve
    env:
      GARMIN_PERSONAL_API_KEY: ${{ secrets.GARMIN_PERSONAL_API_KEY }}
```

### opencode

```bash
opencode mcp add garmin --global --env GARMIN_PERSONAL_API_KEY=your-key-here -- uvx mcp-garmin-connect serve
```

Or in `opencode.json`:

```json
{
  "$schema": "https://opencode.ai/config.json",
  "mcp": {
    "servers": {
      "garmin": {
        "type": "local",
        "command": ["uvx", "mcp-garmin-connect", "serve"],
        "environment": { "GARMIN_PERSONAL_API_KEY": "your-key-here" }
      }
    }
  }
}
```

This is the opencode 2 format. In opencode 1 the `garmin` entry goes directly under `mcp`, without `servers`.

### Hermes

In `~/.hermes/config.yaml`:

```yaml
mcp_servers:
  garmin:
    command: "uvx"
    args: ["mcp-garmin-connect", "serve"]
    env:
      GARMIN_PERSONAL_API_KEY: "your-key-here"
```

### From a source checkout

Replace the command in any of the examples. The credentials can then stay in the `.env` file of the checkout, and the `env` block is optional.

```json
{
  "command": "uv",
  "args": ["--directory", "/path/to/mcp-garmin-connect", "run", "garmin-mcp", "serve"]
}
```

On Windows, write the path as `C:\\path\\to\\mcp-garmin-connect`.

## HTTP transport

Use this for clients, scripts or local web apps that connect to a URL. Prefer stdio when your client supports it, because stdio opens no network port.

Set your credentials in the terminal, then start the server and leave it running:

```bash
uvx mcp-garmin-connect serve --transport http
```

It listens on `http://127.0.0.1:8765/mcp`. Change this with `--host` and `--port`. In Claude Code, for example:

```bash
claude mcp add --transport http garmin http://127.0.0.1:8765/mcp
```

**There is no authentication.** Anyone who can reach the port can read your Garmin data. Keep the server on `127.0.0.1`. Do not bind it to `0.0.0.0`, forward the port, or put it behind a public tunnel as it is. The server may reject requests that use another host name, but that is not a login and does not protect it.

## Claude on the web or phone

It does not work there. Claude on the web and in the mobile apps can only use remote MCP servers. Claude connects to those from Anthropic's infrastructure, so they must be reachable from the public internet. This server runs on your computer and has no authentication, so it must not be made public.

Use Claude Desktop or Claude Code on the computer that runs the server. If you need web or phone access, [indaco/garmin-personal-mcp](https://github.com/indaco/garmin-personal-mcp) has a remote server with its own login that you can host yourself, in preview as of December 2026.

## Clients without MCP support

See [Provider demo agents](../provider-agents.md) for a command that asks an LLM provider directly from the terminal.
