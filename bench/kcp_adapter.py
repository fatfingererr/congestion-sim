"""
KCP Adapter - KCP parameter configuration wrapper.

This module provides a simplified interface for configuring KCP parameters
for Normal and Fast modes, abstracting the underlying KCP implementation details.

MTU Configuration Guidelines
=============================

The Maximum Transmission Unit (MTU) determines the size of each KCP packet and
significantly impacts protocol efficiency and performance.

Protocol Overhead Structure:
    Every KCP packet includes:
    - KCP header: 24 bytes (conv, cmd, frg, wnd, ts, sn, una, len)
    - UDP header: 8 bytes (ports, length, checksum)
    - IPv4 header: 20 bytes minimum (can be up to 60 bytes with options)
    - Total: 52 bytes minimum overhead per packet

Available Data Space:
    Application payload space = MTU - 52 bytes

Efficiency Metrics:
    - Efficiency = (Available Data / MTU) × 100%
    - Overhead Ratio = 52 / Available Data
    - Fragments per 1KB = ceil(1024 / Available Data)

MTU Selection Guide:

    Recommended Values:
    ┌──────┬────────────────┬────────────┬──────────────┬────────────────────┐
    │ MTU  │ Available Data │ Efficiency │ Overhead     │ Use Case           │
    ├──────┼────────────────┼────────────┼──────────────┼────────────────────┤
    │ 1500 │ 1448 bytes     │ 96.5%      │ 3.6%         │ Ethernet optimal   │
    │ 1400 │ 1348 bytes     │ 96.3%      │ 3.9%         │ Default, reliable  │
    │ 576  │ 524 bytes      │ 91.0%      │ 9.9%         │ RFC 791 minimum    │
    │ 256  │ 204 bytes      │ 79.7%      │ 25.5%        │ Constrained nets   │
    │ 128  │ 76 bytes       │ 59.4%      │ 68.4%        │ Small packets      │
    │ 64   │ 12 bytes       │ 18.8%      │ 433%         │ Not recommended    │
    └──────┴────────────────┴────────────┴──────────────┴────────────────────┘

    When to Use Low MTU (<576 bytes):
    - Transmitting very small packets (60-70 bytes)
    - Network hardware limitations (rare)
    - Testing extreme conditions

    Important: MTU < 576 bytes triggers efficiency warnings. Use only when
    specifically required and understand the performance implications.

Example Usage:
    >>> from bench.kcp_adapter import calculate_mtu_efficiency
    >>>
    >>> # Check efficiency before choosing MTU
    >>> metrics = calculate_mtu_efficiency(128)
    >>> print(f"MTU {metrics['mtu']}: {metrics['efficiency_percent']:.1f}% efficient")
    >>> print(f"Can carry {metrics['available_bytes']} bytes per packet")
    >>> print(f"1KB needs {metrics['fragments_per_kb']} segments")
    >>>
    >>> # View comparison table
    >>> from bench.kcp_adapter import print_mtu_efficiency_table
    >>> print_mtu_efficiency_table()
"""

import logging
from typing import Dict, Any, Optional
from dataclasses import dataclass

from .models import KCPModeParams, KCPConfig


@dataclass
class KCPInstance:
    """Mock KCP instance for development. Replace with actual KCP binding."""
    conv: int = 0
    mtu: int = 1400
    snd_wnd: int = 128
    rcv_wnd: int = 512
    nodelay: int = 0
    interval: int = 40
    resend: int = 0
    nc: int = 0
    
    def update(self, current_time_ms: int) -> None:
        """Update KCP state. Mock implementation."""
        pass
    
    def send(self, data: bytes) -> int:
        """Send data through KCP. Mock implementation."""
        return len(data)
    
    def recv(self, size: int) -> bytes:
        """Receive data from KCP. Mock implementation."""
        return b""
    
    def input(self, data: bytes) -> int:
        """Input UDP packet to KCP. Mock implementation."""
        return 0
    
    def output(self, data: bytes) -> None:
        """Output callback for UDP packets. Mock implementation."""
        pass


