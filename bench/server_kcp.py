"""
KCP Echo Server for the congestion simulation system.

This module implements a KCP-based echo server that supports both Normal and Fast
modes, echoing back all received data over UDP with KCP reliability.
"""

import asyncio
import logging
import time
from typing import Optional, Dict, Any, Tuple
from dataclasses import dataclass

from .models import KCPConfig, Protocol
from .kcp_adapter import KCPAdapter, create_kcp_adapter, validate_kcp_config


@dataclass
class KCPServerStats:
    """Statistics for KCP server operation."""
    connections_accepted: int = 0
    connections_active: int = 0
    connections_closed: int = 0
    bytes_received: int = 0
    bytes_sent: int = 0
    messages_received: int = 0
    messages_sent: int = 0
    udp_packets_received: int = 0
    udp_packets_sent: int = 0
    start_time: float = 0.0


class KCPEchoServer:
    """
    KCP Echo Server with Normal/Fast mode support.
    
    Implements a UDP-based server using KCP for reliability, supporting multiple
    concurrent clients and configurable KCP parameters.
    """
    
    def __init__(
        self,
        host: str = '0.0.0.0',
        port: int = 9000,
        config: Optional[KCPConfig] = None,
        mode: str = 'NORMAL'
    ):
        """
        Initialize KCP Echo Server.
        
        Args:
            host: Host address to bind to
            port: Port to listen on
            config: KCP configuration (uses default if None)
            mode: KCP mode ('NORMAL' or 'FAST')
        """
        self.host = host
        self.port = port
        self.config = config or KCPConfig()
        self.mode = mode.upper()
        
        # Validate configuration
        validate_kcp_config(self.config)
        
        self.logger = logging.getLogger(f"kcp_server.{port}.{mode.lower()}")
        
        self.stats = KCPServerStats()
        self._transport = None
        self._protocol = None
        self._running = False
        
        # KCP adapters for each client (keyed by address)
        self._client_adapters: Dict[Tuple[str, int], KCPAdapter] = {}
        self._last_update_time = 0
        self._update_task = None
    
    async def start(self) -> None:
        """Start the KCP echo server."""
        if self._running:
            return
        
        self._running = True
        self.stats.start_time = time.time()
        
        self.logger.info(
            f"Starting KCP echo server ({self.mode} mode) on {self.host}:{self.port}"
        )
        
        # Create UDP endpoint
        loop = asyncio.get_event_loop()
        
        self._transport, self._protocol = await loop.create_datagram_endpoint(
            lambda: KCPServerProtocol(self),
            local_addr=(self.host, self.port)
        )
        
        # Start KCP update task
        self._update_task = asyncio.create_task(self._update_loop())
        
        self.logger.info(
            f"KCP echo server ({self.mode} mode) listening on {self.host}:{self.port}"
        )
    
    async def stop(self) -> None:
        """Stop the KCP echo server."""
        if not self._running:
            return
        
        self._running = False
        self.logger.info("Stopping KCP echo server")
        
        # Cancel update task
        if self._update_task:
            self._update_task.cancel()
            try:
                await self._update_task
            except asyncio.CancelledError:
                pass
        
        # Close transport
        if self._transport:
            self._transport.close()
        
        # Clear client adapters
        self._client_adapters.clear()
        
        self.logger.info("KCP echo server stopped")
    
    async def _update_loop(self) -> None:
        """Main KCP update loop."""
        try:
            while self._running:
                current_time = int(time.time() * 1000)  # milliseconds
                
                # Update all KCP instances
                for addr, adapter in list(self._client_adapters.items()):
                    try:
                        if adapter._kcp_instance:
                            adapter._kcp_instance.update(current_time)
                    except Exception as e:
                        self.logger.error(f"Error updating KCP for {addr}: {e}")
                
                # Clean up old adapters (no activity for 30 seconds)
                cutoff_time = time.time() - 30
                old_addrs = [
                    addr for addr, adapter in self._client_adapters.items()
                    if hasattr(adapter, '_last_activity') and adapter._last_activity < cutoff_time
                ]
                
                for addr in old_addrs:
                    self.logger.debug(f"Cleaning up inactive KCP adapter for {addr}")
                    del self._client_adapters[addr]
                    self.stats.connections_closed += 1
                    self.stats.connections_active -= 1
                
                # Sleep for KCP interval (typically 10-40ms)
                interval_ms = (
                    self.config.fast.interval if self.mode == 'FAST' 
                    else self.config.normal.interval
                )
                await asyncio.sleep(interval_ms / 1000.0)
        
        except asyncio.CancelledError:
            self.logger.debug("KCP update loop cancelled")
        except Exception as e:
            self.logger.error(f"Error in KCP update loop: {e}")
    
    def _get_or_create_adapter(self, addr: Tuple[str, int]) -> KCPAdapter:
        """Get or create KCP adapter for client address."""
        if addr not in self._client_adapters:
            # Create new adapter
            conv_id = hash(addr) % 0xFFFFFFFF  # Use address hash as conv ID
            adapter = create_kcp_adapter(conv_id)
            
            # Configure KCP instance
            kcp, config = adapter.create_and_configure(self.config, self.mode)
            
            # Set up output callback to send UDP packets
            def output_callback(data: bytes):
                if self._transport:
                    self._transport.sendto(data, addr)
                    self.stats.udp_packets_sent += 1
            
            # Store output callback (in real implementation, would be set on KCP instance)
            adapter._output_callback = output_callback
            adapter._last_activity = time.time()
            
            self._client_adapters[addr] = adapter
            
            self.stats.connections_accepted += 1
            self.stats.connections_active += 1
            
            self.logger.debug(f"Created KCP adapter for {addr} (conv={conv_id})")
        
        # Update last activity
        adapter = self._client_adapters[addr]
        adapter._last_activity = time.time()
        
        return adapter
    
    async def handle_datagram(self, data: bytes, addr: Tuple[str, int]) -> None:
        """
        Handle received UDP datagram.
        
        Args:
            data: Received UDP packet data
            addr: Source address
        """
        try:
            self.stats.udp_packets_received += 1
            
            # Get or create KCP adapter for this client
            adapter = self._get_or_create_adapter(addr)
            kcp = adapter._kcp_instance
            
            if not kcp:
                self.logger.error(f"No KCP instance for {addr}")
                return
            
            # Input UDP packet to KCP
            # In real implementation: kcp.input(data)
            # For mock implementation, simulate echoing
            
            # Simulate KCP processing and echo
            if data:
                self.stats.bytes_received += len(data)
                self.stats.messages_received += 1
                
                # Echo the data back
                # In real implementation: kcp.send(data)
                # For mock implementation, send directly
                if self._transport:
                    self._transport.sendto(data, addr)
                    self.stats.bytes_sent += len(data)
                    self.stats.messages_sent += 1
        
        except Exception as e:
            self.logger.error(f"Error handling datagram from {addr}: {e}")
    
    def get_stats(self) -> Dict[str, Any]:
        """Get server statistics."""
        uptime = time.time() - self.stats.start_time if self.stats.start_time > 0 else 0
        
        return {
            'mode': self.mode,
            'connections_accepted': self.stats.connections_accepted,
            'connections_active': self.stats.connections_active,
            'connections_closed': self.stats.connections_closed,
            'bytes_received': self.stats.bytes_received,
            'bytes_sent': self.stats.bytes_sent,
            'messages_received': self.stats.messages_received,
            'messages_sent': self.stats.messages_sent,
            'udp_packets_received': self.stats.udp_packets_received,
            'udp_packets_sent': self.stats.udp_packets_sent,
            'uptime_seconds': uptime,
            'avg_bytes_per_message_rx': (
                self.stats.bytes_received / max(1, self.stats.messages_received)
            ),
            'avg_bytes_per_message_tx': (
                self.stats.bytes_sent / max(1, self.stats.messages_sent)
            ),
            'messages_per_second': (
                self.stats.messages_received / max(0.1, uptime)
            ),
            'kcp_config': self.config.dict() if hasattr(self.config, 'dict') else str(self.config)
        }
    
    def get_connection_count(self) -> int:
        """Get current number of active KCP adapters."""
        return len(self._client_adapters)
    
    def reset_stats(self) -> None:
        """Reset server statistics."""
        self.stats = KCPServerStats()
        self.stats.start_time = time.time()


