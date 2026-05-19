# RPAOrch MCP Server 🤖

A **Model Context Protocol (MCP)** server that exposes UiPath Orchestrator functionality to AI agents. Designed specifically for **RPA developers** to manage and monitor their automation processes through natural language interactions.

## 🎯 Key Features

This MCP server provides comprehensive access to UiPath Orchestrator, enabling AI agents to:

### 🔐 Smart Token Management
- **Automatic Authentication**: Login with username/password
- **Token Caching**: Avoids unnecessary token requests
- **Auto Refresh**: Renews token before expiration
- **JWT Validation**: Checks token validity before API calls

### 📊 Monitoring & Dashboards
- **Health Check**: Verify Orchestrator connectivity
- **Dashboard Summary**: Get real-time overview of jobs, robots, and queues

### 🤖 Robot Management
- List all robots and their connection status
- Get robot details by name or ID
- Filter robots by type (Unattended, Attended, etc.)

### 📦 Process Management
- List all deployed processes/releases
- Get process details and versions
- Start jobs with custom input arguments

### ⚡ Job Control
- **Start Jobs**: Trigger processes with input arguments
- **Stop Jobs**: Graceful (SoftStop) or immediate (Kill) termination
- **Monitor Jobs**: Track running, pending, and faulted jobs
- **Resume Jobs**: Continue suspended job executions

### 📋 Queue Operations
- List and manage queues
- **Add Queue Items**: Single or bulk item insertion
- **Monitor Queue Items**: Track New, InProgress, Failed, Successful items
- Essential for queue-based automation triggers

### 🔐 Asset Management
- List and search assets
- **Read Asset Values**: Get configuration values, credentials
- **Update Assets**: Modify asset values in real-time

### 📜 Log Analysis
- Get execution logs with filtering
- **Job Logs**: Full log history for specific jobs
- **Error Logs**: Critical errors from the last N hours
- Essential for troubleshooting and debugging

### 📅 Schedule Management
- List all triggers and schedules
- **Enable/Disable Schedules**: Control automation timing
- **Create Schedules**: Define new cron-based triggers with Quartz expressions

### 🗄️ Storage Bucket Management
- List all storage buckets in a folder
- **Browse Files**: List files inside buckets with optional recursive traversal
- **Download Links**: Generate temporary signed URLs for files
- **Read Files**: Read file content directly into memory without local persistence
- **Delete Files**: Remove files from storage buckets

### 🖥️ Machine Management
- List registered machines
- View license slots and machine types

## 🚀 Quick Start

### Prerequisites

- Python 3.10 or higher
- Access to a UiPath Orchestrator instance
- Orchestrator credentials (username/password) OR Bearer Token (JWT)

### Installation

1. **Clone the repository**:
```bash
git clone https://github.com/your-username/orchestrator-mcp-server.git
cd orchestrator-mcp-server
```

2. **Create virtual environment**:
```bash
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate
```

3. **Install dependencies**:
```bash
pip install -e .
# or
pip install -r requirements.txt
```

4. **Configure environment**:
```bash
cp env.example .env
# Edit .env with your Orchestrator credentials
```

### Configuration

Create a `.env` file with your Orchestrator settings:

```env
# Orchestrator Base URL
ORCHESTRATOR_URL=your_orch_url

# ============================================
# Authentication - Choose ONE of the options:
# ============================================

# Option 1: Username/Password (Recommended)
# Automatic token management - no manual refresh needed!
ORCHESTRATOR_USERNAME=your_username
ORCHESTRATOR_PASSWORD=your_password
ORCHESTRATOR_TENANT=Default

# Option 2: Static Bearer Token (Manual)
# ORCHESTRATOR_TOKEN=eyJhbGciOiJSUzI1NiIs...your_full_token_here

# ============================================
# Optional Settings
# ============================================
ORCHESTRATOR_FOLDER_ID=123
ORCHESTRATOR_FOLDER_NAME=MyFolder
ORCHESTRATOR_TIMEOUT=30
ORCHESTRATOR_VERIFY_SSL=true
```