class KCPAdapter:
    """
    Adapter for KCP protocol configuration and management.
    
    This class provides a simplified interface for working with KCP,
    handling parameter setup for Normal and Fast modes.
    """
    
    def __init__(self, conv_id: int = 1):
        """
        Initialize KCP adapter.
        
        Args:
            conv_id: Conversation ID for KCP session
        """
        self.conv_id = conv_id
        self.logger = logging.getLogger(f"kcp_adapter.{conv_id}")
        self._kcp_instance: Optional[KCPInstance] = None
        self._current_config: Optional[KCPConfig] = None
        self._current_mode: Optional[str] = None
    
    def create_instance(self, config: KCPConfig) -> KCPInstance:
        """
        Create a new KCP instance with basic configuration.
        
        Args:
            config: KCP configuration
            
        Returns:
            Configured KCP instance
        """
        # For now, using mock implementation
        # In production, this would use actual KCP binding like:
        # import ikcp
        # kcp = ikcp.KCP(self.conv_id, self._output_callback)
        
        self._kcp_instance = KCPInstance(conv=self.conv_id)
        self._current_config = config
        
        # Apply basic configuration
        self._kcp_instance.mtu = config.mtu
        self._kcp_instance.snd_wnd = config.snd_wnd
        self._kcp_instance.rcv_wnd = config.rcv_wnd
        
        self.logger.info(f"Created KCP instance (conv={self.conv_id}, mtu={config.mtu})")
        return self._kcp_instance
    
    def setup_normal_mode(self, kcp: KCPInstance, params: KCPModeParams) -> Dict[str, Any]:
        """
        Configure KCP for Normal mode.
        
        Args:
            kcp: KCP instance to configure
            params: Normal mode parameters
            
        Returns:
            Applied configuration parameters
        """
        self.logger.info("Configuring KCP Normal mode")
        
        # Apply Normal mode parameters
        # In actual implementation:
        # kcp.nodelay(params.nodelay, params.interval, params.resend, params.nc)
        
        kcp.nodelay = params.nodelay
        kcp.interval = params.interval
        kcp.resend = params.resend
        kcp.nc = params.nc
        
        self._current_mode = "NORMAL"
        
        applied_config = {
            'mode': 'NORMAL',
            'nodelay': params.nodelay,
            'interval': params.interval,
            'resend': params.resend,
            'nc': params.nc,
            'mtu': kcp.mtu,
            'snd_wnd': kcp.snd_wnd,
            'rcv_wnd': kcp.rcv_wnd
        }
        
        self.logger.info(f"Normal mode configured: {applied_config}")
        return applied_config
    
    def setup_fast_mode(self, kcp: KCPInstance, params: KCPModeParams) -> Dict[str, Any]:
        """
        Configure KCP for Fast mode.
        
        Args:
            kcp: KCP instance to configure
            params: Fast mode parameters
            
        Returns:
            Applied configuration parameters
        """
        self.logger.info("Configuring KCP Fast mode")
        
        # Apply Fast mode parameters
        # In actual implementation:
        # kcp.nodelay(params.nodelay, params.interval, params.resend, params.nc)
        
        kcp.nodelay = params.nodelay
        kcp.interval = params.interval
        kcp.resend = params.resend
        kcp.nc = params.nc
        
        self._current_mode = "FAST"
        
        applied_config = {
            'mode': 'FAST',
            'nodelay': params.nodelay,
            'interval': params.interval,
            'resend': params.resend,
            'nc': params.nc,
            'mtu': kcp.mtu,
            'snd_wnd': kcp.snd_wnd,
            'rcv_wnd': kcp.rcv_wnd
        }
        
        self.logger.info(f"Fast mode configured: {applied_config}")
        return applied_config
    
    def get_current_params(self) -> Optional[Dict[str, Any]]:
        """
        Get current KCP parameters.
        
        Returns:
            Current configuration parameters or None if not configured
        """
        if not self._kcp_instance:
            return None
        
        return {
            'mode': self._current_mode,
            'nodelay': self._kcp_instance.nodelay,
            'interval': self._kcp_instance.interval,
            'resend': self._kcp_instance.resend,
            'nc': self._kcp_instance.nc,
            'mtu': self._kcp_instance.mtu,
            'snd_wnd': self._kcp_instance.snd_wnd,
            'rcv_wnd': self._kcp_instance.rcv_wnd,
            'conv': self._kcp_instance.conv
        }
    
    def create_and_configure(self, config: KCPConfig, mode: str) -> tuple[KCPInstance, Dict[str, Any]]:
        """
        Create KCP instance and configure for specified mode.
        
        Args:
            config: KCP configuration
            mode: Mode to configure ('NORMAL' or 'FAST')
            
        Returns:
            Tuple of (KCP instance, applied configuration)
            
        Raises:
            ValueError: If mode is not supported
        """
        # Create instance
        kcp = self.create_instance(config)
        
        # Configure mode
        if mode.upper() == 'NORMAL':
            applied_config = self.setup_normal_mode(kcp, config.normal)
        elif mode.upper() == 'FAST':
            applied_config = self.setup_fast_mode(kcp, config.fast)
        else:
            raise ValueError(f"Unsupported KCP mode: {mode}")
        
        return kcp, applied_config
    
    def _output_callback(self, data: bytes) -> None:
        """
        Callback for KCP output (UDP packets to send).
        
        This would be implemented to send UDP packets in a real KCP implementation.
        
        Args:
            data: UDP packet data to send
        """
        # In real implementation, this would send UDP packet
        # For now, just log
        self.logger.debug(f"KCP output: {len(data)} bytes")


