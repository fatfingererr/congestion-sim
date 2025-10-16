"""
Unit tests for metrics calculation and statistics.
"""

import pytest
import time
import numpy as np

from bench.metrics import MetricsCalculator, CPUMonitor, validate_metrics, CPUSample
from bench.models import RTTStats, CPUStats
from bench.client import RTTSample


class TestMetricsCalculator:
    """Test metrics calculator functionality."""
    
    def setUp(self):
        """Set up test fixtures."""
        self.calculator = MetricsCalculator()
    
    def test_calculate_rtt_stats(self):
        """Test RTT statistics calculation."""
        calculator = MetricsCalculator()
        
        # Generate test RTT samples
        base_time = time.time()
        samples = []
        
        # Create samples with known RTT values
        rtt_values = [10, 15, 20, 25, 30, 35, 40, 45, 50, 100]  # Last one is outlier
        
        for i, rtt_ms in enumerate(rtt_values):
            sample = RTTSample(
                sequence=i,
                send_time=base_time + i * 0.1,
                recv_time=base_time + i * 0.1 + rtt_ms/1000,
                rtt_ms=rtt_ms
            )
            samples.append(sample)
        
        # Calculate stats
        stats = calculator.calculate_rtt_stats(samples)
        
        # Verify results
        assert isinstance(stats, RTTStats)
        assert stats.sample_count == 10
        assert stats.max_ms == 100.0
        assert 20 <= stats.p50_ms <= 35  # Median should be around 27.5
        assert 45 <= stats.p99_ms <= 100  # 99th percentile should be high
        assert stats.std_ms > 0  # Standard deviation should be positive
    
    def test_calculate_rtt_stats_with_time_filtering(self):
        """Test RTT stats calculation with time filtering."""
        calculator = MetricsCalculator()
        
        base_time = time.time()
        samples = []
        
        # Create samples across time range
        for i in range(20):
            sample = RTTSample(
                sequence=i,
                send_time=base_time + i * 0.5,
                recv_time=base_time + i * 0.5 + 0.020,  # 20ms RTT
                rtt_ms=20.0 + i  # Increasing RTT
            )
            samples.append(sample)
        
        # Filter to middle 10 samples (exclude warmup and cooldown)
        warmup_end = base_time + 5 * 0.5  # After 5 samples
        cooldown_start = base_time + 15 * 0.5  # Before last 5 samples
        
        stats = calculator.calculate_rtt_stats(samples, warmup_end, cooldown_start)
        
        # Should have 10 samples (indices 5-14)
        assert stats.sample_count == 10
        # RTT values should be 25-34, so median around 29.5
        assert 28 <= stats.p50_ms <= 31
    
    def test_calculate_rtt_stats_empty(self):
        """Test RTT stats calculation with empty samples."""
        calculator = MetricsCalculator()
        
        with pytest.raises(ValueError):
            calculator.calculate_rtt_stats([])
    
    def test_calculate_goodput(self):
        """Test goodput calculation."""
        calculator = MetricsCalculator()
        
        # Test case: 10MB in 60 seconds = ~1.33 Mbps
        goodput_mbps, goodput_bps = calculator.calculate_goodput(10_000_000, 60.0)
        
        assert abs(goodput_mbps - 1.333333) < 0.001
        assert abs(goodput_bps - 1_333_333.333) < 1
    
    def test_calculate_goodput_zero_duration(self):
        """Test goodput calculation with zero duration."""
        calculator = MetricsCalculator()
        
        goodput_mbps, goodput_bps = calculator.calculate_goodput(1000000, 0.0)
        assert goodput_mbps == 0.0
        assert goodput_bps == 0.0
    
    def test_calculate_pps(self):
        """Test packets per second calculation."""
        calculator = MetricsCalculator()
        
        pps = calculator.calculate_pps(1000, 10.0)
        assert pps == 100.0
        
        # Zero duration
        pps = calculator.calculate_pps(1000, 0.0)
        assert pps == 0.0
    
    def test_calculate_overhead_ratio_valid(self):
        """Test valid overhead ratio calculation."""
        calculator = MetricsCalculator()
        
        # Normal case: 20% overhead
        ratio = calculator.calculate_overhead_ratio(1_200_000, 1_000_000)
        assert ratio == 1.2
        
        # Minimal overhead
        ratio = calculator.calculate_overhead_ratio(1_000_001, 1_000_000)
        assert abs(ratio - 1.000001) < 0.000001
    
    def test_calculate_overhead_ratio_invalid(self):
        """Test invalid overhead ratio calculation."""
        calculator = MetricsCalculator()
        
        # Invalid case: wire bytes < app bytes (should be clamped to 1.0)
        ratio = calculator.calculate_overhead_ratio(800_000, 1_000_000)
        assert ratio == 1.0  # Should be clamped
    
    def test_calculate_overhead_ratio_zero_payload(self):
        """Test overhead ratio with zero payload."""
        calculator = MetricsCalculator()
        
        ratio = calculator.calculate_overhead_ratio(1000, 0)
        assert ratio == 1.0
    
    def test_calculate_cpu_stats(self):
        """Test CPU statistics calculation."""
        calculator = MetricsCalculator()
        
        # Create test CPU samples
        samples = [
            CPUSample(timestamp=time.time(), client_percent=15.0, server_percent=12.0),
            CPUSample(timestamp=time.time(), client_percent=18.0, server_percent=14.0),
            CPUSample(timestamp=time.time(), client_percent=16.0, server_percent=13.0),
        ]
        
        stats = calculator.calculate_cpu_stats(samples)
        
        assert isinstance(stats, CPUStats)
        assert abs(stats.cpu_client_percent - 16.333333) < 0.001  # Average of 15, 18, 16
        assert abs(stats.cpu_server_percent - 13.0) < 0.001  # Average of 12, 14, 13
        assert abs(stats.cpu_avg_percent - 16.333333) < 0.001  # Max of client and server
    
    def test_calculate_cpu_stats_empty(self):
        """Test CPU stats calculation with empty samples."""
        calculator = MetricsCalculator()
        
        stats = calculator.calculate_cpu_stats([])
        
        assert stats.cpu_client_percent == 0.0
        assert stats.cpu_server_percent == 0.0
        assert stats.cpu_avg_percent == 0.0


