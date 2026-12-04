"""mcp-ship-check: pre-flight checker for MCP servers."""
from .model import Result, Report
from .checks import run_checks

__version__ = "0.1.0"
__all__ = ["Result", "Report", "run_checks", "__version__"]