### Authentication Methods

#### Option 1: Username/Password (Recommended) ✅

The server automatically:
- Authenticates on first API call
- Caches the token to avoid unnecessary requests
- Refreshes token 5 minutes before expiration
- No manual intervention needed!

#### Option 2: Static Token

If you prefer manual token management:
1. Login to your Orchestrator instance
2. Open browser DevTools (F12) → Network tab
3. Make any action in Orchestrator
4. Copy the `Authorization` header value (without "Bearer " prefix)

⚠️ **Note**: Tokens expire (usually after 1 hour). You'll need to manually refresh.

### Running the Server

```bash
# Using the installed command (stdio transport)
orchestrator-mcp

# SSE transport (HTTP server on port 3000)
orchestrator-mcp-sse

# Or directly with Python
python -m orchestrator_mcp.server
```

## 🔌 Integration with AI Agents

### Cursor IDE

Add to your Cursor MCP settings (`.cursor/mcp.json`):

**Option A — stdio transport (recommended for local use)**:

```json
{
  "mcpServers": {
    "RPAOrchMcpServer": {
      "command": "python",
      "args": ["-m", "orchestrator_mcp.server"],
      "cwd": "/path/to/rpaorch-mcp-server",
      "env": {
        "ORCHESTRATOR_URL": "your_orch_url",
        "ORCHESTRATOR_USERNAME": "your_username",
        "ORCHESTRATOR_PASSWORD": "your_password",
        "ORCHESTRATOR_TENANT": "your_folder_name"
      }
    }
  }
}
```

**Option B — SSE transport (for multi-user or remote deployments)**:

Start the SSE server first:
```bash
orchestrator-mcp-sse  # listens on http://localhost:3000/sse
```

Then point your MCP client at the SSE endpoint:
```json
{
  "mcpServers": {
    "orchestrator": {
      "url": "http://localhost:3000/sse"
    }
  }
}
```
## 📚 Available Tools

### Authentication & Token

| Tool | Description |
|------|-------------|
| `get_token_status` | Check token validity and expiration time |
| `refresh_token` | Force refresh the authentication token |
| `authenticate` | Authenticate with username/password |

### Dashboard & Health

| Tool | Description |
|------|-------------|
| `orchestrator_health_check` | Check Orchestrator connectivity |
| `orchestrator_dashboard` | Get summary of jobs, robots, queues |

### Robots

| Tool | Description |
|------|-------------|
| `list_robots` | List all robots in a folder |
| `get_robot` | Get robot details by name or ID |

### Processes

| Tool | Description |
|------|-------------|
| `list_processes` | List all deployed processes |
| `get_process` | Get process details by name |

### Jobs

| Tool | Description |
|------|-------------|
| `list_jobs` | List jobs with filters (state, process) |
| `get_job` | Get job details by ID or key |
| `get_running_jobs` | Get currently running jobs |
| `get_faulted_jobs` | Get failed jobs (last N hours) |
| `start_job` | Start a new job with input arguments |
| `stop_job` | Stop a running job (SoftStop/Kill) |
| `resume_job` | Resume a suspended job |

### Queues & Items

| Tool | Description |
|------|-------------|
| `list_queues` | List all queues |
| `get_queue` | Get queue details by name |
| `list_queue_items` | List items with status filter |
| `get_queue_item` | Get item details by ID |
| `add_queue_item` | Add single item to queue |
| `add_queue_items_bulk` | Add multiple items at once |
| `get_failed_queue_items` | Get failed items for review |

### Assets

| Tool | Description |
|------|-------------|
| `list_assets` | List all assets |
| `get_asset` | Get asset with full details |
| `get_asset_value` | Get just the asset value |
| `update_asset` | Update asset value |

### Logs

| Tool | Description |
|------|-------------|
| `get_logs` | Get logs with filters |
| `get_job_logs` | Get all logs for a job |
| `get_error_logs` | Get errors from last N hours |

### Schedules

