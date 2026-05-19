"""
UiPath Orchestrator MCP Server

Model Context Protocol server exposing Orchestrator functionality to AI agents.
Designed for RPA developers to manage and monitor their automation processes.
"""

import asyncio
import json
import logging
import os
from contextvars import ContextVar
from datetime import datetime
from typing import Any

from dotenv import load_dotenv
from mcp.server import Server
from mcp.server.stdio import stdio_server
from mcp.types import Resource, TextContent, Tool

logger = logging.getLogger(__name__)

from .auth import TokenManager, get_token_manager, AuthenticationError
from .client import OrchestratorClient, OrchestratorError
from .models import JobState, QueueItemStatus

# Load environment variables
load_dotenv()

# Initialize the MCP server
server = Server("RPAOrchMcpServer")

# Per-connection client context variable.
# SSE mode: each connection sets its own client (with per-user credentials).
# stdio mode: falls back to a single shared client from env vars.
_connection_client: ContextVar[OrchestratorClient | None] = ContextVar(
    "_connection_client", default=None
)

# Shared fallback client for stdio transport (env-var credentials)
_default_client: OrchestratorClient | None = None


def get_client() -> OrchestratorClient:
    """Return the active client for the current connection context.

    SSE mode:  returns the per-connection client set in handle_sse.
    stdio mode: returns (or lazily creates) the shared env-var client.
    """
    client = _connection_client.get()
    if client is not None:
        return client

    global _default_client
    if _default_client is None:
        _default_client = OrchestratorClient()
    return _default_client


# ============================================================================
# Tool Definitions
# ============================================================================


