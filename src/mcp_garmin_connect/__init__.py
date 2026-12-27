"""Garmin Connect MCP server package."""

from importlib.metadata import PackageNotFoundError, version

__all__ = ["__version__"]

try:
    __version__ = version("mcp-garmin-connect")
except PackageNotFoundError:  # running from source without an installed package
    __version__ = "unknown"
