"""
Utility functions for the congestion simulation system.

This module provides common utility functions used throughout the benchmark system.
"""

import os
import yaml
import logging
import uuid
from datetime import datetime
from pathlib import Path
from typing import Optional

from .models import TestConfig, LogLevel


def load_config(path: str) -> TestConfig:
    """
    Load and validate YAML configuration file.
    
    Args:
        path: Path to the configuration file
        
    Returns:
        Validated TestConfig object
        
    Raises:
        FileNotFoundError: If config file doesn't exist
        yaml.YAMLError: If YAML parsing fails
        pydantic.ValidationError: If configuration is invalid
    """
    config_path = Path(path)
    if not config_path.exists():
        raise FileNotFoundError(f"Configuration file not found: {path}")
    
    with open(config_path, 'r', encoding='utf-8') as f:
        config_data = yaml.safe_load(f)
    
    return TestConfig(**config_data)


def setup_logging(level: str = "INFO", log_file: Optional[str] = None) -> logging.Logger:
    """
    Set up logging configuration.
    
    Args:
        level: Logging level (DEBUG, INFO, WARNING, ERROR)
        log_file: Optional log file path. If None, logs only to console.
        
    Returns:
        Configured logger instance
    """
    # Convert string level to logging constant
    numeric_level = getattr(logging, level.upper(), logging.INFO)
    
    # Create formatter
    formatter = logging.Formatter(
        '%(asctime)s - %(name)s - %(levelname)s - %(message)s',
        datefmt='%Y-%m-%d %H:%M:%S'
    )
    
    # Set up root logger
    root_logger = logging.getLogger()
    root_logger.setLevel(numeric_level)
    
    # Clear any existing handlers
    root_logger.handlers.clear()
    
    # Console handler
    console_handler = logging.StreamHandler()
    console_handler.setFormatter(formatter)
    root_logger.addHandler(console_handler)
    
    # File handler if specified
    if log_file:
        ensure_directory(os.path.dirname(log_file))
        file_handler = logging.FileHandler(log_file)
        file_handler.setFormatter(formatter)
        root_logger.addHandler(file_handler)
    
    return root_logger


def ensure_directory(path: str) -> None:
    """
    Ensure directory exists, creating it if necessary.
    
    Args:
        path: Directory path to ensure exists
    """
    if path:  # Only create if path is not empty
        Path(path).mkdir(parents=True, exist_ok=True)


def generate_test_id() -> str:
    """
    Generate unique test identifier with timestamp and UUID.
    
    Returns:
        Unique test ID string in format: YYYYMMDD_HHMMSS_uuid
    """
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    unique_id = str(uuid.uuid4())[:8]
    return f"{timestamp}_{unique_id}"


def format_timestamp(dt: Optional[datetime] = None) -> str:
    """
    Format timestamp for use in filenames.
    
    Args:
        dt: Datetime object. If None, uses current time.
        
    Returns:
        Formatted timestamp string (YYYYMMDD_HHMMSS)
    """
    if dt is None:
        dt = datetime.now()
    return dt.strftime("%Y%m%d_%H%M%S")


def format_bytes(bytes_value: int) -> str:
    """
    Format bytes value in human-readable format.
    
    Args:
        bytes_value: Number of bytes
        
    Returns:
        Formatted string (e.g., "1.2 MB", "3.4 KB")
    """
    for unit in ['B', 'KB', 'MB', 'GB']:
        if bytes_value < 1024.0:
            return f"{bytes_value:.1f} {unit}"
        bytes_value /= 1024.0
    return f"{bytes_value:.1f} TB"


def format_duration(seconds: float) -> str:
    """
    Format duration in human-readable format.
    
    Args:
        seconds: Duration in seconds
        
    Returns:
        Formatted string (e.g., "1m 23s", "2h 15m")
    """
    if seconds < 60:
        return f"{seconds:.1f}s"
    elif seconds < 3600:
        minutes = int(seconds // 60)
        secs = seconds % 60
        return f"{minutes}m {secs:.0f}s"
    else:
        hours = int(seconds // 3600)
        minutes = int((seconds % 3600) // 60)
        return f"{hours}h {minutes}m"


def validate_network_interface(interface: str) -> bool:
    """
    Validate that a network interface exists.
    
    Args:
        interface: Network interface name (e.g., 'eth0', 'lo')
        
    Returns:
        True if interface exists, False otherwise
    """
    try:
        import psutil
        interfaces = psutil.net_if_addrs()
        return interface in interfaces
    except ImportError:
        # Fallback method using /sys/class/net
        return Path(f"/sys/class/net/{interface}").exists()


def get_available_interfaces() -> list:
    """
    Get list of available network interfaces.
    
    Returns:
        List of interface names
    """
    try:
        import psutil
        return list(psutil.net_if_addrs().keys())
    except ImportError:
        # Fallback method using /sys/class/net
        net_path = Path("/sys/class/net")
        if net_path.exists():
            return [iface.name for iface in net_path.iterdir() if iface.is_dir()]
        return []


def check_pcap_permissions() -> tuple[bool, str]:
    """
    Check if current user has permissions for packet capture.
    
    Returns:
        Tuple of (has_permission, error_message)
    """
    import os
    import subprocess
    
    # Check if running as root
    if os.geteuid() == 0:
        return True, "Running as root"
    
    # Check for CAP_NET_RAW capability
    try:
        result = subprocess.run(
            ["getcap", "/usr/bin/python3"],
            capture_output=True,
            text=True,
            timeout=5
        )
        if "cap_net_raw" in result.stdout.lower():
            return True, "CAP_NET_RAW capability present"
    except (subprocess.TimeoutExpired, FileNotFoundError):
        pass
    
    # Check if user is in wireshark group
    try:
        import grp
        wireshark_group = grp.getgrnam('wireshark')
        if os.getuid() in wireshark_group.gr_mem:
            return True, "User in wireshark group"
    except KeyError:
        pass
    
    return False, (
        "Insufficient permissions for packet capture. "
        "Run as root, set CAP_NET_RAW capability, or add user to wireshark group."
    )


def safe_divide(numerator: float, denominator: float, default: float = 0.0) -> float:
    """
    Safely divide two numbers, returning default if denominator is zero.
    
    Args:
        numerator: Numerator value
        denominator: Denominator value
        default: Default value to return if denominator is zero
        
    Returns:
        Result of division or default value
    """
    return numerator / denominator if denominator != 0 else default


def clamp(value: float, min_value: float, max_value: float) -> float:
    """
    Clamp value between min and max bounds.
    
    Args:
        value: Value to clamp
        min_value: Minimum allowed value
        max_value: Maximum allowed value
        
    Returns:
        Clamped value
    """
    return max(min_value, min(value, max_value))