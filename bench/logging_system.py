"""
Enhanced Logging and Traceability system for the congestion simulation.

This module provides comprehensive logging capabilities including JSON logs,
timeseries data collection, and pcap file management for full traceability.
"""

import json
import logging
import time
from datetime import datetime
from pathlib import Path
from typing import Dict, Any, List, Optional
from dataclasses import dataclass, asdict

from .models import TestScenario, TestResult, TestConfig
from .utils import ensure_directory, format_timestamp


@dataclass
class TimeseriesDataPoint:
    """Single timeseries data point."""
    timestamp: float
    app_payload_bytes_per_sec: int = 0
    wire_bytes_tx_per_sec: int = 0
    wire_bytes_rx_per_sec: int = 0
    rtt_p50_per_sec: float = 0.0
    rtt_p99_per_sec: float = 0.0
    cpu_client_per_sec: float = 0.0
    cpu_server_per_sec: float = 0.0
    packets_tx_per_sec: int = 0
    packets_rx_per_sec: int = 0


@dataclass
class TestLog:
    """Complete test log structure."""
    test_id: str
    start_time: str
    end_time: str
    scenario: Dict[str, Any]
    kcp_params: Optional[Dict[str, Any]] = None
    timeseries: List[Dict[str, Any]] = None
    final_metrics: Optional[Dict[str, Any]] = None
    errors: List[str] = None
    warnings: List[str] = None
    
    def __post_init__(self):
        if self.timeseries is None:
            self.timeseries = []
        if self.errors is None:
            self.errors = []
        if self.warnings is None:
            self.warnings = []


class JSONLogger:
    """
    JSON logger for structured test data.
    
    Provides comprehensive logging in JSON format for full traceability
    and post-test analysis.
    """
    
    def __init__(self, log_dir: str = "results/logs"):
        """
        Initialize JSON logger.
        
        Args:
            log_dir: Directory for JSON log files
        """
        self.log_dir = Path(log_dir)
        ensure_directory(str(self.log_dir))
        
        self.logger = logging.getLogger("json_logger")
        self._current_test_log: Optional[TestLog] = None
        self._timeseries_data: List[TimeseriesDataPoint] = []
        self._last_timeseries_time = 0.0
    
    def start_test_log(
        self,
        test_id: str,
        scenario: TestScenario,
        kcp_params: Optional[Dict[str, Any]] = None
    ) -> None:
        """
        Start logging for a new test.
        
        Args:
            test_id: Unique test identifier
            scenario: Test scenario
            kcp_params: KCP parameters if applicable
        """
        self.logger.info(f"Starting test log for {test_id}")
        
        self._current_test_log = TestLog(
            test_id=test_id,
            start_time=datetime.now().isoformat(),
            end_time="",
            scenario={
                "proto": scenario.proto.value,
                "delay_ms": scenario.delay_ms,
                "loss_rate": scenario.loss_rate
            },
            kcp_params=kcp_params
        )
        
        self._timeseries_data.clear()
        self._last_timeseries_time = time.time()
    
    def add_timeseries_point(
        self,
        app_payload_bytes_per_sec: int = 0,
        wire_bytes_tx_per_sec: int = 0,
        wire_bytes_rx_per_sec: int = 0,
        rtt_p50_per_sec: float = 0.0,
        rtt_p99_per_sec: float = 0.0,
        cpu_client_per_sec: float = 0.0,
        cpu_server_per_sec: float = 0.0,
        packets_tx_per_sec: int = 0,
        packets_rx_per_sec: int = 0
    ) -> None:
        """Add a timeseries data point."""
        if not self._current_test_log:
            return
        
        point = TimeseriesDataPoint(
            timestamp=time.time(),
            app_payload_bytes_per_sec=app_payload_bytes_per_sec,
            wire_bytes_tx_per_sec=wire_bytes_tx_per_sec,
            wire_bytes_rx_per_sec=wire_bytes_rx_per_sec,
            rtt_p50_per_sec=rtt_p50_per_sec,
            rtt_p99_per_sec=rtt_p99_per_sec,
            cpu_client_per_sec=cpu_client_per_sec,
            cpu_server_per_sec=cpu_server_per_sec,
            packets_tx_per_sec=packets_tx_per_sec,
            packets_rx_per_sec=packets_rx_per_sec
        )
        
        self._timeseries_data.append(point)
    
    def add_error(self, error_message: str) -> None:
        """Add error message to current test log."""
        if self._current_test_log:
            self._current_test_log.errors.append(f"{datetime.now().isoformat()}: {error_message}")
        
        self.logger.error(error_message)
    
    def add_warning(self, warning_message: str) -> None:
        """Add warning message to current test log."""
        if self._current_test_log:
            self._current_test_log.warnings.append(f"{datetime.now().isoformat()}: {warning_message}")
        
        self.logger.warning(warning_message)
    
    def finalize_test_log(self, final_metrics: Dict[str, Any]) -> str:
        """
        Finalize and save test log.
        
        Args:
            final_metrics: Final test metrics
            
        Returns:
            Path to saved JSON log file
        """
        if not self._current_test_log:
            raise ValueError("No active test log to finalize")
        
        # Set end time
        self._current_test_log.end_time = datetime.now().isoformat()
        
        # Add final metrics
        self._current_test_log.final_metrics = final_metrics
        
        # Convert timeseries data
        self._current_test_log.timeseries = [
            asdict(point) for point in self._timeseries_data
        ]
        
        # Save to file
        log_file = self.log_dir / f"{self._current_test_log.test_id}.json"
        
        with open(log_file, 'w', encoding='utf-8') as f:
            json.dump(asdict(self._current_test_log), f, indent=2, ensure_ascii=False)
        
        self.logger.info(f"Test log saved: {log_file}")
        
        # Reset current log
        self._current_test_log = None
        self._timeseries_data.clear()
        
        return str(log_file)
    
    def get_current_test_id(self) -> Optional[str]:
        """Get current test ID."""
        return self._current_test_log.test_id if self._current_test_log else None


