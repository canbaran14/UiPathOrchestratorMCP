"""
Pydantic models for UiPath Orchestrator API responses and requests.
"""

from datetime import datetime
from enum import Enum
from typing import Any, Optional

from pydantic import BaseModel, Field


# ============================================================================
# Enums
# ============================================================================


class JobState(str, Enum):
    """UiPath Job states"""

    PENDING = "Pending"
    RUNNING = "Running"
    STOPPING = "Stopping"
    TERMINATING = "Terminating"
    FAULTED = "Faulted"
    SUCCESSFUL = "Successful"
    STOPPED = "Stopped"
    SUSPENDED = "Suspended"
    RESUMED = "Resumed"


class RobotType(str, Enum):
    """UiPath Robot types"""

    NONPRODUCTION = "NonProduction"
    ATTENDED = "Attended"
    UNATTENDED = "Unattended"
    STUDIO = "Studio"
    DEVELOPMENT = "Development"
    STUDIOX = "StudioX"
    HEADLESS = "Headless"
    STUDIOPROTRIAL = "StudioProTrial"
    TESTAUTOMATION = "TestAutomation"


class QueueItemStatus(str, Enum):
    """Queue Item processing status"""

    NEW = "New"
    INPROGRESS = "InProgress"
    FAILED = "Failed"
    SUCCESSFUL = "Successful"
    ABANDONED = "Abandoned"
    RETRIED = "Retried"
    DELETED = "Deleted"


class AssetType(str, Enum):
    """Asset value types"""

    TEXT = "Text"
    INTEGER = "Integer"
    BOOL = "Bool"
    CREDENTIAL = "Credential"
    WINDOWS_CREDENTIAL = "WindowsCredential"
    KEY_VALUE_LIST = "KeyValueList"


class LogLevel(str, Enum):
    """Robot log levels"""

    TRACE = "Trace"
    INFO = "Info"
    WARN = "Warn"
    ERROR = "Error"
    FATAL = "Fatal"


# ============================================================================
# Response Models
# ============================================================================


class Robot(BaseModel):
    """UiPath Robot information"""

    id: int = Field(alias="Id")
    name: str = Field(alias="Name")
    machine_name: Optional[str] = Field(None, alias="MachineName")
    description: Optional[str] = Field(None, alias="Description")
    type: Optional[RobotType] = Field(None, alias="Type")
    is_connected: Optional[bool] = Field(None, alias="IsConnected")
    license_key: Optional[str] = Field(None, alias="LicenseKey")
    machine_id: Optional[int] = Field(None, alias="MachineId")

    class Config:
        populate_by_name = True


class Process(BaseModel):
    """UiPath Process (Release) information"""

    id: int = Field(alias="Id")
    key: str = Field(alias="Key")
    name: str = Field(alias="Name")
    process_key: Optional[str] = Field(None, alias="ProcessKey")
    process_version: Optional[str] = Field(None, alias="ProcessVersion")
    description: Optional[str] = Field(None, alias="Description")
    is_latest_version: Optional[bool] = Field(None, alias="IsLatestVersion")
    environment_id: Optional[int] = Field(None, alias="EnvironmentId")
    environment_name: Optional[str] = Field(None, alias="EnvironmentName")
    entry_point_id: Optional[int] = Field(None, alias="EntryPointId")

    class Config:
        populate_by_name = True


class Job(BaseModel):
    """UiPath Job information"""

    id: int = Field(alias="Id")
    key: str = Field(alias="Key")
    state: JobState = Field(alias="State")
    start_time: Optional[datetime] = Field(None, alias="StartTime")
    end_time: Optional[datetime] = Field(None, alias="EndTime")
    source: Optional[str] = Field(None, alias="Source")
    source_type: Optional[str] = Field(None, alias="SourceType")
    batch_execution_key: Optional[str] = Field(None, alias="BatchExecutionKey")
    info: Optional[str] = Field(None, alias="Info")
    creation_time: Optional[datetime] = Field(None, alias="CreationTime")
    starting_schedule_id: Optional[int] = Field(None, alias="StartingScheduleId")
    release_name: Optional[str] = Field(None, alias="ReleaseName")
    release_version_id: Optional[int] = Field(None, alias="ReleaseVersionId")
    host_machine_name: Optional[str] = Field(None, alias="HostMachineName")
    machine_name: Optional[str] = Field(None, alias="MachineName")
    robot_name: Optional[str] = Field(None, alias="Robot.Name")
    input_arguments: Optional[str] = Field(None, alias="InputArguments")
    output_arguments: Optional[str] = Field(None, alias="OutputArguments")

    class Config:
        populate_by_name = True


