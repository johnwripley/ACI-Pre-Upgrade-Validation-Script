"""
GetPASS Client Module
Handles credential retrieval from GetPASS system.
Supports both GetPASS API and command-line tool.
"""

import subprocess
import json
import logging
import requests
from typing import Tuple, Optional

log = logging.getLogger(__name__)


class GetPASSClient:
    """Client for retrieving credentials from GetPASS."""
    
    def __init__(self, server_url: str = "", account: str = "", timeout: int = 30):
        """
        Initialize GetPASS client.
        
        Args:
            server_url: GetPASS API server URL (empty for CLI tool)
            account: GetPASS account/application name
            timeout: Timeout in seconds
        """
        self.server_url = server_url
        self.account = account
        self.timeout = timeout
    
    def get_credentials(self, hostname: str) -> Tuple[str, str]:
        """
        Retrieve credentials for a given hostname.
        
        Args:
            hostname: APIC hostname or IP address
            
        Returns:
            Tuple of (username, password)
            
        Raises:
            Exception: If credential retrieval fails
        """
        if self.server_url:
            return self._get_from_api(hostname)
        else:
            return self._get_from_cli(hostname)
    
    def _get_from_api(self, hostname: str) -> Tuple[str, str]:
        """Retrieve credentials from GetPASS API."""
        try:
            url = f"{self.server_url}/api/v1/credentials"
            params = {
                "account": self.account,
                "hostname": hostname
            }
            response = requests.get(url, params=params, timeout=self.timeout)
            response.raise_for_status()
            data = response.json()
            return data.get("username", "admin"), data.get("password", "")
        except Exception as e:
            log.error(f"Failed to get credentials from GetPASS API: {e}")
            raise
    
    def _get_from_cli(self, hostname: str) -> Tuple[str, str]:
        """
        Retrieve credentials using GetPASS CLI tool.
        This assumes GetPASS CLI is installed and configured.
        """
        try:
            # Try common GetPASS CLI commands
            # Adjust based on your GetPASS implementation
            cmd = ["getpass", "get", "--hostname", hostname, "--account", self.account]
            result = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=self.timeout,
                check=True
            )
            
            # Parse JSON output
            data = json.loads(result.stdout)
            username = data.get("username", "admin")
            password = data.get("password", "")
            
            return username, password
        except FileNotFoundError:
            log.warning("GetPASS CLI not found. Falling back to prompt.")
            return self._prompt_credentials()
        except subprocess.CalledProcessError as e:
            log.error(f"GetPASS CLI failed: {e.stderr}")
            return self._prompt_credentials()
        except Exception as e:
            log.error(f"Failed to get credentials from GetPASS CLI: {e}")
            return self._prompt_credentials()
    
    def _prompt_credentials(self) -> Tuple[str, str]:
        """Fallback to prompting for credentials."""
        from getpass import getpass
        print(f"\nGetPASS not available. Please enter credentials manually.")
        username = input("Username: ")
        password = getpass("Password: ")
        return username, password
