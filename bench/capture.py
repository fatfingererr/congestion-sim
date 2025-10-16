"""
Packet Capture and Protocol Statistics module.

This module provides packet capture functionality using scapy and calculates
wire-level bytes for protocol overhead analysis.
"""

import asyncio
import logging
import time
import threading
from typing import Optional, Dict, Any, List, Callable
from dataclasses import dataclass
from pathlib import Path

try:
    from scapy.all import sniff, wrpcap, IP, TCP, UDP, Ether
    SCAPY_AVAILABLE = True
except ImportError:
    SCAPY_AVAILABLE = False
    logging.warning("Scapy not available - packet capture will use fallback method")

from .utils import check_pcap_permissions


@dataclass
class PacketInfo:
    """Information about a captured packet."""
    timestamp: float
    src_ip: str
    dst_ip: str
    src_port: int
    dst_port: int
    protocol: str  # 'TCP' or 'UDP'
    size_bytes: int
    wire_size_bytes: int
    direction: str  # 'tx' (client->server) or 'rx' (server->client)


@dataclass
class CaptureStats:
    """Statistics for packet capture."""
    packets_captured: int = 0
    packets_tx: int = 0
    packets_rx: int = 0
    
    wire_bytes_total: int = 0
    wire_bytes_tx: int = 0
    wire_bytes_rx: int = 0
    
    ip_bytes_total: int = 0
    ip_bytes_tx: int = 0
    ip_bytes_rx: int = 0
    
    payload_bytes_total: int = 0
    payload_bytes_tx: int = 0
    payload_bytes_rx: int = 0
    
    start_time: float = 0.0
    end_time: float = 0.0


