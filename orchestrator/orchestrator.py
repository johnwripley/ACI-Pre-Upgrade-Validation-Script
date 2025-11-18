#!/usr/bin/env python3
"""
ACI Fabric Orchestrator
Orchestrates execution of pre-upgrade validation script across multiple ACI fabrics.
"""

import os
import sys
import yaml
import logging
import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime
from typing import List, Dict, Any
from pathlib import Path

from getpass_client import GetPASSClient
from apic_executor import APICExecutor
from result_parser import ResultParser

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler('orchestrator.log'),
        logging.StreamHandler(sys.stdout)
    ]
)
log = logging.getLogger(__name__)


class FabricOrchestrator:
    """Main orchestrator class for managing multi-fabric validation."""
    
    def __init__(self, config_path: str = "config.yaml"):
        """
        Initialize orchestrator.
        
        Args:
            config_path: Path to configuration file
        """
        self.config = self._load_config(config_path)
        self.results_dir = Path(self.config["results"]["results_dir"])
        self.results_dir.mkdir(parents=True, exist_ok=True)
        
        # Initialize GetPASS client
        getpass_config = self.config.get("getpass", {})
        self.getpass_client = GetPASSClient(
            server_url=getpass_config.get("server_url", ""),
            account=getpass_config.get("account", ""),
            timeout=getpass_config.get("timeout", 30)
        )
        
        # Execution configuration
        self.max_parallel = self.config["execution"]["max_parallel"]
        self.execution_timeout = self.config["execution"]["execution_timeout"]
        self.retry_failed = self.config["execution"]["retry_failed"]
        self.retry_attempts = self.config["execution"]["retry_attempts"]
    
    def _load_config(self, config_path: str) -> Dict[str, Any]:
        """Load configuration from YAML file."""
        abs_config_path = os.path.abspath(config_path)
        with open(abs_config_path, 'r') as f:
            config = yaml.safe_load(f)
        config["_config_path"] = abs_config_path  # Store for path resolution
        return config
    
    def run_validation(self, fabric_names: List[str] = None, target_version: str = None) -> Dict[str, Any]:
        """
        Run validation across all configured fabrics.
        
        Args:
            fabric_names: Optional list of specific fabric names to run (None = all)
            target_version: Optional target version override
            
        Returns:
            Dictionary with execution results
        """
        apics = self._get_enabled_apics(fabric_names)
        
        if not apics:
            log.warning("No enabled APICs found")
            return {"success": False, "message": "No enabled APICs found"}
        
        log.info(f"Starting validation for {len(apics)} fabric(s)")
        
        # Create execution session
        session_id = datetime.now().strftime("%Y%m%d_%H%M%S")
        session_dir = self.results_dir / session_id
        session_dir.mkdir(parents=True, exist_ok=True)
        
        # Execute in parallel
        results = {}
        with ThreadPoolExecutor(max_workers=self.max_parallel) as executor:
            futures = {}
            for apic_config in apics:
                future = executor.submit(
                    self._execute_fabric_validation,
                    apic_config,
                    session_dir,
                    target_version
                )
                futures[future] = apic_config["hostname"]
            
            # Collect results
            for future in as_completed(futures):
                hostname = futures[future]
                try:
                    result = future.result()
                    results[hostname] = result
                except Exception as e:
                    log.error(f"Execution failed for {hostname}: {e}")
                    results[hostname] = {
                        "success": False,
                        "error": str(e)
                    }
        
        # Save session summary
        summary = {
            "session_id": session_id,
            "timestamp": datetime.now().isoformat(),
            "total_fabrics": len(apics),
            "results": results
        }
        
        summary_path = session_dir / "session_summary.json"
        with open(summary_path, 'w') as f:
            import json
            json.dump(summary, f, indent=2)
        
        log.info(f"Validation session {session_id} completed")
        return summary
    
    def _get_enabled_apics(self, fabric_names: List[str] = None) -> List[Dict[str, Any]]:
        """Get list of enabled APICs, optionally filtered by name."""
        apics = []
        for apic in self.config["apics"]:
            if not apic.get("enabled", True):
                continue
            if fabric_names and apic.get("friendly_name") not in fabric_names:
                continue
            apics.append(apic)
        return apics
    
    def _execute_fabric_validation(self, apic_config: Dict[str, Any], 
                                   session_dir: Path, target_version: str = None) -> Dict[str, Any]:
        """
        Execute validation for a single fabric.
        
        Args:
            apic_config: APIC configuration dictionary
            session_dir: Session results directory
            target_version: Optional target version override
            
        Returns:
            Execution result dictionary
        """
        hostname = apic_config["hostname"]
        friendly_name = apic_config.get("friendly_name", hostname)
        fabric_target_version = target_version or apic_config.get("target_version", "")
        
        log.info(f"Starting validation for {friendly_name} ({hostname})")
        
        # Get credentials
        try:
            username, password = self.getpass_client.get_credentials(hostname)
        except Exception as e:
            log.error(f"Failed to get credentials for {hostname}: {e}")
            return {
                "success": False,
                "error": f"Credential retrieval failed: {e}",
                "fabric_name": friendly_name,
                "hostname": hostname
            }
        
        # Prepare script arguments
        script_config = self.config["script"]
        script_args = script_config.get("additional_args", []).copy()
        if fabric_target_version:
            script_args.extend(["-t", fabric_target_version])
        script_args.append("--no-cleanup")  # Keep files for retrieval
        
        # Execute validation
        local_script_path = script_config["local_path"]
        # Resolve relative paths relative to config file location
        if not os.path.isabs(local_script_path):
            config_dir = os.path.dirname(os.path.abspath(self.config.get("_config_path", ".")))
            local_script_path = os.path.join(config_dir, local_script_path)
        
        if not os.path.exists(local_script_path):
            result["error"] = f"Validation script not found: {local_script_path}"
            log.error(result["error"])
            return result
        
        remote_script_path = script_config["remote_path"]
        python_interpreter = script_config.get("python_interpreter", "python")
        
        result = {
            "fabric_name": friendly_name,
            "hostname": hostname,
            "success": False,
            "timestamp": datetime.now().isoformat()
        }
        
        try:
            with APICExecutor(
                hostname=hostname,
                username=username,
                password=password,
                local_script_path=local_script_path,
                remote_script_path=remote_script_path,
                python_interpreter=python_interpreter,
                timeout=self.execution_timeout
            ) as executor:
                # Deploy script
                if not executor.deploy_script():
                    result["error"] = "Failed to deploy script"
                    return result
                
                # Execute script
                success, stdout, stderr = executor.execute_script(script_args)
                
                if not success:
                    result["error"] = f"Script execution failed: {stderr}"
                    result["stdout"] = stdout
                    result["stderr"] = stderr
                    return result
                
                # Retrieve results
                results_path = executor.retrieve_results(
                    str(session_dir),
                    friendly_name.replace(" ", "_")
                )
                
                if results_path:
                    # Parse results
                    parser = ResultParser(results_path)
                    parsed_results = parser.parse()
                    
                    result["success"] = True
                    result["results_path"] = results_path
                    result["parsed_results"] = parsed_results
                    result["summary"] = parsed_results.get("summary", {})
                    result["failed_checks"] = len(parser.get_failed_checks(parsed_results))
                    result["total_checks"] = len(parsed_results.get("checks", []))
                else:
                    result["warning"] = "Results retrieved but parsing failed"
                    result["success"] = True  # Script executed successfully
                
        except Exception as e:
            log.exception(f"Exception during validation for {hostname}")
            result["error"] = str(e)
        
        return result
    
    def re_run_validation(self, fabric_name: str, target_version: str = None) -> Dict[str, Any]:
        """
        Re-run validation for a specific fabric.
        
        Args:
            fabric_name: Friendly name of the fabric
            target_version: Optional target version override
            
        Returns:
            Execution result dictionary
        """
        return self.run_validation(fabric_names=[fabric_name], target_version=target_version)


