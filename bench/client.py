"""
Traffic Client for the congestion simulation system.

This module implements a high-performance client that generates data streams
and RTT probe traffic, supporting both TCP and KCP protocols.
"""

import asyncio
import time
import logging
import struct
from typing import List, Optional, Dict, Any, Tuple
from dataclasses import dataclass, field

from .models import Protocol, TestConfig, KCPConfig
from .kcp_adapter import create_kcp_adapter, validate_kcp_config


@dataclass
class RTTSample:
    """Single RTT measurement sample."""
    sequence: int
    send_time: float
    recv_time: float
    rtt_ms: float


@dataclass
class ClientStats:
    """Statistics for client operation."""
    data_bytes_sent: int = 0
    data_bytes_received: int = 0
    data_messages_sent: int = 0
    data_messages_received: int = 0
    
    probe_packets_sent: int = 0
    probe_packets_received: int = 0
    probe_bytes_sent: int = 0
    probe_bytes_received: int = 0
    
    rtt_samples: List[RTTSample] = field(default_factory=list)
    
    connection_start_time: float = 0.0
    connection_end_time: float = 0.0
    
    errors: int = 0
    timeouts: int = 0


class TrafficClient:
    """
    High-performance traffic client for benchmarking.
    
    Generates both data traffic and RTT probe traffic simultaneously,
    supporting TCP and KCP protocols with configurable parameters.
    """
    
    def __init__(
        self,
        server_addr: Tuple[str, int],
        protocol: Protocol,
        config: TestConfig,
        kcp_mode: Optional[str] = None
    ):
        """
        Initialize traffic client.
        
        Args:
            server_addr: Server address (host, port)
            protocol: Protocol to use (TCP, KCP_NORMAL, KCP_FAST)
            config: Test configuration
            kcp_mode: KCP mode if using KCP protocol
        """
        self.server_addr = server_addr
        self.protocol = protocol
        self.config = config
        self.kcp_mode = kcp_mode
        
        self.logger = logging.getLogger(f"client.{protocol.value.lower()}")
        self.stats = ClientStats()
        
        # Connection objects
        self._tcp_reader = None
        self._tcp_writer = None
        self._tcp_probe_reader = None  # Separate connection for probes
        self._tcp_probe_writer = None
        self._udp_transport = None
        self._udp_protocol = None
        self._kcp_adapter = None
        
        # Control variables
        self._running = False
        self._connected = False
        
        # Traffic generation
        self._data_task = None
        self._probe_task = None
        self._recv_task = None
        self._probe_recv_task = None  # Separate task for probe responses
        
        # RTT tracking
        self._next_probe_seq = 1
        self._pending_probes: Dict[int, float] = {}  # seq -> send_time

        # TCP receive buffer for message framing
        self._tcp_recv_buffer = b''
        
        # Rate limiting for data traffic
        self._target_interval = self._calculate_send_interval()
    
    def _calculate_send_interval(self) -> float:
        """Calculate interval between data messages to achieve target throughput."""
        # Target: config.target_goodput_mbps Mbps
        # Message size: config.payload_bytes bytes
        # Convert Mbps to bytes per second
        target_bytes_per_sec = self.config.target_goodput_mbps * 1_000_000 / 8
        
        # Calculate messages per second needed
        messages_per_sec = target_bytes_per_sec / self.config.payload_bytes
        
        # Calculate interval between messages
        return 1.0 / messages_per_sec if messages_per_sec > 0 else 0.1
    
    async def connect(self) -> None:
        """Establish connection to server."""
        if self._connected:
            return
        
        self.logger.info(f"Connecting to {self.server_addr} using {self.protocol.value}")
        self.stats.connection_start_time = time.time()
        
        try:
            if self.protocol == Protocol.TCP:
                await self._connect_tcp()
            else:  # KCP protocols
                await self._connect_kcp()
            
            self._connected = True
            self.logger.info(f"Connected to {self.server_addr}")
        
        except Exception as e:
            self.logger.error(f"Failed to connect: {e}")
            raise
    
    async def _connect_tcp(self) -> None:
        """Establish TCP connection."""
        # Data connection
        self._tcp_reader, self._tcp_writer = await asyncio.open_connection(
            self.server_addr[0], self.server_addr[1]
        )
        # Separate probe connection
        self._tcp_probe_reader, self._tcp_probe_writer = await asyncio.open_connection(
            self.server_addr[0], self.server_addr[1]
        )
    
    async def _connect_kcp(self) -> None:
        """Establish KCP connection (UDP-based)."""
        # Create KCP adapter
        conv_id = int(time.time()) % 0xFFFFFFFF
        self._kcp_adapter = create_kcp_adapter(conv_id)
        
        # Configure KCP
        mode = 'NORMAL' if self.protocol == Protocol.KCP_NORMAL else 'FAST'
        kcp, kcp_config = self._kcp_adapter.create_and_configure(self.config.kcp, mode)
        
        # Create UDP connection
        loop = asyncio.get_event_loop()
        self._udp_transport, self._udp_protocol = await loop.create_datagram_endpoint(
            lambda: UDPClientProtocol(self),
            remote_addr=self.server_addr
        )
        
        # Set up KCP output callback
        def output_callback(data: bytes):
            if self._udp_transport:
                self._udp_transport.sendto(data)
        
        self._kcp_adapter._output_callback = output_callback
    
    async def start_traffic(self) -> None:
        """Start generating traffic."""
        if not self._connected:
            await self.connect()
        
        if self._running:
            return
        
        self._running = True
        self.logger.info("Starting traffic generation")

        # Start traffic generation tasks
        self._data_task = asyncio.create_task(self._data_stream_loop())
        self._probe_task = asyncio.create_task(self._rtt_probe_loop())
        self._recv_task = asyncio.create_task(self._receive_loop())

        # For TCP, add separate probe receive task
        if self.protocol == Protocol.TCP:
            self._probe_recv_task = asyncio.create_task(self._probe_receive_loop())

        self.logger.info("Traffic generation started")
    
    async def stop_traffic(self) -> None:
        """Stop generating traffic."""
        if not self._running:
            return
        
        self._running = False
        self.logger.info("Stopping traffic generation")
        
        # Cancel tasks
        for task in [self._data_task, self._probe_task, self._recv_task, self._probe_recv_task]:
            if task:
                task.cancel()
                try:
                    await task
                except asyncio.CancelledError:
                    pass
        
        self.stats.connection_end_time = time.time()
        self.logger.info("Traffic generation stopped")
    
    async def disconnect(self) -> None:
        """Disconnect from server."""
        if not self._connected:
            return
        
        await self.stop_traffic()
        
        self.logger.info("Disconnecting from server")
        
        # Close connections
        if self._tcp_writer:
            self._tcp_writer.close()
            await self._tcp_writer.wait_closed()

        if self._tcp_probe_writer:
            self._tcp_probe_writer.close()
            await self._tcp_probe_writer.wait_closed()

        if self._udp_transport:
            self._udp_transport.close()

        self._connected = False
        self.logger.info("Disconnected from server")
    
    async def _data_stream_loop(self) -> None:
        """Main data stream generation loop."""
        try:
            while self._running:
                # Create data payload
                payload = b'D' * self.config.payload_bytes  # 'D' for data
                
                # Send data
                await self._send_data(payload)
                
                # Update statistics
                self.stats.data_bytes_sent += len(payload)
                self.stats.data_messages_sent += 1
                
                # Rate limiting
                await asyncio.sleep(self._target_interval)
        
        except asyncio.CancelledError:
            self.logger.debug("Data stream loop cancelled")
        except Exception as e:
            self.logger.error(f"Error in data stream loop: {e}")
            self.stats.errors += 1
    
    async def _rtt_probe_loop(self) -> None:
        """RTT probe generation loop."""
        try:
            while self._running:
                # Create RTT probe packet
                seq = self._next_probe_seq
                self._next_probe_seq += 1

                send_time = time.time()

                # Probe format: 'P' + sequence (4 bytes) + timestamp (8 bytes)
                probe_data = struct.pack('!cIQ', b'P', seq, int(send_time * 1_000_000))

                # Send probe on separate connection for TCP
                if self.protocol == Protocol.TCP:
                    if self._tcp_probe_writer:
                        # Add length prefix for TCP framing
                        length = len(probe_data)
                        framed_data = struct.pack('!H', length) + probe_data
                        self._tcp_probe_writer.write(framed_data)
                        await self._tcp_probe_writer.drain()
                else:
                    # For KCP, use regular send path (UDP doesn't have HOL blocking)
                    await self._send_data(probe_data)

                # Track pending probe
                self._pending_probes[seq] = send_time

                # Update statistics
                self.stats.probe_bytes_sent += len(probe_data)
                self.stats.probe_packets_sent += 1

                # Clean up old pending probes (timeout after 5 seconds)
                cutoff_time = send_time - 5.0
                old_seqs = [s for s, t in self._pending_probes.items() if t < cutoff_time]
                for seq in old_seqs:
                    del self._pending_probes[seq]
                    self.stats.timeouts += 1

                # Wait for next probe interval
                await asyncio.sleep(self.config.rtt_probe_interval_ms / 1000.0)

        except asyncio.CancelledError:
            self.logger.debug("RTT probe loop cancelled")
        except Exception as e:
            self.logger.error(f"Error in RTT probe loop: {e}")
            self.stats.errors += 1
    
    async def _receive_loop(self) -> None:
        """Main receive loop for handling echoed data."""
        try:
            while self._running:
                # Receive data
                data = await self._receive_data()

                if not data:
                    await asyncio.sleep(0.001)  # Small delay to prevent busy waiting
                    continue

                # Process received data
                # For TCP, only data responses on data connection
                # For KCP, both data and probes on same channel
                if self.protocol == Protocol.TCP:
                    # Data response only
                    await self._handle_data_response(data)
                else:
                    # KCP: check if it's probe or data
                    if data.startswith(b'P'):
                        # RTT probe response
                        await self._handle_probe_response(data)
                    else:
                        # Data response
                        await self._handle_data_response(data)

        except asyncio.CancelledError:
            self.logger.debug("Receive loop cancelled")
        except Exception as e:
            self.logger.error(f"Error in receive loop: {e}")
            self.stats.errors += 1

    async def _probe_receive_loop(self) -> None:
        """Separate receive loop for TCP probe responses."""
        tcp_probe_recv_buffer = b''

        try:
            while self._running:
                if not self._tcp_probe_reader:
                    await asyncio.sleep(0.001)
                    continue

                try:
                    # Read and buffer data
                    chunk = await asyncio.wait_for(self._tcp_probe_reader.read(4096), timeout=0.01)
                    if chunk:
                        tcp_probe_recv_buffer += chunk

                    # Try to extract a complete message
                    if len(tcp_probe_recv_buffer) >= 2:
                        # Read length prefix
                        msg_length = struct.unpack('!H', tcp_probe_recv_buffer[:2])[0]

                        # Check if we have the complete message
                        if len(tcp_probe_recv_buffer) >= 2 + msg_length:
                            # Extract message
                            message = tcp_probe_recv_buffer[2:2+msg_length]
                            # Remove message from buffer
                            tcp_probe_recv_buffer = tcp_probe_recv_buffer[2+msg_length:]

                            # Process probe response
                            await self._handle_probe_response(message)

                except asyncio.TimeoutError:
                    pass

        except asyncio.CancelledError:
            self.logger.debug("Probe receive loop cancelled")
        except Exception as e:
            self.logger.error(f"Error in probe receive loop: {e}")
            self.stats.errors += 1
    
    async def _handle_probe_response(self, data: bytes) -> None:
        """Handle RTT probe response."""
        try:
            if len(data) >= 13:  # 'P' + seq (4) + timestamp (8)
                # Parse probe response
                marker, seq, send_timestamp_us = struct.unpack('!cIQ', data[:13])
                
                if seq in self._pending_probes:
                    # Calculate RTT
                    recv_time = time.time()
                    send_time = self._pending_probes[seq]
                    rtt_ms = (recv_time - send_time) * 1000.0
                    
                    # Store RTT sample
                    sample = RTTSample(
                        sequence=seq,
                        send_time=send_time,
                        recv_time=recv_time,
                        rtt_ms=rtt_ms
                    )
                    self.stats.rtt_samples.append(sample)
                    
                    # Remove from pending
                    del self._pending_probes[seq]
                    
                    # Update statistics
                    self.stats.probe_bytes_received += len(data)
                    self.stats.probe_packets_received += 1
                    
                    self.logger.debug(f"RTT sample: seq={seq}, rtt={rtt_ms:.2f}ms")
        
        except Exception as e:
            self.logger.error(f"Error handling probe response: {e}")
            self.stats.errors += 1
    
    async def _handle_data_response(self, data: bytes) -> None:
        """Handle data response."""
        # Update statistics for echoed data
        self.stats.data_bytes_received += len(data)
        self.stats.data_messages_received += 1
    
    async def _send_data(self, data: bytes) -> None:
        """Send data using the appropriate protocol."""
        if self.protocol == Protocol.TCP:
            if self._tcp_writer:
                # Add length prefix for TCP framing: 2 bytes for length + data
                length = len(data)
                framed_data = struct.pack('!H', length) + data
                self._tcp_writer.write(framed_data)
                await self._tcp_writer.drain()
        else:  # KCP protocols
            if self._kcp_adapter and self._kcp_adapter._kcp_instance:
                # In real implementation: self._kcp_adapter._kcp_instance.send(data)
                # For mock implementation, send directly via UDP
                if self._udp_transport:
                    self._udp_transport.sendto(data)
    
    async def _receive_data(self) -> Optional[bytes]:
        """Receive data using the appropriate protocol."""
        if self.protocol == Protocol.TCP:
            if self._tcp_reader:
                try:
                    # Read and buffer data
                    chunk = await asyncio.wait_for(self._tcp_reader.read(4096), timeout=0.01)
                    if chunk:
                        self._tcp_recv_buffer += chunk

                    # Try to extract a complete message
                    if len(self._tcp_recv_buffer) >= 2:
                        # Read length prefix
                        msg_length = struct.unpack('!H', self._tcp_recv_buffer[:2])[0]

                        # Check if we have the complete message
                        if len(self._tcp_recv_buffer) >= 2 + msg_length:
                            # Extract message
                            message = self._tcp_recv_buffer[2:2+msg_length]
                            # Remove message from buffer
                            self._tcp_recv_buffer = self._tcp_recv_buffer[2+msg_length:]
                            return message

                    return None
                except asyncio.TimeoutError:
                    return None
        else:  # KCP protocols
            # For KCP, data is received via UDP protocol callback
            # Return None here as data is handled in the UDP protocol
            return None
    
    def get_stats(self) -> Dict[str, Any]:
        """Get client statistics."""
        uptime = (
            self.stats.connection_end_time - self.stats.connection_start_time
            if self.stats.connection_end_time > 0
            else time.time() - self.stats.connection_start_time
            if self.stats.connection_start_time > 0
            else 0
        )
        
        # Calculate application payload bytes (data only, excluding probes)
        app_payload_bytes = self.stats.data_bytes_received
        
        # Calculate packets per second
        total_messages = self.stats.data_messages_sent + self.stats.probe_packets_sent
        pps = total_messages / max(0.1, uptime)
        
        return {
            'protocol': self.protocol.value,
            'uptime_seconds': uptime,
            'data_bytes_sent': self.stats.data_bytes_sent,
            'data_bytes_received': self.stats.data_bytes_received,
            'data_messages_sent': self.stats.data_messages_sent,
            'data_messages_received': self.stats.data_messages_received,
            'probe_packets_sent': self.stats.probe_packets_sent,
            'probe_packets_received': self.stats.probe_packets_received,
            'probe_bytes_sent': self.stats.probe_bytes_sent,
            'probe_bytes_received': self.stats.probe_bytes_received,
            'rtt_samples_count': len(self.stats.rtt_samples),
            'app_payload_bytes': app_payload_bytes,
            'app_pps': pps,
            'errors': self.stats.errors,
            'timeouts': self.stats.timeouts,
            'kcp_params': (
                self._kcp_adapter.get_current_params() 
                if self._kcp_adapter else None
            )
        }
    
    def get_rtt_samples(self) -> List[RTTSample]:
        """Get all RTT samples."""
        return self.stats.rtt_samples.copy()


