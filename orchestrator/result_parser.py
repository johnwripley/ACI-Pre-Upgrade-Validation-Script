"""
Result Parser Module
Robust parsing of validation script outputs from different fabric types.
"""

import os
import json
import logging
import tarfile
from typing import Dict, List, Optional, Any
from datetime import datetime
from pathlib import Path

log = logging.getLogger(__name__)


class ResultParser:
    """Parses validation script results from various output formats."""
    
    # Result status constants (matching script constants)
    PASS = 'PASS'
    FAIL_O = 'FAIL - OUTAGE WARNING!!'
    FAIL_UF = 'FAIL - UPGRADE FAILURE!!'
    ERROR = 'ERROR !!'
    MANUAL = 'MANUAL CHECK REQUIRED'
    POST = 'POST UPGRADE CHECK REQUIRED'
    NA = 'N/A'
    DONE = 'DONE'
    
    def __init__(self, results_path: str):
        """
        Initialize result parser.
        
        Args:
            results_path: Path to extracted results directory or bundle
        """
        self.results_path = results_path
        self.json_dir = None
        self.summary_file = None
        self.meta_file = None
        self.result_file = None
        self._discover_files()
    
    def _discover_files(self):
        """Discover result files in the results directory."""
        path = Path(self.results_path)
        
        # If it's a tar file, extract it first
        if path.suffix == '.tgz' or path.suffix == '.tar.gz':
            extract_dir = path.parent / f"{path.stem}_extracted"
            if not extract_dir.exists():
                with tarfile.open(path, 'r:gz') as tar:
                    tar.extractall(extract_dir)
            path = extract_dir
        
        # Look for standard directory structure
        json_dir = path / "preupgrade_validator_logs" / "json_results"
        if json_dir.exists():
            self.json_dir = json_dir
        
        # Try alternative paths
        if not self.json_dir:
            json_dir = path / "json_results"
            if json_dir.exists():
                self.json_dir = json_dir
        
        # Find summary file
        summary_paths = [
            path / "preupgrade_validator_logs" / "summary.json",
            path / "summary.json",
            path.parent / "summary.json"
        ]
        for sp in summary_paths:
            if sp.exists():
                self.summary_file = sp
                break
        
        # Find meta file
        meta_paths = [
            path / "preupgrade_validator_logs" / "meta.json",
            path / "meta.json"
        ]
        for mp in meta_paths:
            if mp.exists():
                self.meta_file = mp
                break
        
        # Find result text file
        result_paths = list(path.rglob("preupgrade_validator_*.txt"))
        if result_paths:
            self.result_file = result_paths[0]
    
    def parse(self) -> Dict[str, Any]:
        """
        Parse all results and return structured data.
        
        Returns:
            Dictionary containing parsed results
        """
        results = {
            "summary": self._parse_summary(),
            "checks": self._parse_checks(),
            "metadata": self._parse_metadata(),
            "timestamp": datetime.now().isoformat()
        }
        return results
    
    def _parse_summary(self) -> Dict[str, int]:
        """Parse summary.json file."""
        if not self.summary_file or not self.summary_file.exists():
            return {}
        
        try:
            with open(self.summary_file, 'r') as f:
                summary = json.load(f)
            return summary
        except Exception as e:
            log.error(f"Failed to parse summary file: {e}")
            return {}
    
    def _parse_checks(self) -> List[Dict[str, Any]]:
        """Parse all individual check JSON files."""
        checks = []
        
        if not self.json_dir or not self.json_dir.exists():
            log.warning("JSON results directory not found")
            return checks
        
        # Parse each JSON file
        for json_file in self.json_dir.glob("*.json"):
            try:
                with open(json_file, 'r') as f:
                    check_data = json.load(f)
                
                # Normalize the check data
                normalized = self._normalize_check(check_data)
                checks.append(normalized)
            except Exception as e:
                log.error(f"Failed to parse check file {json_file}: {e}")
                continue
        
        # Sort by ruleId for consistency
        checks.sort(key=lambda x: x.get("ruleId", ""))
        
        return checks
    
    def _normalize_check(self, check_data: Dict[str, Any]) -> Dict[str, Any]:
        """
        Normalize check data to a consistent format.
        Handles variations in output format across different fabric types.
        """
        normalized = {
            "ruleId": check_data.get("ruleId", ""),
            "name": check_data.get("name", ""),
            "description": check_data.get("description", ""),
            "ruleStatus": check_data.get("ruleStatus", "unknown"),
            "severity": check_data.get("severity", "informational"),
            "reason": check_data.get("reason", ""),
            "sub_reason": check_data.get("sub_reason", ""),
            "recommended_action": check_data.get("recommended_action", ""),
            "docUrl": check_data.get("docUrl", ""),
            "showValidation": check_data.get("showValidation", True),
            "failureDetails": check_data.get("failureDetails", {}),
            "failType": check_data.get("failureDetails", {}).get("failType", ""),
            "failureData": check_data.get("failureDetails", {}).get("data", []),
            "unformattedData": check_data.get("failureDetails", {}).get("unformatted_data", []),
        }
        
        # Determine status category
        fail_type = normalized["failType"]
        if normalized["ruleStatus"] == "passed":
            normalized["status_category"] = "PASS"
        elif fail_type == self.FAIL_O:
            normalized["status_category"] = "FAIL_O"
        elif fail_type == self.FAIL_UF:
            normalized["status_category"] = "FAIL_UF"
        elif fail_type == self.ERROR:
            normalized["status_category"] = "ERROR"
        elif fail_type == self.MANUAL:
            normalized["status_category"] = "MANUAL"
        elif fail_type == self.POST:
            normalized["status_category"] = "POST"
        elif fail_type == self.NA:
            normalized["status_category"] = "NA"
        else:
            normalized["status_category"] = normalized["ruleStatus"].upper()
        
        return normalized
    
    def _parse_metadata(self) -> Dict[str, Any]:
        """Parse metadata file if available."""
        if not self.meta_file or not self.meta_file.exists():
            return {}
        
        try:
            with open(self.meta_file, 'r') as f:
                metadata = json.load(f)
            return metadata
        except Exception as e:
            log.error(f"Failed to parse metadata file: {e}")
            return {}
    
    def get_failed_checks(self, parsed_results: Dict[str, Any]) -> List[Dict[str, Any]]:
        """Extract only failed checks from parsed results."""
        failed = []
        for check in parsed_results.get("checks", []):
            status = check.get("status_category", "")
            if status in [self.FAIL_O, self.FAIL_UF, self.ERROR, self.MANUAL]:
                failed.append(check)
        return failed
    
    def get_passed_checks(self, parsed_results: Dict[str, Any]) -> List[Dict[str, Any]]:
        """Extract only passed checks from parsed results."""
        passed = []
        for check in parsed_results.get("checks", []):
            if check.get("status_category") == self.PASS:
                passed.append(check)
        return passed