@server.list_tools()
async def list_tools() -> list[Tool]:
    """List all available tools."""
    return [
        # =====================================================================
        # Authentication & Token Management
        # =====================================================================
        Tool(
            name="get_token_status",
            description="Get the current authentication token status including validity, expiration time, and remaining seconds. Useful for monitoring token health.",
            inputSchema={
                "type": "object",
                "properties": {},
                "required": [],
            },
        ),
        Tool(
            name="refresh_token",
            description="Force refresh the authentication token. Use this if you encounter authentication errors or want to ensure a fresh token.",
            inputSchema={
                "type": "object",
                "properties": {
                    "force": {
                        "type": "boolean",
                        "description": "Force refresh even if current token is valid (default: true)",
                        "default": True,
                    },
                },
                "required": [],
            },
        ),
        Tool(
            name="authenticate",
            description="Authenticate with Orchestrator using username/password and get a new token. Credentials should be set via environment variables (ORCHESTRATOR_USERNAME, ORCHESTRATOR_PASSWORD).",
            inputSchema={
                "type": "object",
                "properties": {
                    "username": {
                        "type": "string",
                        "description": "Username or email (optional, uses env var if not provided)",
                    },
                    "password": {
                        "type": "string",
                        "description": "Password (optional, uses env var if not provided)",
                    },
                    "tenant": {
                        "type": "string",
                        "description": "Tenant name (default: 'Default')",
                        "default": "Default",
                    },
                },
                "required": [],
            },
        ),
        # =====================================================================
        # Dashboard & Health
        # =====================================================================
        Tool(
            name="orchestrator_health_check",
            description="Check Orchestrator connectivity and get basic connection info. Use this to verify the connection is working.",
            inputSchema={
                "type": "object",
                "properties": {},
                "required": [],
            },
        ),
        Tool(
            name="orchestrator_dashboard",
            description="Get a summary dashboard of the Orchestrator state including running jobs, pending jobs, faulted jobs, robot status, and queue item counts. Great for a quick overview.",
            inputSchema={
                "type": "object",
                "properties": {
                    "folder_id": {
                        "type": "integer",
                        "description": "Optional folder ID to scope the dashboard",
                    },
                },
                "required": [],
            },
        ),
        # =====================================================================
        # Folders
        # =====================================================================
        Tool(
            name="list_folders",
            description="List all folders (organization units) in Orchestrator. Folders help organize robots, processes, and queues.",
            inputSchema={
                "type": "object",
                "properties": {
                    "filter": {
                        "type": "string",
                        "description": "Optional OData filter query (e.g., \"IsActive eq true\")",
                    },
                },
                "required": [],
            },
        ),
        # =====================================================================
        # Robots
        # =====================================================================
        Tool(
            name="list_robots",
            description="List all robots in a folder. Shows robot names, types, connection status, and machine assignments.",
            inputSchema={
                "type": "object",
                "properties": {
                    "folder_id": {
                        "type": "integer",
                        "description": "Folder ID to list robots from",
                    },
                    "filter": {
                        "type": "string",
                        "description": "Optional OData filter (e.g., \"Type eq 'Unattended'\")",
                    },
                },
                "required": [],
            },
        ),
        Tool(
            name="get_robot",
            description="Get details of a specific robot by name or ID.",
            inputSchema={
                "type": "object",
                "properties": {
                    "name": {
                        "type": "string",
                        "description": "Robot name to search for",
                    },
                    "robot_id": {
                        "type": "integer",
                        "description": "Robot ID (use instead of name)",
                    },
                    "folder_id": {
                        "type": "integer",
                        "description": "Folder ID where the robot is located",
                    },
                },
                "required": [],
            },
        ),
        # =====================================================================
        # Processes (Releases)
        # =====================================================================
        Tool(
            name="list_processes",
            description="List all processes (releases) deployed to a folder. Shows process names, versions, and descriptions.",
            inputSchema={
                "type": "object",
                "properties": {
                    "folder_id": {
                        "type": "integer",
                        "description": "Folder ID to list processes from",
                    },
                    "filter": {
                        "type": "string",
                        "description": "Optional OData filter (e.g., \"contains(Name, 'Invoice')\")",
                    },
                },
                "required": [],
            },
        ),
        Tool(
            name="get_process",
            description="Get details of a specific process by name.",
            inputSchema={
                "type": "object",
                "properties": {
                    "name": {
                        "type": "string",
                        "description": "Process name to search for",
                    },
                    "folder_id": {
                        "type": "integer",
                        "description": "Folder ID where the process is deployed",
                    },
                },
                "required": ["name"],
            },
        ),
        # =====================================================================
        # Jobs
        # =====================================================================
        Tool(
            name="list_jobs",
            description="List jobs with optional filtering. Can filter by state (Running, Pending, Faulted, Successful, etc.), process name, or time range.",
            inputSchema={
                "type": "object",
                "properties": {
                    "state": {
                        "type": "string",
                        "enum": ["Pending", "Running", "Stopping", "Terminating", "Faulted", "Successful", "Stopped", "Suspended", "Resumed"],
                        "description": "Filter by job state",
                    },
                    "process_name": {
                        "type": "string",
                        "description": "Filter by process/release name",
                    },
                    "folder_id": {
                        "type": "integer",
                        "description": "Folder ID to list jobs from",
                    },
                    "top": {
                        "type": "integer",
                        "description": "Maximum number of jobs to return (default: 50)",
                        "default": 50,
                    },
                    "filter": {
                        "type": "string",
                        "description": "Custom OData filter query",
                    },
                },
                "required": [],
            },
        ),
        Tool(
            name="get_job",
            description="Get details of a specific job by ID or key.",
            inputSchema={
                "type": "object",
                "properties": {
                    "job_id": {
                        "type": "integer",
                        "description": "Job ID",
                    },
                    "job_key": {
                        "type": "string",
                        "description": "Job key (GUID)",
                    },
                    "folder_id": {
                        "type": "integer",
                        "description": "Folder ID where the job is located",
                    },
                },
                "required": [],
            },
        ),
        Tool(
            name="get_running_jobs",
            description="Get all currently running jobs. Useful for monitoring active automations.",
            inputSchema={
                "type": "object",
                "properties": {
                    "folder_id": {
                        "type": "integer",
                        "description": "Folder ID to check",
                    },
                },
                "required": [],
            },
        ),
        Tool(
            name="get_faulted_jobs",
            description="Get jobs that failed in the last N hours. Essential for troubleshooting and monitoring.",
            inputSchema={
                "type": "object",
                "properties": {
                    "hours": {
                        "type": "integer",
                        "description": "Number of hours to look back (default: 24)",
                        "default": 24,
                    },
                    "folder_id": {
                        "type": "integer",
                        "description": "Folder ID to check",
                    },
                },
                "required": [],
            },
        ),
        Tool(
            name="start_job",
            description="Start a new job for a process. Can specify input arguments and target robots.",
            inputSchema={
                "type": "object",
                "properties": {
                    "process_name": {
                        "type": "string",
                        "description": "Name of the process to run",
                    },
                    "release_key": {
                        "type": "string",
                        "description": "Release key (alternative to process_name)",
                    },
                    "input_arguments": {
                        "type": "object",
                        "description": "Input arguments to pass to the process (key-value pairs)",
                    },
                    "robot_ids": {
                        "type": "array",
                        "items": {"type": "integer"},
                        "description": "Specific robot IDs to run on",
                    },
                    "jobs_count": {
                        "type": "integer",
                        "description": "Number of jobs to create (default: 1)",
                        "default": 1,
                    },
                    "folder_id": {
                        "type": "integer",
                        "description": "Folder ID where the process is deployed",
                    },
                },
                "required": [],
            },
        ),
        Tool(
            name="stop_job",
            description="Stop a running job. Can use soft stop (graceful) or kill (immediate).",
            inputSchema={
                "type": "object",
                "properties": {
                    "job_id": {
                        "type": "integer",
                        "description": "ID of the job to stop",
                    },
                    "strategy": {
                        "type": "string",
                        "enum": ["SoftStop", "Kill"],
                        "description": "Stop strategy: SoftStop (graceful) or Kill (immediate). Default: SoftStop",
                        "default": "SoftStop",
                    },
                    "folder_id": {
                        "type": "integer",
                        "description": "Folder ID where the job is running",
                    },
                },
                "required": ["job_id"],
            },
        ),
        Tool(
            name="resume_job",
            description="Resume a suspended job.",
            inputSchema={
                "type": "object",
                "properties": {
                    "job_id": {
                        "type": "integer",
                        "description": "ID of the job to resume",
                    },
                    "folder_id": {
                        "type": "integer",
                        "description": "Folder ID where the job is located",
                    },
                },
                "required": ["job_id"],
            },
        ),
        # =====================================================================
        # Queues
        # =====================================================================
        Tool(
            name="list_queues",
            description="List all queues in a folder. Shows queue names, descriptions, and retry settings.",
            inputSchema={
                "type": "object",
                "properties": {
                    "folder_id": {
                        "type": "integer",
                        "description": "Folder ID to list queues from",
                    },
                    "filter": {
                        "type": "string",
                        "description": "Optional OData filter query",
                    },
                },
                "required": [],
            },
        ),
        Tool(
            name="get_queue",
            description="Get details of a specific queue by name.",
            inputSchema={
                "type": "object",
                "properties": {
                    "name": {
                        "type": "string",
                        "description": "Queue name",
                    },
                    "folder_id": {
                        "type": "integer",
                        "description": "Folder ID where the queue is located",
                    },
                },
                "required": ["name"],
            },
        ),
        # =====================================================================
        # Queue Items
        # =====================================================================
        Tool(
            name="list_queue_items",
            description="List queue items with optional filtering by queue name and status.",
            inputSchema={
                "type": "object",
                "properties": {
                    "queue_name": {
                        "type": "string",
                        "description": "Filter by queue name",
                    },
                    "status": {
                        "type": "string",
                        "enum": ["New", "InProgress", "Failed", "Successful", "Abandoned", "Retried", "Deleted"],
                        "description": "Filter by item status",
                    },
                    "folder_id": {
                        "type": "integer",
                        "description": "Folder ID",
                    },
                    "top": {
                        "type": "integer",
                        "description": "Maximum number of items to return (default: 50)",
                        "default": 50,
                    },
                    "filter": {
                        "type": "string",
                        "description": "Custom OData filter query",
                    },
                },
                "required": [],
            },
        ),
        Tool(
            name="get_queue_item",
            description="Get details of a specific queue item by ID.",
            inputSchema={
                "type": "object",
                "properties": {
                    "item_id": {
                        "type": "integer",
                        "description": "Queue item ID",
                    },
                    "folder_id": {
                        "type": "integer",
                        "description": "Folder ID",
                    },
                },
                "required": ["item_id"],
            },
        ),
        Tool(
            name="add_queue_item",
            description="Add a new item to a queue. Essential for triggering queue-based automations.",
            inputSchema={
                "type": "object",
                "properties": {
                    "queue_name": {
                        "type": "string",
                        "description": "Name of the queue to add the item to",
                    },
                    "data": {
                        "type": "object",
                        "description": "The item's data payload (SpecificContent)",
                    },
                    "reference": {
                        "type": "string",
                        "description": "Unique reference for the item (optional)",
                    },
                    "priority": {
                        "type": "string",
                        "enum": ["Low", "Normal", "High"],
                        "description": "Item priority (default: Normal)",
                        "default": "Normal",
                    },
                    "folder_id": {
                        "type": "integer",
                        "description": "Folder ID where the queue is located",
                    },
                },
                "required": ["queue_name", "data"],
            },
        ),
        Tool(
            name="add_queue_items_bulk",
            description="Add multiple items to a queue at once. Efficient for batch processing.",
            inputSchema={
                "type": "object",
                "properties": {
                    "queue_name": {
                        "type": "string",
                        "description": "Name of the queue",
                    },
                    "items": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "properties": {
                                "SpecificContent": {"type": "object"},
                                "Reference": {"type": "string"},
                                "Priority": {"type": "string"},
                            },
                        },
                        "description": "Array of items to add. Each item should have SpecificContent (data), optional Reference and Priority",
                    },
                    "folder_id": {
                        "type": "integer",
                        "description": "Folder ID",
                    },
                },
                "required": ["queue_name", "items"],
            },
        ),
        Tool(
            name="get_failed_queue_items",
            description="Get failed queue items. Useful for identifying items that need reprocessing or investigation.",
            inputSchema={
                "type": "object",
                "properties": {
                    "queue_name": {
                        "type": "string",
                        "description": "Optional: filter by specific queue",
                    },
                    "folder_id": {
                        "type": "integer",
                        "description": "Folder ID",
                    },
                    "top": {
                        "type": "integer",
                        "description": "Maximum number of items to return (default: 100)",
                        "default": 100,
                    },
                },
                "required": [],
            },
        ),
        # =====================================================================
        # Assets
        # =====================================================================
        Tool(
            name="list_assets",
            description="List all assets in a folder. Assets store configuration values, credentials, and other data used by processes.",
            inputSchema={
                "type": "object",
                "properties": {
                    "folder_id": {
                        "type": "integer",
                        "description": "Folder ID to list assets from",
                    },
                    "filter": {
                        "type": "string",
                        "description": "Optional OData filter query",
                    },
                },
                "required": [],
            },
        ),
        Tool(
            name="get_asset",
            description="Get an asset by name, including its value.",
            inputSchema={
                "type": "object",
                "properties": {
                    "name": {
                        "type": "string",
                        "description": "Asset name",
                    },
                    "folder_id": {
                        "type": "integer",
                        "description": "Folder ID",
                    },
                },
                "required": ["name"],
            },
        ),
        Tool(
            name="get_asset_value",
            description="Get just the value of an asset (simpler output than get_asset).",
            inputSchema={
                "type": "object",
                "properties": {
                    "name": {
                        "type": "string",
                        "description": "Asset name",
                    },
                    "robot_id": {
                        "type": "integer",
                        "description": "Robot ID (for per-robot assets)",
                    },
                    "folder_id": {
                        "type": "integer",
                        "description": "Folder ID",
                    },
                },
                "required": ["name"],
            },
        ),
        Tool(
            name="update_asset",
            description="Update the value of an existing asset.",
            inputSchema={
                "type": "object",
                "properties": {
                    "name": {
                        "type": "string",
                        "description": "Asset name",
                    },
                    "value": {
                        "type": ["string", "integer", "boolean"],
                        "description": "New value for the asset",
                    },
                    "folder_id": {
                        "type": "integer",
                        "description": "Folder ID",
                    },
                },
                "required": ["name", "value"],
            },
        ),
        # =====================================================================
        # Logs
        # =====================================================================
        Tool(
            name="get_logs",
            description="Get robot execution logs. Can filter by job, log level, or custom criteria.",
            inputSchema={
                "type": "object",
                "properties": {
                    "job_key": {
                        "type": "string",
                        "description": "Filter logs by job key",
                    },
                    "level": {
                        "type": "string",
                        "enum": ["Trace", "Info", "Warn", "Error", "Fatal"],
                        "description": "Filter by log level",
                    },
                    "folder_id": {
                        "type": "integer",
                        "description": "Folder ID",
                    },
                    "top": {
                        "type": "integer",
                        "description": "Maximum number of logs to return (default: 100)",
                        "default": 100,
                    },
                    "filter": {
                        "type": "string",
                        "description": "Custom OData filter query",
                    },
                },
                "required": [],
            },
        ),
        Tool(
            name="get_job_logs",
            description="Get all logs for a specific job. Essential for debugging job failures.",
            inputSchema={
                "type": "object",
                "properties": {
                    "job_key": {
                        "type": "string",
                        "description": "Job key (GUID) to get logs for",
                    },
                    "level": {
                        "type": "string",
                        "enum": ["Trace", "Info", "Warn", "Error", "Fatal"],
                        "description": "Optional: filter by log level",
                    },
                    "folder_id": {
                        "type": "integer",
                        "description": "Folder ID",
                    },
                },
                "required": ["job_key"],
            },
        ),
        Tool(
            name="get_error_logs",
            description="Get error and fatal logs from the last N hours. Critical for monitoring and alerting.",
            inputSchema={
                "type": "object",
                "properties": {
                    "hours": {
                        "type": "integer",
                        "description": "Number of hours to look back (default: 24)",
                        "default": 24,
                    },
                    "folder_id": {
                        "type": "integer",
                        "description": "Folder ID",
                    },
                },
                "required": [],
            },
        ),
        # =====================================================================
        # Schedules
        # =====================================================================
        Tool(
            name="list_schedules",
            description="List all schedules (triggers) in a folder. Shows schedule names, cron expressions, and enabled status.",
            inputSchema={
                "type": "object",
                "properties": {
                    "folder_id": {
                        "type": "integer",
                        "description": "Folder ID to list schedules from",
                    },
                    "filter": {
                        "type": "string",
                        "description": "Optional OData filter query (e.g., \"Enabled eq true\")",
                    },
                },
                "required": [],
            },
        ),
        Tool(
            name="enable_schedule",
            description="Enable a disabled schedule.",
            inputSchema={
                "type": "object",
                "properties": {
                    "schedule_id": {
                        "type": "integer",
                        "description": "Schedule ID to enable",
                    },
                    "folder_id": {
                        "type": "integer",
                        "description": "Folder ID",
                    },
                },
                "required": ["schedule_id"],
            },
        ),
        Tool(
            name="disable_schedule",
            description="Disable an active schedule.",
            inputSchema={
                "type": "object",
                "properties": {
                    "schedule_id": {
                        "type": "integer",
                        "description": "Schedule ID to disable",
                    },
                    "folder_id": {
                        "type": "integer",
                        "description": "Folder ID",
                    },
                },
                "required": ["schedule_id"],
            },
        ),
        Tool(
            name="create_schedule",
            description=(
                "Create a new process schedule with a cron expression. "
                "Use Quartz cron format: 'seconds minutes hours day-of-month month day-of-week year'. "
                "Examples: '0 0 9 * * ? *' = every day at 09:00, '0 0 */4 * * ? *' = every 4 hours, "
                "'0 30 8 ? * MON-FRI *' = weekdays at 08:30."
            ),
            inputSchema={
                "type": "object",
                "properties": {
                    "name": {
                        "type": "string",
                        "description": "Display name for the schedule",
                    },
                    "release_name": {
                        "type": "string",
                        "description": "Exact name of the process/release to schedule",
                    },
                    "cron_expression": {
                        "type": "string",
                        "description": "Quartz cron expression (e.g. '0 0 9 * * ? *' for daily at 09:00)",
                    },
                    "timezone": {
                        "type": "string",
                        "description": "Windows timezone ID (default: 'UTC')",
                        "default": "UTC",
                    },
                    "enabled": {
                        "type": "boolean",
                        "description": "Whether to activate the schedule immediately (default: true)",
                        "default": True,
                    },
                    "stop_strategy": {
                        "type": "string",
                        "description": "How to stop the job: 'SoftStop' (graceful) or 'Kill' (force)",
                        "enum": ["SoftStop", "Kill"],
                        "default": "SoftStop",
                    },
                    "stop_after_minutes": {
                        "type": "integer",
                        "description": "Minutes after which the job is stopped (default: 720 = 12 hours)",
                        "default": 720,
                    },
                    "input_arguments": {
                        "type": "object",
                        "description": "Optional input arguments to pass to the process",
                    },
                    "folder_id": {
                        "type": "integer",
                        "description": "Folder ID where the process lives",
                    },
                },
                "required": ["name", "release_name", "cron_expression"],
            },
        ),
        # =====================================================================
        # Machines
        # =====================================================================
        Tool(
            name="list_machines",
            description="List all machines registered in Orchestrator. Shows machine names, types, and license slots.",
            inputSchema={
                "type": "object",
                "properties": {
                    "filter": {
                        "type": "string",
                        "description": "Optional OData filter query",
                    },
                },
                "required": [],
            },
        ),
        # =====================================================================
        # Storage Buckets
        # =====================================================================
        Tool(
            name="list_storage_buckets",
            description="List all storage buckets in a folder. Storage buckets are used to store and retrieve files from automation processes.",
            inputSchema={
                "type": "object",
                "properties": {
                    "folder_id": {
                        "type": "integer",
                        "description": "Folder ID to list storage buckets from",
                    },
                    "filter": {
                        "type": "string",
                        "description": "Optional OData filter query",
                    },
                },
                "required": [],
            },
        ),
        Tool(
            name="list_bucket_files",
            description="List files inside a specific storage bucket. Optionally filter by directory path.",
            inputSchema={
                "type": "object",
                "properties": {
                    "bucket_name": {
                        "type": "string",
                        "description": "Name of the storage bucket",
                    },
                    "prefix": {
                        "type": "string",
                        "description": "Directory path to list files from (e.g. '/' for root, 'reports/' for subfolder)",
                        "default": "/",
                    },
                    "recursive": {
                        "type": "boolean",
                        "description": "Whether to list files recursively in all subdirectories",
                        "default": False,
                    },
                    "folder_id": {
                        "type": "integer",
                        "description": "Folder ID where the bucket is located",
                    },
                },
                "required": ["bucket_name"],
            },
        ),
        Tool(
            name="get_bucket_file_url",
            description="Get a temporary download URL for a file stored in a storage bucket.",
            inputSchema={
                "type": "object",
                "properties": {
                    "bucket_name": {
                        "type": "string",
                        "description": "Name of the storage bucket",
                    },
                    "file_path": {
                        "type": "string",
                        "description": "Full path of the file within the bucket (e.g. 'reports/output.xlsx')",
                    },
                    "folder_id": {
                        "type": "integer",
                        "description": "Folder ID where the bucket is located",
                    },
                },
                "required": ["bucket_name", "file_path"],
            },
        ),
        Tool(
            name="delete_bucket_file",
            description="Delete a file from a storage bucket.",
            inputSchema={
                "type": "object",
                "properties": {
                    "bucket_name": {
                        "type": "string",
                        "description": "Name of the storage bucket",
                    },
                    "file_path": {
                        "type": "string",
                        "description": "Full path of the file to delete within the bucket",
                    },
                    "folder_id": {
                        "type": "integer",
                        "description": "Folder ID where the bucket is located",
                    },
                },
                "required": ["bucket_name", "file_path"],
            },
        ),
        Tool(
            name="read_bucket_file",
            description=(
                "Read the content of a file from a storage bucket directly into memory. "
                "The file is never written to disk — fetched via a temporary signed URL and returned immediately. "
                "Nothing persists locally. The bucket file is left untouched."
            ),
            inputSchema={
                "type": "object",
                "properties": {
                    "bucket_name": {
                        "type": "string",
                        "description": "Name of the storage bucket",
                    },
                    "file_path": {
                        "type": "string",
                        "description": "Full path of the file within the bucket (e.g. 'Announcement.txt')",
                    },
                    "folder_id": {
                        "type": "integer",
                        "description": "Folder ID where the bucket is located",
                    },
                },
                "required": ["bucket_name", "file_path"],
            },
        ),
    ]