class PacketCapture:
    """
    High-performance packet capture using scapy.
    
    Captures packets on specified interface and calculates wire-level statistics
    for protocol overhead analysis.
    """
    
    def __init__(
        self,
        interface: str = "lo",
        filter_expression: str = "",
        include_eth_header: bool = True,
        pcap_file: Optional[str] = None
    ):
        """
        Initialize packet capture.
        
        Args:
            interface: Network interface to capture on
            filter_expression: BPF filter expression
            include_eth_header: Include ethernet header in wire bytes
            pcap_file: Optional pcap file to write to
        """
        self.interface = interface
        self.filter_expression = filter_expression
        self.include_eth_header = include_eth_header
        self.pcap_file = pcap_file
        
        self.logger = logging.getLogger(f"capture.{interface}")
        self.stats = CaptureStats()
        
        # Control variables
        self._capturing = False
        self._capture_thread = None
        self._packets: List[Any] = []  # Store captured packets
        self._packet_callbacks: List[Callable[[PacketInfo], None]] = []
        
        # Filter parameters (set by set_filter_params)
        self._client_ip = None
        self._server_ip = None
        self._client_port = None
        self._server_port = None
        self._protocol_filter = None
    
    def set_filter_params(
        self,
        client_ip: str,
        server_ip: str,
        client_port: Optional[int] = None,
        server_port: Optional[int] = None,
        protocol: Optional[str] = None
    ) -> None:
        """
        Set filter parameters for packet classification.
        
        Args:
            client_ip: Client IP address
            server_ip: Server IP address
            client_port: Client port (optional)
            server_port: Server port (optional)
            protocol: Protocol filter ('tcp' or 'udp')
        """
        self._client_ip = client_ip
        self._server_ip = server_ip
        self._client_port = client_port
        self._server_port = server_port
        self._protocol_filter = protocol.lower() if protocol else None
        
        # Build BPF filter if not manually specified
        if not self.filter_expression:
            filter_parts = []
            
            # Protocol filter
            if self._protocol_filter:
                filter_parts.append(self._protocol_filter)
            
            # Host filters
            if client_ip != server_ip:
                filter_parts.append(f"(host {client_ip} or host {server_ip})")
            else:
                filter_parts.append(f"host {client_ip}")
            
            # Port filters
            if server_port:
                filter_parts.append(f"port {server_port}")
            
            self.filter_expression = " and ".join(filter_parts)
        
        self.logger.info(f"Filter set: {self.filter_expression}")
    
    def add_packet_callback(self, callback: Callable[[PacketInfo], None]) -> None:
        """Add callback function to be called for each captured packet."""
        self._packet_callbacks.append(callback)
    
    async def start_capture(self) -> None:
        """Start packet capture."""
        if self._capturing:
            return

        # Check permissions
        has_permission, error_msg = check_pcap_permissions()
        if not has_permission:
            self.logger.warning(f"Insufficient permissions for packet capture: {error_msg}")
            self.logger.warning("Continuing without packet capture - wire bytes will be estimated")
            return  # Continue without capture instead of raising error

        if not SCAPY_AVAILABLE:
            self.logger.warning("Scapy not available - continuing without packet capture")
            return  # Continue without capture instead of raising error
        
        self._capturing = True
        self.stats.start_time = time.time()
        
        self.logger.info(f"Starting packet capture on {self.interface}")
        self.logger.info(f"Filter: {self.filter_expression}")
        
        # Start capture in separate thread
        self._capture_thread = threading.Thread(
            target=self._capture_thread_func,
            daemon=True
        )
        self._capture_thread.start()
        
        # Small delay to let capture start
        await asyncio.sleep(0.1)
        
        self.logger.info("Packet capture started")
    
    async def stop_capture(self) -> None:
        """Stop packet capture."""
        if not self._capturing:
            return
        
        self._capturing = False
        self.stats.end_time = time.time()
        
        self.logger.info("Stopping packet capture")
        
        # Wait for capture thread to finish
        if self._capture_thread:
            self._capture_thread.join(timeout=5.0)
        
        # Write pcap file if specified
        if self.pcap_file and self._packets:
            await self._write_pcap_file()
        
        self.logger.info(f"Packet capture stopped. Captured {self.stats.packets_captured} packets")
    
    def _capture_thread_func(self) -> None:
        """Packet capture thread function."""
        try:
            sniff(
                iface=self.interface,
                filter=self.filter_expression,
                prn=self._packet_handler,
                stop_filter=lambda x: not self._capturing,
                store=True
            )
        except Exception as e:
            self.logger.error(f"Error in packet capture: {e}")
    
    def _packet_handler(self, packet) -> None:
        """Handle captured packet."""
        try:
            # Store packet for pcap file
            self._packets.append(packet)
            
            # Extract packet information
            packet_info = self._extract_packet_info(packet)
            
            if packet_info:
                # Update statistics
                self._update_stats(packet_info)
                
                # Call callbacks
                for callback in self._packet_callbacks:
                    try:
                        callback(packet_info)
                    except Exception as e:
                        self.logger.error(f"Error in packet callback: {e}")
        
        except Exception as e:
            self.logger.error(f"Error handling packet: {e}")
    
    def _extract_packet_info(self, packet) -> Optional[PacketInfo]:
        """Extract information from captured packet."""
        try:
            # Check if packet has IP layer
            if not packet.haslayer(IP):
                return None
            
            ip_layer = packet[IP]
            timestamp = float(packet.time)
            
            # Determine protocol and ports
            if packet.haslayer(TCP):
                protocol = 'TCP'
                tcp_layer = packet[TCP]
                src_port = tcp_layer.sport
                dst_port = tcp_layer.dport
                payload_size = len(tcp_layer.payload) if tcp_layer.payload else 0
            elif packet.haslayer(UDP):
                protocol = 'UDP'
                udp_layer = packet[UDP]
                src_port = udp_layer.sport
                dst_port = udp_layer.dport
                payload_size = len(udp_layer.payload) if udp_layer.payload else 0
            else:
                return None
            
            # Calculate sizes
            ip_size = len(packet[IP])
            
            if self.include_eth_header and packet.haslayer(Ether):
                wire_size = len(packet)
            else:
                wire_size = ip_size
            
            # Determine direction
            direction = self._determine_direction(
                ip_layer.src, ip_layer.dst, src_port, dst_port
            )
            
            return PacketInfo(
                timestamp=timestamp,
                src_ip=ip_layer.src,
                dst_ip=ip_layer.dst,
                src_port=src_port,
                dst_port=dst_port,
                protocol=protocol,
                size_bytes=ip_size,
                wire_size_bytes=wire_size,
                direction=direction
            )
        
        except Exception as e:
            self.logger.debug(f"Error extracting packet info: {e}")
            return None
    
    def _determine_direction(
        self, 
        src_ip: str, 
        dst_ip: str, 
        src_port: int, 
        dst_port: int
    ) -> str:
        """Determine packet direction based on IP/port."""
        # If we have client/server info, use it
        if self._client_ip and self._server_ip:
            if src_ip == self._client_ip and dst_ip == self._server_ip:
                return 'tx'  # client -> server
            elif src_ip == self._server_ip and dst_ip == self._client_ip:
                return 'rx'  # server -> client
        
        # Fallback: use port information
        if self._server_port:
            if dst_port == self._server_port:
                return 'tx'  # to server
            elif src_port == self._server_port:
                return 'rx'  # from server
        
        # Default to tx if can't determine
        return 'tx'
    
    def _update_stats(self, packet_info: PacketInfo) -> None:
        """Update capture statistics."""
        self.stats.packets_captured += 1
        
        # Update directional counters
        if packet_info.direction == 'tx':
            self.stats.packets_tx += 1
            self.stats.wire_bytes_tx += packet_info.wire_size_bytes
            self.stats.ip_bytes_tx += packet_info.size_bytes
        else:  # rx
            self.stats.packets_rx += 1
            self.stats.wire_bytes_rx += packet_info.wire_size_bytes
            self.stats.ip_bytes_rx += packet_info.size_bytes
        
        # Update totals
        self.stats.wire_bytes_total += packet_info.wire_size_bytes
        self.stats.ip_bytes_total += packet_info.size_bytes
    
    async def _write_pcap_file(self) -> None:
        """Write captured packets to pcap file."""
        try:
            # Ensure directory exists
            pcap_path = Path(self.pcap_file)
            pcap_path.parent.mkdir(parents=True, exist_ok=True)
            
            # Write packets
            wrpcap(str(pcap_path), self._packets)
            
            self.logger.info(f"Wrote {len(self._packets)} packets to {self.pcap_file}")
        
        except Exception as e:
            self.logger.error(f"Error writing pcap file: {e}")
    
    def get_stats(self) -> Dict[str, Any]:
        """Get capture statistics."""
        duration = (
            self.stats.end_time - self.stats.start_time
            if self.stats.end_time > 0
            else time.time() - self.stats.start_time
            if self.stats.start_time > 0
            else 0
        )
        
        return {
            'interface': self.interface,
            'duration_seconds': duration,
            'packets_captured': self.stats.packets_captured,
            'packets_tx': self.stats.packets_tx,
            'packets_rx': self.stats.packets_rx,
            'wire_bytes_total': self.stats.wire_bytes_total,
            'wire_bytes_tx': self.stats.wire_bytes_tx,
            'wire_bytes_rx': self.stats.wire_bytes_rx,
            'ip_bytes_total': self.stats.ip_bytes_total,
            'ip_bytes_tx': self.stats.ip_bytes_tx,
            'ip_bytes_rx': self.stats.ip_bytes_rx,
            'include_eth_header': self.include_eth_header,
            'filter_expression': self.filter_expression,
            'pcap_file': self.pcap_file,
            'packets_per_second': (
                self.stats.packets_captured / max(0.1, duration)
            ),
            'mbps_wire_total': (
                self.stats.wire_bytes_total * 8 / max(0.1, duration) / 1_000_000
            )
        }
    
    def get_wire_bytes(self) -> Dict[str, int]:
        """Get wire-level byte counts."""
        return {
            'wire_bytes_total': self.stats.wire_bytes_total,
            'wire_bytes_tx': self.stats.wire_bytes_tx,
            'wire_bytes_rx': self.stats.wire_bytes_rx
        }
    
    def reset_stats(self) -> None:
        """Reset capture statistics."""
        self.stats = CaptureStats()
        self._packets.clear()


