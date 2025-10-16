"""
TCP Echo Server for the congestion simulation system.

This module implements a high-performance TCP echo server that responds to all
received data, supporting multiple concurrent clients.
"""

import asyncio
import logging
import time
import struct
from typing import Optional, Dict, Any, Set
from dataclasses import dataclass


@dataclass
class TCPServerStats:
    """Statistics for TCP server operation."""
    connections_accepted: int = 0
    connections_active: int = 0
    connections_closed: int = 0
    bytes_received: int = 0
    bytes_sent: int = 0
    messages_received: int = 0
    messages_sent: int = 0
    start_time: float = 0.0


class TCPEchoServer:
    """
    High-performance TCP Echo Server.
    
    Accepts multiple concurrent connections and echoes back all received data.
    Maintains statistics for monitoring and debugging.
    """
    
    def __init__(self, host: str = '0.0.0.0', port: int = 9000):
        """
        Initialize TCP Echo Server.
        
        Args:
            host: Host address to bind to
            port: Port to listen on
        """
        self.host = host
        self.port = port
        self.logger = logging.getLogger(f"tcp_server.{port}")
        
        self.stats = TCPServerStats()
        self._server = None
        self._running = False
        self._connections: Set[asyncio.StreamWriter] = set()
    
    async def start(self) -> None:
        """Start the TCP echo server."""
        if self._running:
            return
        
        self._running = True
        self.stats.start_time = time.time()
        
        self.logger.info(f"Starting TCP echo server on {self.host}:{self.port}")
        
        self._server = await asyncio.start_server(
            self._handle_client,
            self.host,
            self.port
        )
        
        self.logger.info(f"TCP echo server listening on {self.host}:{self.port}")
    
    async def stop(self) -> None:
        """Stop the TCP echo server."""
        if not self._running:
            return
        
        self._running = False
        self.logger.info("Stopping TCP echo server")
        
        # Close all active connections
        for writer in self._connections.copy():
            writer.close()
            await writer.wait_closed()
        
        # Close server
        if self._server:
            self._server.close()
            await self._server.wait_closed()
        
        self.logger.info("TCP echo server stopped")
    
    async def _handle_client(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        """
        Handle a client connection.

        Args:
            reader: Stream reader for receiving data
            writer: Stream writer for sending data
        """
        client_addr = writer.get_extra_info('peername')
        self.logger.debug(f"New connection from {client_addr}")

        # Update connection statistics
        self.stats.connections_accepted += 1
        self.stats.connections_active += 1
        self._connections.add(writer)

        # Buffer for message framing
        recv_buffer = b''

        try:
            while self._running:
                # Read data from client
                chunk = await reader.read(4096)

                if not chunk:
                    # Client disconnected
                    break

                # Add to buffer
                recv_buffer += chunk

                # Process all complete messages in buffer
                while len(recv_buffer) >= 2:
                    # Read length prefix
                    msg_length = struct.unpack('!H', recv_buffer[:2])[0]

                    # Check if we have the complete message
                    if len(recv_buffer) < 2 + msg_length:
                        break  # Wait for more data

                    # Extract message
                    message = recv_buffer[2:2+msg_length]
                    recv_buffer = recv_buffer[2+msg_length:]

                    # Update receive statistics
                    self.stats.bytes_received += len(message)
                    self.stats.messages_received += 1

                    # Echo message back with length prefix
                    framed_msg = struct.pack('!H', len(message)) + message
                    writer.write(framed_msg)
                    await writer.drain()

                    # Update send statistics
                    self.stats.bytes_sent += len(message)
                    self.stats.messages_sent += 1

        except asyncio.CancelledError:
            self.logger.debug(f"Connection to {client_addr} cancelled")
        except Exception as e:
            self.logger.error(f"Error handling client {client_addr}: {e}")

        finally:
            # Clean up connection
            self._connections.discard(writer)
            self.stats.connections_active -= 1
            self.stats.connections_closed += 1

            writer.close()
            await writer.wait_closed()

            self.logger.debug(f"Connection to {client_addr} closed")
    
    def get_stats(self) -> Dict[str, Any]:
        """Get server statistics."""
        uptime = time.time() - self.stats.start_time if self.stats.start_time > 0 else 0
        
        return {
            'connections_accepted': self.stats.connections_accepted,
            'connections_active': self.stats.connections_active,
            'connections_closed': self.stats.connections_closed,
            'bytes_received': self.stats.bytes_received,
            'bytes_sent': self.stats.bytes_sent,
            'messages_received': self.stats.messages_received,
            'messages_sent': self.stats.messages_sent,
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
            'bytes_per_second_rx': (
                self.stats.bytes_received / max(0.1, uptime)
            ),
            'bytes_per_second_tx': (
                self.stats.bytes_sent / max(0.1, uptime)
            )
        }
    
    def get_connection_count(self) -> int:
        """Get current number of active connections."""
        return len(self._connections)
    
    def reset_stats(self) -> None:
        """Reset server statistics."""
        self.stats = TCPServerStats()
        self.stats.start_time = time.time()


async def create_tcp_server(host: str = '0.0.0.0', port: int = 9000) -> TCPEchoServer:
    """
    Factory function to create and start a TCP echo server.
    
    Args:
        host: Host address to bind to
        port: Port to listen on
        
    Returns:
        Started TCPEchoServer instance
    """
    server = TCPEchoServer(host, port)
    await server.start()
    return server


async def main():
    """Main function for standalone server testing."""
    import argparse
    from ..utils import setup_logging
    
    parser = argparse.ArgumentParser(description='TCP Echo Server')
    parser.add_argument('--host', default='0.0.0.0', help='Host to bind to')
    parser.add_argument('--port', type=int, default=9000, help='Port to listen on')
    parser.add_argument('--log-level', default='INFO', help='Logging level')
    
    args = parser.parse_args()
    
    # Set up logging
    setup_logging(args.log_level)
    
    # Create and start server
    server = await create_tcp_server(args.host, args.port)
    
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