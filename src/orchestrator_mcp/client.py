"""
UiPath Orchestrator API Client

Async HTTP client for communicating with UiPath Orchestrator REST API.
Uses Bearer Token authentication with automatic token management.
"""

import json
import os
from datetime import datetime
from typing import Any, Optional
from urllib.parse import urljoin

import httpx

from .auth import TokenManager, get_token_manager
from .models import (
    Asset,
    AssetType,
    Folder,
    Job,
    JobState,
    Machine,
    ODataResponse,
    Process,
    Queue,
    QueueItem,
    QueueItemStatus,
    Robot,
    RobotLog,
    Schedule,
    StorageBucket,
    StorageBucketFile,
)


class OrchestratorError(Exception):
    """Custom exception for Orchestrator API errors"""

    def __init__(self, message: str, status_code: int = None, response_body: str = None):
        self.message = message
        self.status_code = status_code
        self.response_body = response_body
        super().__init__(self.message)


class OrchestratorClient:
    """
    Async client for UiPath Orchestrator API.

    Uses Bearer Token (JWT) authentication with automatic token management.
    Token is automatically refreshed when it expires or is about to expire.
    """

    def __init__(
        self,
        base_url: str = None,
        token: str = None,
        tenant: str = None,
        username: str = None,
        password: str = None,
        folder_id: int = None,
        folder_name: str = None,
        timeout: int = 30,
        verify_ssl: bool = None,
        use_token_manager: bool = True,
    ):
        """
        Initialize the Orchestrator client.

        Args:
            base_url: Orchestrator base URL (e.g., https://cloud.uipath.com/orgname/tenantname)
            token: Bearer token (JWT) for authentication (optional if using token manager)
            tenant: Tenant name for multi-tenant setups
            username: Username for authentication (used by token manager)
            password: Password for authentication (used by token manager)
            folder_id: Default folder ID to use
            folder_name: Default folder name to use
            timeout: Request timeout in seconds
            verify_ssl: Whether to verify SSL certificates
            use_token_manager: Whether to use automatic token management (default: True)
        """
        # Load from environment if not provided
        self.base_url = (base_url or os.getenv("ORCHESTRATOR_URL", "")).rstrip("/")
        self.tenant = tenant or os.getenv("ORCHESTRATOR_TENANT")
        self.timeout = timeout or int(os.getenv("ORCHESTRATOR_TIMEOUT", "30"))
        self.verify_ssl = (
            verify_ssl if verify_ssl is not None else os.getenv("ORCHESTRATOR_VERIFY_SSL", "true").lower() == "true"
        )

        # Token management
        self._use_token_manager = use_token_manager
        self._static_token = token or os.getenv("ORCHESTRATOR_TOKEN")
        self._token_manager: Optional[TokenManager] = None

        # Initialize token manager if credentials are available
        if use_token_manager:
            _username = username or os.getenv("ORCHESTRATOR_USERNAME")
            _password = password or os.getenv("ORCHESTRATOR_PASSWORD")

            if _username and _password:
                self._token_manager = TokenManager(
                    base_url=self.base_url,
                    username=_username,
                    password=_password,
                    tenant=self.tenant,
                    timeout=self.timeout,
                    verify_ssl=self.verify_ssl,
                )
            elif self._static_token:
                # Use static token but still use token manager for validation
                self._token_manager = get_token_manager()
            else:
                raise OrchestratorError(
                    message="No authentication method provided. Set either:\n"
                    "  - ORCHESTRATOR_TOKEN for static token, or\n"
                    "  - ORCHESTRATOR_USERNAME and ORCHESTRATOR_PASSWORD for automatic token management"
                )
        elif not self._static_token:
            raise OrchestratorError(
                message="No authentication token provided. Set ORCHESTRATOR_TOKEN environment variable."
            )

        # Folder context
        folder_id_env = os.getenv("ORCHESTRATOR_FOLDER_ID")
        self.folder_id = folder_id or (int(folder_id_env) if folder_id_env else None)
        self.folder_name = folder_name or os.getenv("ORCHESTRATOR_FOLDER_NAME")

        # Build API base URL
        self.api_url = f"{self.base_url}/odata"

        # HTTP client will be created on first use
        self._client: Optional[httpx.AsyncClient] = None

    async def _get_token(self) -> str:
        """Get a valid authentication token."""
        if self._token_manager:
            return await self._token_manager.get_token()
        return self._static_token

    async def _get_client(self) -> httpx.AsyncClient:
        """Get or create the HTTP client with current token."""
        # Get current valid token
        token = await self._get_token()

        # Recreate client if token changed or client doesn't exist
        if self._client is None:
            headers = {
                "Content-Type": "application/json",
                "Accept": "application/json",
                "Authorization": f"Bearer {token}",
            }

            # Add tenant header if specified
            if self.tenant:
                headers["X-UIPATH-TenantName"] = self.tenant

            # Add folder header if specified
            if self.folder_id:
                headers["X-UIPATH-OrganizationUnitId"] = str(self.folder_id)

            self._client = httpx.AsyncClient(
                base_url=self.api_url,
                headers=headers,
                timeout=self.timeout,
                verify=self.verify_ssl,
            )
        else:
            # Update authorization header with current token
            self._client.headers["Authorization"] = f"Bearer {token}"

        return self._client

    async def close(self):
        """Close the HTTP client and token manager."""
        if self._client:
            await self._client.aclose()
            self._client = None
        if self._token_manager:
            await self._token_manager.close()

    def get_token_status(self) -> dict:
        """
        Get the current token status.

        Returns:
            Dict with token status information
        """
        if self._token_manager:
            return self._token_manager.get_token_status()
        return {
            "has_token": bool(self._static_token),
            "is_valid": bool(self._static_token),
            "message": "Using static token (no expiration tracking)",
        }

    async def _request(
        self,
        method: str,
        endpoint: str,
        params: dict = None,
        json_data: dict = None,
        folder_id: int = None,
    ) -> dict:
        """Make an API request."""
        client = await self._get_client()

        # Override folder if specified
        headers = {}
        if folder_id:
            headers["X-UIPATH-OrganizationUnitId"] = str(folder_id)

        try:
            response = await client.request(
                method=method,
                url=endpoint,
                params=params,
                json=json_data,
                headers=headers if headers else None,
            )
            response.raise_for_status()

            if response.status_code == 204:
                return {}

            return response.json()

        except httpx.HTTPStatusError as e:
            error_body = e.response.text
            try:
                error_json = e.response.json()
                error_message = error_json.get("message", error_json.get("Message", str(error_json)))
            except Exception:
                error_message = error_body

            raise OrchestratorError(
                message=f"API Error: {error_message}",
                status_code=e.response.status_code,
                response_body=error_body,
            )
        except httpx.RequestError as e:
            raise OrchestratorError(message=f"Request failed: {str(e)}")

    # ========================================================================
    # Folders
    # ========================================================================

    async def get_folders(self, filter_query: str = None, top: int = 100) -> list[Folder]:
        """
        List all folders (organization units).

        Args:
            filter_query: OData filter query
            top: Maximum number of results

        Returns:
            List of Folder objects
        """
        params = {"$top": top}
        if filter_query:
            params["$filter"] = filter_query

        response = await self._request("GET", "/Folders", params=params)
        odata = ODataResponse(**response)
        return [Folder(**item) for item in odata.value]

    async def get_folder_by_name(self, name: str) -> Optional[Folder]:
        """Get a folder by its display name."""
        folders = await self.get_folders(filter_query=f"DisplayName eq '{name}'", top=1)
        return folders[0] if folders else None

    # ========================================================================
    # Robots
    # ========================================================================

    async def get_robots(
        self,
        filter_query: str = None,
        top: int = 100,
        folder_id: int = None,
    ) -> list[Robot]:
        """
        List all robots.

        Args:
            filter_query: OData filter query
            top: Maximum number of results
            folder_id: Folder ID to query (overrides default)

        Returns:
            List of Robot objects
        """
        params = {"$top": top}
        if filter_query:
            params["$filter"] = filter_query

        response = await self._request(
            "GET", "/Robots", params=params, folder_id=folder_id or self.folder_id
        )
        odata = ODataResponse(**response)
        return [Robot(**item) for item in odata.value]

    async def get_robot_by_name(self, name: str, folder_id: int = None) -> Optional[Robot]:
        """Get a robot by name."""
        robots = await self.get_robots(
            filter_query=f"Name eq '{name}'", top=1, folder_id=folder_id
        )
        return robots[0] if robots else None

    async def get_robot_by_id(self, robot_id: int, folder_id: int = None) -> Optional[Robot]:
        """Get a robot by ID."""
        try:
            response = await self._request(
                "GET", f"/Robots({robot_id})", folder_id=folder_id or self.folder_id
            )
            return Robot(**response)
        except OrchestratorError:
            return None

    # ========================================================================
    # Processes (Releases)
    # ========================================================================

    async def get_processes(
        self,
        filter_query: str = None,
        top: int = 100,
        folder_id: int = None,
    ) -> list[Process]:
        """
        List all processes (releases).

        Args:
            filter_query: OData filter query
            top: Maximum number of results
            folder_id: Folder ID to query

        Returns:
            List of Process objects
        """
        params = {"$top": top}
        if filter_query:
            params["$filter"] = filter_query

        response = await self._request(
            "GET", "/Releases", params=params, folder_id=folder_id or self.folder_id
        )
        odata = ODataResponse(**response)
        return [Process(**item) for item in odata.value]

    async def get_process_by_name(self, name: str, folder_id: int = None) -> Optional[Process]:
        """Get a process by name."""
        processes = await self.get_processes(
            filter_query=f"Name eq '{name}'", top=1, folder_id=folder_id
        )
        return processes[0] if processes else None

    # ========================================================================
    # Jobs
    # ========================================================================

    async def get_jobs(
        self,
        filter_query: str = None,
        top: int = 100,
        order_by: str = "CreationTime desc",
        folder_id: int = None,
    ) -> list[Job]:
        """
        List jobs.

        Args:
            filter_query: OData filter query (e.g., "State eq 'Running'")
            top: Maximum number of results
            order_by: OData ordering
            folder_id: Folder ID to query

        Returns:
            List of Job objects
        """
        params = {"$top": top, "$orderby": order_by}
        if filter_query:
            params["$filter"] = filter_query

        response = await self._request(
            "GET", "/Jobs", params=params, folder_id=folder_id or self.folder_id
        )
        odata = ODataResponse(**response)
        return [Job(**item) for item in odata.value]

    async def get_job_by_id(self, job_id: int, folder_id: int = None) -> Optional[Job]:
        """Get a job by ID."""
        try:
            response = await self._request(
                "GET", f"/Jobs({job_id})", folder_id=folder_id or self.folder_id
            )
            return Job(**response)
        except OrchestratorError:
            return None

    async def get_job_by_key(self, job_key: str, folder_id: int = None) -> Optional[Job]:
        """Get a job by its key."""
        jobs = await self.get_jobs(
            filter_query=f"Key eq '{job_key}'", top=1, folder_id=folder_id
        )
        return jobs[0] if jobs else None

    async def get_running_jobs(self, folder_id: int = None) -> list[Job]:
        """Get all currently running jobs."""
        return await self.get_jobs(filter_query="State eq 'Running'", folder_id=folder_id)

    async def get_pending_jobs(self, folder_id: int = None) -> list[Job]:
        """Get all pending jobs."""
        return await self.get_jobs(filter_query="State eq 'Pending'", folder_id=folder_id)

    async def get_faulted_jobs(
        self, hours: int = 24, folder_id: int = None
    ) -> list[Job]:
        """Get faulted jobs in the last N hours."""
        from datetime import timedelta

        since = (datetime.utcnow() - timedelta(hours=hours)).isoformat() + "Z"
        return await self.get_jobs(
            filter_query=f"State eq 'Faulted' and CreationTime gt {since}",
            folder_id=folder_id,
        )

    async def start_job(
        self,
        release_key: str,
        robot_ids: list[int] = None,
        jobs_count: int = 1,
        input_arguments: dict = None,
        strategy: str = "ModernJobsCount",
        folder_id: int = None,
    ) -> list[Job]:
        """
        Start a new job.

        Args:
            release_key: The release key (process key)
            robot_ids: List of robot IDs to run on (optional for modern folders)
            jobs_count: Number of jobs to create
            input_arguments: Input arguments for the process
            strategy: Allocation strategy (ModernJobsCount, Specific, etc.)
            folder_id: Folder ID

        Returns:
            List of created Job objects
        """
        start_info = {
            "ReleaseKey": release_key,
            "Strategy": strategy,
            "JobsCount": jobs_count,
        }

        if robot_ids:
            start_info["RobotIds"] = robot_ids
            start_info["Strategy"] = "Specific"

        if input_arguments:
            start_info["InputArguments"] = json.dumps(input_arguments)

        payload = {"startInfo": start_info}

        response = await self._request(
            "POST",
            "/Jobs/UiPath.Server.Configuration.OData.StartJobs",
            json_data=payload,
            folder_id=folder_id or self.folder_id,
        )

        jobs_data = response.get("value", [])
        return [Job(**job) for job in jobs_data]

    async def stop_job(
        self,
        job_id: int,
        strategy: str = "SoftStop",
        folder_id: int = None,
    ) -> bool:
        """
        Stop a running job.

        Args:
            job_id: Job ID to stop
            strategy: Stop strategy (SoftStop or Kill)
            folder_id: Folder ID

        Returns:
            True if successful
        """
        payload = {"strategy": strategy, "jobIds": [job_id]}

        await self._request(
            "POST",
            "/Jobs/UiPath.Server.Configuration.OData.StopJobs",
            json_data=payload,
            folder_id=folder_id or self.folder_id,
        )
        return True

    async def resume_job(self, job_id: int, folder_id: int = None) -> bool:
        """Resume a suspended job."""
        await self._request(
            "POST",
            f"/Jobs({job_id})/UiPath.Server.Configuration.OData.ResumeJob",
            folder_id=folder_id or self.folder_id,
        )
        return True

    # ========================================================================
    # Queues
    # ========================================================================

    async def get_queues(
        self,
        filter_query: str = None,
        top: int = 100,
        folder_id: int = None,
    ) -> list[Queue]:
        """
        List all queues.

        Args:
            filter_query: OData filter query
            top: Maximum number of results
            folder_id: Folder ID

        Returns:
            List of Queue objects
        """
        params = {"$top": top}
        if filter_query:
            params["$filter"] = filter_query

        response = await self._request(
            "GET", "/QueueDefinitions", params=params, folder_id=folder_id or self.folder_id
        )
        odata = ODataResponse(**response)
        return [Queue(**item) for item in odata.value]

    async def get_queue_by_name(self, name: str, folder_id: int = None) -> Optional[Queue]:
        """Get a queue by name."""
        queues = await self.get_queues(
            filter_query=f"Name eq '{name}'", top=1, folder_id=folder_id
        )
        return queues[0] if queues else None

    # ========================================================================
    # Queue Items
    # ========================================================================

    async def get_queue_items(
        self,
        queue_name: str = None,
        status: QueueItemStatus = None,
        filter_query: str = None,
        top: int = 100,
        order_by: str = "CreationTime desc",
        folder_id: int = None,
    ) -> list[QueueItem]:
        """
        List queue items.

        Args:
            queue_name: Filter by queue name
            status: Filter by status
            filter_query: Custom OData filter
            top: Maximum number of results
            order_by: OData ordering
            folder_id: Folder ID

        Returns:
            List of QueueItem objects
        """
        params = {"$top": top, "$orderby": order_by}

        filters = []
        if filter_query:
            filters.append(filter_query)
        if status:
            filters.append(f"Status eq '{status.value}'")

        if filters:
            params["$filter"] = " and ".join(filters)

        endpoint = "/QueueItems"
        if queue_name:
            # Get queue ID first
            queue = await self.get_queue_by_name(queue_name, folder_id)
            if queue:
                current_filter = params.get("$filter", "")
                queue_filter = f"QueueDefinitionId eq {queue.id}"
                params["$filter"] = f"{queue_filter} and {current_filter}" if current_filter else queue_filter

        response = await self._request(
            "GET", endpoint, params=params, folder_id=folder_id or self.folder_id
        )
        odata = ODataResponse(**response)
        return [QueueItem(**item) for item in odata.value]

    async def get_queue_item_by_id(
        self, item_id: int, folder_id: int = None
    ) -> Optional[QueueItem]:
        """Get a queue item by ID."""
        try:
            response = await self._request(
                "GET", f"/QueueItems({item_id})", folder_id=folder_id or self.folder_id
            )
            return QueueItem(**response)
        except OrchestratorError:
            return None

    async def add_queue_item(
        self,
        queue_name: str,
        specific_content: dict[str, Any],
        reference: str = None,
        priority: str = "Normal",
        defer_date: datetime = None,
        due_date: datetime = None,
        folder_id: int = None,
    ) -> QueueItem:
        """
        Add a new item to a queue.

        Args:
            queue_name: Name of the queue
            specific_content: The item's data payload
            reference: Unique reference for the item
            priority: Priority level (Low, Normal, High)
            defer_date: Date after which the item can be processed
            due_date: Deadline for processing
            folder_id: Folder ID

        Returns:
            Created QueueItem object
        """
        item_data = {
            "Name": queue_name,
            "Priority": priority,
            "SpecificContent": specific_content,
        }

        if reference:
            item_data["Reference"] = reference
        if defer_date:
            item_data["DeferDate"] = defer_date.isoformat()
        if due_date:
            item_data["DueDate"] = due_date.isoformat()

        payload = {"itemData": item_data}

        response = await self._request(
            "POST",
            "/Queues/UiPathODataSvc.AddQueueItem",
            json_data=payload,
            folder_id=folder_id or self.folder_id,
        )

        return QueueItem(**response)

    async def add_queue_items_bulk(
        self,
        queue_name: str,
        items: list[dict[str, Any]],
        folder_id: int = None,
    ) -> dict:
        """
        Add multiple items to a queue in bulk.

        Args:
            queue_name: Name of the queue
            items: List of items (each with SpecificContent, optional Reference, Priority)
            folder_id: Folder ID

        Returns:
            Bulk add result
        """
        queue_items = []
        for item in items:
            queue_item = {
                "Name": queue_name,
                "Priority": item.get("Priority", "Normal"),
                "SpecificContent": item.get("SpecificContent", item),
            }
            if "Reference" in item:
                queue_item["Reference"] = item["Reference"]
            queue_items.append(queue_item)

        payload = {"queueItems": queue_items}

        response = await self._request(
            "POST",
            "/Queues/UiPathODataSvc.BulkAddQueueItems",
            json_data=payload,
            folder_id=folder_id or self.folder_id,
        )

        return response

    async def set_queue_item_status(
        self,
        item_id: int,
        status: QueueItemStatus,
        output: dict = None,
        exception_type: str = None,
        exception_reason: str = None,
        folder_id: int = None,
    ) -> bool:
        """
        Set the status of a queue item (mark as successful, failed, etc.).

        Args:
            item_id: Queue item ID
            status: New status
            output: Output data (for successful items)
            exception_type: Exception type (for failed items: Business, Application)
            exception_reason: Exception reason message
            folder_id: Folder ID

        Returns:
            True if successful
        """
        payload = {"Status": status.value}

        if output:
            payload["Output"] = output
        if exception_type:
            payload["ProcessingException"] = {
                "Type": exception_type,
                "Reason": exception_reason or "",
            }

        await self._request(
            "POST",
            f"/QueueItems({item_id})/UiPathODataSvc.SetItemStatus",
            json_data=payload,
            folder_id=folder_id or self.folder_id,
        )
        return True

    # ========================================================================
    # Assets
    # ========================================================================

    async def get_assets(
        self,
        filter_query: str = None,
        top: int = 100,
        folder_id: int = None,
    ) -> list[Asset]:
        """
        List all assets.

        Args:
            filter_query: OData filter query
            top: Maximum number of results
            folder_id: Folder ID

        Returns:
            List of Asset objects
        """
        params = {"$top": top}
        if filter_query:
            params["$filter"] = filter_query

        response = await self._request(
            "GET", "/Assets", params=params, folder_id=folder_id or self.folder_id
        )
        odata = ODataResponse(**response)
        return [Asset(**item) for item in odata.value]

    async def get_asset_by_name(self, name: str, folder_id: int = None) -> Optional[Asset]:
        """Get an asset by name."""
        assets = await self.get_assets(
            filter_query=f"Name eq '{name}'", top=1, folder_id=folder_id
        )
        return assets[0] if assets else None

    async def get_asset_value(
        self, name: str, robot_id: int = None, folder_id: int = None
    ) -> Any:
        """
        Get the value of an asset.

        Args:
            name: Asset name
            robot_id: Robot ID (for per-robot assets)
            folder_id: Folder ID

        Returns:
            Asset value (type depends on asset type)
        """
        params = {"assetName": name}
        if robot_id:
            params["robotId"] = robot_id

        response = await self._request(
            "GET",
            "/Assets/UiPath.Server.Configuration.OData.GetRobotAsset",
            params=params,
            folder_id=folder_id or self.folder_id,
        )

        # Return the appropriate value based on type
        value_type = response.get("ValueType")
        if value_type == "Text":
            return response.get("StringValue")
        elif value_type == "Integer":
            return response.get("IntValue")
        elif value_type == "Bool":
            return response.get("BoolValue")
        elif value_type == "Credential":
            return {
                "username": response.get("CredentialUsername"),
                "password": response.get("CredentialPassword"),
            }
        else:
            return response.get("Value") or response.get("StringValue")

    async def update_asset(
        self,
        name: str,
        value: Any,
        value_type: AssetType = None,
        folder_id: int = None,
    ) -> Asset:
        """
        Update an asset's value.

        Args:
            name: Asset name
            value: New value
            value_type: Value type (auto-detected if not provided)
            folder_id: Folder ID

        Returns:
            Updated Asset object
        """
        # Get existing asset
        asset = await self.get_asset_by_name(name, folder_id)
        if not asset:
            raise OrchestratorError(f"Asset '{name}' not found")

        # Determine value type
        if value_type is None:
            if isinstance(value, bool):
                value_type = AssetType.BOOL
            elif isinstance(value, int):
                value_type = AssetType.INTEGER
            else:
                value_type = AssetType.TEXT

        # Build update payload
        payload = {"Name": name, "ValueScope": "Global", "ValueType": value_type.value}

        if value_type == AssetType.TEXT:
            payload["StringValue"] = str(value)
        elif value_type == AssetType.INTEGER:
            payload["IntValue"] = int(value)
        elif value_type == AssetType.BOOL:
            payload["BoolValue"] = bool(value)
        else:
            payload["Value"] = str(value)

        response = await self._request(
            "PUT",
            f"/Assets({asset.id})",
            json_data=payload,
            folder_id=folder_id or self.folder_id,
        )

        return Asset(**response)

    # ========================================================================
    # Machines
    # ========================================================================

    async def get_machines(
        self,
        filter_query: str = None,
        top: int = 100,
    ) -> list[Machine]:
        """
        List all machines.

        Args:
            filter_query: OData filter query
            top: Maximum number of results

        Returns:
            List of Machine objects
        """
        params = {"$top": top}
        if filter_query:
            params["$filter"] = filter_query

        response = await self._request("GET", "/Machines", params=params)
        odata = ODataResponse(**response)
        return [Machine(**item) for item in odata.value]

    # ========================================================================
    # Logs
    # ========================================================================

    async def get_logs(
        self,
        filter_query: str = None,
        top: int = 100,
        order_by: str = "TimeStamp desc",
        job_key: str = None,
        level: str = None,
        folder_id: int = None,
    ) -> list[RobotLog]:
        """
        Get robot execution logs.

        Args:
            filter_query: OData filter query
            top: Maximum number of results
            order_by: OData ordering
            job_key: Filter by job key
            level: Filter by log level (Info, Warn, Error, Fatal)
            folder_id: Folder ID

        Returns:
            List of RobotLog objects
        """
        params = {"$top": top, "$orderby": order_by}

        filters = []
        if filter_query:
            filters.append(filter_query)
        if job_key:
            filters.append(f"JobKey eq '{job_key}'")
        if level:
            filters.append(f"Level eq '{level}'")

        if filters:
            params["$filter"] = " and ".join(filters)

        response = await self._request(
            "GET", "/RobotLogs", params=params, folder_id=folder_id or self.folder_id
        )
        odata = ODataResponse(**response)
        return [RobotLog(**item) for item in odata.value]

    async def get_job_logs(
        self, job_key: str, level: str = None, folder_id: int = None
    ) -> list[RobotLog]:
        """Get all logs for a specific job."""
        return await self.get_logs(
            job_key=job_key, level=level, top=1000, folder_id=folder_id
        )

    async def get_error_logs(
        self, hours: int = 24, folder_id: int = None
    ) -> list[RobotLog]:
        """Get error and fatal logs from the last N hours."""
        from datetime import timedelta

        since = (datetime.utcnow() - timedelta(hours=hours)).isoformat() + "Z"
        return await self.get_logs(
            filter_query=f"(Level eq 'Error' or Level eq 'Fatal') and TimeStamp gt {since}",
            folder_id=folder_id,
        )

    # ========================================================================
    # Schedules
    # ========================================================================

    async def get_schedules(
        self,
        filter_query: str = None,
        top: int = 100,
        folder_id: int = None,
    ) -> list[Schedule]:
        """
        List all schedules.

        Args:
            filter_query: OData filter query
            top: Maximum number of results
            folder_id: Folder ID

        Returns:
            List of Schedule objects
        """
        params = {"$top": top}
        if filter_query:
            params["$filter"] = filter_query

        response = await self._request(
            "GET", "/ProcessSchedules", params=params, folder_id=folder_id or self.folder_id
        )
        odata = ODataResponse(**response)
        return [Schedule(**item) for item in odata.value]

    async def enable_schedule(self, schedule_id: int, folder_id: int = None) -> bool:
        """Enable a schedule."""
        await self._request(
            "POST",
            f"/ProcessSchedules({schedule_id})/UiPath.Server.Configuration.OData.SetEnabled",
            json_data={"enabled": True},
            folder_id=folder_id or self.folder_id,
        )
        return True

    async def disable_schedule(self, schedule_id: int, folder_id: int = None) -> bool:
        """Disable a schedule."""
        await self._request(
            "POST",
            f"/ProcessSchedules({schedule_id})/UiPath.Server.Configuration.OData.SetEnabled",
            json_data={"enabled": False},
            folder_id=folder_id or self.folder_id,
        )
        return True

    async def create_schedule(
        self,
        name: str,
        release_name: str,
        cron_expression: str,
        timezone: str = "UTC",
        enabled: bool = True,
        stop_strategy: str = "SoftStop",
        stop_after_minutes: int = 720,
        input_arguments: dict = None,
        folder_id: int = None,
    ) -> Schedule:
        """
        Create a new process schedule.

        Args:
            name: Display name for the schedule
            release_name: Name of the process/release to schedule
            cron_expression: Quartz cron expression (e.g. '0 0 9 * * ? *' for daily at 09:00)
            timezone: Windows timezone ID (default: 'UTC')
            enabled: Whether to activate the schedule immediately (default: True)
            stop_strategy: How to stop the job - 'SoftStop' or 'Kill' (default: 'SoftStop')
            stop_after_minutes: Minutes after which to stop the job (default: 720 = 12h)
            input_arguments: Optional dict of input arguments for the process
            folder_id: Folder ID where the process lives

        Returns:
            Created Schedule object
        """
        process = await self.get_process_by_name(release_name, folder_id=folder_id)
        if not process:
            raise OrchestratorError(message=f"Process '{release_name}' not found")

        payload = {
            "Name": name,
            "Enabled": enabled,
            "ReleaseId": process.id,
            "ReleaseKey": process.key,
            "StartProcessCron": cron_expression,
            "TimeZoneId": timezone,
            "StartStrategy": 0,
            "RuntimeType": "Unattended",
            "StopStrategy": stop_strategy,
            "StopProcessExpression": str(stop_after_minutes * 60),
            "KillProcessExpression": "3600",
            "UseCalendar": False,
            "ResumeOnSameContext": False,
            "RunAsMe": False,
            "ConsecutiveJobFailuresThreshold": 0,
            "JobFailuresGracePeriodInHours": 0,
        }

        if input_arguments:
            import json
            payload["InputArguments"] = json.dumps(input_arguments)

        response = await self._request(
            "POST",
            "/ProcessSchedules",
            json_data=payload,
            folder_id=folder_id or self.folder_id,
        )
        return Schedule(**response)

    # ========================================================================
    # Storage Buckets
    # ========================================================================

    async def get_storage_buckets(
        self,
        filter_query: str = None,
        top: int = 100,
        folder_id: int = None,
    ) -> list[StorageBucket]:
        """List all storage buckets in a folder."""
        params: dict = {}
        if filter_query:
            params["$filter"] = filter_query

        effective_folder_id = folder_id or self.folder_id
        response = await self._request(
            "GET",
            "/Buckets",
            params=params if params else None,
            folder_id=effective_folder_id,
        )
        # Handle both OData wrapped and plain list responses
        if "value" in response:
            odata = ODataResponse(**response)
            items = odata.value
        else:
            items = response if isinstance(response, list) else []
        return [StorageBucket(**item) for item in items]

    async def get_storage_bucket_by_name(
        self, name: str, folder_id: int = None
    ) -> Optional[StorageBucket]:
        """Get a storage bucket by name."""
        buckets = await self.get_storage_buckets(folder_id=folder_id)
        for bucket in buckets:
            if bucket.name == name:
                return bucket
        return None

    async def list_bucket_files(
        self,
        bucket_name: str,
        prefix: str = "/",
        recursive: bool = False,
        folder_id: int = None,
    ) -> list[StorageBucketFile]:
        """List files in a storage bucket."""
        bucket = await self.get_storage_bucket_by_name(bucket_name, folder_id=folder_id)
        if not bucket:
            raise OrchestratorError(message=f"Storage bucket '{bucket_name}' not found")

        params: dict = {
            "directory": prefix,
            "recursive": str(recursive).lower(),
        }
        response = await self._request(
            "GET",
            f"/Buckets({bucket.id})/UiPath.Server.Configuration.OData.GetFiles",
            params=params,
            folder_id=folder_id or self.folder_id,
        )
        odata = ODataResponse(**response)
        return [StorageBucketFile(**item) for item in odata.value]

    async def get_bucket_file_download_url(
        self,
        bucket_name: str,
        file_path: str,
        folder_id: int = None,
    ) -> str:
        """Get a download URL for a file in a storage bucket."""
        bucket = await self.get_storage_bucket_by_name(bucket_name, folder_id=folder_id)
        if not bucket:
            raise OrchestratorError(message=f"Storage bucket '{bucket_name}' not found")

        response = await self._request(
            "GET",
            f"/Buckets({bucket.id})/UiPath.Server.Configuration.OData.GetReadUri",
            params={"path": file_path},
            folder_id=folder_id or self.folder_id,
        )
        return response.get("Uri") or response.get("value", "")

    async def read_bucket_file(
        self,
        bucket_name: str,
        file_path: str,
        folder_id: int = None,
    ) -> dict:
        """
        Read the content of a file from a storage bucket directly into memory.

        The file is never written to disk — content is fetched via a temporary
        signed URL and returned immediately. Nothing persists locally.

        Args:
            bucket_name: Name of the storage bucket
            file_path: Path of the file within the bucket
            folder_id: Folder ID where the bucket is located

        Returns:
            Dict with file_path, content, content_type, and size
        """
        import httpx

        download_url = await self.get_bucket_file_download_url(bucket_name, file_path, folder_id=folder_id)
        if not download_url:
            raise OrchestratorError(message=f"Could not get download URL for '{file_path}' in bucket '{bucket_name}'")

        token = await self._get_token()
        async with httpx.AsyncClient(verify=self.verify_ssl, timeout=self.timeout) as c:
            response = await c.get(download_url, headers={"Authorization": f"Bearer {token}"})
            response.raise_for_status()
            content = response.text
            content_type = response.headers.get("content-type", "")
            size = len(response.content)

        return {
            "file_path": file_path,
            "content": content,
            "content_type": content_type,
            "size": size,
        }

    async def delete_bucket_file(
        self,
        bucket_name: str,
        file_path: str,
        folder_id: int = None,
    ) -> bool:
        """Delete a file from a storage bucket."""
        bucket = await self.get_storage_bucket_by_name(bucket_name, folder_id=folder_id)
        if not bucket:
            raise OrchestratorError(message=f"Storage bucket '{bucket_name}' not found")

        await self._request(
            "DELETE",
            f"/Buckets({bucket.id})/UiPath.Server.Configuration.OData.DeleteFile",
            params={"path": file_path},
            folder_id=folder_id or self.folder_id,
        )
        return True

    # ========================================================================
    # Utility Methods
    # ========================================================================

    async def health_check(self) -> dict:
        """
        Check Orchestrator connectivity and get basic info.

        Returns:
            Dict with connection status and info
        """
        try:
            folders = await self.get_folders(top=1)
            return {
                "status": "connected",
                "url": self.base_url,
                "folders_accessible": len(folders) > 0,
            }
        except OrchestratorError as e:
            return {
                "status": "error",
                "url": self.base_url,
                "error": str(e),
            }

    async def get_dashboard_summary(self, folder_id: int = None) -> dict:
        """
        Get a summary of the current Orchestrator state.

        Returns:
            Dict with counts of jobs, queue items, etc.
        """
        running_jobs = await self.get_running_jobs(folder_id)
        pending_jobs = await self.get_pending_jobs(folder_id)
        faulted_jobs = await self.get_faulted_jobs(hours=24, folder_id=folder_id)
        robots = await self.get_robots(folder_id=folder_id)
        queues = await self.get_queues(folder_id=folder_id)

        # Get queue item counts
        new_items = await self.get_queue_items(
            status=QueueItemStatus.NEW, top=1000, folder_id=folder_id
        )
        failed_items = await self.get_queue_items(
            status=QueueItemStatus.FAILED, top=1000, folder_id=folder_id
        )

        return {
            "jobs": {
                "running": len(running_jobs),
                "pending": len(pending_jobs),
                "faulted_24h": len(faulted_jobs),
            },
            "robots": {
                "total": len(robots),
                "connected": len([r for r in robots if r.is_connected]),
            },
            "queues": {
                "total": len(queues),
                "new_items": len(new_items),
                "failed_items": len(failed_items),
            },
        }