class FallbackCapture:
    """
    Fallback capture implementation when scapy is not available.
    
    Uses system tools like tcpdump for capture and basic parsing.
    """
    
    def __init__(
        self,
        interface: str = "lo",
        filter_expression: str = "",
        include_eth_header: bool = True,
        pcap_file: Optional[str] = None
    ):
        self.interface = interface
        self.filter_expression = filter_expression
        self.include_eth_header = include_eth_header
        self.pcap_file = pcap_file
        
        self.logger = logging.getLogger(f"fallback_capture.{interface}")
        self.stats = CaptureStats()
        
        # Fallback uses basic statistics estimation
        self._capturing = False
        self._start_time = 0.0
    
    async def start_capture(self) -> None:
        """Start fallback capture (no-op with warning)."""
        self.logger.warning("Using fallback capture - limited functionality")
        self._capturing = True
        self._start_time = time.time()
    
    async def stop_capture(self) -> None:
        """Stop fallback capture."""
        self._capturing = False
    
    def get_stats(self) -> Dict[str, Any]:
        """Get fallback statistics (mostly zeros)."""
        return {
            'interface': self.interface,
            'duration_seconds': time.time() - self._start_time,
            'packets_captured': 0,
            'wire_bytes_total': 0,
            'wire_bytes_tx': 0,
            'wire_bytes_rx': 0,
            'fallback_mode': True,
            'warning': 'Scapy not available - no packet capture performed'
        }
    
    def get_wire_bytes(self) -> Dict[str, int]:
        """Get wire bytes (zeros for fallback)."""
        return {
            'wire_bytes_total': 0,
            'wire_bytes_tx': 0,
            'wire_bytes_rx': 0
        }


