# ACI Fabric Validation Orchestrator

Enterprise-grade tool for orchestrating ACI Pre-Upgrade Validation Script execution across up to 100 unique ACI fabrics, with a beautiful consolidated dashboard for viewing and managing results.

## Features

### 1. Multi-Fabric Orchestration
- Execute validation script across multiple ACI fabrics in parallel
- Support for up to 100 unique APIC hostnames
- Configurable parallel execution limits
- Automatic retry for failed executions
- GetPASS integration for secure credential management

### 2. Enterprise Dashboard
- Beautiful, modern web interface
- Consolidated view of all fabric validation results
- Real-time filtering and sorting
- Detailed check information with failure details
- Visual status indicators and severity levels

### 3. Streamlined Workflow
- View failed tests prominently in dashboard
- One-click re-run validation for specific fabrics
- Track validation history across multiple sessions
- Export and archive results for compliance

## Installation

1. Install Python dependencies:
```bash
pip install -r requirements.txt
```

2. Ensure the validation script is available:
```bash
# The script should be at: ./aci-preupgrade-validation-script.py
# Or update config.yaml to point to the correct location
```

3. Configure GetPASS (optional):
   - If using GetPASS API: Update `getpass.server_url` in `config.yaml`
   - If using GetPASS CLI: Ensure `getpass` command is in PATH
   - If not using GetPASS: Credentials will be prompted interactively

## Configuration

Edit `config.yaml` to configure:

1. **APIC Hostnames**: Add your APIC hostnames to the `apics` list
2. **GetPASS Settings**: Configure GetPASS server URL and account
3. **Script Paths**: Verify local and remote script paths
4. **Execution Settings**: Adjust parallel execution limits and timeouts
5. **Dashboard Settings**: Configure port and authentication

### Example Configuration

```yaml
apics:
  - hostname: "apic1.example.com"
    friendly_name: "Production Fabric 1"
    target_version: "6.2(1a)"
    enabled: true
  - hostname: "apic2.example.com"
    friendly_name: "Production Fabric 2"
    target_version: ""
    enabled: true
```

## Usage

### Running Validation

Run validation across all configured fabrics:

```bash
python orchestrator.py
```

Run validation for specific fabrics:

```bash
python orchestrator.py -f "Production Fabric 1" "Production Fabric 2"
```

Specify target version override:

```bash
python orchestrator.py -t "6.2(1a)"
```

### Starting the Dashboard

Start the web dashboard:

```bash
python dashboard.py
```

Then open your browser to `http://localhost:8080`

### Re-running Validation

From the dashboard:
1. Click "Re-run" button next to any failed check
2. Or use the API: `POST /api/rerun` with `{"fabric_name": "..."}`

From command line:

```bash
python orchestrator.py --rerun "Production Fabric 1"
```

## Architecture

### Components

1. **orchestrator.py**: Main orchestration script
   - Manages parallel execution
   - Coordinates script deployment
   - Collects and stores results

2. **apic_executor.py**: APIC connection and execution
   - SSH connection management
   - Script deployment via SCP
   - Result bundle retrieval

3. **getpass_client.py**: Credential management
   - GetPASS API integration
   - GetPASS CLI integration
   - Fallback to interactive prompts

4. **result_parser.py**: Result parsing
   - Robust parsing of various output formats
   - Handles different fabric types
   - Normalizes check data

5. **dashboard.py**: Web dashboard
   - Flask-based web interface
   - RESTful API for data access
   - Real-time result display

### Result Storage

Results are stored in `./orchestrator_results/` directory:

```
orchestrator_results/
├── 20240101_120000/          # Session directory
│   ├── session_summary.json  # Session metadata
│   ├── Production_Fabric_1/  # Per-fabric results
│   │   ├── extracted/       # Extracted result bundle
│   │   │   ├── json_results/ # Individual check JSONs
│   │   │   └── summary.json  # Summary statistics
│   │   └── *.tgz            # Original bundle
│   └── Production_Fabric_2/
└── 20240101_130000/          # Next session
```

## API Endpoints

The dashboard exposes the following REST API:

- `GET /api/sessions` - List all validation sessions
- `GET /api/session/<session_id>` - Get session details
- `GET /api/fabrics` - List configured fabrics
- `GET /api/fabric/<fabric_name>/checks` - Get all checks for a fabric
- `GET /api/fabric/<fabric_name>/failed` - Get failed checks only
- `GET /api/consolidated` - Get consolidated results from latest session
- `POST /api/rerun` - Trigger re-run for a fabric

## Workflow

### Standard Workflow

1. **Initial Validation**
   ```bash
   python orchestrator.py
   ```

2. **View Results**
   - Start dashboard: `python dashboard.py`
   - Open browser to view consolidated results
   - Filter to see only failed checks

3. **Fix Issues**
   - Review failure details in dashboard
   - Follow recommended actions
   - Fix underlying issues in ACI fabric

4. **Re-run Validation**
   - Click "Re-run" button in dashboard for specific fabric
   - Or use command line: `python orchestrator.py --rerun "Fabric Name"`
   - Verify that previously failed checks now pass

5. **Track Progress**
   - Compare results across sessions
   - Export results for documentation
   - Archive old sessions

### Best Practices

- Run validation during maintenance windows
- Keep target version consistent across fabrics when possible
- Review failed checks before proceeding with upgrades
- Archive results for compliance and audit purposes
- Use GetPASS for secure credential management in production

## Troubleshooting

### Connection Issues

- Verify SSH connectivity to APICs
- Check credentials in GetPASS
- Ensure firewall rules allow SSH access

### Script Execution Failures

- Check APIC disk space (`/data/techsupport`)
- Verify Python interpreter path
- Review execution logs in `orchestrator.log`

### Result Parsing Issues

- Ensure script completed successfully
- Check for result bundle in APIC filesystem
- Review extracted results in session directory

### Dashboard Issues

- Verify Flask dependencies installed
- Check port availability
- Review browser console for errors

## Security Considerations

- Credentials are handled securely via GetPASS
- SSH connections use paramiko with proper key handling
- Dashboard authentication can be enabled in config
- Results contain sensitive fabric information - protect accordingly

## License

See LICENSE file in repository root.

## Support

For issues with the validation script itself, see:
https://github.com/datacenter/ACI-Pre-Upgrade-Validation-Script

For orchestrator issues, check logs in `orchestrator.log` and dashboard console.