| Tool | Description |
|------|-------------|
| `list_schedules` | List all schedules/triggers |
| `enable_schedule` | Enable a schedule |
| `disable_schedule` | Disable a schedule |
| `create_schedule` | Create a new schedule with a Quartz cron expression |

### Storage Buckets

| Tool | Description |
|------|-------------|
| `list_storage_buckets` | List all storage buckets in a folder |
| `list_bucket_files` | List files in a bucket (supports path prefix & recursive) |
| `get_bucket_file_url` | Get a temporary signed download URL for a file |
| `read_bucket_file` | Read a file's content directly into memory |
| `delete_bucket_file` | Delete a file from a storage bucket |

### Machines & Folders

| Tool | Description |
|------|-------------|
| `list_machines` | List registered machines |
| `list_folders` | List organization folders |

## 💡 Example Use Cases

### 1. Morning Health Check
```
🇹🇷 "Orchestrator'ın durumunu kontrol et ve son 24 saatteki hatalı job'ları listele"
🇬🇧 "Check Orchestrator status and list faulted jobs from the last 24 hours"
```

### 2. Start a Process with Arguments
```
🇹🇷 "InvoiceProcessor sürecini başlat, InvoiceNumber=INV-2024-001 ve Priority=High argumentleri ile"
🇬🇧 "Start the InvoiceProcessor process with arguments InvoiceNumber=INV-2024-001 and Priority=High"
```

### 3. Queue Item Management
```
🇹🇷 "PaymentQueue kuyruğuna yeni bir item ekle: CustomerID=12345, Amount=150.00, Currency=TRY"
🇬🇧 "Add a new item to PaymentQueue: CustomerID=12345, Amount=150.00, Currency=TRY"
```

### 4. Troubleshoot Failed Jobs
```
🇹🇷 "Son başarısız job'un loglarını getir ve hata nedenini analiz et"
🇬🇧 "Get logs from the last faulted job and analyze the root cause of the error"
```

### 5. Batch Queue Operations
```
🇹🇷 "Excel'deki müşteri listesini PaymentQueue'ya toplu olarak ekle"
🇬🇧 "Bulk-add the customer list from Excel into PaymentQueue"
```

### 6. Asset Management
```
🇹🇷 "MaxRetryCount asset değerini 5'e güncelle"
🇬🇧 "Update the MaxRetryCount asset value to 5"
```

### 7. Schedule Control
```
🇹🇷 "DailyReport schedule'ını devre dışı bırak"
🇬🇧 "Disable the DailyReport schedule"
```

## 🛠️ Development

### Project Structure

```
rpaorch-mcp-server/
├── src/
│   └── orchestrator_mcp/
│       ├── __init__.py      # Package init
│       ├── auth.py          # Token management & authentication
│       ├── client.py        # Orchestrator API client
│       ├── models.py        # Pydantic data models
│       └── server.py        # MCP server implementation (stdio + SSE)
├── pyproject.toml           # Project configuration
├── mcp-config.json          # MCP SSE client config example
├── requirements.txt         # Dependencies
├── env.example              # Environment template
└── README.md               # This file
```

### Running Tests

```bash
pip install -e ".[dev]"
pytest
```

### Code Formatting

```bash
black src/
ruff check src/ --fix
```

## 🔒 Security Notes

- **Never commit `.env` files** with real credentials
- **Use Username/Password auth** for automatic token management
- Tokens are automatically refreshed before expiration
- Use **folder-level permissions** to limit scope
- Consider creating a **service account** for production use
- Store credentials securely (environment variables, secrets manager)

## 📋 API Compatibility

This MCP server is compatible with:
- UiPath Orchestrator 2020.10+
- UiPath Orchestrator 2021.10+
- UiPath Orchestrator 2022.10+
- UiPath Orchestrator 2023.10+
- UiPath Automation Cloud

## 🤝 Contributing

1. Fork the repository
2. Create a feature branch
3. Make your changes
4. Run tests and linting
5. Submit a pull request

## 📄 License

MIT License - See LICENSE file for details.

---

**Built with ❤️ for the RPA Developer community**