# ============================================================================
# Tool Handlers
# ============================================================================


@server.call_tool()
async def call_tool(name: str, arguments: dict[str, Any]) -> list[TextContent]:
    """Handle tool calls."""
    client = get_client()

    try:
        result = await _execute_tool(client, name, arguments)
        return [TextContent(type="text", text=json.dumps(result, indent=2, default=str))]
    except OrchestratorError as e:
        error_result = {
            "error": True,
            "message": e.message,
            "status_code": e.status_code,
        }
        return [TextContent(type="text", text=json.dumps(error_result, indent=2))]
    except Exception as e:
        error_result = {
            "error": True,
            "message": str(e),
            "type": type(e).__name__,
        }
        return [TextContent(type="text", text=json.dumps(error_result, indent=2))]


async def _execute_tool(client: OrchestratorClient, name: str, args: dict[str, Any]) -> Any:
    """Execute a tool and return the result."""

    # =========================================================================
    # Authentication & Token Management
    # =========================================================================
    if name == "get_token_status":
        return client.get_token_status()

    elif name == "refresh_token":
        force = args.get("force", True)
        try:
            token_manager = get_token_manager()
            token_info = await token_manager.get_token(force_refresh=force)
            status = token_manager.get_token_status()
            return {
                "message": "Token refreshed successfully" if force else "Token validated",
                "status": status,
            }
        except AuthenticationError as e:
            return {
                "error": True,
                "message": f"Token refresh failed: {e.message}",
                "status_code": e.status_code,
            }

    elif name == "authenticate":
        try:
            # Create a temporary token manager with provided or env credentials
            verify_ssl = os.getenv("ORCHESTRATOR_VERIFY_SSL", "true").lower() == "true"
            temp_manager = TokenManager(
                base_url=os.getenv("ORCHESTRATOR_URL"),
                username=args.get("username") or os.getenv("ORCHESTRATOR_USERNAME"),
                password=args.get("password") or os.getenv("ORCHESTRATOR_PASSWORD"),
                tenant=args.get("tenant", "Default"),
                verify_ssl=verify_ssl,
            )
            token_info = await temp_manager.authenticate()
            await temp_manager.close()

            # Update the global token manager
            global_manager = get_token_manager()
            global_manager._token_info = token_info

            return {
                "message": "Authentication successful",
                "token_status": {
                    "is_valid": True,
                    "expires_at": token_info.expires_at.isoformat(),
                    "remaining_seconds": token_info.remaining_seconds,
                    "tenant": token_info.tenant,
                },
            }
        except AuthenticationError as e:
            return {
                "error": True,
                "message": f"Authentication failed: {e.message}",
                "status_code": e.status_code,
            }

    # =========================================================================
    # Dashboard & Health
    # =========================================================================
    elif name == "orchestrator_health_check":
        return await client.health_check()

    elif name == "orchestrator_dashboard":
        return await client.get_dashboard_summary(folder_id=args.get("folder_id"))

    # =========================================================================
    # Folders
    # =========================================================================
    elif name == "list_folders":
        folders = await client.get_folders(filter_query=args.get("filter"))
        return {"folders": [f.model_dump(by_alias=True) for f in folders]}

    # =========================================================================
    # Robots
    # =========================================================================
    elif name == "list_robots":
        robots = await client.get_robots(
            filter_query=args.get("filter"),
            folder_id=args.get("folder_id"),
        )
        return {"robots": [r.model_dump(by_alias=True) for r in robots]}

    elif name == "get_robot":
        robot = None
        if args.get("robot_id"):
            robot = await client.get_robot_by_id(
                args["robot_id"], folder_id=args.get("folder_id")
            )
        elif args.get("name"):
            robot = await client.get_robot_by_name(
                args["name"], folder_id=args.get("folder_id")
            )
        if robot:
            return robot.model_dump(by_alias=True)
        return {"error": "Robot not found"}

    # =========================================================================
    # Processes
    # =========================================================================
    elif name == "list_processes":
        processes = await client.get_processes(
            filter_query=args.get("filter"),
            folder_id=args.get("folder_id"),
        )
        return {"processes": [p.model_dump(by_alias=True) for p in processes]}

    elif name == "get_process":
        process = await client.get_process_by_name(
            args["name"], folder_id=args.get("folder_id")
        )
        if process:
            return process.model_dump(by_alias=True)
        return {"error": f"Process '{args['name']}' not found"}

    # =========================================================================
    # Jobs
    # =========================================================================
    elif name == "list_jobs":
        filter_parts = []
        if args.get("state"):
            filter_parts.append(f"State eq '{args['state']}'")
        if args.get("process_name"):
            filter_parts.append(f"ReleaseName eq '{args['process_name']}'")
        if args.get("filter"):
            filter_parts.append(args["filter"])

        filter_query = " and ".join(filter_parts) if filter_parts else None

        jobs = await client.get_jobs(
            filter_query=filter_query,
            top=args.get("top", 50),
            folder_id=args.get("folder_id"),
        )
        return {"jobs": [j.model_dump(by_alias=True) for j in jobs]}

    elif name == "get_job":
        job = None
        if args.get("job_id"):
            job = await client.get_job_by_id(
                args["job_id"], folder_id=args.get("folder_id")
            )
        elif args.get("job_key"):
            job = await client.get_job_by_key(
                args["job_key"], folder_id=args.get("folder_id")
            )
        if job:
            return job.model_dump(by_alias=True)
        return {"error": "Job not found"}

    elif name == "get_running_jobs":
        jobs = await client.get_running_jobs(folder_id=args.get("folder_id"))
        return {"running_jobs": [j.model_dump(by_alias=True) for j in jobs]}

    elif name == "get_faulted_jobs":
        jobs = await client.get_faulted_jobs(
            hours=args.get("hours", 24),
            folder_id=args.get("folder_id"),
        )
        return {"faulted_jobs": [j.model_dump(by_alias=True) for j in jobs]}

    elif name == "start_job":
        # Get release key
        release_key = args.get("release_key")
        if not release_key and args.get("process_name"):
            process = await client.get_process_by_name(
                args["process_name"], folder_id=args.get("folder_id")
            )
            if not process:
                return {"error": f"Process '{args['process_name']}' not found"}
            release_key = process.key

        if not release_key:
            return {"error": "Either process_name or release_key is required"}

        jobs = await client.start_job(
            release_key=release_key,
            robot_ids=args.get("robot_ids"),
            jobs_count=args.get("jobs_count", 1),
            input_arguments=args.get("input_arguments"),
            folder_id=args.get("folder_id"),
        )
        return {
            "message": f"Started {len(jobs)} job(s)",
            "jobs": [j.model_dump(by_alias=True) for j in jobs],
        }

    elif name == "stop_job":
        await client.stop_job(
            job_id=args["job_id"],
            strategy=args.get("strategy", "SoftStop"),
            folder_id=args.get("folder_id"),
        )
        return {"message": f"Stop request sent for job {args['job_id']}"}

    elif name == "resume_job":
        await client.resume_job(
            job_id=args["job_id"],
            folder_id=args.get("folder_id"),
        )
        return {"message": f"Resume request sent for job {args['job_id']}"}

    # =========================================================================
    # Queues
    # =========================================================================
    elif name == "list_queues":
        queues = await client.get_queues(
            filter_query=args.get("filter"),
            folder_id=args.get("folder_id"),
        )
        return {"queues": [q.model_dump(by_alias=True) for q in queues]}

    elif name == "get_queue":
        queue = await client.get_queue_by_name(
            args["name"], folder_id=args.get("folder_id")
        )
        if queue:
            return queue.model_dump(by_alias=True)
        return {"error": f"Queue '{args['name']}' not found"}

    # =========================================================================
    # Queue Items
    # =========================================================================
    elif name == "list_queue_items":
        status = QueueItemStatus(args["status"]) if args.get("status") else None
        items = await client.get_queue_items(
            queue_name=args.get("queue_name"),
            status=status,
            filter_query=args.get("filter"),
            top=args.get("top", 50),
            folder_id=args.get("folder_id"),
        )
        return {"queue_items": [i.model_dump(by_alias=True) for i in items]}

    elif name == "get_queue_item":
        item = await client.get_queue_item_by_id(
            args["item_id"], folder_id=args.get("folder_id")
        )
        if item:
            return item.model_dump(by_alias=True)
        return {"error": f"Queue item {args['item_id']} not found"}

    elif name == "add_queue_item":
        item = await client.add_queue_item(
            queue_name=args["queue_name"],
            specific_content=args["data"],
            reference=args.get("reference"),
            priority=args.get("priority", "Normal"),
            folder_id=args.get("folder_id"),
        )
        return {
            "message": "Queue item added successfully",
            "item": item.model_dump(by_alias=True),
        }

    elif name == "add_queue_items_bulk":
        result = await client.add_queue_items_bulk(
            queue_name=args["queue_name"],
            items=args["items"],
            folder_id=args.get("folder_id"),
        )
        return {
            "message": f"Bulk add completed",
            "result": result,
        }

    elif name == "get_failed_queue_items":
        items = await client.get_queue_items(
            queue_name=args.get("queue_name"),
            status=QueueItemStatus.FAILED,
            top=args.get("top", 100),
            folder_id=args.get("folder_id"),
        )
        return {"failed_items": [i.model_dump(by_alias=True) for i in items]}

    # =========================================================================
    # Assets
    # =========================================================================
    elif name == "list_assets":
        assets = await client.get_assets(
            filter_query=args.get("filter"),
            folder_id=args.get("folder_id"),
        )
        return {"assets": [a.model_dump(by_alias=True) for a in assets]}

    elif name == "get_asset":
        asset = await client.get_asset_by_name(
            args["name"], folder_id=args.get("folder_id")
        )
        if asset:
            return asset.model_dump(by_alias=True)
        return {"error": f"Asset '{args['name']}' not found"}

    elif name == "get_asset_value":
        value = await client.get_asset_value(
            name=args["name"],
            robot_id=args.get("robot_id"),
            folder_id=args.get("folder_id"),
        )
        return {"name": args["name"], "value": value}

    elif name == "update_asset":
        asset = await client.update_asset(
            name=args["name"],
            value=args["value"],
            folder_id=args.get("folder_id"),
        )
        return {
            "message": f"Asset '{args['name']}' updated successfully",
            "asset": asset.model_dump(by_alias=True),
        }

    # =========================================================================
    # Logs
    # =========================================================================
    elif name == "get_logs":
        logs = await client.get_logs(
            job_key=args.get("job_key"),
            level=args.get("level"),
            filter_query=args.get("filter"),
            top=args.get("top", 100),
            folder_id=args.get("folder_id"),
        )
        return {"logs": [log.model_dump(by_alias=True) for log in logs]}

    elif name == "get_job_logs":
        logs = await client.get_job_logs(
            job_key=args["job_key"],
            level=args.get("level"),
            folder_id=args.get("folder_id"),
        )
        return {"logs": [log.model_dump(by_alias=True) for log in logs]}

    elif name == "get_error_logs":
        logs = await client.get_error_logs(
            hours=args.get("hours", 24),
            folder_id=args.get("folder_id"),
        )
        return {"error_logs": [log.model_dump(by_alias=True) for log in logs]}

    # =========================================================================
    # Schedules
    # =========================================================================
    elif name == "list_schedules":
        schedules = await client.get_schedules(
            filter_query=args.get("filter"),
            folder_id=args.get("folder_id"),
        )
        return {"schedules": [s.model_dump(by_alias=True) for s in schedules]}

    elif name == "enable_schedule":
        await client.enable_schedule(
            schedule_id=args["schedule_id"],
            folder_id=args.get("folder_id"),
        )
        return {"message": f"Schedule {args['schedule_id']} enabled"}

    elif name == "disable_schedule":
        await client.disable_schedule(
            schedule_id=args["schedule_id"],
            folder_id=args.get("folder_id"),
        )
        return {"message": f"Schedule {args['schedule_id']} disabled"}

    elif name == "create_schedule":
        schedule = await client.create_schedule(
            name=args["name"],
            release_name=args["release_name"],
            cron_expression=args["cron_expression"],
            timezone=args.get("timezone", "UTC"),
            enabled=args.get("enabled", True),
            stop_strategy=args.get("stop_strategy", "SoftStop"),
            stop_after_minutes=args.get("stop_after_minutes", 720),
            input_arguments=args.get("input_arguments"),
            folder_id=args.get("folder_id"),
        )
        return {
            "id": schedule.id,
            "name": schedule.name,
            "release_name": schedule.release_name,
            "cron": schedule.start_process_cron,
            "next_run": str(schedule.next_run_time),
            "enabled": schedule.enabled,
            "timezone": schedule.timezone_id,
        }

    # =========================================================================
    # Machines
    # =========================================================================
    elif name == "list_machines":
        machines = await client.get_machines(filter_query=args.get("filter"))
        return {"machines": [m.model_dump(by_alias=True) for m in machines]}

    # =========================================================================
    # Storage Buckets
    # =========================================================================
    elif name == "list_storage_buckets":
        buckets = await client.get_storage_buckets(
            filter_query=args.get("filter"),
            folder_id=args.get("folder_id"),
        )
        return {"storage_buckets": [b.model_dump(by_alias=True) for b in buckets]}

    elif name == "list_bucket_files":
        files = await client.list_bucket_files(
            bucket_name=args["bucket_name"],
            prefix=args.get("prefix", "/"),
            recursive=args.get("recursive", False),
            folder_id=args.get("folder_id"),
        )
        return {
            "bucket": args["bucket_name"],
            "files": [f.model_dump(by_alias=True) for f in files],
            "count": len(files),
        }

    elif name == "get_bucket_file_url":
        url = await client.get_bucket_file_download_url(
            bucket_name=args["bucket_name"],
            file_path=args["file_path"],
            folder_id=args.get("folder_id"),
        )
        return {
            "bucket": args["bucket_name"],
            "file_path": args["file_path"],
            "download_url": url,
        }

    elif name == "delete_bucket_file":
        await client.delete_bucket_file(
            bucket_name=args["bucket_name"],
            file_path=args["file_path"],
            folder_id=args.get("folder_id"),
        )
        return {"message": f"File '{args['file_path']}' deleted from bucket '{args['bucket_name']}'"}

    elif name == "read_bucket_file":
        result = await client.read_bucket_file(
            bucket_name=args["bucket_name"],
            file_path=args["file_path"],
            folder_id=args.get("folder_id"),
        )
        return result

    else:
        return {"error": f"Unknown tool: {name}"}


