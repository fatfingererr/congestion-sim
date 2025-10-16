"""
Unit tests for network relay functionality.
"""

import pytest
import asyncio
import time

from bench.relay import NetEmRelay, create_relay
from bench.models import Protocol


class TestNetEmRelay:
    """Test NetEm relay functionality."""
    
    @pytest.mark.asyncio
    async def test_relay_creation(self):
        """Test relay creation and basic functionality."""
        relay = NetEmRelay(
            client_addr=('127.0.0.1', 0),
            server_addr=('127.0.0.1', 9000),
            relay_port=9001,
            protocol=Protocol.TCP,
            delay_ms=10.0,
            loss_rate=0.1,
            jitter_ms=2.0
        )
        
        assert relay.delay_ms == 10.0
        assert relay.loss_rate == 0.1
        assert relay.jitter_ms == 2.0
        assert relay.protocol == Protocol.TCP
    
    @pytest.mark.asyncio
    async def test_relay_start_stop(self):
        """Test relay start and stop operations."""
        relay = NetEmRelay(
            client_addr=('127.0.0.1', 0),
            server_addr=('127.0.0.1', 9000),
            relay_port=9002,
            protocol=Protocol.TCP,
            delay_ms=0.0,
            loss_rate=0.0
        )
        
        # Start relay
        await relay.start()
        assert relay._running
        
        # Stop relay
        await relay.stop()
        assert not relay._running
    
    @pytest.mark.asyncio
    async def test_relay_stats(self):
        """Test relay statistics collection."""
        relay = NetEmRelay(
            client_addr=('127.0.0.1', 0),
            server_addr=('127.0.0.1', 9000),
            relay_port=9003,
            protocol=Protocol.TCP,
            delay_ms=0.0,
            loss_rate=0.0
        )
        
        # Get initial stats
        stats = relay.get_stats()
        assert stats['packets_forwarded'] == 0
        assert stats['packets_dropped'] == 0
        assert stats['bytes_forwarded'] == 0
        assert stats['effective_loss_rate'] == 0.0
    
    def test_should_drop_packet(self):
        """Test packet dropping logic."""
        # Test with no loss
        relay = NetEmRelay(
            client_addr=('127.0.0.1', 0),
            server_addr=('127.0.0.1', 9000),
            relay_port=9004,
            protocol=Protocol.TCP,
            loss_rate=0.0,
            seed=12345  # Fixed seed for reproducible results
        )
        
        # With 0% loss, should never drop
        drops = sum(relay._should_drop_packet() for _ in range(1000))
        assert drops == 0
        
        # Test with 100% loss
        relay.loss_rate = 1.0
        drops = sum(relay._should_drop_packet() for _ in range(1000))
        assert drops == 1000
        
        # Test with 50% loss (should be approximately 500/1000)
        relay.loss_rate = 0.5
        drops = sum(relay._should_drop_packet() for _ in range(1000))
        assert 400 <= drops <= 600  # Allow some variance
    
    def test_calculate_delay(self):
        """Test delay calculation with jitter."""
        # Test with no jitter
        relay = NetEmRelay(
            client_addr=('127.0.0.1', 0),
            server_addr=('127.0.0.1', 9000),
            relay_port=9005,
            protocol=Protocol.TCP,
            delay_ms=100.0,
            jitter_ms=0.0
        )
        
        delay = relay._calculate_delay()
        assert delay == 0.1  # 100ms = 0.1 seconds
        
        # Test with jitter
        relay.jitter_ms = 10.0  # ±10ms jitter
        delays = [relay._calculate_delay() for _ in range(100)]
        
        # All delays should be between 90ms and 110ms
        assert all(0.09 <= d <= 0.11 for d in delays)
        
        # Should have some variation
        assert len(set(delays)) > 1  # Not all the same
    
    @pytest.mark.asyncio
    async def test_create_relay_factory(self):
        """Test relay factory function."""
        relay = await create_relay(
            client_addr=('127.0.0.1', 0),
            server_addr=('127.0.0.1', 9000),
            relay_port=9006,
            protocol=Protocol.UDP,  # Test UDP relay
            delay_ms=50.0,
            loss_rate=0.05
        )
        
        assert relay.delay_ms == 50.0
        assert relay.loss_rate == 0.05
        assert relay.protocol == Protocol.UDP
        assert relay._running
        
        # Clean up
        await relay.stop()
    
    @pytest.mark.asyncio
    async def test_relay_with_different_protocols(self):
        """Test relay with different protocols."""
        # TCP relay
        tcp_relay = NetEmRelay(
            client_addr=('127.0.0.1', 0),
            server_addr=('127.0.0.1', 9000),
            relay_port=9007,
            protocol=Protocol.TCP,
            delay_ms=10.0
        )
        
        await tcp_relay.start()
        assert tcp_relay._running
        await tcp_relay.stop()
        
        # UDP relay (for KCP)
        udp_relay = NetEmRelay(
            client_addr=('127.0.0.1', 0),
            server_addr=('127.0.0.1', 9000),
            relay_port=9008,
            protocol=Protocol.KCP_NORMAL,
            delay_ms=10.0
        )
        
        await udp_relay.start()
        assert udp_relay._running
        await udp_relay.stop()