def create_kcp_adapter(conv_id: int = 1) -> KCPAdapter:
    """
    Factory function to create a KCP adapter.
    
    Args:
        conv_id: Conversation ID for KCP session
        
    Returns:
        KCPAdapter instance
    """
    return KCPAdapter(conv_id)


def validate_kcp_config(config: KCPConfig) -> bool:
    """
    Validate KCP configuration parameters.

    Args:
        config: KCP configuration to validate

    Returns:
        True if configuration is valid

    Raises:
        ValueError: If configuration is invalid
    """
    MIN_MTU = 52  # KCP(24) + UDP(8) + IPv4(20)
    MAX_MTU = 9000
    RECOMMENDED_MIN_MTU = 576  # RFC 791 standard

    # Validate MTU range
    if config.mtu < MIN_MTU:
        raise ValueError(
            f"MTU {config.mtu} is too small. Minimum required: {MIN_MTU} bytes. "
            f"Protocol headers: KCP(24) + UDP(8) + IPv4(20) = {MIN_MTU} bytes."
        )

    if config.mtu > MAX_MTU:
        raise ValueError(
            f"MTU {config.mtu} exceeds maximum allowed value ({MAX_MTU} bytes)."
        )

    # Warn if below RFC 791 recommended minimum
    if config.mtu < RECOMMENDED_MIN_MTU:
        logger = logging.getLogger('kcp_adapter')
        available_data = config.mtu - MIN_MTU
        overhead_ratio = MIN_MTU / available_data if available_data > 0 else float('inf')

        logger.warning(
            f"MTU {config.mtu} is below RFC 791 minimum ({RECOMMENDED_MIN_MTU} bytes). "
            f"Only {available_data} bytes available for application data. "
            f"Protocol overhead: {overhead_ratio:.1f}x ({overhead_ratio*100:.0f}%). "
            f"This configuration may cause performance degradation."
        )

    # Validate window sizes
    if config.snd_wnd < 1 or config.rcv_wnd < 1:
        raise ValueError("Window sizes must be positive")

    if config.snd_wnd > 32768 or config.rcv_wnd > 32768:
        raise ValueError("Window sizes must not exceed 32768")

    # Validate mode parameters
    for mode_name, params in [("normal", config.normal), ("fast", config.fast)]:
        if not 0 <= params.nodelay <= 1:
            raise ValueError(f"{mode_name} mode: nodelay must be 0 or 1")

        if not 10 <= params.interval <= 5000:
            raise ValueError(f"{mode_name} mode: interval must be between 10 and 5000")

        if not 0 <= params.resend <= 10:
            raise ValueError(f"{mode_name} mode: resend must be between 0 and 10")

        if not 0 <= params.nc <= 1:
            raise ValueError(f"{mode_name} mode: nc must be 0 or 1")

    return True