class UDPClientProtocol(asyncio.DatagramProtocol):
    """UDP protocol handler for KCP client."""
    
    def __init__(self, client: TrafficClient):
        self.client = client
        self.transport = None
    
    def connection_made(self, transport):
        """Called when UDP connection is ready."""
        self.transport = transport
        self.client.logger.debug("UDP client protocol ready")
    
    def datagram_received(self, data: bytes, addr: Tuple[str, int]) -> None:
        """Handle received UDP datagram."""
        # Process received data in the client
        if data.startswith(b'P'):
            # RTT probe response
            asyncio.create_task(self.client._handle_probe_response(data))
        else:
            # Data response
            asyncio.create_task(self.client._handle_data_response(data))
    
    def error_received(self, exc: Exception) -> None:
        """Handle UDP errors."""
        self.client.logger.error(f"UDP error: {exc}")
        self.client.stats.errors += 1


async def create_traffic_client(
    server_addr: Tuple[str, int],
    protocol: Protocol,
    config: TestConfig,
    kcp_mode: Optional[str] = None
) -> TrafficClient:
    """
    Factory function to create a traffic client.
    
    Args:
        server_addr: Server address (host, port)
        protocol: Protocol to use
        config: Test configuration
        kcp_mode: KCP mode if using KCP protocol
        
    Returns:
        TrafficClient instance
    """
    return TrafficClient(server_addr, protocol, config, kcp_mode)


