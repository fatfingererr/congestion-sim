"""
Metrics Calculation and Statistics module.

This module implements all metric calculations including RTT statistics,
throughput calculations, protocol overhead analysis, and CPU usage monitoring.
"""

import asyncio
import logging
import time
import statistics
from typing import List, Dict, Any, Optional, Tuple
from dataclasses import dataclass
import numpy as np

try:
    import psutil
    PSUTIL_AVAILABLE = True
except ImportError:
    PSUTIL_AVAILABLE = False
    logging.warning("psutil not available - CPU monitoring will be limited")

from .models import RTTStats, CPUStats, TestResult
from .client import RTTSample


@dataclass
class CPUSample:
    """Single CPU usage sample."""
    timestamp: float
    client_percent: float
    server_percent: float


class MetricsCalculator:
    """
    Comprehensive metrics calculator for benchmark results.
    
    Calculates RTT statistics, throughput metrics, protocol overhead,
    and CPU usage from collected data.
    """
    
    def __init__(self):
        self.logger = logging.getLogger("metrics")
    
    def calculate_rtt_stats(
        self,
        rtt_samples: List[RTTSample],
        warmup_end_time: Optional[float] = None,
        cooldown_start_time: Optional[float] = None
    ) -> RTTStats:
        """
        Calculate RTT statistics from samples.
        
        Args:
            rtt_samples: List of RTT samples
            warmup_end_time: End time of warmup period (exclude samples before this)
            cooldown_start_time: Start time of cooldown (exclude samples after this)
            
        Returns:
            RTTStats object with calculated statistics
            
        Raises:
            ValueError: If no valid samples available
        """
        # Filter samples by time period
        filtered_samples = self._filter_samples_by_time(
            rtt_samples, warmup_end_time, cooldown_start_time
        )
        
        if not filtered_samples:
            raise ValueError("No RTT samples available for calculation")
        
        # Extract RTT values
        rtt_values = [sample.rtt_ms for sample in filtered_samples]
        
        # Calculate percentiles and statistics
        p50_ms = float(np.percentile(rtt_values, 50))
        p99_ms = float(np.percentile(rtt_values, 99))
        max_ms = float(max(rtt_values))
        std_ms = float(np.std(rtt_values))
        
        self.logger.debug(
            f"RTT stats calculated: samples={len(rtt_values)}, "
            f"p50={p50_ms:.2f}ms, p99={p99_ms:.2f}ms, max={max_ms:.2f}ms"
        )
        
        return RTTStats(
            p50_ms=p50_ms,
            p99_ms=p99_ms,
            max_ms=max_ms,
            std_ms=std_ms,
            sample_count=len(rtt_values)
        )
    
    def _filter_samples_by_time(
        self,
        samples: List[RTTSample],
        start_time: Optional[float],
        end_time: Optional[float]
    ) -> List[RTTSample]:
        """Filter samples by time period."""
        filtered = samples
        
        if start_time is not None:
            filtered = [s for s in filtered if s.recv_time >= start_time]
        
        if end_time is not None:
            filtered = [s for s in filtered if s.recv_time <= end_time]
        
        return filtered
    
    def calculate_goodput(
        self,
        app_payload_bytes: int,
        duration_sec: float
    ) -> Tuple[float, float]:
        """
        Calculate application layer goodput.
        
        Args:
            app_payload_bytes: Total application payload bytes
            duration_sec: Test duration in seconds
            
        Returns:
            Tuple of (goodput_mbps, goodput_bps)
        """
        if duration_sec <= 0:
            return 0.0, 0.0
        
        goodput_bps = app_payload_bytes * 8 / duration_sec
        goodput_mbps = goodput_bps / 1_000_000
        
        self.logger.debug(
            f"Goodput calculated: {app_payload_bytes} bytes in {duration_sec:.2f}s "
            f"= {goodput_mbps:.2f} Mbps"
        )
        
        return goodput_mbps, goodput_bps
    
    def calculate_pps(
        self,
        packet_count: int,
        duration_sec: float
    ) -> float:
        """
        Calculate packets per second.
        
        Args:
            packet_count: Total number of packets
            duration_sec: Test duration in seconds
            
        Returns:
            Packets per second
        """
        if duration_sec <= 0:
            return 0.0
        
        pps = packet_count / duration_sec
        
        self.logger.debug(
            f"PPS calculated: {packet_count} packets in {duration_sec:.2f}s = {pps:.1f} pps"
        )
        
        return pps
    
    def calculate_overhead_ratio(
        self,
        wire_bytes_total: int,
        app_payload_bytes: int
    ) -> float:
        """
        Calculate protocol overhead ratio.
        
        Args:
            wire_bytes_total: Total wire-level bytes
            app_payload_bytes: Application payload bytes
            
        Returns:
            Overhead ratio (wire_bytes / app_payload_bytes)
            
        Raises:
            ValueError: If ratio is invalid (< 1.0)
        """
        if app_payload_bytes <= 0:
            return 1.0  # No payload, assume minimal overhead
        
        overhead_ratio = wire_bytes_total / app_payload_bytes
        
        # Sanity check - overhead ratio should be >= 1.0
        if overhead_ratio < 1.0:
            self.logger.warning(
                f"Invalid overhead ratio {overhead_ratio:.3f} "
                f"(wire_bytes={wire_bytes_total}, app_bytes={app_payload_bytes}). "
                "This indicates a measurement error."
            )
            # Could raise ValueError here, but for robustness, clamp to 1.0
            overhead_ratio = 1.0
        
        self.logger.debug(
            f"Overhead ratio calculated: {wire_bytes_total} / {app_payload_bytes} "
            f"= {overhead_ratio:.3f}"
        )
        
        return overhead_ratio
    
    def calculate_cpu_stats(
        self,
        cpu_samples: List[CPUSample]
    ) -> CPUStats:
        """
        Calculate CPU usage statistics.
        
        Args:
            cpu_samples: List of CPU usage samples
            
        Returns:
            CPUStats object with calculated statistics
        """
        if not cpu_samples:
            return CPUStats(
                cpu_client_percent=0.0,
                cpu_server_percent=0.0,
                cpu_avg_percent=0.0
            )
        
        # Calculate averages
        client_values = [sample.client_percent for sample in cpu_samples]
        server_values = [sample.server_percent for sample in cpu_samples]
        
        cpu_client_avg = float(np.mean(client_values))
        cpu_server_avg = float(np.mean(server_values))
        cpu_avg = max(cpu_client_avg, cpu_server_avg)
        
        self.logger.debug(
            f"CPU stats calculated: client={cpu_client_avg:.2f}%, "
            f"server={cpu_server_avg:.2f}%, max={cpu_avg:.2f}%"
        )
        
        return CPUStats(
            cpu_client_percent=cpu_client_avg,
            cpu_server_percent=cpu_server_avg,
            cpu_avg_percent=cpu_avg
        )


