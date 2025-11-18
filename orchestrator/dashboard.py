#!/usr/bin/env python3
"""
ACI Fabric Validation Dashboard
Enterprise-grade web dashboard for viewing and managing validation results.
"""

import os
import json
import logging
from pathlib import Path
from datetime import datetime
from typing import Dict, List, Any, Optional
from flask import Flask, render_template, jsonify, request, send_from_directory
from flask_cors import CORS
import yaml

from result_parser import ResultParser

# Configure logging
logging.basicConfig(level=logging.INFO)
log = logging.getLogger(__name__)

app = Flask(__name__, template_folder='templates')
CORS(app)

# Global state
orchestrator_instance = None
config = None


def init_dashboard(config_path: str = "config.yaml", orchestrator=None):
    """Initialize dashboard with configuration."""
    global orchestrator_instance, config
    
    config = load_config(config_path)
    orchestrator_instance = orchestrator
    
    # Ensure results directory exists
    results_dir = Path(config["results"]["results_dir"])
    results_dir.mkdir(parents=True, exist_ok=True)


def load_config(config_path: str) -> Dict[str, Any]:
    """Load configuration file."""
    with open(config_path, 'r') as f:
        return yaml.safe_load(f)


@app.route('/')
def index():
    """Main dashboard page."""
    return render_template('dashboard.html')


@app.route('/api/sessions')
def get_sessions():
    """Get list of all validation sessions."""
    results_dir = Path(config["results"]["results_dir"])
    sessions = []
    
    for session_dir in sorted(results_dir.iterdir(), reverse=True):
        if not session_dir.is_dir():
            continue
        
        summary_file = session_dir / "session_summary.json"
        if summary_file.exists():
            try:
                with open(summary_file, 'r') as f:
                    summary = json.load(f)
                sessions.append({
                    "session_id": summary.get("session_id", session_dir.name),
                    "timestamp": summary.get("timestamp", ""),
                    "total_fabrics": summary.get("total_fabrics", 0),
                    "results": summary.get("results", {})
                })
            except Exception as e:
                log.error(f"Failed to load session {session_dir.name}: {e}")
    
    return jsonify(sessions)


@app.route('/api/session/<session_id>')
def get_session(session_id: str):
    """Get detailed information for a specific session."""
    results_dir = Path(config["results"]["results_dir"])
    session_dir = results_dir / session_id
    
    if not session_dir.exists():
        return jsonify({"error": "Session not found"}), 404
    
    summary_file = session_dir / "session_summary.json"
    if summary_file.exists():
        with open(summary_file, 'r') as f:
            summary = json.load(f)
    
    # Load detailed results for each fabric
    detailed_results = {}
    for hostname, fabric_result in summary.get("results", {}).items():
        if fabric_result.get("success"):
            results_path = fabric_result.get("results_path")
            if results_path and Path(results_path).exists():
                try:
                    parser = ResultParser(results_path)
                    parsed = parser.parse()
                    detailed_results[hostname] = {
                        **fabric_result,
                        "parsed_results": parsed,
                        "failed_checks": parser.get_failed_checks(parsed),
                        "passed_checks": parser.get_passed_checks(parsed)
                    }
                except Exception as e:
                    log.error(f"Failed to parse results for {hostname}: {e}")
                    detailed_results[hostname] = fabric_result
            else:
                detailed_results[hostname] = fabric_result
        else:
            detailed_results[hostname] = fabric_result
    
    summary["detailed_results"] = detailed_results
    return jsonify(summary)


@app.route('/api/fabrics')
def get_fabrics():
    """Get list of configured fabrics."""
    fabrics = []
    for apic in config.get("apics", []):
        if apic.get("enabled", True):
            fabrics.append({
                "hostname": apic["hostname"],
                "friendly_name": apic.get("friendly_name", apic["hostname"]),
                "target_version": apic.get("target_version", "")
            })
    return jsonify(fabrics)


@app.route('/api/fabric/<fabric_name>/checks')
def get_fabric_checks(fabric_name: str):
    """Get all checks for a specific fabric from the latest session."""
    results_dir = Path(config["results"]["results_dir"])
    
    # Find latest session with results for this fabric
    for session_dir in sorted(results_dir.iterdir(), reverse=True):
        if not session_dir.is_dir():
            continue
        
        summary_file = session_dir / "session_summary.json"
        if not summary_file.exists():
            continue
        
        with open(summary_file, 'r') as f:
            summary = json.load(f)
        
        # Find fabric in results
        for hostname, fabric_result in summary.get("results", {}).items():
            if fabric_result.get("fabric_name") == fabric_name:
                if fabric_result.get("success"):
                    results_path = fabric_result.get("results_path")
                    if results_path and Path(results_path).exists():
                        parser = ResultParser(results_path)
                        parsed = parser.parse()
                        return jsonify({
                            "checks": parsed.get("checks", []),
                            "summary": parsed.get("summary", {}),
                            "metadata": parsed.get("metadata", {}),
                            "session_id": summary.get("session_id"),
                            "timestamp": fabric_result.get("timestamp")
                        })
    
    return jsonify({"error": "No results found for fabric"}), 404