def calculate_mtu_efficiency(mtu: int) -> Dict[str, Any]:
    """
    Calculate efficiency metrics for a given MTU value.

    This function computes various efficiency metrics to help users understand
    the performance implications of their MTU choice.

    Args:
        mtu: MTU value in bytes

    Returns:
        Dictionary containing efficiency metrics:
        - mtu: Input MTU value
        - header_bytes: Total protocol header overhead
        - available_bytes: Data space available for application payload
        - overhead_ratio: Header to payload ratio (lower is better)
        - overhead_percent: Overhead as percentage
        - efficiency_percent: Payload efficiency (higher is better)
        - fragments_per_kb: Number of segments needed to transmit 1KB
        - warnings: List of efficiency warnings

    Example:
        >>> metrics = calculate_mtu_efficiency(128)
        >>> print(f"Efficiency: {metrics['efficiency_percent']:.1f}%")
        Efficiency: 59.4%
    """
    HEADER_SIZE = 52  # KCP(24) + UDP(8) + IPv4(20)
    RECOMMENDED_MIN_MTU = 576

    if mtu < HEADER_SIZE:
        return {
            'mtu': mtu,
            'header_bytes': HEADER_SIZE,
            'available_bytes': 0,
            'overhead_ratio': float('inf'),
            'overhead_percent': float('inf'),
            'efficiency_percent': 0.0,
            'fragments_per_kb': float('inf'),
            'warnings': [f'MTU too small - cannot carry any application data (minimum {HEADER_SIZE} bytes)']
        }

    available_bytes = mtu - HEADER_SIZE

    # Handle edge case where MTU equals header size exactly (0 bytes available)
    if available_bytes == 0:
        return {
            'mtu': mtu,
            'header_bytes': HEADER_SIZE,
            'available_bytes': 0,
            'overhead_ratio': float('inf'),
            'overhead_percent': float('inf'),
            'efficiency_percent': 0.0,
            'fragments_per_kb': float('inf'),
            'warnings': [f'MTU equals header size - cannot carry any application data']
        }

    overhead_ratio = HEADER_SIZE / available_bytes
    overhead_percent = overhead_ratio * 100
    efficiency_percent = (available_bytes / mtu) * 100

    # Calculate fragmentation for 1KB payload
    payload_1kb = 1024
    fragments_per_kb = (payload_1kb + available_bytes - 1) // available_bytes  # Ceiling division

    # Collect warnings
    warnings = []
    if mtu < RECOMMENDED_MIN_MTU:
        warnings.append(f'Below RFC 791 minimum ({RECOMMENDED_MIN_MTU} bytes)')

    if overhead_ratio > 1.0:
        warnings.append(f'Protocol overhead ({overhead_ratio:.1f}x) exceeds payload size')
    elif overhead_ratio > 0.5:
        warnings.append(f'High overhead ratio: {overhead_percent:.0f}%')

    if fragments_per_kb > 10:
        warnings.append(f'High fragmentation: {fragments_per_kb} segments per 1KB')

    if efficiency_percent < 50:
        warnings.append(f'Low efficiency: only {efficiency_percent:.1f}% of bandwidth for data')

    return {
        'mtu': mtu,
        'header_bytes': HEADER_SIZE,
        'available_bytes': available_bytes,
        'overhead_ratio': overhead_ratio,
        'overhead_percent': overhead_percent,
        'efficiency_percent': efficiency_percent,
        'fragments_per_kb': fragments_per_kb,
        'warnings': warnings
    }


def print_mtu_efficiency_table():
    """
    Print a comparison table of MTU efficiency for common values.

    This is a utility function useful for debugging and documentation.
    """
    print("\nMTU Efficiency Comparison Table")
    print("=" * 100)
    print(f"{'MTU':>6} | {'Available':>9} | {'Efficiency':>10} | {'Overhead':>10} | {'Fragments':>10} | Warnings")
    print(f"{'(bytes)':>6} | {'Data (B)':>9} | {'(%)':>10} | {'Ratio':>10} | {'per 1KB':>10} |")
    print("-" * 100)

    for mtu in [52, 64, 104, 128, 256, 576, 1400, 1500]:
        metrics = calculate_mtu_efficiency(mtu)
        warnings_str = '; '.join(metrics['warnings'][:2]) if metrics['warnings'] else 'None'
        if len(warnings_str) > 40:
            warnings_str = warnings_str[:37] + '...'

        print(
            f"{metrics['mtu']:6d} | "
            f"{metrics['available_bytes']:9d} | "
            f"{metrics['efficiency_percent']:9.1f}% | "
            f"{metrics['overhead_ratio']:9.2f}x | "
            f"{metrics['fragments_per_kb']:10d} | "
            f"{warnings_str}"
        )

    print("=" * 100)


# Note: KCP Python binding installation
"""
To use actual KCP, install a Python KCP binding:

Option 1: Using ikcp
pip install ikcp

Option 2: Using kcp-python
pip install kcp

Option 3: Build from source
git clone https://github.com/skywind3000/kcp
# Follow build instructions

If no Python binding is available, consider:
1. Using a Go/C++ sidecar process
2. Creating a simple C extension
3. Using UDP with manual reliability (for testing)
"""