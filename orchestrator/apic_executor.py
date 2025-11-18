"""
APIC Executor Module
Handles SSH connections, script deployment, and execution on APIC devices.
"""

import os
import paramiko
import logging
import tempfile
import tarfile
import shutil
from typing import Dict, Optional, Tuple
from datetime import datetime
import time

log = logging.getLogger(__name__)


class APICExecutor:
    """Handles execution of validation script on APIC devices."""
    
    def __init__(self, hostname: str, username: str, password: str, 
                 local_script_path: str, remote_script_path: str,
                 python_interpreter: str = "python", timeout: int = 3600):
        """
        Initialize APIC executor.
        
        Args:
            hostname: APIC hostname or IP
            username: SSH username
            password: SSH password
            local_script_path: Path to script on local machine
            remote_script_path: Path where script will be copied on APIC
            python_interpreter: Python command to use
            timeout: Execution timeout in seconds
        """
        self.hostname = hostname
        self.username = username
        self.password = password
        self.local_script_path = local_script_path
        self.remote_script_path = remote_script_path
        self.python_interpreter = python_interpreter
        self.timeout = timeout
        self.ssh_client = None
    
    def connect(self) -> bool:
        """Establish SSH connection to APIC."""
        try:
            self.ssh_client = paramiko.SSHClient()
            self.ssh_client.set_missing_host_key_policy(paramiko.AutoAddPolicy())
            
            # Parse hostname:port if port is specified
            host, port = self._parse_hostname_port()
            
            self.ssh_client.connect(
                hostname=host,
                port=port,
                username=self.username,
                password=self.password,
                timeout=30,
                look_for_keys=False,
                allow_agent=False
            )
            log.info(f"Connected to {self.hostname}")
            return True
        except Exception as e:
            log.error(f"Failed to connect to {self.hostname}: {e}")
            return False
    
    def _parse_hostname_port(self) -> Tuple[str, int]:
        """Parse hostname:port format."""
        if ":" in self.hostname:
            host, port = self.hostname.rsplit(":", 1)
            return host, int(port)
        return self.hostname, 22
    
    def disconnect(self):
        """Close SSH connection."""
        if self.ssh_client:
            self.ssh_client.close()
            self.ssh_client = None
    
    def deploy_script(self) -> bool:
        """Copy validation script to APIC."""
        try:
            sftp = self.ssh_client.open_sftp()
            
            # Create remote directory if it doesn't exist
            remote_dir = os.path.dirname(self.remote_script_path)
            self._ensure_remote_directory(remote_dir)
            
            # Copy script file
            sftp.put(self.local_script_path, self.remote_script_path)
            sftp.chmod(self.remote_script_path, 0o755)
            
            sftp.close()
            log.info(f"Script deployed to {self.hostname}:{self.remote_script_path}")
            return True
        except Exception as e:
            log.error(f"Failed to deploy script to {self.hostname}: {e}")
            return False
    
    def _ensure_remote_directory(self, remote_dir: str):
        """Ensure remote directory exists."""
        try:
            self.ssh_client.exec_command(f"mkdir -p {remote_dir}")
        except Exception:
            pass  # Directory might already exist
    
    def execute_script(self, script_args: list = None) -> Tuple[bool, str, str]:
        """
        Execute validation script on APIC.
        
        Args:
            script_args: Additional arguments to pass to script
            
        Returns:
            Tuple of (success, stdout, stderr)
        """
        if script_args is None:
            script_args = []
        
        try:
            # Build command
            cmd_parts = [self.python_interpreter, self.remote_script_path] + script_args
            command = " ".join(cmd_parts)
            
            log.info(f"Executing script on {self.hostname}: {command}")
            
            # Execute command with timeout
            stdin, stdout, stderr = self.ssh_client.exec_command(
                command,
                timeout=self.timeout
            )
            
            # Wait for completion
            exit_status = stdout.channel.recv_exit_status()
            
            stdout_text = stdout.read().decode('utf-8', errors='replace')
            stderr_text = stderr.read().decode('utf-8', errors='replace')
            
            success = exit_status == 0
            log.info(f"Script execution on {self.hostname} completed with exit status {exit_status}")
            
            return success, stdout_text, stderr_text
        except Exception as e:
            log.error(f"Failed to execute script on {self.hostname}: {e}")
            return False, "", str(e)
    
    def retrieve_results(self, local_results_dir: str, fabric_name: str) -> Optional[str]:
        """
        Retrieve result bundle from APIC.
        
        Args:
            local_results_dir: Local directory to save results
            fabric_name: Name identifier for this fabric
            
        Returns:
            Path to retrieved bundle, or None if failed
        """
        try:
            # Find the result bundle on APIC
            # The script creates a bundle like: preupgrade_validator_YYYY-MM-DDTHH-MM-SS+0000.tgz
            find_cmd = "find /data/techsupport -name 'preupgrade_validator_*.tgz' -type f -mtime -1 | tail -1"
            stdin, stdout, stderr = self.ssh_client.exec_command(find_cmd)
            bundle_path = stdout.read().decode('utf-8').strip()
            
            if not bundle_path:
                log.warning(f"No result bundle found on {self.hostname}")
                return None
            
            # Also try to get the logs directory
            log_dir = "/data/techsupport/preupgrade_validator_logs"
            
            # Create local directory for this fabric
            fabric_dir = os.path.join(local_results_dir, fabric_name)
            os.makedirs(fabric_dir, exist_ok=True)
            
            # Download bundle
            sftp = self.ssh_client.open_sftp()
            local_bundle_path = os.path.join(fabric_dir, os.path.basename(bundle_path))
            sftp.get(bundle_path, local_bundle_path)
            
            # Also try to download the logs directory if it exists
            try:
                self._download_directory(sftp, log_dir, fabric_dir)
            except Exception as e:
                log.warning(f"Could not download logs directory: {e}")
            
            sftp.close()
            
            # Extract bundle
            if os.path.exists(local_bundle_path):
                extract_dir = os.path.join(fabric_dir, "extracted")
                os.makedirs(extract_dir, exist_ok=True)
                with tarfile.open(local_bundle_path, 'r:gz') as tar:
                    tar.extractall(extract_dir)
                log.info(f"Results retrieved from {self.hostname} to {local_bundle_path}")
                return extract_dir
            
            return None
        except Exception as e:
            log.error(f"Failed to retrieve results from {self.hostname}: {e}")
            return None
    
    def _download_directory(self, sftp, remote_dir: str, local_dir: str):
        """Recursively download a directory."""
        try:
            os.makedirs(local_dir, exist_ok=True)
            for item in sftp.listdir_attr(remote_dir):
                remote_path = f"{remote_dir}/{item.filename}"
                local_path = os.path.join(local_dir, item.filename)
                
                if item.st_mode & 0o170000 == 0o040000:  # Directory
                    self._download_directory(sftp, remote_path, local_path)
                else:  # File
                    sftp.get(remote_path, local_path)
        except Exception as e:
            log.debug(f"Error downloading directory {remote_dir}: {e}")
            raise
    
    def __enter__(self):
        """Context manager entry."""
        self.connect()
        return self
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        """Context manager exit."""
        self.disconnect()