@app.route('/api/fabric/<fabric_name>/failed')
def get_failed_checks(fabric_name: str):
    """Get only failed checks for a specific fabric."""
    results_dir = Path(config["results"]["results_dir"])
    
    # Find latest session with results for this fabric
    for session_dir in sorted(results_dir.iterdir(), reverse=True):
        if not session_dir.is_dir():
            continue
        
        summary_file = session_dir / "session_summary.json"
        if not summary_file.exists():
            continue
        
        with open(summary_file, 'r') as f:
            summary = json.load(f)
        
        # Find fabric in results
        for hostname, fabric_result in summary.get("results", {}).items():
            if fabric_result.get("fabric_name") == fabric_name:
                if fabric_result.get("success"):
                    results_path = fabric_result.get("results_path")
                    if results_path and Path(results_path).exists():
                        parser = ResultParser(results_path)
                        parsed = parser.parse()
                        failed = parser.get_failed_checks(parsed)
                        return jsonify({
                            "failed_checks": failed,
                            "count": len(failed),
                            "session_id": summary.get("session_id"),
                            "timestamp": fabric_result.get("timestamp")
                        })
    
    return jsonify({"error": "No results found for fabric"}), 404


@app.route('/api/rerun', methods=['POST'])
def rerun_validation():
    """Trigger re-run of validation for a specific fabric."""
    if not orchestrator_instance:
        return jsonify({"error": "Orchestrator not initialized"}), 500
    
    data = request.get_json()
    fabric_name = data.get("fabric_name")
    target_version = data.get("target_version")
    
    if not fabric_name:
        return jsonify({"error": "fabric_name required"}), 400
    
    try:
        result = orchestrator_instance.re_run_validation(fabric_name, target_version)
        return jsonify(result)
    except Exception as e:
        log.exception("Failed to re-run validation")
        return jsonify({"error": str(e)}), 500


@app.route('/api/consolidated')
def get_consolidated_results():
    """Get consolidated results across all fabrics from latest session."""
    results_dir = Path(config["results"]["results_dir"])
    
    # Get latest session
    latest_session = None
    for session_dir in sorted(results_dir.iterdir(), reverse=True):
        if session_dir.is_dir():
            summary_file = session_dir / "session_summary.json"
            if summary_file.exists():
                with open(summary_file, 'r') as f:
                    latest_session = json.load(f)
                break
    
    if not latest_session:
        return jsonify({"error": "No sessions found"}), 404
    
    # Consolidate all checks across fabrics
    all_checks = {}
    fabric_summaries = {}
    
    for hostname, fabric_result in latest_session.get("results", {}).items():
        fabric_name = fabric_result.get("fabric_name", hostname)
        
        if fabric_result.get("success"):
            results_path = fabric_result.get("results_path")
            if results_path and Path(results_path).exists():
                try:
                    parser = ResultParser(results_path)
                    parsed = parser.parse()
                    checks = parsed.get("checks", [])
                    summary = parsed.get("summary", {})
                    
                    fabric_summaries[fabric_name] = {
                        "summary": summary,
                        "total_checks": len(checks),
                        "failed_checks": len(parser.get_failed_checks(parsed)),
                        "hostname": hostname
                    }
                    
                    # Consolidate checks by ruleId
                    for check in checks:
                        rule_id = check.get("ruleId")
                        if rule_id not in all_checks:
                            all_checks[rule_id] = {
                                "ruleId": rule_id,
                                "name": check.get("name", ""),
                                "description": check.get("description", ""),
                                "fabrics": []
                            }
                        
                        all_checks[rule_id]["fabrics"].append({
                            "fabric_name": fabric_name,
                            "hostname": hostname,
                            "status": check.get("status_category", ""),
                            "severity": check.get("severity", ""),
                            "reason": check.get("reason", ""),
                            "recommended_action": check.get("recommended_action", ""),
                            "failureDetails": check.get("failureDetails", {})
                        })
                except Exception as e:
                    log.error(f"Failed to parse results for {fabric_name}: {e}")
    
    return jsonify({
        "session_id": latest_session.get("session_id"),
        "timestamp": latest_session.get("timestamp"),
        "fabric_summaries": fabric_summaries,
        "consolidated_checks": list(all_checks.values())
    })


if __name__ == '__main__':
    import argparse
    
    parser = argparse.ArgumentParser(description="ACI Validation Dashboard")
    parser.add_argument("-c", "--config", default="config.yaml", help="Configuration file path")
    parser.add_argument("-p", "--port", type=int, help="Port to run on (overrides config)")
    parser.add_argument("--host", help="Host to bind to (overrides config)")
    
    args = parser.parse_args()
    
    init_dashboard(args.config)
    
    dashboard_config = config.get("dashboard", {})
    port = args.port or dashboard_config.get("port", 8080)
    host = args.host or dashboard_config.get("host", "0.0.0.0")
    
    app.run(host=host, port=port, debug=True)
