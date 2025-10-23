"""
Data models for the congestion simulation system using Pydantic for validation.

This module defines all configuration and result data structures used throughout
the benchmark system.
"""

from typing import List, Optional, Dict, Any
from datetime import datetime
from enum import Enum

from pydantic import BaseModel, Field, validator


class Protocol(str, Enum):
    """Supported protocols for testing."""
    TCP = "TCP"
    KCP_NORMAL = "KCP_NORMAL"
    KCP_FAST = "KCP_FAST"


class LogLevel(str, Enum):
    """Logging levels."""
    DEBUG = "DEBUG"
    INFO = "INFO"
    WARNING = "WARNING"
    ERROR = "ERROR"


class KCPModeParams(BaseModel):
    """KCP mode-specific parameters."""
    nodelay: int = Field(ge=0, le=1, description="Enable/disable nodelay")
    interval: int = Field(ge=10, le=5000, description="Update interval in ms")
    resend: int = Field(ge=0, le=10, description="Fast resend mode")
    nc: int = Field(ge=0, le=1, description="Turn off congestion control")


class KCPConfig(BaseModel):
    """
    KCP protocol configuration.

    This class defines all configuration parameters for the KCP reliable UDP protocol.

    Attributes:
        mtu: Maximum Transmission Unit in bytes.
            - Valid range: 52-9000 bytes
            - Recommended: >= 576 bytes (RFC 791 standard)
            - Values < 576 will trigger efficiency warnings
            - Available data space = MTU - 52 bytes (protocol headers)

        snd_wnd: Send window size in segments (1-32768)
        rcv_wnd: Receive window size in segments (1-32768)
        normal: KCP Normal mode parameters (default: low latency optimization off)
        fast: KCP Fast mode parameters (default: low latency optimization on)

    MTU Selection Guidelines:
        - For small packets (60-70 bytes): Use MTU=128 (76 bytes data, 59% efficiency)
        - For standard use: Use MTU=1400-1500 (1348-1448 bytes data, 96% efficiency)
        - For constrained networks: Use MTU=576 (524 bytes data, 91% efficiency)

    Examples:
        >>> # Standard configuration
        >>> config = KCPConfig(mtu=1400, snd_wnd=128, rcv_wnd=512)

        >>> # Small packet configuration (triggers warning)
        >>> config = KCPConfig(mtu=128, snd_wnd=256, rcv_wnd=1024)

        >>> # Calculate efficiency
        >>> from bench.kcp_adapter import calculate_mtu_efficiency
        >>> metrics = calculate_mtu_efficiency(config.mtu)
        >>> print(f"Efficiency: {metrics['efficiency_percent']:.1f}%")

    Warnings:
        Setting MTU < 576 bytes will trigger a UserWarning with detailed efficiency
        analysis. This is allowed but not recommended for production use.
    """
    mtu: int = Field(
        default=1400,
        ge=52,  # Absolute minimum: KCP(24) + UDP(8) + IPv4(20)
        le=9000,
        description="Maximum transmission unit (RFC 791 recommends >= 576 bytes)"
    )
    snd_wnd: int = Field(default=128, ge=1, le=32768, description="Send window size")
    rcv_wnd: int = Field(default=512, ge=1, le=32768, description="Receive window size")

    normal: KCPModeParams = Field(
        default=KCPModeParams(nodelay=0, interval=40, resend=0, nc=0),
        description="Normal mode parameters"
    )
    fast: KCPModeParams = Field(
        default=KCPModeParams(nodelay=1, interval=10, resend=2, nc=1),
        description="Fast mode parameters"
    )

    @validator('mtu')
    def validate_mtu_with_warning(cls, v):
        """
        Validate MTU value with efficiency warnings.

        Absolute minimum: 52 bytes (protocol headers)
        Recommended minimum: 576 bytes (RFC 791 standard)
        """
        MIN_MTU = 52  # KCP(24) + UDP(8) + IPv4(20)
        RECOMMENDED_MIN_MTU = 576  # RFC 791 standard

        if v < MIN_MTU:
            raise ValueError(
                f"MTU must be at least {MIN_MTU} bytes (minimum protocol headers). "
                f"Got {v} bytes. KCP requires: 24 bytes header, UDP: 8 bytes, IPv4: 20 bytes."
            )

        if v < RECOMMENDED_MIN_MTU:
            import warnings
            available_data = v - MIN_MTU
            overhead_ratio = MIN_MTU / available_data if available_data > 0 else float('inf')
            efficiency_percent = (available_data / v) * 100 if v > 0 else 0

            warnings.warn(
                f"\n"
                f"MTU {v} bytes is below RFC 791 recommended minimum ({RECOMMENDED_MIN_MTU} bytes)\n"
                f"\n"
                f"Efficiency Analysis:\n"
                f"  - Available data space: {available_data} bytes\n"
                f"  - Protocol overhead: {overhead_ratio:.2f}x ({overhead_ratio*100:.0f}%)\n"
                f"  - Transmission efficiency: {efficiency_percent:.1f}%\n"
                f"\n"
                f"Impact:\n"
                f"  - High protocol overhead reduces effective throughput\n"
                f"  - Large files require extensive fragmentation\n"
                f"  - Increased CPU usage for packet processing\n"
                f"  - May encounter network compatibility issues\n"
                f"\n"
                f"This configuration is NOT recommended for production use unless specifically required.\n",
                UserWarning,
                stacklevel=2
            )

        return v