def main():
    """Main entry point."""
    parser = argparse.ArgumentParser(description="ACI Fabric Validation Orchestrator")
    parser.add_argument(
        "-c", "--config",
        default="config.yaml",
        help="Path to configuration file"
    )
    parser.add_argument(
        "-f", "--fabrics",
        nargs="+",
        help="Specific fabric names to run (default: all enabled)"
    )
    parser.add_argument(
        "-t", "--target-version",
        help="Target version override for all fabrics"
    )
    parser.add_argument(
        "--rerun",
        help="Re-run validation for a specific fabric by name"
    )
    
    args = parser.parse_args()
    
    orchestrator = FabricOrchestrator(args.config)
    
    if args.rerun:
        result = orchestrator.re_run_validation(args.rerun, args.target_version)
    else:
        result = orchestrator.run_validation(args.fabrics, args.target_version)
    
    # Print summary
    print("\n" + "="*60)
    print("Validation Summary")
    print("="*60)
    print(f"Session ID: {result.get('session_id', 'N/A')}")
    print(f"Total Fabrics: {result.get('total_fabrics', 0)}")
    
    for hostname, fabric_result in result.get("results", {}).items():
        status = "✓" if fabric_result.get("success") else "✗"
        fabric_name = fabric_result.get("fabric_name", hostname)
        failed = fabric_result.get("failed_checks", 0)
        total = fabric_result.get("total_checks", 0)
        print(f"{status} {fabric_name}: {failed}/{total} failed checks")
    
    print("="*60)


if __name__ == "__main__":
    main()