class Folder(BaseModel):
    """UiPath Folder (Organization Unit) information"""

    id: int = Field(alias="Id")
    key: Optional[str] = Field(None, alias="Key")
    display_name: str = Field(alias="DisplayName")
    fully_qualified_name: Optional[str] = Field(None, alias="FullyQualifiedName")
    description: Optional[str] = Field(None, alias="Description")
    is_active: Optional[bool] = Field(None, alias="IsActive")
    parent_id: Optional[int] = Field(None, alias="ParentId")
    feed_type: Optional[str] = Field(None, alias="FeedType")

    class Config:
        populate_by_name = True


class Queue(BaseModel):
    """UiPath Queue information"""

    id: int = Field(alias="Id")
    name: str = Field(alias="Name")
    description: Optional[str] = Field(None, alias="Description")
    max_number_of_retries: Optional[int] = Field(None, alias="MaxNumberOfRetries")
    accept_automatically_retry: Optional[bool] = Field(None, alias="AcceptAutomaticallyRetry")
    enforce_unique_reference: Optional[bool] = Field(None, alias="EnforceUniqueReference")
    creation_time: Optional[datetime] = Field(None, alias="CreationTime")
    release_id: Optional[int] = Field(None, alias="ReleaseId")

    class Config:
        populate_by_name = True


class QueueItem(BaseModel):
    """UiPath Queue Item information"""

    id: int = Field(alias="Id")
    queue_definition_id: int = Field(alias="QueueDefinitionId")
    status: QueueItemStatus = Field(alias="Status")
    reference: Optional[str] = Field(None, alias="Reference")
    priority: Optional[str] = Field(None, alias="Priority")
    specific_content: Optional[dict[str, Any]] = Field(None, alias="SpecificContent")
    output: Optional[dict[str, Any]] = Field(None, alias="Output")
    analytics_data: Optional[dict[str, Any]] = Field(None, alias="AnalyticsData")
    progress: Optional[str] = Field(None, alias="Progress")
    creation_time: Optional[datetime] = Field(None, alias="CreationTime")
    start_processing_time: Optional[datetime] = Field(None, alias="StartProcessingTime")
    end_processing_time: Optional[datetime] = Field(None, alias="EndProcessingTime")
    retry_number: Optional[int] = Field(None, alias="RetryNumber")
    review_status: Optional[str] = Field(None, alias="ReviewStatus")
    robot_name: Optional[str] = Field(None, alias="Robot.Name")
    processing_exception_type: Optional[str] = Field(None, alias="ProcessingException.Type")
    processing_exception_reason: Optional[str] = Field(None, alias="ProcessingException.Reason")

    class Config:
        populate_by_name = True


class Asset(BaseModel):
    """UiPath Asset information"""

    id: int = Field(alias="Id")
    name: str = Field(alias="Name")
    value_scope: Optional[str] = Field(None, alias="ValueScope")
    value_type: Optional[AssetType] = Field(None, alias="ValueType")
    value: Optional[str] = Field(None, alias="Value")
    string_value: Optional[str] = Field(None, alias="StringValue")
    int_value: Optional[int] = Field(None, alias="IntValue")
    bool_value: Optional[bool] = Field(None, alias="BoolValue")
    credential_username: Optional[str] = Field(None, alias="CredentialUsername")
    description: Optional[str] = Field(None, alias="Description")
    can_be_deleted: Optional[bool] = Field(None, alias="CanBeDeleted")

    class Config:
        populate_by_name = True


class Machine(BaseModel):
    """UiPath Machine information"""

    id: int = Field(alias="Id")
    key: Optional[str] = Field(None, alias="Key")
    name: str = Field(alias="Name")
    description: Optional[str] = Field(None, alias="Description")
    type: Optional[str] = Field(None, alias="Type")
    non_production_slots: Optional[int] = Field(None, alias="NonProductionSlots")
    unattended_slots: Optional[int] = Field(None, alias="UnattendedSlots")
    headless_slots: Optional[int] = Field(None, alias="HeadlessSlots")
    license_key: Optional[str] = Field(None, alias="LicenseKey")

    class Config:
        populate_by_name = True