class CaptureConfig(BaseModel):
    """Packet capture configuration."""
    interface: str = Field(default="lo", description="Network interface to capture on")
    include_eth_header: bool = Field(default=True, description="Include ethernet header in wire bytes")
    filter_expression: str = Field(default="", description="BPF filter expression")


class TestMatrix(BaseModel):
    """Test matrix configuration."""
    delays_ms: List[int] = Field(default=[10, 100], description="Simulated delays in milliseconds")
    losses: List[float] = Field(default=[0.0, 0.05], description="Packet loss rates (0.0-1.0)")
    protos: List[Protocol] = Field(
        default=[Protocol.TCP, Protocol.KCP_NORMAL, Protocol.KCP_FAST],
        description="Protocols to test"
    )
    
    @validator('losses')
    def validate_losses(cls, v):
        for loss in v:
            if not 0.0 <= loss <= 1.0:
                raise ValueError(f"Loss rate must be between 0.0 and 1.0, got {loss}")
        return v


class TestConfig(BaseModel):
    """Complete test configuration."""
    # Test timing
    duration_sec: int = Field(default=60, ge=10, description="Test duration in seconds")
    warmup_sec: int = Field(default=10, ge=5, description="Warmup period in seconds")
    cooldown_sec: int = Field(default=5, ge=2, description="Cooldown period in seconds")
    
    # Traffic parameters
    payload_bytes: int = Field(default=1024, ge=64, le=65536, description="Payload size per message")
    target_goodput_mbps: float = Field(default=20.0, ge=0.1, description="Target application throughput")
    rtt_probe_interval_ms: int = Field(default=100, ge=10, description="RTT probe interval in milliseconds")
    
    # Protocol configurations
    kcp: KCPConfig = Field(default_factory=KCPConfig)
    capture: CaptureConfig = Field(default_factory=CaptureConfig)
    matrix: TestMatrix = Field(default_factory=TestMatrix)
    
    # System monitoring
    cpu_sample_interval_ms: int = Field(default=500, ge=100, description="CPU sampling interval")
    log_level: LogLevel = Field(default=LogLevel.INFO, description="Logging level")
    
    # Network configuration
    server_port: int = Field(default=9000, ge=1024, le=65535, description="Server port")
    relay_port: int = Field(default=9001, ge=1024, le=65535, description="Relay port")
    client_bind_port: int = Field(default=0, ge=0, le=65535, description="Client bind port (0 for random)")


