"""
Test Orchestrator for the congestion simulation system.

This module implements the main test orchestrator that automatically executes
the complete test matrix, coordinating all components and collecting results.
"""

import asyncio
import argparse
import logging
import time
import signal
import sys
from datetime import datetime
from typing import List, Dict, Any, Optional, Tuple
from pathlib import Path

from .models import (
    TestConfig, TestScenario, TestResult, TestSuite, Protocol,
    RTTStats, CPUStats
)
from .utils import (
    load_config, setup_logging, generate_test_id, format_timestamp,
    ensure_directory, validate_network_interface
)
from .server_tcp import create_tcp_server
from .server_kcp import create_kcp_server
from .client import create_traffic_client
from .relay import create_relay
from .capture import create_packet_capture
from .metrics import MetricsCalculator, CPUMonitor


class TestOrchestrator:
    """
    Main test orchestrator that coordinates all benchmark components.
    
    Executes the complete test matrix, managing server startup, relay configuration,
    client traffic generation, packet capture, and metrics collection.
    """
    
    def __init__(self, config: TestConfig, pcap_dir: Optional[str] = None):
        """
        Initialize test orchestrator.

        Args:
            config: Test configuration
            pcap_dir: Directory for pcap files (default: results/raw_pcaps)
        """
        self.config = config
        self.pcap_dir = pcap_dir or "results/raw_pcaps"
        self.logger = logging.getLogger("orchestrator")
        
        # Test suite for collecting results
        self.test_suite = TestSuite(
            config=config,
            suite_start_time=datetime.now()
        )
        
        # Component instances
        self._servers = {}  # protocol -> server instance
        self._relay = None
        self._client = None
        self._capture = None
        self._cpu_monitor = None
        self._metrics_calculator = MetricsCalculator()
        
        # Control variables
        self._running = False
        self._interrupted = False
        
        # Set up signal handlers
        signal.signal(signal.SIGINT, self._signal_handler)
        signal.signal(signal.SIGTERM, self._signal_handler)
    
    def _signal_handler(self, signum, frame):
        """Handle interrupt signals."""
        self.logger.info(f"Received signal {signum}")
        self._interrupted = True
        if self._running:
            asyncio.create_task(self.stop())
    
    async def run_full_test_matrix(self) -> TestSuite:
        """
        Run the complete test matrix.
        
        Returns:
            TestSuite with all results
        """
        self._running = True
        self.logger.info("Starting full test matrix execution")
        
        try:
            # Generate test scenarios
            scenarios = self._generate_test_scenarios()
            self.logger.info(f"Generated {len(scenarios)} test scenarios")
            
            # Run each scenario
            for i, scenario in enumerate(scenarios):
                if self._interrupted:
                    self.logger.info("Test execution interrupted")
                    break
                
                self.logger.info(f"Running scenario {i+1}/{len(scenarios)}: {scenario.get_scenario_id()}")
                
                try:
                    result = await self._run_single_scenario(scenario)
                    self.test_suite.add_result(result)
                    self.logger.info(f"Scenario completed: {scenario.get_scenario_id()}")
                
                except Exception as e:
                    self.logger.error(f"Scenario failed: {scenario.get_scenario_id()}: {e}")
                    # Continue with next scenario
                    continue
                
                # Brief pause between scenarios
                if not self._interrupted:
                    await asyncio.sleep(1.0)
            
            self.test_suite.suite_end_time = datetime.now()
            self.logger.info("Test matrix execution completed")
            
            return self.test_suite
        
        finally:
            self._running = False
            await self._cleanup_all()
    
    def _generate_test_scenarios(self) -> List[TestScenario]:
        """Generate all test scenarios from the test matrix."""
        scenarios = []
        
        for protocol in self.config.matrix.protos:
            for delay_ms in self.config.matrix.delays_ms:
                for loss_rate in self.config.matrix.losses:
                    # Determine KCP parameters if applicable
                    kcp_params = None
                    if protocol == Protocol.KCP_NORMAL:
                        kcp_params = self.config.kcp.normal
                    elif protocol == Protocol.KCP_FAST:
                        kcp_params = self.config.kcp.fast
                    
                    scenario = TestScenario(
                        proto=protocol,
                        delay_ms=delay_ms,
                        loss_rate=loss_rate,
                        kcp_params=kcp_params
                    )
                    scenarios.append(scenario)
        
        return scenarios
    
    async def _run_single_scenario(self, scenario: TestScenario) -> TestResult:
        """
        Run a single test scenario.
        
        Args:
            scenario: Test scenario to run
            
        Returns:
            TestResult with collected metrics
        """
        test_id = generate_test_id()
        scenario_id = scenario.get_scenario_id()
        
        self.logger.info(f"Starting scenario {scenario_id} (test_id={test_id})")
        
        start_time = datetime.now()
        
        try:
            # Step 1: Start server if not already running for this protocol
            await self._ensure_server_running(scenario.proto)
            
            # Step 2: Start relay with scenario parameters
            relay_port = self.config.relay_port
            await self._start_relay(scenario, relay_port)
            
            # Step 3: Start packet capture
            pcap_file = self._get_pcap_filename(scenario, test_id)
            await self._start_capture(scenario, pcap_file)
            
            # Step 4: Start CPU monitoring
            await self._start_cpu_monitoring()

            # Step 5: Start client traffic (before warmup)
            await self._start_client(scenario, relay_port)

            # Step 6: Warmup period (let TCP stabilize)
            self.logger.info(f"Warmup period: {self.config.warmup_sec}s")
            warmup_start = time.time()
            await asyncio.sleep(self.config.warmup_sec)
            warmup_end = time.time()

            # Step 7: Main test period
            self.logger.info(f"Main test period: {self.config.duration_sec}s")
            test_start = time.time()
            await asyncio.sleep(self.config.duration_sec)
            test_end = time.time()

            # Step 8: Cooldown period
            self.logger.info(f"Cooldown period: {self.config.cooldown_sec}s")
            await asyncio.sleep(self.config.cooldown_sec)
            cooldown_end = time.time()
            
            # Step 9: Stop components and collect metrics
            end_time = datetime.now()
            
            # Stop client
            await self._stop_client()
            
            # Stop CPU monitoring
            await self._stop_cpu_monitoring()
            
            # Stop capture
            await self._stop_capture()
            
            # Stop relay
            await self._stop_relay()
            
            # Step 10: Calculate metrics
            result = await self._calculate_scenario_result(
                scenario=scenario,
                test_id=test_id,
                start_time=start_time,
                end_time=end_time,
                warmup_end_time=warmup_end,
                cooldown_start_time=test_end,
                pcap_file=pcap_file
            )
            
            self.logger.info(f"Scenario {scenario_id} completed successfully")
            return result
        
        except Exception as e:
            self.logger.error(f"Error in scenario {scenario_id}: {e}")
            # Clean up components
            await self._cleanup_scenario_components()
            raise
    
    async def _ensure_server_running(self, protocol: Protocol) -> None:
        """Ensure server is running for the specified protocol."""
        # For KCP protocols, use a shared key since they share the same UDP port
        server_key = protocol
        if protocol in (Protocol.KCP_NORMAL, Protocol.KCP_FAST):
            # KCP protocols share the same UDP server
            server_key = 'KCP'
            # Check if any KCP server is already running
            if 'KCP' in self._servers:
                self.logger.debug(f"{protocol.value} using existing KCP server")
                return

        if server_key in self._servers:
            return  # Server already running

        self.logger.info(f"Starting {protocol.value} server")

        if protocol == Protocol.TCP:
            server = await create_tcp_server(
                host='127.0.0.1',
                port=self.config.server_port
            )
        else:  # KCP protocols
            # Create KCP server in NORMAL mode (both modes can connect to it)
            server = await create_kcp_server(
                host='127.0.0.1',
                port=self.config.server_port,
                config=self.config.kcp,
                mode='NORMAL'
            )

        self._servers[server_key] = server
        self.logger.info(f"{protocol.value} server started on port {self.config.server_port}")
    
    async def _start_relay(self, scenario: TestScenario, relay_port: int) -> None:
        """Start network relay with scenario parameters."""
        self.logger.info(
            f"Starting relay (delay={scenario.delay_ms}ms, loss={scenario.loss_rate:.3f})"
        )
        
        self._relay = await create_relay(
            client_addr=('127.0.0.1', 0),  # Client will connect to relay
            server_addr=('127.0.0.1', self.config.server_port),
            relay_port=relay_port,
            protocol=scenario.proto,
            delay_ms=scenario.delay_ms,
            loss_rate=scenario.loss_rate,
            jitter_ms=0.0  # No jitter for now
        )
    
    async def _start_capture(self, scenario: TestScenario, pcap_file: str) -> None:
        """Start packet capture."""
        self.logger.info(f"Starting packet capture on {self.config.capture.interface}")
        
        self._capture = await create_packet_capture(
            interface=self.config.capture.interface,
            filter_expression=self.config.capture.filter_expression,
            include_eth_header=self.config.capture.include_eth_header,
            pcap_file=pcap_file
        )
        
        # Set filter parameters for better packet classification
        self._capture.set_filter_params(
            client_ip='127.0.0.1',
            server_ip='127.0.0.1',
            server_port=self.config.relay_port,  # Capture relay traffic
            protocol='tcp' if scenario.proto == Protocol.TCP else 'udp'
        )
        
        await self._capture.start_capture()
    
    async def _start_cpu_monitoring(self) -> None:
        """Start CPU monitoring."""
        self.logger.info("Starting CPU monitoring")
        
        self._cpu_monitor = CPUMonitor(
            sample_interval_ms=self.config.cpu_sample_interval_ms
        )
        
        # Note: PIDs would be set when processes are started
        # For now, we'll monitor our own process
        import os
        self._cpu_monitor.set_pids(
            client_pid=os.getpid(),  # This process acts as client
            server_pid=os.getpid()   # This process acts as server
        )
        
        await self._cpu_monitor.start_monitoring()
    
    async def _start_client(self, scenario: TestScenario, relay_port: int) -> None:
        """Start traffic client."""
        self.logger.info("Starting traffic client")
        
        # Determine KCP mode
        kcp_mode = None
        if scenario.proto == Protocol.KCP_NORMAL:
            kcp_mode = 'NORMAL'
        elif scenario.proto == Protocol.KCP_FAST:
            kcp_mode = 'FAST'
        
        self._client = await create_traffic_client(
            server_addr=('127.0.0.1', relay_port),  # Connect to relay
            protocol=scenario.proto,
            config=self.config,
            kcp_mode=kcp_mode
        )
        
        await self._client.start_traffic()
    
    async def _stop_client(self) -> None:
        """Stop traffic client."""
        if self._client:
            self.logger.info("Stopping traffic client")
            await self._client.disconnect()
    
    async def _stop_cpu_monitoring(self) -> None:
        """Stop CPU monitoring."""
        if self._cpu_monitor:
            self.logger.info("Stopping CPU monitoring")
            await self._cpu_monitor.stop_monitoring()
    
    async def _stop_capture(self) -> None:
        """Stop packet capture."""
        if self._capture:
            self.logger.info("Stopping packet capture")
            await self._capture.stop_capture()
    
    async def _stop_relay(self) -> None:
        """Stop network relay."""
        if self._relay:
            self.logger.info("Stopping relay")
            try:
                await self._relay.stop()
            except Exception as e:
                self.logger.debug(f"Error stopping relay: {e}")
            finally:
                self._relay = None
    
    def _get_pcap_filename(self, scenario: TestScenario, test_id: str) -> str:
        """Generate pcap filename for scenario."""
        timestamp = format_timestamp()
        filename = f"{scenario.get_scenario_id()}_{timestamp}_{test_id[:8]}.pcap"
        return str(Path(self.pcap_dir) / filename)
    
    async def _calculate_scenario_result(
        self,
        scenario: TestScenario,
        test_id: str,
        start_time: datetime,
        end_time: datetime,
        warmup_end_time: float,
        cooldown_start_time: float,
        pcap_file: str
    ) -> TestResult:
        """Calculate final results for a scenario."""
        self.logger.info("Calculating scenario results")
        
        # Get client statistics
        client_stats = self._client.get_stats() if self._client else {}
        rtt_samples = self._client.get_rtt_samples() if self._client else []
        
        # Calculate RTT statistics
        try:
            rtt_stats = self._metrics_calculator.calculate_rtt_stats(
                rtt_samples=rtt_samples,
                warmup_end_time=warmup_end_time,
                cooldown_start_time=cooldown_start_time
            )
        except ValueError as e:
            self.logger.warning(f"RTT calculation failed: {e}")
            rtt_stats = RTTStats(p50_ms=0, p99_ms=0, max_ms=0, std_ms=0, sample_count=0)
        
        # Get capture statistics
        capture_stats = self._capture.get_stats() if self._capture else {}
        wire_bytes = self._capture.get_wire_bytes() if self._capture else {}
        
        # Calculate throughput
        duration = self.config.duration_sec
        app_payload_bytes = client_stats.get('app_payload_bytes', 0)
        app_goodput_mbps, _ = self._metrics_calculator.calculate_goodput(
            app_payload_bytes, duration
        )
        
        # Calculate PPS
        total_packets = (
            client_stats.get('data_messages_sent', 0) +
            client_stats.get('probe_packets_sent', 0)
        )
        app_pps = self._metrics_calculator.calculate_pps(total_packets, duration)
        
        # Calculate overhead ratio
        wire_bytes_total = wire_bytes.get('wire_bytes_total', app_payload_bytes)
        overhead_ratio = self._metrics_calculator.calculate_overhead_ratio(
            wire_bytes_total, app_payload_bytes
        )
        
        # Get CPU statistics
        cpu_samples = self._cpu_monitor.get_samples() if self._cpu_monitor else []
        cpu_stats = self._metrics_calculator.calculate_cpu_stats(cpu_samples)
        
        # Create result
        result = TestResult(
            scenario=scenario,
            test_id=test_id,
            start_time=start_time,
            end_time=end_time,
            rtt_stats=rtt_stats,
            app_goodput_mbps=app_goodput_mbps,
            app_pps=app_pps,
            overhead_ratio=overhead_ratio,
            cpu_stats=cpu_stats,
            wire_bytes_total=wire_bytes_total,
            wire_bytes_tx=wire_bytes.get('wire_bytes_tx', 0),
            wire_bytes_rx=wire_bytes.get('wire_bytes_rx', 0),
            app_payload_bytes=app_payload_bytes,
            pcap_file=pcap_file
        )
        
        self.logger.info(
            f"Results calculated: goodput={app_goodput_mbps:.2f}Mbps, "
            f"p50_rtt={rtt_stats.p50_ms:.2f}ms, overhead={overhead_ratio:.3f}"
        )
        
        return result
    
    async def _cleanup_scenario_components(self) -> None:
        """Clean up components after scenario."""
        # Stop client
        if self._client:
            try:
                await self._client.disconnect()
            except Exception as e:
                self.logger.debug(f"Error stopping client: {e}")
            finally:
                self._client = None

        # Stop CPU monitor
        if self._cpu_monitor:
            try:
                await self._cpu_monitor.stop_monitoring()
            except Exception as e:
                self.logger.debug(f"Error stopping CPU monitor: {e}")
            finally:
                self._cpu_monitor = None

        # Stop capture
        if self._capture:
            try:
                await self._capture.stop_capture()
            except Exception as e:
                self.logger.debug(f"Error stopping capture: {e}")
            finally:
                self._capture = None

        # Stop relay
        if self._relay:
            try:
                await self._relay.stop()
            except Exception as e:
                self.logger.debug(f"Error stopping relay: {e}")
            finally:
                self._relay = None
    
    async def _cleanup_all(self) -> None:
        """Clean up all components."""
        await self._cleanup_scenario_components()

        # Stop all servers
        for server_key, server in list(self._servers.items()):
            try:
                # Handle both Protocol enum and string keys (e.g., 'KCP')
                server_name = server_key.value if hasattr(server_key, 'value') else server_key
                self.logger.info(f"Stopping {server_name} server")
                await server.stop()
            except Exception as e:
                server_name = server_key.value if hasattr(server_key, 'value') else server_key
                self.logger.debug(f"Error stopping {server_name} server: {e}")
        self._servers.clear()
    
    async def stop(self) -> None:
        """Stop the orchestrator."""
        self.logger.info("Stopping orchestrator")
        self._running = False
        await self._cleanup_all()