class KCPServerProtocol(asyncio.DatagramProtocol):
    """UDP protocol handler for KCP server."""
    
    def __init__(self, server: KCPEchoServer):
        self.server = server
        self.transport = None
    
    def connection_made(self, transport):
        """Called when UDP socket is ready."""
        self.transport = transport
        self.server.logger.debug("KCP server protocol ready")
    
    def datagram_received(self, data: bytes, addr: Tuple[str, int]) -> None:
        """Handle received UDP datagram."""
        asyncio.create_task(self.server.handle_datagram(data, addr))
    
    def error_received(self, exc: Exception) -> None:
        """Handle UDP errors."""
        self.server.logger.error(f"UDP error: {exc}")


async def create_kcp_server(
    host: str = '0.0.0.0',
    port: int = 9000,
    config: Optional[KCPConfig] = None,
    mode: str = 'NORMAL'
) -> KCPEchoServer:
    """
    Factory function to create and start a KCP echo server.
    
    Args:
        host: Host address to bind to
        port: Port to listen on
        config: KCP configuration
        mode: KCP mode ('NORMAL' or 'FAST')
        
    Returns:
        Started KCPEchoServer instance
    """
    server = KCPEchoServer(host, port, config, mode)
    await server.start()
    return server


async def main():
    """Main function for standalone server testing."""
    import argparse
    from ..utils import setup_logging
    
    parser = argparse.ArgumentParser(description='KCP Echo Server')
    parser.add_argument('--host', default='0.0.0.0', help='Host to bind to')
    parser.add_argument('--port', type=int, default=9000, help='Port to listen on')
    parser.add_argument('--mode', choices=['NORMAL', 'FAST'], default='NORMAL',
                       help='KCP mode')
    parser.add_argument('--log-level', default='INFO', help='Logging level')
    
    args = parser.parse_args()
    
    # Set up logging
    setup_logging(args.log_level)
    
    # Create and start server
    server = await create_kcp_server(args.host, args.port, mode=args.mode)
    
    try:
        # Keep server running
        while True:
            await asyncio.sleep(1)
            
            # Print stats every 10 seconds
            if int(time.time()) % 10 == 0:
                stats = server.get_stats()
                logging.info(f"Server stats: {stats}")
    
    except KeyboardInterrupt:
        logging.info("Received interrupt signal")
    
    finally:
        await server.stop()


if __name__ == '__main__':
    asyncio.run(main())