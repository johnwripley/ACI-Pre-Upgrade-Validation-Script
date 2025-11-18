# Architecture Overview

## System Components

### 1. Orchestrator (`orchestrator.py`)
Main entry point for running validations across multiple fabrics.

**Key Responsibilities:**
- Loads configuration from YAML
- Manages parallel execution using ThreadPoolExecutor
- Coordinates credential retrieval via GetPASS
- Creates execution sessions with timestamps
- Collects and stores results

**Key Classes:**
- `FabricOrchestrator`: Main orchestrator class

### 2. APIC Executor (`apic_executor.py`)
Handles SSH connections and script execution on individual APICs.

**Key Responsibilities:**
- Establishes SSH connections using Paramiko
- Deploys validation script to APIC
- Executes script with proper arguments
- Retrieves result bundles and logs
- Manages connection lifecycle

**Key Classes:**
- `APICExecutor`: Context manager for APIC operations

### 3. GetPASS Client (`getpass_client.py`)
Manages credential retrieval from GetPASS system.

**Key Responsibilities:**
- Supports GetPASS API integration
- Supports GetPASS CLI tool
- Falls back to interactive prompts
- Handles timeouts and errors gracefully

**Key Classes:**
- `GetPASSClient`: Credential retrieval client

### 4. Result Parser (`result_parser.py`)
Robust parsing of validation script outputs.

**Key Responsibilities:**
- Discovers result files in various directory structures
- Parses JSON result files
- Normalizes check data across different formats
- Handles variations in output format
- Extracts failed/passed checks

**Key Classes:**
- `ResultParser`: Result parsing and normalization

### 5. Dashboard (`dashboard.py`)
Web-based dashboard for viewing and managing results.

**Key Responsibilities:**
- Serves web interface
- Provides REST API for data access
- Consolidates results across fabrics
- Enables filtering and sorting
- Supports re-run workflow

**Key Endpoints:**
- `/`: Main dashboard page
- `/api/sessions`: List validation sessions
- `/api/session/<id>`: Session details
- `/api/fabrics`: List configured fabrics
- `/api/fabric/<name>/checks`: Fabric check details
- `/api/fabric/<name>/failed`: Failed checks only
- `/api/consolidated`: Consolidated latest results
- `/api/rerun`: Trigger re-run (POST)

## Data Flow

```
1. User runs orchestrator.py
   ↓
2. Orchestrator loads config.yaml
   ↓
3. For each APIC:
   a. GetPASS retrieves credentials
   b. APICExecutor connects via SSH
   c. Script deployed to APIC
   d. Script executed with arguments
   e. Results retrieved and stored
   ↓
4. ResultParser processes results
   ↓
5. Results stored in session directory
   ↓
6. Dashboard reads results and displays
```

## Result Storage Structure

```
orchestrator_results/
└── YYYYMMDD_HHMMSS/          # Session ID
    ├── session_summary.json  # Session metadata
    └── Fabric_Name/          # Per-fabric directory
        ├── extracted/        # Extracted bundle
        │   ├── json_results/ # Individual check JSONs
        │   │   ├── check1.json
        │   │   └── check2.json
        │   ├── summary.json  # Summary statistics
        │   └── meta.json     # Metadata (if available)
        └── bundle.tgz        # Original bundle
```

## Error Handling

### Connection Errors
- Retry logic for transient failures
- Clear error messages in results
- Logging to orchestrator.log

### Execution Errors
- Script execution failures captured
- Partial results preserved
- Error details in session summary

### Parsing Errors
- Graceful degradation
- Warnings logged
- Partial data returned when possible

## Security Considerations

1. **Credentials**: Managed via GetPASS, never stored in plaintext
2. **SSH**: Uses Paramiko with proper host key handling
3. **Results**: Contain sensitive fabric data - protect accordingly
4. **Dashboard**: Optional authentication available

## Scalability

- **Parallel Execution**: Configurable max workers (default: 10)
- **Timeouts**: Per-fabric execution timeout (default: 1 hour)
- **Storage**: Results archived after configurable days
- **Dashboard**: Stateless design, scales horizontally

## Extensibility

### Adding New Features

1. **New Check Types**: ResultParser handles variations automatically
2. **New Credential Sources**: Extend GetPASSClient
3. **New Dashboard Views**: Add routes to dashboard.py
4. **New Execution Modes**: Extend FabricOrchestrator.run_validation()

### Configuration

All behavior configurable via `config.yaml`:
- APIC list and settings
- Execution parameters
- Result storage
- Dashboard settings