# ============================================================================
# Resources (Optional - for exposing Orchestrator docs/info)
# ============================================================================


@server.list_resources()
async def list_resources() -> list[Resource]:
    """List available resources."""
    return [
        Resource(
            uri="orchestrator://info",
            name="Orchestrator Connection Info",
            description="Information about the connected Orchestrator instance",
            mimeType="application/json",
        ),
    ]


@server.read_resource()
async def read_resource(uri: str) -> str:
    """Read a resource."""
    if uri == "orchestrator://info":
        client = get_client()
        info = await client.health_check()
        return json.dumps(info, indent=2)

    raise ValueError(f"Unknown resource: {uri}")


# ============================================================================
# Server Entry Point
# ============================================================================


def create_server() -> Server:
    """Create and return the MCP server instance."""
    return server


# --------------------------------------------------------------------------
# STDIO Transport (default - for local MCP clients like Cursor)
# --------------------------------------------------------------------------


async def run_server():
    """Run the MCP server using stdio transport."""
    async with stdio_server() as (read_stream, write_stream):
        await server.run(
            read_stream,
            write_stream,
            server.create_initialization_options(),
        )


def main():
    """Main entry point for stdio transport."""
    asyncio.run(run_server())


# --------------------------------------------------------------------------
# SSE Transport (for MCP Server Platform / remote access)
# --------------------------------------------------------------------------


