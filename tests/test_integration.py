"""
Integration tests for the complete congestion simulation system.

These tests verify that components work together correctly and validate
system behavior under various scenarios.
"""

import pytest
import asyncio
import tempfile
import os
from pathlib import Path

from bench.models import TestConfig, Protocol, TestScenario
from bench.server_tcp import create_tcp_server
from bench.client import create_traffic_client
from bench.relay import create_relay
from bench.metrics import MetricsCalculator
from bench.utils import load_config


class TestBasicIntegration:
    """Basic integration tests for component interaction."""
    
    @pytest.mark.asyncio
    async def test_tcp_echo_basic(self):
        """Test basic TCP echo functionality."""
        # Start TCP server
        server = await create_tcp_server('127.0.0.1', 9100)
        
        try:
            # Create minimal config
            config = TestConfig(
                duration_sec=5,
                warmup_sec=1,
                cooldown_sec=1,
                payload_bytes=100,
                target_goodput_mbps=1.0,
                rtt_probe_interval_ms=200
            )
            
            # Create client
            client = await create_traffic_client(
                server_addr=('127.0.0.1', 9100),
                protocol=Protocol.TCP,
                config=config
            )
            
            # Run for short duration
            await client.start_traffic()
            await asyncio.sleep(2.0)
            await client.stop_traffic()
            
            # Check basic stats
            stats = client.get_stats()
            assert stats['protocol'] == 'TCP'
            assert stats['data_messages_sent'] > 0
            assert stats['probe_packets_sent'] > 0
            
            # Check RTT samples
            rtt_samples = client.get_rtt_samples()
            assert len(rtt_samples) > 0
            
            # RTT should be reasonable for localhost
            avg_rtt = sum(s.rtt_ms for s in rtt_samples) / len(rtt_samples)
            assert 0.1 <= avg_rtt <= 50.0  # 0.1ms to 50ms is reasonable for localhost
            
            await client.disconnect()
        
        finally:
            await server.stop()
    
    @pytest.mark.asyncio
    async def test_tcp_with_relay(self):
        """Test TCP traffic through relay with delay and loss."""
        # Start TCP server
        server = await create_tcp_server('127.0.0.1', 9101)
        
        try:
            # Start relay with some delay and loss
            relay = await create_relay(
                client_addr=('127.0.0.1', 0),
                server_addr=('127.0.0.1', 9101),
                relay_port=9201,
                protocol=Protocol.TCP,
                delay_ms=20.0,  # 20ms delay
                loss_rate=0.02,  # 2% loss
                seed=12345  # Reproducible results
            )
            
            # Create config
            config = TestConfig(
                duration_sec=3,
                warmup_sec=1,
                cooldown_sec=1,
                payload_bytes=100,
                target_goodput_mbps=1.0,
                rtt_probe_interval_ms=100
            )
            
            # Create client connecting to relay
            client = await create_traffic_client(
                server_addr=('127.0.0.1', 9201),  # Connect to relay
                protocol=Protocol.TCP,
                config=config
            )
            
            # Run test
            await client.start_traffic()
            await asyncio.sleep(2.0)
            await client.stop_traffic()
            
            # Check client stats
            client_stats = client.get_stats()
            assert client_stats['data_messages_sent'] > 0
            
            # Check relay stats
            relay_stats = relay.get_stats()
            assert relay_stats['packets_forwarded'] > 0
            
            # Some packets should be dropped due to 2% loss
            if relay_stats['packets_dropped'] > 0:
                effective_loss = relay_stats['effective_loss_rate']
                assert 0.0 <= effective_loss <= 0.1  # Should be around 2% but allow variance
            
            # RTT should reflect added delay
            rtt_samples = client.get_rtt_samples()
            if rtt_samples:
                avg_rtt = sum(s.rtt_ms for s in rtt_samples) / len(rtt_samples)
                # Should be at least 40ms (20ms each way) plus processing
                assert avg_rtt >= 35.0
            
            await client.disconnect()
            await relay.stop()
        
        finally:
            await server.stop()