class TimeseriesCollector:
    """
    Timeseries data collector for real-time metrics.
    
    Collects metrics at regular intervals during test execution
    for detailed performance analysis.
    """
    
    def __init__(
        self,
        json_logger: JSONLogger,
        collection_interval_sec: float = 1.0
    ):
        """
        Initialize timeseries collector.
        
        Args:
            json_logger: JSON logger instance
            collection_interval_sec: Data collection interval
        """
        self.json_logger = json_logger
        self.collection_interval_sec = collection_interval_sec
        
        self.logger = logging.getLogger("timeseries_collector")
        
        # Data sources
        self._client = None
        self._capture = None
        self._cpu_monitor = None
        
        # Control variables
        self._collecting = False
        self._collection_task = None
        
        # Previous values for rate calculations
        self._prev_stats = {}
        self._prev_time = 0.0
    
    def set_data_sources(self, client=None, capture=None, cpu_monitor=None) -> None:
        """Set data sources for collection."""
        self._client = client
        self._capture = capture
        self._cpu_monitor = cpu_monitor
    
    async def start_collection(self) -> None:
        """Start timeseries data collection."""
        if self._collecting:
            return
        
        self._collecting = True
        self._prev_stats.clear()
        self._prev_time = time.time()
        
        self.logger.info(f"Starting timeseries collection (interval={self.collection_interval_sec}s)")
        
        # Start collection task
        import asyncio
        self._collection_task = asyncio.create_task(self._collection_loop())
    
    async def stop_collection(self) -> None:
        """Stop timeseries data collection."""
        if not self._collecting:
            return
        
        self._collecting = False
        
        if self._collection_task:
            self._collection_task.cancel()
            try:
                await self._collection_task
            except asyncio.CancelledError:
                pass
        
        self.logger.info("Timeseries collection stopped")
    
    async def _collection_loop(self) -> None:
        """Main collection loop."""
        try:
            while self._collecting:
                # Collect current stats
                current_time = time.time()
                current_stats = self._collect_current_stats()
                
                # Calculate rates if we have previous data
                if self._prev_stats and self._prev_time > 0:
                    time_delta = current_time - self._prev_time
                    rates = self._calculate_rates(current_stats, self._prev_stats, time_delta)
                    
                    # Add to JSON logger
                    self.json_logger.add_timeseries_point(**rates)
                
                # Update previous values
                self._prev_stats = current_stats
                self._prev_time = current_time
                
                # Wait for next collection
                import asyncio
                await asyncio.sleep(self.collection_interval_sec)
        
        except asyncio.CancelledError:
            self.logger.debug("Timeseries collection loop cancelled")
        except Exception as e:
            self.logger.error(f"Error in timeseries collection: {e}")
    
    def _collect_current_stats(self) -> Dict[str, Any]:
        """Collect current statistics from all sources."""
        stats = {}
        
        # Client stats
        if self._client:
            client_stats = self._client.get_stats()
            stats.update({
                'app_payload_bytes': client_stats.get('app_payload_bytes', 0),
                'data_messages_sent': client_stats.get('data_messages_sent', 0),
                'probe_packets_sent': client_stats.get('probe_packets_sent', 0),
            })
            
            # RTT stats from recent samples
            rtt_samples = self._client.get_rtt_samples()
            if rtt_samples:
                recent_samples = [s for s in rtt_samples if s.recv_time > self._prev_time]
                if recent_samples:
                    rtts = [s.rtt_ms for s in recent_samples]
                    import numpy as np
                    stats.update({
                        'rtt_p50': float(np.percentile(rtts, 50)),
                        'rtt_p99': float(np.percentile(rtts, 99)),
                    })
        
        # Capture stats
        if self._capture:
            capture_stats = self._capture.get_stats()
            stats.update({
                'wire_bytes_tx': capture_stats.get('wire_bytes_tx', 0),
                'wire_bytes_rx': capture_stats.get('wire_bytes_rx', 0),
                'packets_tx': capture_stats.get('packets_tx', 0),
                'packets_rx': capture_stats.get('packets_rx', 0),
            })
        
        # CPU stats
        if self._cpu_monitor:
            cpu_samples = self._cpu_monitor.get_samples()
            if cpu_samples:
                # Get recent samples
                recent_samples = [s for s in cpu_samples if s.timestamp > self._prev_time]
                if recent_samples:
                    import numpy as np
                    client_cpu = [s.client_percent for s in recent_samples]
                    server_cpu = [s.server_percent for s in recent_samples]
                    stats.update({
                        'cpu_client': float(np.mean(client_cpu)) if client_cpu else 0.0,
                        'cpu_server': float(np.mean(server_cpu)) if server_cpu else 0.0,
                    })
        
        return stats
    
    def _calculate_rates(
        self,
        current: Dict[str, Any],
        previous: Dict[str, Any],
        time_delta: float
    ) -> Dict[str, Any]:
        """Calculate per-second rates from current and previous values."""
        if time_delta <= 0:
            return {}
        
        rates = {}
        
        # Byte rates
        for key in ['app_payload_bytes', 'wire_bytes_tx', 'wire_bytes_rx']:
            current_val = current.get(key, 0)
            prev_val = previous.get(key, 0)
            rate = max(0, (current_val - prev_val) / time_delta)
            rates[f"{key}_per_sec"] = int(rate)
        
        # Packet rates
        for key in ['packets_tx', 'packets_rx']:
            current_val = current.get(key, 0)
            prev_val = previous.get(key, 0)
            rate = max(0, (current_val - prev_val) / time_delta)
            rates[f"{key}_per_sec"] = int(rate)
        
        # RTT values (not rates)
        for key in ['rtt_p50', 'rtt_p99']:
            rates[f"{key}_per_sec"] = current.get(key, 0.0)
        
        # CPU values (not rates)
        for key in ['cpu_client', 'cpu_server']:
            rates[f"{key}_per_sec"] = current.get(key, 0.0)
        
        return rates