class _SseResponse:
    """No-op response stub for SSE endpoints.

    The actual SSE response is already sent through the raw ASGI `send` callable
    by SseServerTransport. Starlette's Route wrapper expects a callable response
    object; this stub satisfies that contract without sending duplicate headers.
    """

    async def __call__(self, scope, receive, send):
        pass


def create_starlette_app():
    """Create a Starlette application with SSE transport for the MCP server."""
    from mcp.server.sse import SseServerTransport
    from starlette.applications import Starlette
    from starlette.responses import JSONResponse
    from starlette.routing import Mount, Route

    sse = SseServerTransport("/messages/")

    async def handle_sse(request):
        # Extract per-user credentials from request headers.
        # Priority: X-Orchestrator-* headers → env vars (shared service account fallback)
        username = (
            request.headers.get("X-Orchestrator-Username")
            or os.getenv("ORCHESTRATOR_USERNAME")
        )
        password = (
            request.headers.get("X-Orchestrator-Password")
            or os.getenv("ORCHESTRATOR_PASSWORD")
        )
        token = (
            request.headers.get("X-Orchestrator-Token")
            or os.getenv("ORCHESTRATOR_TOKEN")
        )

        # Build a dedicated client for this connection.
        # OrchestratorClient's TokenManager will handle auto-refresh
        # as long as username+password are available.
        connection_client = OrchestratorClient(
            username=username,
            password=password,
            token=token,
        )
        token_set = _connection_client.set(connection_client)

        auth_source = "per-user credentials" if request.headers.get("X-Orchestrator-Username") else "server env vars"
        logger.info(f"SSE connection established — auth: {auth_source}")

        try:
            async with sse.connect_sse(
                request.scope, request.receive, request._send
            ) as (read_stream, write_stream):
                await server.run(
                    read_stream,
                    write_stream,
                    server.create_initialization_options(),
                )
        finally:
            _connection_client.reset(token_set)
            await connection_client.close()

        return _SseResponse()

    async def handle_health(request):
        return JSONResponse(
            {
                "status": "ok",
                "server": "RPAOrchMcpServer",
                "transport": "sse",
            }
        )

    app = Starlette(
        debug=False,
        routes=[
            Route("/sse", endpoint=handle_sse),
            Mount("/messages", app=sse.handle_post_message),
            Route("/health", endpoint=handle_health),
        ],
    )

    return app


def main_sse():
    """Main entry point for SSE transport."""
    import uvicorn

    host = os.getenv("MCP_HOST", "0.0.0.0")
    port = int(os.getenv("MCP_PORT", "3000"))

    logging.basicConfig(level=logging.INFO)
    logger.info(f"Starting Orchestrator MCP Server (SSE) on {host}:{port}")
    logger.info(f"SSE endpoint: http://{host}:{port}/sse")
    logger.info(f"Health check: http://{host}:{port}/health")

    app = create_starlette_app()
    uvicorn.run(app, host=host, port=port)


if __name__ == "__main__":
    main()
