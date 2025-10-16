"""
NetEm Relay - Network simulation layer with delay, packet loss, and jitter.

This module implements an application-layer proxy that simulates network conditions
by applying configurable delay, packet loss, and jitter to forwarded traffic.
"""

import asyncio
import random
import time
import logging
from typing import Optional, Dict, Any, Tuple
from dataclasses import dataclass

from .models import Protocol


@dataclass
class RelayStats:
    """Statistics for relay operation."""
    packets_forwarded: int = 0
    packets_dropped: int = 0
    bytes_forwarded: int = 0
    bytes_dropped: int = 0
    client_to_server_packets: int = 0
    server_to_client_packets: int = 0
    client_to_server_bytes: int = 0
    server_to_client_bytes: int = 0


class NetEmRelay:
    """
    Network emulation relay that applies delay, loss, and jitter to traffic.
    
    This relay sits between client and server, forwarding traffic while applying
    network conditions to simulate real-world scenarios.
    """
    
    def __init__(
        self,
        client_addr: Tuple[str, int],
        server_addr: Tuple[str, int],
        relay_port: int,
        protocol: Protocol,
        delay_ms: float = 0.0,
        loss_rate: float = 0.0,
        jitter_ms: float = 0.0,
        seed: Optional[int] = None
    ):
        """
        Initialize NetEm relay.
        
        Args:
            client_addr: Client address (host, port)
            server_addr: Server address (host, port)
            relay_port: Port for relay to listen on
            protocol: Protocol type (TCP or UDP-based)
            delay_ms: One-way delay in milliseconds
            loss_rate: Packet loss rate (0.0-1.0)
            jitter_ms: Jitter amount in milliseconds (±jitter_ms)
            seed: Random seed for reproducible loss patterns
        """
        self.client_addr = client_addr
        self.server_addr = server_addr
        self.relay_port = relay_port
        self.protocol = protocol
        self.delay_ms = delay_ms
        self.loss_rate = loss_rate
        self.jitter_ms = jitter_ms
        
        # Set random seed for reproducible tests
        if seed is not None:
            random.seed(seed)
        
        self.stats = RelayStats()
        self.logger = logging.getLogger(f"relay.{protocol.value.lower()}")
        
        # Control variables
        self._running = False
        self._server = None
        self._connections = set()
    
    async def start(self) -> None:
        """Start the relay server."""
        if self._running:
            return
        
        self._running = True
        self.logger.info(
            f"Starting {self.protocol.value} relay on port {self.relay_port} "
            f"(delay={self.delay_ms}ms, loss={self.loss_rate:.3f}, jitter={self.jitter_ms}ms)"
        )
        
        if self.protocol == Protocol.TCP:
            await self._start_tcp_relay()
        else:  # KCP protocols use UDP
            await self._start_udp_relay()
    
    async def stop(self) -> None:
        """Stop the relay server."""
        if not self._running:
            return

        self.logger.info("Stopping relay server")

        # Set running to False to stop accepting new packets
        self._running = False

        # Give time for delayed packets to be sent (up to 2x max delay)
        # This prevents socket.send() errors from pending delayed packets
        max_delay_sec = (self.delay_ms * 2) / 1000.0
        if max_delay_sec > 0:
            self.logger.debug(f"Waiting {max_delay_sec:.3f}s for delayed packets to complete")
            await asyncio.sleep(min(max_delay_sec, 0.5))  # Cap at 500ms

        # Close all connections gracefully
        for conn in self._connections.copy():
            try:
                if hasattr(conn, 'close'):
                    conn.close()
                    # Give a short timeout for graceful close
                    try:
                        await asyncio.wait_for(conn.wait_closed(), timeout=0.5)
                    except asyncio.TimeoutError:
                        self.logger.debug("Connection close timeout, forcing close")
            except Exception as e:
                self.logger.debug(f"Error closing connection: {e}")

        self._connections.clear()

        # Close server
        if self._server:
            try:
                self._server.close()
                if hasattr(self._server, 'wait_closed'):
                    await asyncio.wait_for(self._server.wait_closed(), timeout=1.0)
            except Exception as e:
                self.logger.debug(f"Error closing server: {e}")
            finally:
                self._server = None

        # Add a small delay to ensure port is released
        await asyncio.sleep(0.1)

        self.logger.info("Relay server stopped")
    
    def get_stats(self) -> Dict[str, Any]:
        """Get relay statistics."""
        return {
            'packets_forwarded': self.stats.packets_forwarded,
            'packets_dropped': self.stats.packets_dropped,
            'bytes_forwarded': self.stats.bytes_forwarded,
            'bytes_dropped': self.stats.bytes_dropped,
            'client_to_server_packets': self.stats.client_to_server_packets,
            'server_to_client_packets': self.stats.server_to_client_packets,
            'client_to_server_bytes': self.stats.client_to_server_bytes,
            'server_to_client_bytes': self.stats.server_to_client_bytes,
            'effective_loss_rate': (
                self.stats.packets_dropped / 
                max(1, self.stats.packets_forwarded + self.stats.packets_dropped)
            )
        }
    
    async def _start_tcp_relay(self) -> None:
        """Start TCP relay server."""
        self._server = await asyncio.start_server(
            self._handle_tcp_client,
            '0.0.0.0',
            self.relay_port
        )
        
        self.logger.info(f"TCP relay listening on port {self.relay_port}")
    
    async def _start_udp_relay(self) -> None:
        """Start UDP relay server."""
        loop = asyncio.get_event_loop()
        
        # Create UDP socket
        transport, protocol = await loop.create_datagram_endpoint(
            lambda: UDPRelayProtocol(self),
            local_addr=('0.0.0.0', self.relay_port)
        )
        
        self._server = transport
        self.logger.info(f"UDP relay listening on port {self.relay_port}")
    
    async def _handle_tcp_client(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        """Handle TCP client connection."""
        client_addr = writer.get_extra_info('peername')
        self.logger.debug(f"New TCP connection from {client_addr}")
        
        try:
            # Connect to server
            server_reader, server_writer = await asyncio.open_connection(
                self.server_addr[0], self.server_addr[1]
            )
            
            self._connections.add(writer)
            self._connections.add(server_writer)
            
            # Start bidirectional forwarding
            await asyncio.gather(
                self._forward_tcp_data(reader, server_writer, "client_to_server"),
                self._forward_tcp_data(server_reader, writer, "server_to_client"),
                return_exceptions=True
            )
        
        except Exception as e:
            self.logger.error(f"Error handling TCP client {client_addr}: {e}")

        finally:
            # Clean up connections
            self._connections.discard(writer)
            if 'server_writer' in locals():
                self._connections.discard(server_writer)
                try:
                    server_writer.close()
                    await asyncio.wait_for(server_writer.wait_closed(), timeout=0.5)
                except (asyncio.TimeoutError, ConnectionResetError, BrokenPipeError):
                    pass

            try:
                writer.close()
                await asyncio.wait_for(writer.wait_closed(), timeout=0.5)
            except (asyncio.TimeoutError, ConnectionResetError, BrokenPipeError):
                pass

            self.logger.debug(f"TCP connection from {client_addr} closed")
    
    async def _forward_tcp_data(
        self,
        reader: asyncio.StreamReader,
        writer: asyncio.StreamWriter,
        direction: str
    ) -> None:
        """Forward TCP data with network emulation."""
        while self._running:
            try:
                data = await reader.read(4096)
                if not data:
                    break

                # Apply packet loss
                if self._should_drop_packet():
                    self.stats.packets_dropped += 1
                    self.stats.bytes_dropped += len(data)
                    continue

                # Apply delay and jitter
                delay = self._calculate_delay()
                if delay > 0:
                    await asyncio.sleep(delay)

                # Check if we're still running after delay
                if not self._running:
                    break

                # Forward data
                writer.write(data)
                await writer.drain()

                # Update statistics
                self.stats.packets_forwarded += 1
                self.stats.bytes_forwarded += len(data)

                if direction == "client_to_server":
                    self.stats.client_to_server_packets += 1
                    self.stats.client_to_server_bytes += len(data)
                else:
                    self.stats.server_to_client_packets += 1
                    self.stats.server_to_client_bytes += len(data)

            except asyncio.CancelledError:
                break
            except (ConnectionResetError, BrokenPipeError):
                # Normal during shutdown
                self.logger.debug(f"Connection closed during {direction} forwarding")
                break
            except Exception as e:
                if self._running:
                    self.logger.error(f"Error forwarding TCP data ({direction}): {e}")
                break
    
    async def _forward_udp_data(self, data: bytes, addr: Tuple[str, int], direction: str) -> None:
        """Forward UDP data with network emulation."""
        # Apply packet loss
        if self._should_drop_packet():
            self.stats.packets_dropped += 1
            self.stats.bytes_dropped += len(data)
            return
        
        # Apply delay and jitter
        delay = self._calculate_delay()
        if delay > 0:
            await asyncio.sleep(delay)
        
        # Update statistics
        self.stats.packets_forwarded += 1
        self.stats.bytes_forwarded += len(data)
        
        if direction == "client_to_server":
            self.stats.client_to_server_packets += 1
            self.stats.client_to_server_bytes += len(data)
        else:
            self.stats.server_to_client_packets += 1
            self.stats.server_to_client_bytes += len(data)
        
        return data  # Return data to be sent
    
    def _should_drop_packet(self) -> bool:
        """Determine if packet should be dropped based on loss rate."""
        return random.random() < self.loss_rate
    
    def _calculate_delay(self) -> float:
        """Calculate delay including jitter."""
        base_delay = self.delay_ms / 1000.0  # Convert to seconds
        
        if self.jitter_ms > 0:
            jitter = random.uniform(-self.jitter_ms, self.jitter_ms) / 1000.0
            return max(0, base_delay + jitter)
        
        return base_delay


class UDPRelayProtocol(asyncio.DatagramProtocol):
    """UDP protocol handler for the relay."""

    def __init__(self, relay: NetEmRelay):
        self.relay = relay
        self.transport = None
        self.server_transport = None
        self.client_addrs = {}  # Map server responses back to clients

    def connection_made(self, transport):
        """Called when UDP socket is ready."""
        self.transport = transport
        self.relay.logger.debug("UDP relay protocol ready")

    def datagram_received(self, data: bytes, addr: Tuple[str, int]) -> None:
        """Handle received UDP datagram."""
        asyncio.create_task(self._handle_datagram(data, addr))

    async def _handle_datagram(self, data: bytes, addr: Tuple[str, int]) -> None:
        """Handle UDP datagram with async processing."""
        # Determine direction based on address
        if addr[0] == self.relay.server_addr[0] and addr[1] == self.relay.server_addr[1]:
            # Data from server - find corresponding client
            direction = "server_to_client"
            # For simplicity, broadcast to all known clients
            # In a real implementation, you'd track connections properly
        else:
            # Data from client
            direction = "client_to_server"
            self.client_addrs[addr] = time.time()  # Track client

        # Apply network emulation
        forwarded_data = await self.relay._forward_udp_data(data, addr, direction)

        # Check if relay is still running before sending
        if forwarded_data is not None and self.relay._running:
            try:
                if direction == "client_to_server":
                    # Forward to server
                    self.transport.sendto(forwarded_data, self.relay.server_addr)
                else:
                    # Forward to all known clients (simplified)
                    for client_addr in list(self.client_addrs.keys()):
                        # Remove old clients (> 30 seconds)
                        if time.time() - self.client_addrs[client_addr] > 30:
                            del self.client_addrs[client_addr]
                        else:
                            self.transport.sendto(forwarded_data, client_addr)
            except (OSError, RuntimeError):
                # Suppress errors when transport is closing
                pass


async def create_relay(
    client_addr: Tuple[str, int],
    server_addr: Tuple[str, int],
    relay_port: int,
    protocol: Protocol,
    delay_ms: float = 0.0,
    loss_rate: float = 0.0,
    jitter_ms: float = 0.0,
    seed: Optional[int] = None
) -> NetEmRelay:
    """
    Factory function to create and start a relay.
    
    Args:
        client_addr: Client address (host, port)
        server_addr: Server address (host, port)
        relay_port: Port for relay to listen on
        protocol: Protocol type
        delay_ms: One-way delay in milliseconds
        loss_rate: Packet loss rate (0.0-1.0)
        jitter_ms: Jitter amount in milliseconds
        seed: Random seed for reproducible tests
        
    Returns:
        Started NetEmRelay instance
    """
    relay = NetEmRelay(
        client_addr=client_addr,
        server_addr=server_addr,
        relay_port=relay_port,
        protocol=protocol,
        delay_ms=delay_ms,
        loss_rate=loss_rate,
        jitter_ms=jitter_ms,
        seed=seed
    )
    
    await relay.start()
    return relay