class PcapManager:
    """
    Pcap file manager for organizing and tracking capture files.
    
    Provides naming conventions and metadata tracking for pcap files.
    """
    
    def __init__(self, pcap_dir: str = "results/raw_pcaps"):
        """
        Initialize pcap manager.
        
        Args:
            pcap_dir: Directory for pcap files
        """
        self.pcap_dir = Path(pcap_dir)
        ensure_directory(str(self.pcap_dir))
        
        self.logger = logging.getLogger("pcap_manager")
        self._pcap_metadata: Dict[str, Dict[str, Any]] = {}
    
    def generate_pcap_filename(
        self,
        scenario: TestScenario,
        test_id: str,
        timestamp: Optional[datetime] = None
    ) -> str:
        """
        Generate standardized pcap filename.
        
        Args:
            scenario: Test scenario
            test_id: Test identifier
            timestamp: Timestamp (uses current time if None)
            
        Returns:
            Full path to pcap file
        """
        if timestamp is None:
            timestamp = datetime.now()
        
        timestamp_str = format_timestamp(timestamp)
        
        filename = (
            f"{scenario.proto.value}_{scenario.delay_ms}ms_"
            f"{scenario.loss_rate:.3f}_{timestamp_str}_{test_id[:8]}.pcap"
        )
        
        return str(self.pcap_dir / filename)
    
    def register_pcap(
        self,
        pcap_file: str,
        scenario: TestScenario,
        test_id: str,
        metadata: Optional[Dict[str, Any]] = None
    ) -> None:
        """
        Register pcap file with metadata.
        
        Args:
            pcap_file: Path to pcap file
            scenario: Test scenario
            test_id: Test identifier
            metadata: Additional metadata
        """
        pcap_metadata = {
            'test_id': test_id,
            'scenario': asdict(scenario),
            'file_path': pcap_file,
            'created_time': datetime.now().isoformat(),
            'file_size_bytes': 0,  # Will be updated when file exists
        }
        
        if metadata:
            pcap_metadata.update(metadata)
        
        self._pcap_metadata[pcap_file] = pcap_metadata
        
        self.logger.info(f"Registered pcap file: {pcap_file}")
    
    def update_pcap_size(self, pcap_file: str) -> None:
        """Update pcap file size in metadata."""
        if pcap_file in self._pcap_metadata:
            try:
                file_path = Path(pcap_file)
                if file_path.exists():
                    self._pcap_metadata[pcap_file]['file_size_bytes'] = file_path.stat().st_size
            except Exception as e:
                self.logger.warning(f"Failed to update pcap size for {pcap_file}: {e}")
    
    def get_pcap_metadata(self, pcap_file: str) -> Optional[Dict[str, Any]]:
        """Get metadata for pcap file."""
        return self._pcap_metadata.get(pcap_file)
    
    def list_pcap_files(self) -> List[str]:
        """List all registered pcap files."""
        return list(self._pcap_metadata.keys())
    
    def cleanup_old_pcaps(self, max_age_days: int = 30) -> int:
        """
        Clean up old pcap files.
        
        Args:
            max_age_days: Maximum age in days
            
        Returns:
            Number of files removed
        """
        removed_count = 0
        cutoff_time = time.time() - (max_age_days * 24 * 3600)
        
        for pcap_file in list(self._pcap_metadata.keys()):
            try:
                file_path = Path(pcap_file)
                if file_path.exists() and file_path.stat().st_mtime < cutoff_time:
                    file_path.unlink()
                    del self._pcap_metadata[pcap_file]
                    removed_count += 1
                    self.logger.info(f"Removed old pcap file: {pcap_file}")
            except Exception as e:
                self.logger.warning(f"Failed to remove pcap file {pcap_file}: {e}")
        
        return removed_count


