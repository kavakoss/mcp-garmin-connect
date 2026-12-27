"""Start the MCP server for the Claude Desktop extension (see manifest.json).

This is a plain script rather than the ``garmin-mcp`` command because hosts may run
``server.entry_point`` directly, and because Windows Smart App Control can block the
unsigned .exe that uv generates for console commands.
"""

from __future__ import annotations

import os
from pathlib import Path

from mcp_garmin_connect.server import run_server


def main() -> None:
    # The host starts us inside the extension folder, which is hidden and replaced on
    # update. download_activity_file saves relative to the working directory, so use a
    # folder the user can find.
    home = Path.home()
    downloads = home / "Downloads"
    os.chdir(downloads if downloads.is_dir() else home)
    run_server(transport="stdio")


if __name__ == "__main__":
    main()