class RobotLog(BaseModel):
    """UiPath Robot Log entry"""

    id: int = Field(alias="Id")
    level: LogLevel = Field(alias="Level")
    message: str = Field(alias="Message")
    timestamp: datetime = Field(alias="TimeStamp")
    robot_name: Optional[str] = Field(None, alias="RobotName")
    machine_name: Optional[str] = Field(None, alias="MachineName")
    process_name: Optional[str] = Field(None, alias="ProcessName")
    job_key: Optional[str] = Field(None, alias="JobKey")
    window_title: Optional[str] = Field(None, alias="WindowsIdentity")
    raw_message: Optional[str] = Field(None, alias="RawMessage")

    class Config:
        populate_by_name = True


class Schedule(BaseModel):
    """UiPath Schedule information"""

    id: int = Field(alias="Id")
    name: str = Field(alias="Name")
    enabled: bool = Field(alias="Enabled")
    release_id: Optional[int] = Field(None, alias="ReleaseId")
    release_key: Optional[str] = Field(None, alias="ReleaseKey")
    release_name: Optional[str] = Field(None, alias="ReleaseName")
    start_process_cron: Optional[str] = Field(None, alias="StartProcessCron")
    start_process_cron_details: Optional[str] = Field(None, alias="StartProcessCronDetails")
    next_run_time: Optional[datetime] = Field(None, alias="StartProcessNextOccurrence")
    timezone_id: Optional[str] = Field(None, alias="TimeZoneId")
    stop_after_minutes: Optional[int] = Field(None, alias="StopAfterMinutes")
    stop_strategy: Optional[str] = Field(None, alias="StopStrategy")
    input_arguments: Optional[str] = Field(None, alias="InputArguments")

    class Config:
        populate_by_name = True


class StorageBucket(BaseModel):
    """UiPath Storage Bucket information"""

    id: int = Field(alias="Id")
    name: str = Field(alias="Name")
    description: Optional[str] = Field(None, alias="Description")
    storage_provider: Optional[str] = Field(None, alias="StorageProvider")
    storage_parameters: Optional[str] = Field(None, alias="StorageParameters")
    readonly: Optional[bool] = Field(None, alias="Readonly")

    class Config:
        populate_by_name = True


class StorageBucketFile(BaseModel):
    """File entry within a Storage Bucket"""

    full_path: str = Field(alias="FullPath")
    name: Optional[str] = Field(None, alias="Name")
    size: Optional[int] = Field(None, alias="Size")
    last_modified: Optional[datetime] = Field(None, alias="LastModified")
    content_type: Optional[str] = Field(None, alias="ContentType")
    is_directory: Optional[bool] = Field(False, alias="IsDirectory")

    class Config:
        populate_by_name = True


# ============================================================================
# Request Models
# ============================================================================


class StartJobRequest(BaseModel):
    """Request to start a new job"""

    release_key: str
    robot_ids: Optional[list[int]] = None
    jobs_count: int = 1
    strategy: str = "Specific"  # Specific, JobsCount, RobotCount, ModernJobsCount
    input_arguments: Optional[dict[str, Any]] = None
    machine_robot_ids: Optional[list[dict[str, int]]] = None


class AddQueueItemRequest(BaseModel):
    """Request to add a queue item"""

    queue_name: str
    specific_content: dict[str, Any]
    reference: Optional[str] = None
    priority: str = "Normal"  # Low, Normal, High
    defer_date: Optional[datetime] = None
    due_date: Optional[datetime] = None


class SetQueueItemStatusRequest(BaseModel):
    """Request to set queue item status"""

    item_id: int
    status: QueueItemStatus
    output: Optional[dict[str, Any]] = None
    exception_type: Optional[str] = None
    exception_reason: Optional[str] = None


class UpdateAssetRequest(BaseModel):
    """Request to update an asset value"""

    asset_name: str
    value_type: AssetType
    value: Any


# ============================================================================
# OData Response Wrapper
# ============================================================================


class ODataResponse(BaseModel):
    """Generic OData response wrapper"""

    odata_context: Optional[str] = Field(None, alias="@odata.context")
    odata_count: Optional[int] = Field(None, alias="@odata.count")
    value: list[dict[str, Any]] = Field(default_factory=list)

    class Config:
        populate_by_name = True