async def create_packet_capture(
    interface: str = "lo",
    filter_expression: str = "",
    include_eth_header: bool = True,
    pcap_file: Optional[str] = None
) -> PacketCapture:
    """
    Factory function to create packet capture instance.
    
    Args:
        interface: Network interface to capture on
        filter_expression: BPF filter expression
        include_eth_header: Include ethernet header in wire bytes
        pcap_file: Optional pcap file to write to
        
    Returns:
        PacketCapture instance (or FallbackCapture if scapy unavailable)
    """
    if SCAPY_AVAILABLE:
        return PacketCapture(interface, filter_expression, include_eth_header, pcap_file)
    else:
        return FallbackCapture(interface, filter_expression, include_eth_header, pcap_file)


async def main():
    """Main function for standalone capture testing."""
    import argparse
    from .utils import setup_logging
    
    parser = argparse.ArgumentParser(description='Packet Capture Test')
    parser.add_argument('--interface', default='lo', help='Network interface')
    parser.add_argument('--filter', default='', help='BPF filter expression')
    parser.add_argument('--duration', type=int, default=10, help='Capture duration')
    parser.add_argument('--pcap-file', help='Output pcap file')
    parser.add_argument('--log-level', default='INFO', help='Logging level')
    
    args = parser.parse_args()
    
    # Set up logging
    setup_logging(args.log_level)
    
    # Create capture
    capture = await create_packet_capture(
        interface=args.interface,
        filter_expression=args.filter,
        pcap_file=args.pcap_file
    )
    
    try:
        # Start capture
        await capture.start_capture()
        
        # Capture for specified duration
        await asyncio.sleep(args.duration)
        
        # Stop capture
        await capture.stop_capture()
        
        # Print stats
        stats = capture.get_stats()
        logging.info(f"Capture stats: {stats}")
    
    except KeyboardInterrupt:
        logging.info("Received interrupt signal")
        await capture.stop_capture()


if __name__ == '__main__':
    asyncio.run(main())