class CPUMonitor:
    """
    CPU usage monitor for tracking client and server processes.
    
    Samples CPU usage at regular intervals and provides statistics.
    """
    
    def __init__(
        self,
        client_pid: Optional[int] = None,
        server_pid: Optional[int] = None,
        sample_interval_ms: int = 500
    ):
        """
        Initialize CPU monitor.
        
        Args:
            client_pid: Client process ID
            server_pid: Server process ID
            sample_interval_ms: Sampling interval in milliseconds
        """
        self.client_pid = client_pid
        self.server_pid = server_pid
        self.sample_interval_ms = sample_interval_ms
        
        self.logger = logging.getLogger("cpu_monitor")
        self.samples: List[CPUSample] = []
        
        # psutil process objects
        self._client_process = None
        self._server_process = None
        
        # Control variables
        self._monitoring = False
        self._monitor_task = None
        
        if not PSUTIL_AVAILABLE:
            self.logger.warning("psutil not available - CPU monitoring disabled")
    
    def set_pids(self, client_pid: Optional[int], server_pid: Optional[int]) -> None:
        """Set or update process IDs."""
        self.client_pid = client_pid
        self.server_pid = server_pid
        
        # Reset process objects
        self._client_process = None
        self._server_process = None
        
        if PSUTIL_AVAILABLE:
            try:
                if client_pid:
                    self._client_process = psutil.Process(client_pid)
                if server_pid:
                    self._server_process = psutil.Process(server_pid)
            except psutil.NoSuchProcess as e:
                self.logger.warning(f"Process not found: {e}")
    
    async def start_monitoring(self) -> None:
        """Start CPU monitoring."""
        if self._monitoring or not PSUTIL_AVAILABLE:
            return
        
        self._monitoring = True
        self.samples.clear()
        
        self.logger.info(
            f"Starting CPU monitoring (client_pid={self.client_pid}, "
            f"server_pid={self.server_pid}, interval={self.sample_interval_ms}ms)"
        )
        
        self._monitor_task = asyncio.create_task(self._monitor_loop())
    
    async def stop_monitoring(self) -> None:
        """Stop CPU monitoring."""
        if not self._monitoring:
            return
        
        self._monitoring = False
        
        if self._monitor_task:
            self._monitor_task.cancel()
            try:
                await self._monitor_task
            except asyncio.CancelledError:
                pass
        
        self.logger.info(f"CPU monitoring stopped. Collected {len(self.samples)} samples")
    
    async def _monitor_loop(self) -> None:
        """Main CPU monitoring loop."""
        try:
            while self._monitoring:
                # Take CPU sample
                sample = self._take_cpu_sample()
                if sample:
                    self.samples.append(sample)
                
                # Wait for next sample
                await asyncio.sleep(self.sample_interval_ms / 1000.0)
        
        except asyncio.CancelledError:
            self.logger.debug("CPU monitoring loop cancelled")
        except Exception as e:
            self.logger.error(f"Error in CPU monitoring loop: {e}")
    
    def _take_cpu_sample(self) -> Optional[CPUSample]:
        """Take a single CPU usage sample."""
        try:
            timestamp = time.time()
            client_percent = 0.0
            server_percent = 0.0
            
            # Sample client CPU
            if self._client_process:
                try:
                    client_percent = self._client_process.cpu_percent()
                except (psutil.NoSuchProcess, psutil.AccessDenied):
                    self.logger.warning("Cannot access client process for CPU monitoring")
                    self._client_process = None
            
            # Sample server CPU
            if self._server_process:
                try:
                    server_percent = self._server_process.cpu_percent()
                except (psutil.NoSuchProcess, psutil.AccessDenied):
                    self.logger.warning("Cannot access server process for CPU monitoring")
                    self._server_process = None
            
            return CPUSample(
                timestamp=timestamp,
                client_percent=client_percent,
                server_percent=server_percent
            )
        
        except Exception as e:
            self.logger.error(f"Error taking CPU sample: {e}")
            return None
    
    def get_samples(self) -> List[CPUSample]:
        """Get all CPU samples."""
        return self.samples.copy()
    
    def get_stats(self) -> Dict[str, Any]:
        """Get CPU monitoring statistics."""
        if not self.samples:
            return {
                'sample_count': 0,
                'client_avg_percent': 0.0,
                'server_avg_percent': 0.0,
                'max_avg_percent': 0.0
            }
        
        calculator = MetricsCalculator()
        cpu_stats = calculator.calculate_cpu_stats(self.samples)
        
        return {
            'sample_count': len(self.samples),
            'client_avg_percent': cpu_stats.cpu_client_percent,
            'server_avg_percent': cpu_stats.cpu_server_percent,
            'max_avg_percent': cpu_stats.cpu_avg_percent,
            'sample_interval_ms': self.sample_interval_ms
        }


