"""
KCP Adapter - KCP parameter configuration wrapper.

This module provides a simplified interface for configuring KCP parameters
for Normal and Fast modes, abstracting the underlying KCP implementation details.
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
    # Validate MTU
    if not 576 <= config.mtu <= 9000:
        raise ValueError(f"MTU must be between 576 and 9000, got {config.mtu}")
    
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