class TestMetricsIntegration:
    """Integration tests for metrics calculation."""
    
    @pytest.mark.asyncio
    async def test_rtt_metrics_calculation(self):
        """Test RTT metrics calculation with real data."""
        # Start server
        server = await create_tcp_server('127.0.0.1', 9102)
        
        try:
            config = TestConfig(
                duration_sec=5,
                warmup_sec=1,
                cooldown_sec=1,
                payload_bytes=100,
                target_goodput_mbps=0.5,
                rtt_probe_interval_ms=50  # Frequent probes
            )
            
            client = await create_traffic_client(
                server_addr=('127.0.0.1', 9102),
                protocol=Protocol.TCP,
                config=config
            )
            
            # Run test
            test_start = asyncio.get_event_loop().time()
            await client.start_traffic()
            
            # Wait for warmup
            await asyncio.sleep(config.warmup_sec)
            warmup_end = asyncio.get_event_loop().time()
            
            # Main test period
            await asyncio.sleep(config.duration_sec)
            test_end = asyncio.get_event_loop().time()
            
            # Cooldown
            await asyncio.sleep(config.cooldown_sec)
            
            await client.stop_traffic()
            
            # Calculate metrics
            calculator = MetricsCalculator()
            rtt_samples = client.get_rtt_samples()
            
            # Test RTT calculation
            rtt_stats = calculator.calculate_rtt_stats(
                rtt_samples=rtt_samples,
                warmup_end_time=warmup_end,
                cooldown_start_time=test_end
            )
            
            assert rtt_stats.sample_count > 0
            assert rtt_stats.p50_ms > 0
            assert rtt_stats.p99_ms >= rtt_stats.p50_ms
            assert rtt_stats.max_ms >= rtt_stats.p99_ms
            assert rtt_stats.std_ms >= 0
            
            # Test goodput calculation
            client_stats = client.get_stats()
            goodput_mbps, _ = calculator.calculate_goodput(
                client_stats['app_payload_bytes'],
                config.duration_sec
            )
            assert goodput_mbps > 0
            
            # Test overhead calculation (should be close to 1.0 for local TCP)
            overhead_ratio = calculator.calculate_overhead_ratio(
                client_stats['app_payload_bytes'] * 1.1,  # Simulate some overhead
                client_stats['app_payload_bytes']
            )
            assert 1.0 <= overhead_ratio <= 2.0
            
            await client.disconnect()
        
        finally:
            await server.stop()


class TestConfigurationValidation:
    """Test configuration loading and validation."""
    
    def test_load_valid_config(self):
        """Test loading valid configuration."""
        # Create temporary config file
        config_content = """
duration_sec: 30
warmup_sec: 5
cooldown_sec: 3
payload_bytes: 512
target_goodput_mbps: 10.0
rtt_probe_interval_ms: 100

kcp:
  mtu: 1400
  snd_wnd: 128
  rcv_wnd: 512
  normal:
    nodelay: 0
    interval: 40
    resend: 0
    nc: 0
  fast:
    nodelay: 1
    interval: 10
    resend: 2
    nc: 1

matrix:
  delays_ms: [10, 50]
  losses: [0.0, 0.01]
  protos: ["TCP", "KCP_NORMAL"]

cpu_sample_interval_ms: 500
log_level: "INFO"
"""
        
        with tempfile.NamedTemporaryFile(mode='w', suffix='.yml', delete=False) as f:
            f.write(config_content)
            config_file = f.name
        
        try:
            config = load_config(config_file)
            
            assert config.duration_sec == 30
            assert config.warmup_sec == 5
            assert config.payload_bytes == 512
            assert config.target_goodput_mbps == 10.0
            
            assert config.kcp.mtu == 1400
            assert config.kcp.normal.nodelay == 0
            assert config.kcp.fast.nodelay == 1
            
            assert len(config.matrix.delays_ms) == 2
            assert len(config.matrix.losses) == 2
            assert len(config.matrix.protos) == 2
            
        finally:
            os.unlink(config_file)
    
    def test_load_invalid_config(self):
        """Test loading invalid configuration."""
        # Create invalid config
        invalid_config = """
duration_sec: 5  # Too short
warmup_sec: 1
payload_bytes: 50000  # Too large
target_goodput_mbps: -1  # Negative
"""
        
        with tempfile.NamedTemporaryFile(mode='w', suffix='.yml', delete=False) as f:
            f.write(invalid_config)
            config_file = f.name
        
        try:
            with pytest.raises(ValueError):
                load_config(config_file)
        finally:
            os.unlink(config_file)