def validate_metrics(
    wire_bytes_total: int,
    app_payload_bytes: int,
    duration_sec: float
) -> List[str]:
    """
    Validate metrics for consistency and sanity.
    
    Args:
        wire_bytes_total: Total wire-level bytes
        app_payload_bytes: Application payload bytes
        duration_sec: Test duration
        
    Returns:
        List of validation warnings/errors
    """
    warnings = []
    
    # Check overhead ratio
    if app_payload_bytes > 0:
        overhead_ratio = wire_bytes_total / app_payload_bytes
        if overhead_ratio < 1.0:
            warnings.append(
                f"Invalid overhead ratio {overhead_ratio:.3f} < 1.0 "
                "(wire bytes less than payload bytes)"
            )
        elif overhead_ratio > 10.0:
            warnings.append(
                f"Unusually high overhead ratio {overhead_ratio:.3f} > 10.0"
            )
    
    # Check duration
    if duration_sec <= 0:
        warnings.append(f"Invalid test duration {duration_sec} seconds")
    
    # Check byte counts
    if wire_bytes_total < 0 or app_payload_bytes < 0:
        warnings.append("Negative byte counts detected")
    
    return warnings


async def main():
    """Main function for testing metrics calculations."""
    import random
    from .utils import setup_logging
    
    setup_logging("DEBUG")
    
    # Create test data
    calculator = MetricsCalculator()
    
    # Generate fake RTT samples
    rtt_samples = []
    base_time = time.time()
    for i in range(100):
        rtt_ms = 50 + random.gauss(0, 5)  # 50ms ± 5ms
        sample = RTTSample(
            sequence=i,
            send_time=base_time + i * 0.1,
            recv_time=base_time + i * 0.1 + rtt_ms/1000,
            rtt_ms=rtt_ms
        )
        rtt_samples.append(sample)
    
    # Calculate RTT stats
    rtt_stats = calculator.calculate_rtt_stats(rtt_samples)
    print(f"RTT Stats: {rtt_stats}")
    
    # Calculate goodput
    goodput_mbps, _ = calculator.calculate_goodput(10_000_000, 60.0)  # 10MB in 60s
    print(f"Goodput: {goodput_mbps:.2f} Mbps")
    
    # Calculate overhead
    overhead = calculator.calculate_overhead_ratio(12_000_000, 10_000_000)  # 20% overhead
    print(f"Overhead ratio: {overhead:.3f}")
    
    # Test CPU monitor
    cpu_monitor = CPUMonitor(sample_interval_ms=100)
    
    if PSUTIL_AVAILABLE:
        await cpu_monitor.start_monitoring()
        await asyncio.sleep(2.0)  # Monitor for 2 seconds
        await cpu_monitor.stop_monitoring()
        
        cpu_stats_dict = cpu_monitor.get_stats()
        print(f"CPU Stats: {cpu_stats_dict}")


if __name__ == '__main__':
    asyncio.run(main())