async def main():
    """Main function for standalone client testing."""
    import argparse
    from ..utils import setup_logging, load_config
    
    parser = argparse.ArgumentParser(description='Traffic Client')
    parser.add_argument('--host', default='127.0.0.1', help='Server host')
    parser.add_argument('--port', type=int, default=9000, help='Server port')
    parser.add_argument('--protocol', choices=['TCP', 'KCP_NORMAL', 'KCP_FAST'],
                       default='TCP', help='Protocol to use')
    parser.add_argument('--config', default='config.yml', help='Configuration file')
    parser.add_argument('--duration', type=int, default=30, help='Test duration in seconds')
    parser.add_argument('--log-level', default='INFO', help='Logging level')
    
    args = parser.parse_args()
    
    # Set up logging
    setup_logging(args.log_level)
    
    # Load configuration
    config = load_config(args.config)
    protocol = Protocol(args.protocol)
    
    # Create client
    client = await create_traffic_client(
        (args.host, args.port),
        protocol,
        config,
        args.protocol if protocol != Protocol.TCP else None
    )
    
    try:
        # Start traffic
        await client.start_traffic()
        
        # Run for specified duration
        await asyncio.sleep(args.duration)
        
        # Get final stats
        stats = client.get_stats()
        logging.info(f"Final stats: {stats}")
        
        # Print RTT summary
        rtt_samples = client.get_rtt_samples()
        if rtt_samples:
            rtts = [s.rtt_ms for s in rtt_samples]
            logging.info(f"RTT samples: count={len(rtts)}, "
                        f"min={min(rtts):.2f}ms, max={max(rtts):.2f}ms, "
                        f"avg={sum(rtts)/len(rtts):.2f}ms")
    
    except KeyboardInterrupt:
        logging.info("Received interrupt signal")
    
    finally:
        await client.disconnect()


if __name__ == '__main__':
    asyncio.run(main())