def main():
    """Main function for testing logging system."""
    from .models import TestScenario, Protocol
    
    # Test JSON logger
    json_logger = JSONLogger("test_logs")
    
    # Start test
    scenario = TestScenario(proto=Protocol.TCP, delay_ms=10, loss_rate=0.0)
    json_logger.start_test_log("test_123", scenario)
    
    # Add some timeseries data
    for i in range(5):
        json_logger.add_timeseries_point(
            app_payload_bytes_per_sec=1000000 + i * 1000,
            rtt_p50_per_sec=20.0 + i * 0.5,
            cpu_client_per_sec=15.0 + i * 0.1
        )
        time.sleep(0.1)
    
    # Add warnings and errors
    json_logger.add_warning("Test warning message")
    json_logger.add_error("Test error message")
    
    # Finalize
    final_metrics = {
        'p50_ms': 21.0,
        'p99_ms': 25.0,
        'app_goodput_mbps': 20.0,
        'overhead_ratio': 1.05
    }
    
    log_file = json_logger.finalize_test_log(final_metrics)
    print(f"JSON log saved: {log_file}")
    
    # Test pcap manager
    pcap_manager = PcapManager("test_pcaps")
    pcap_file = pcap_manager.generate_pcap_filename(scenario, "test_123")
    pcap_manager.register_pcap(pcap_file, scenario, "test_123")
    
    print(f"Pcap file registered: {pcap_file}")
    print(f"Pcap metadata: {pcap_manager.get_pcap_metadata(pcap_file)}")


if __name__ == '__main__':
    main()