class TestRelayIntegration:
    """Integration tests for relay functionality."""
    
    @pytest.mark.asyncio
    async def test_relay_with_echo_server(self):
        """Test relay with a simple echo server."""
        # This would require setting up an actual echo server
        # For now, we'll test the relay can start and stop cleanly
        
        relay = await create_relay(
            client_addr=('127.0.0.1', 0),
            server_addr=('127.0.0.1', 9999),  # Non-existent server
            relay_port=9010,
            protocol=Protocol.TCP,
            delay_ms=5.0,
            loss_rate=0.01
        )
        
        # Relay should start even if target server doesn't exist
        assert relay._running
        
        # Test stats
        stats = relay.get_stats()
        assert 'packets_forwarded' in stats
        assert 'effective_loss_rate' in stats
        
        await relay.stop()
        assert not relay._running
    
    @pytest.mark.asyncio
    async def test_relay_performance(self):
        """Test relay doesn't introduce excessive overhead."""
        relay = NetEmRelay(
            client_addr=('127.0.0.1', 0),
            server_addr=('127.0.0.1', 9000),
            relay_port=9011,
            protocol=Protocol.TCP,
            delay_ms=0.0,  # No artificial delay
            loss_rate=0.0   # No packet loss
        )
        
        # Test delay calculation performance
        start_time = time.time()
        delays = [relay._calculate_delay() for _ in range(10000)]
        end_time = time.time()
        
        # Should be very fast (< 0.1 seconds for 10k calculations)
        assert end_time - start_time < 0.1
        
        # All delays should be 0 (no jitter, no base delay)
        assert all(d == 0.0 for d in delays)
    
    @pytest.mark.asyncio
    async def test_multiple_relays(self):
        """Test running multiple relays simultaneously."""
        relays = []
        
        # Create multiple relays on different ports
        for i, protocol in enumerate([Protocol.TCP, Protocol.KCP_NORMAL, Protocol.KCP_FAST]):
            relay = NetEmRelay(
                client_addr=('127.0.0.1', 0),
                server_addr=('127.0.0.1', 9000 + i),
                relay_port=9020 + i,
                protocol=protocol,
                delay_ms=10.0 + i * 10,
                loss_rate=0.01 * (i + 1)
            )
            await relay.start()
            relays.append(relay)
        
        # All relays should be running
        assert all(relay._running for relay in relays)
        
        # Each should have different configurations
        assert relays[0].delay_ms == 10.0
        assert relays[1].delay_ms == 20.0
        assert relays[2].delay_ms == 30.0
        
        # Clean up
        for relay in relays:
            await relay.stop()
        
        assert all(not relay._running for relay in relays)


if __name__ == '__main__':
    pytest.main([__file__, '-v'])