async def main():
    """Main function for orchestrator."""
    parser = argparse.ArgumentParser(description='Congestion Simulation Orchestrator')
    parser.add_argument('--config', default='config.yml', help='Configuration file')
    parser.add_argument('--log-level', default='INFO', help='Logging level')
    parser.add_argument('--log-file', help='Log file path')
    
    # Filtering options
    parser.add_argument('--only-protos', nargs='+', help='Only test specified protocols')
    parser.add_argument('--only-delays', type=int, nargs='+', help='Only test specified delays')
    parser.add_argument('--only-losses', type=float, nargs='+', help='Only test specified loss rates')
    parser.add_argument('--repeat', type=int, default=1, help='Repeat each test N times')
    
    # Output options
    parser.add_argument('--out-csv', help='Output CSV file')
    parser.add_argument('--out-md', help='Output Markdown file')
    parser.add_argument('--out-excel', help='Output Excel file')
    parser.add_argument('--pcap-dir', help='Directory for pcap files (default: results/raw_pcaps)')

    args = parser.parse_args()
    
    # Set up logging
    setup_logging(args.log_level, args.log_file)
    
    try:
        # Load configuration
        config = load_config(args.config)
        
        # Apply filters if specified
        if args.only_protos:
            config.matrix.protos = [Protocol(p) for p in args.only_protos]
        if args.only_delays:
            config.matrix.delays_ms = args.only_delays
        if args.only_losses:
            config.matrix.losses = args.only_losses
        
        # Validate network interface
        if not validate_network_interface(config.capture.interface):
            logging.error(f"Network interface '{config.capture.interface}' not found")
            available = ', '.join(get_available_interfaces())
            logging.error(f"Available interfaces: {available}")
            sys.exit(1)
        
        # Ensure pcap directory exists (run-specific directory passed via --pcap-dir)
        pcap_dir = args.pcap_dir or "results/raw_pcaps"
        ensure_directory(pcap_dir)
        # Note: logs and csv directories are now created within run-specific directories


        # Create and run orchestrator
        orchestrator = TestOrchestrator(config, pcap_dir=pcap_dir)
        
        for repeat in range(args.repeat):
            if args.repeat > 1:
                logging.info(f"Starting test run {repeat + 1}/{args.repeat}")
            
            test_suite = await orchestrator.run_full_test_matrix()
            
            # Export results if output files specified
            if args.out_csv:
                await export_csv(test_suite, args.out_csv)
            if args.out_md:
                await export_markdown(test_suite, args.out_md)
            if args.out_excel:
                await export_excel(test_suite, args.out_excel)
        
        logging.info("All tests completed successfully")
    
    except KeyboardInterrupt:
        logging.info("Received interrupt signal")
    except Exception as e:
        logging.error(f"Orchestrator failed: {e}")
        sys.exit(1)


# Import report generation functions
from .reports import export_csv, export_markdown, export_excel


if __name__ == '__main__':
    asyncio.run(main())