class TestCPUMonitor:
    """Test CPU monitor functionality."""
    
    @pytest.mark.asyncio
    async def test_cpu_monitor_basic(self):
        """Test basic CPU monitor functionality."""
        monitor = CPUMonitor(sample_interval_ms=100)
        
        # Test without PIDs (should not crash)
        await monitor.start_monitoring()
        await asyncio.sleep(0.3)  # Let it collect a few samples
        await monitor.stop_monitoring()
        
        # Should have collected some samples (even if zeros)
        samples = monitor.get_samples()
        assert len(samples) >= 2  # At least 2 samples in 0.3 seconds with 0.1s interval
    
    @pytest.mark.asyncio
    async def test_cpu_monitor_with_pids(self):
        """Test CPU monitor with actual PIDs."""
        import os
        
        monitor = CPUMonitor(sample_interval_ms=100)
        monitor.set_pids(client_pid=os.getpid(), server_pid=os.getpid())
        
        await monitor.start_monitoring()
        await asyncio.sleep(0.3)
        await monitor.stop_monitoring()
        
        samples = monitor.get_samples()
        assert len(samples) >= 2
        
        # Should have some CPU usage data
        for sample in samples:
            assert sample.client_percent >= 0
            assert sample.server_percent >= 0
    
    def test_cpu_monitor_stats(self):
        """Test CPU monitor statistics."""
        monitor = CPUMonitor()
        
        # Add some mock samples
        monitor.samples = [
            CPUSample(timestamp=time.time(), client_percent=10.0, server_percent=8.0),
            CPUSample(timestamp=time.time(), client_percent=12.0, server_percent=9.0),
            CPUSample(timestamp=time.time(), client_percent=11.0, server_percent=10.0),
        ]
        
        stats = monitor.get_stats()
        
        assert stats['sample_count'] == 3
        assert abs(stats['client_avg_percent'] - 11.0) < 0.001
        assert abs(stats['server_avg_percent'] - 9.0) < 0.001
        assert abs(stats['max_avg_percent'] - 11.0) < 0.001


class TestValidateMetrics:
    """Test metrics validation functions."""
    
    def test_validate_metrics_valid(self):
        """Test validation with valid metrics."""
        warnings = validate_metrics(
            wire_bytes_total=1_100_000,
            app_payload_bytes=1_000_000,
            duration_sec=60.0
        )
        
        assert len(warnings) == 0
    
    def test_validate_metrics_invalid_overhead(self):
        """Test validation with invalid overhead ratio."""
        warnings = validate_metrics(
            wire_bytes_total=900_000,  # Less than payload
            app_payload_bytes=1_000_000,
            duration_sec=60.0
        )
        
        assert len(warnings) >= 1
        assert "overhead ratio" in warnings[0].lower()
    
    def test_validate_metrics_high_overhead(self):
        """Test validation with unusually high overhead."""
        warnings = validate_metrics(
            wire_bytes_total=15_000_000,  # 15x overhead
            app_payload_bytes=1_000_000,
            duration_sec=60.0
        )
        
        assert len(warnings) >= 1
        assert "unusually high" in warnings[0].lower()
    
    def test_validate_metrics_invalid_duration(self):
        """Test validation with invalid duration."""
        warnings = validate_metrics(
            wire_bytes_total=1_100_000,
            app_payload_bytes=1_000_000,
            duration_sec=-5.0  # Negative duration
        )
        
        assert len(warnings) >= 1
        assert "duration" in warnings[0].lower()
    
    def test_validate_metrics_negative_bytes(self):
        """Test validation with negative byte counts."""
        warnings = validate_metrics(
            wire_bytes_total=-1000,  # Negative
            app_payload_bytes=1_000_000,
            duration_sec=60.0
        )
        
        assert len(warnings) >= 1
        assert "negative" in warnings[0].lower()


# Import asyncio for async tests
import asyncio


if __name__ == '__main__':
    pytest.main([__file__])