class TestReproducibility:
    """Test reproducibility of results."""
    
    @pytest.mark.asyncio
    async def test_reproducible_loss_patterns(self):
        """Test that relay loss patterns are reproducible with same seed."""
        results = []
        
        # Run same test twice with same seed
        for run in range(2):
            # Start server
            server = await create_tcp_server('127.0.0.1', 9103 + run)
            
            try:
                # Create relay with fixed seed
                relay = await create_relay(
                    client_addr=('127.0.0.1', 0),
                    server_addr=('127.0.0.1', 9103 + run),
                    relay_port=9203 + run,
                    protocol=Protocol.TCP,
                    delay_ms=0.0,
                    loss_rate=0.1,  # 10% loss
                    seed=42  # Fixed seed
                )
                
                config = TestConfig(
                    duration_sec=2,
                    warmup_sec=0,
                    cooldown_sec=0,
                    payload_bytes=100,
                    target_goodput_mbps=1.0,
                    rtt_probe_interval_ms=50
                )
                
                client = await create_traffic_client(
                    server_addr=('127.0.0.1', 9203 + run),
                    protocol=Protocol.TCP,
                    config=config
                )
                
                await client.start_traffic()
                await asyncio.sleep(1.5)
                await client.stop_traffic()
                
                # Collect results
                relay_stats = relay.get_stats()
                client_stats = client.get_stats()
                
                results.append({
                    'packets_forwarded': relay_stats['packets_forwarded'],
                    'packets_dropped': relay_stats['packets_dropped'],
                    'messages_sent': client_stats['data_messages_sent']
                })
                
                await client.disconnect()
                await relay.stop()
            
            finally:
                await server.stop()
        
        # Results should be identical (or very close) due to fixed seed
        assert len(results) == 2
        
        # Packet counts might vary slightly due to timing, but should be close
        assert abs(results[0]['messages_sent'] - results[1]['messages_sent']) <= 2
        
        # Drop patterns should be identical with same seed
        # (This might not be exactly equal due to timing variations)
        drop_diff = abs(results[0]['packets_dropped'] - results[1]['packets_dropped'])
        total_packets = max(results[0]['packets_forwarded'] + results[0]['packets_dropped'], 1)
        drop_variance = drop_diff / total_packets
        
        # Drop variance should be small (< 5%)
        assert drop_variance < 0.05


class TestSystemLimits:
    """Test system behavior under various limits and edge cases."""
    
    @pytest.mark.asyncio
    async def test_high_loss_rate(self):
        """Test system behavior with very high packet loss."""
        server = await create_tcp_server('127.0.0.1', 9104)
        
        try:
            # Create relay with 90% packet loss
            relay = await create_relay(
                client_addr=('127.0.0.1', 0),
                server_addr=('127.0.0.1', 9104),
                relay_port=9204,
                protocol=Protocol.TCP,
                delay_ms=0.0,
                loss_rate=0.9,  # 90% loss!
                seed=123
            )
            
            config = TestConfig(
                duration_sec=3,
                warmup_sec=1,
                cooldown_sec=1,
                payload_bytes=100,
                target_goodput_mbps=0.1,  # Very low target
                rtt_probe_interval_ms=100
            )
            
            client = await create_traffic_client(
                server_addr=('127.0.0.1', 9204),
                protocol=Protocol.TCP,
                config=config
            )
            
            # System should handle high loss gracefully
            await client.start_traffic()
            await asyncio.sleep(2.0)
            await client.stop_traffic()
            
            # Check that system didn't crash
            relay_stats = relay.get_stats()
            assert 'packets_dropped' in relay_stats
            
            # Most packets should be dropped
            if relay_stats['packets_forwarded'] + relay_stats['packets_dropped'] > 0:
                loss_rate = relay_stats['packets_dropped'] / (
                    relay_stats['packets_forwarded'] + relay_stats['packets_dropped']
                )
                assert loss_rate > 0.8  # Should be around 90%
            
            await client.disconnect()
            await relay.stop()
        
        finally:
            await server.stop()
    
    @pytest.mark.asyncio
    async def test_zero_delay_zero_loss(self):
        """Test baseline performance with no artificial impairments."""
        server = await create_tcp_server('127.0.0.1', 9105)
        
        try:
            # Perfect network conditions
            relay = await create_relay(
                client_addr=('127.0.0.1', 0),
                server_addr=('127.0.0.1', 9105),
                relay_port=9205,
                protocol=Protocol.TCP,
                delay_ms=0.0,
                loss_rate=0.0
            )
            
            config = TestConfig(
                duration_sec=3,
                warmup_sec=1,
                cooldown_sec=1,
                payload_bytes=1024,
                target_goodput_mbps=10.0,
                rtt_probe_interval_ms=50
            )
            
            client = await create_traffic_client(
                server_addr=('127.0.0.1', 9205),
                protocol=Protocol.TCP,
                config=config
            )
            
            await client.start_traffic()
            await asyncio.sleep(2.0)
            await client.stop_traffic()
            
            # Should have good performance
            client_stats = client.get_stats()
            assert client_stats['data_messages_sent'] > 0
            
            # No packets should be dropped
            relay_stats = relay.get_stats()
            assert relay_stats['packets_dropped'] == 0
            
            # RTT should be very low for localhost
            rtt_samples = client.get_rtt_samples()
            if rtt_samples:
                avg_rtt = sum(s.rtt_ms for s in rtt_samples) / len(rtt_samples)
                assert avg_rtt < 10.0  # Should be very low
            
            await client.disconnect()
            await relay.stop()
        
        finally:
            await server.stop()


if __name__ == '__main__':
    pytest.main([__file__, '-v', '-s'])