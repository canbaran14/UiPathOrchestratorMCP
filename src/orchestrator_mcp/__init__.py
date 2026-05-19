"""
UiPath Orchestrator MCP Server

A Model Context Protocol server that exposes UiPath Orchestrator functionality
to AI agents, enabling natural language control of RPA processes.
"""

__version__ = "1.0.1"
__author__ = "Trendyol RPA Team"

from .auth import TokenManager, get_token_manager, get_valid_token, AuthenticationError
from .client import OrchestratorClient
from .server import create_server

__all__ = [
    "OrchestratorClient",
    "create_server",
    "TokenManager",
    "get_token_manager",
    "get_valid_token",
    "AuthenticationError",
    "__version__",
]