class TestScenario(BaseModel):
    """Single test scenario definition."""
    proto: Protocol
    delay_ms: int = Field(ge=0, description="Simulated delay in milliseconds")
    loss_rate: float = Field(ge=0.0, le=1.0, description="Packet loss rate")
    kcp_params: Optional[KCPModeParams] = Field(default=None, description="KCP parameters if applicable")
    
    def get_scenario_id(self) -> str:
        """Generate unique scenario identifier."""
        return f"{self.proto.value}_{self.delay_ms}ms_{self.loss_rate:.3f}"


class RTTStats(BaseModel):
    """RTT statistics."""
    p50_ms: float = Field(description="50th percentile RTT")
    p99_ms: float = Field(description="99th percentile RTT")
    max_ms: float = Field(description="Maximum RTT")
    std_ms: float = Field(description="RTT standard deviation")
    sample_count: int = Field(description="Number of RTT samples")


class CPUStats(BaseModel):
    """CPU usage statistics."""
    cpu_client_percent: float = Field(description="Client CPU usage percentage")
    cpu_server_percent: float = Field(description="Server CPU usage percentage")
    cpu_avg_percent: float = Field(description="Average CPU usage (max of client/server)")


class TestResult(BaseModel):
    """Complete test result for a single scenario."""
    scenario: TestScenario
    test_id: str = Field(description="Unique test identifier")
    start_time: datetime
    end_time: datetime
    
    # Latency statistics
    rtt_stats: RTTStats
    
    # Throughput metrics
    app_goodput_mbps: float = Field(description="Application layer goodput in Mbps")
    app_pps: float = Field(description="Application layer packets per second")
    
    # Protocol overhead
    overhead_ratio: float = Field(ge=1.0, description="Wire bytes / app payload bytes ratio")
    
    # CPU usage
    cpu_stats: CPUStats
    
    # Raw data for traceability
    wire_bytes_total: int = Field(description="Total wire-level bytes")
    wire_bytes_tx: int = Field(description="Transmitted wire bytes")
    wire_bytes_rx: int = Field(description="Received wire bytes")
    app_payload_bytes: int = Field(description="Application payload bytes")
    
    # Additional information
    notes: str = Field(default="", description="Additional notes or observations")
    pcap_file: Optional[str] = Field(default=None, description="Path to pcap file")
    
    def get_notes_with_params(self) -> str:
        """Get formatted notes including protocol parameters."""
        notes = []
        
        if self.scenario.kcp_params:
            kcp = self.scenario.kcp_params
            notes.append(f"nodelay={kcp.nodelay}, interval={kcp.interval}, resend={kcp.resend}, nc={kcp.nc}")
        
        notes.append(f"app_pps={self.app_pps:.1f}")
        notes.append(f"client={self.cpu_stats.cpu_client_percent:.2f}%, server={self.cpu_stats.cpu_server_percent:.2f}%")
        
        if self.notes:
            notes.append(self.notes)
        
        return "; ".join(notes)


class TestSuite(BaseModel):
    """Complete test suite results."""
    config: TestConfig
    results: List[TestResult] = Field(default_factory=list)
    suite_start_time: datetime
    suite_end_time: Optional[datetime] = None
    
    def add_result(self, result: TestResult):
        """Add a test result to the suite."""
        self.results.append(result)
    
    def get_summary_stats(self) -> Dict[str, Any]:
        """Get summary statistics for the test suite."""
        if not self.results:
            return {}
        
        return {
            "total_tests": len(self.results),
            "protocols_tested": list(set(r.scenario.proto for r in self.results)),
            "avg_goodput_mbps": sum(r.app_goodput_mbps for r in self.results) / len(self.results),
            "avg_overhead_ratio": sum(r.overhead_ratio for r in self.results) / len(self.results),
            "avg_cpu_percent": sum(r.cpu_stats.cpu_avg_percent for r in self.results) / len(self.results),
        }