"""
Unit tests for data models and configuration validation.
"""

import pytest
from datetime import datetime

from bench.models import (
    TestConfig, KCPConfig, KCPModeParams, TestMatrix, TestScenario,
    TestResult, RTTStats, CPUStats, Protocol, LogLevel
)


class TestKCPModeParams:
    """Test KCP mode parameters validation."""
    
    def test_valid_params(self):
        """Test valid KCP parameters."""
        params = KCPModeParams(nodelay=1, interval=10, resend=2, nc=1)
        assert params.nodelay == 1
        assert params.interval == 10
        assert params.resend == 2
        assert params.nc == 1
    
    def test_invalid_nodelay(self):
        """Test invalid nodelay values."""
        with pytest.raises(ValueError):
            KCPModeParams(nodelay=2, interval=10, resend=0, nc=0)
    
    def test_invalid_interval(self):
        """Test invalid interval values."""
        with pytest.raises(ValueError):
            KCPModeParams(nodelay=0, interval=5, resend=0, nc=0)  # Too low
        
        with pytest.raises(ValueError):
            KCPModeParams(nodelay=0, interval=6000, resend=0, nc=0)  # Too high
    
    def test_invalid_resend(self):
        """Test invalid resend values."""
        with pytest.raises(ValueError):
            KCPModeParams(nodelay=0, interval=40, resend=15, nc=0)  # Too high


class TestKCPConfig:
    """Test KCP configuration validation."""
    
    def test_default_config(self):
        """Test default KCP configuration."""
        config = KCPConfig()
        assert config.mtu == 1400
        assert config.snd_wnd == 128
        assert config.rcv_wnd == 512
        assert config.normal.nodelay == 0
        assert config.fast.nodelay == 1
    
    def test_invalid_mtu(self):
        """Test invalid MTU values."""
        # Test absolute minimum (below protocol header size)
        with pytest.raises(ValueError):
            KCPConfig(mtu=51)  # Too low - below KCP+UDP+IP headers (52 bytes)

        with pytest.raises(ValueError):
            KCPConfig(mtu=20)  # Way too low

        # Test maximum
        with pytest.raises(ValueError):
            KCPConfig(mtu=10000)  # Too high

        with pytest.raises(ValueError):
            KCPConfig(mtu=15000)  # Way too high

    def test_mtu_below_rfc_standard_triggers_warning(self):
        """Test that MTU below 576 bytes triggers a warning but is still valid."""
        import warnings

        # Test MTU=128 (below RFC 791 standard but above absolute minimum)
        with warnings.catch_warnings(record=True) as w:
            warnings.simplefilter("always")
            config = KCPConfig(mtu=128)

            # Should issue exactly one warning
            assert len(w) == 1
            assert issubclass(w[0].category, UserWarning)

            # Warning message should mention RFC 791 and efficiency
            warning_msg = str(w[0].message)
            assert "RFC 791" in warning_msg
            assert "576" in warning_msg
            assert "76 bytes" in warning_msg  # Available data for MTU=128

            # Configuration should still be valid
            assert config.mtu == 128

    def test_mtu_at_rfc_standard_no_warning(self):
        """Test that MTU at or above 576 bytes does not trigger warning."""
        import warnings

        with warnings.catch_warnings(record=True) as w:
            warnings.simplefilter("always")

            # MTU=576 should not trigger warning
            config_576 = KCPConfig(mtu=576)
            assert len(w) == 0
            assert config_576.mtu == 576

            # MTU=1400 should not trigger warning
            config_1400 = KCPConfig(mtu=1400)
            assert len(w) == 0
            assert config_1400.mtu == 1400

    def test_mtu_boundary_values(self):
        """Test MTU boundary values comprehensively."""
        import warnings

        # Valid MTU values that should work
        valid_mtus = [52, 53, 64, 128, 256, 575, 576, 1400, 1500, 9000]

        for mtu in valid_mtus:
            with warnings.catch_warnings(record=True):
                warnings.simplefilter("always")
                config = KCPConfig(mtu=mtu)
                assert config.mtu == mtu

        # Invalid MTU values that should raise ValueError
        invalid_mtus = [0, 1, 20, 51, 9001, 10000, 65536]

        for mtu in invalid_mtus:
            with pytest.raises(ValueError):
                KCPConfig(mtu=mtu)

    def test_invalid_window_sizes(self):
        """Test invalid window sizes."""
        with pytest.raises(ValueError):
            KCPConfig(snd_wnd=0)  # Too low
        
        with pytest.raises(ValueError):
            KCPConfig(rcv_wnd=50000)  # Too high


class TestTestMatrix:
    """Test test matrix validation."""
    
    def test_valid_matrix(self):
        """Test valid test matrix."""
        matrix = TestMatrix(
            delays_ms=[10, 100],
            losses=[0.0, 0.05],
            protos=[Protocol.TCP, Protocol.KCP_NORMAL]
        )
        assert len(matrix.delays_ms) == 2
        assert len(matrix.losses) == 2
        assert len(matrix.protos) == 2
    
    def test_invalid_loss_rates(self):
        """Test invalid loss rates."""
        with pytest.raises(ValueError):
            TestMatrix(losses=[-0.1])  # Negative
        
        with pytest.raises(ValueError):
            TestMatrix(losses=[1.5])  # > 1.0


class TestTestConfig:
    """Test complete configuration validation."""
    
    def test_default_config(self):
        """Test default configuration."""
        config = TestConfig()
        assert config.duration_sec == 60
        assert config.warmup_sec == 10
        assert config.payload_bytes == 1024
        assert config.target_goodput_mbps == 20.0
    
    def test_invalid_durations(self):
        """Test invalid duration values."""
        with pytest.raises(ValueError):
            TestConfig(duration_sec=5)  # Too short
        
        with pytest.raises(ValueError):
            TestConfig(warmup_sec=2)  # Too short
    
    def test_invalid_payload_size(self):
        """Test invalid payload sizes."""
        with pytest.raises(ValueError):
            TestConfig(payload_bytes=32)  # Too small
        
        with pytest.raises(ValueError):
            TestConfig(payload_bytes=100000)  # Too large
    
    def test_invalid_ports(self):
        """Test invalid port numbers."""
        with pytest.raises(ValueError):
            TestConfig(server_port=80)  # Privileged port
        
        with pytest.raises(ValueError):
            TestConfig(relay_port=70000)  # Too high


class TestTestScenario:
    """Test test scenario model."""
    
    def test_scenario_creation(self):
        """Test scenario creation."""
        scenario = TestScenario(
            proto=Protocol.TCP,
            delay_ms=10,
            loss_rate=0.05
        )
        assert scenario.proto == Protocol.TCP
        assert scenario.delay_ms == 10
        assert scenario.loss_rate == 0.05
        assert scenario.kcp_params is None
    
    def test_scenario_id_generation(self):
        """Test scenario ID generation."""
        scenario = TestScenario(
            proto=Protocol.KCP_FAST,
            delay_ms=100,
            loss_rate=0.05
        )
        scenario_id = scenario.get_scenario_id()
        assert scenario_id == "KCP_FAST_100ms_0.050"
    
    def test_invalid_loss_rate(self):
        """Test invalid loss rate."""
        with pytest.raises(ValueError):
            TestScenario(
                proto=Protocol.TCP,
                delay_ms=10,
                loss_rate=1.5  # > 1.0
            )


class TestRTTStats:
    """Test RTT statistics model."""
    
    def test_rtt_stats_creation(self):
        """Test RTT stats creation."""
        stats = RTTStats(
            p50_ms=20.5,
            p99_ms=45.2,
            max_ms=67.8,
            std_ms=8.3,
            sample_count=1000
        )
        assert stats.p50_ms == 20.5
        assert stats.p99_ms == 45.2
        assert stats.max_ms == 67.8
        assert stats.std_ms == 8.3
        assert stats.sample_count == 1000


class TestCPUStats:
    """Test CPU statistics model."""
    
    def test_cpu_stats_creation(self):
        """Test CPU stats creation."""
        stats = CPUStats(
            cpu_client_percent=15.5,
            cpu_server_percent=12.3,
            cpu_avg_percent=15.5
        )
        assert stats.cpu_client_percent == 15.5
        assert stats.cpu_server_percent == 12.3
        assert stats.cpu_avg_percent == 15.5


class TestTestResult:
    """Test test result model."""
    
    def test_result_creation(self):
        """Test result creation."""
        scenario = TestScenario(proto=Protocol.TCP, delay_ms=10, loss_rate=0.0)
        rtt_stats = RTTStats(p50_ms=20, p99_ms=40, max_ms=60, std_ms=5, sample_count=100)
        cpu_stats = CPUStats(cpu_client_percent=15, cpu_server_percent=12, cpu_avg_percent=15)
        
        result = TestResult(
            scenario=scenario,
            test_id="test_123",
            start_time=datetime.now(),
            end_time=datetime.now(),
            rtt_stats=rtt_stats,
            app_goodput_mbps=20.0,
            app_pps=2000,
            overhead_ratio=1.05,
            cpu_stats=cpu_stats,
            wire_bytes_total=1050000,
            wire_bytes_tx=525000,
            wire_bytes_rx=525000,
            app_payload_bytes=1000000
        )
        
        assert result.scenario.proto == Protocol.TCP
        assert result.app_goodput_mbps == 20.0
        assert result.overhead_ratio == 1.05
    
    def test_invalid_overhead_ratio(self):
        """Test invalid overhead ratio."""
        scenario = TestScenario(proto=Protocol.TCP, delay_ms=10, loss_rate=0.0)
        rtt_stats = RTTStats(p50_ms=20, p99_ms=40, max_ms=60, std_ms=5, sample_count=100)
        cpu_stats = CPUStats(cpu_client_percent=15, cpu_server_percent=12, cpu_avg_percent=15)
        
        with pytest.raises(ValueError):
            TestResult(
                scenario=scenario,
                test_id="test_123",
                start_time=datetime.now(),
                end_time=datetime.now(),
                rtt_stats=rtt_stats,
                app_goodput_mbps=20.0,
                app_pps=2000,
                overhead_ratio=0.95,  # < 1.0, invalid
                cpu_stats=cpu_stats,
                wire_bytes_total=950000,
                wire_bytes_tx=475000,
                wire_bytes_rx=475000,
                app_payload_bytes=1000000
            )
    
    def test_get_notes_with_params(self):
        """Test notes generation with parameters."""
        kcp_params = KCPModeParams(nodelay=1, interval=10, resend=2, nc=1)
        scenario = TestScenario(
            proto=Protocol.KCP_FAST,
            delay_ms=100,
            loss_rate=0.05,
            kcp_params=kcp_params
        )
        rtt_stats = RTTStats(p50_ms=110, p99_ms=140, max_ms=180, std_ms=10, sample_count=100)
        cpu_stats = CPUStats(cpu_client_percent=20, cpu_server_percent=15, cpu_avg_percent=20)
        
        result = TestResult(
            scenario=scenario,
            test_id="test_456",
            start_time=datetime.now(),
            end_time=datetime.now(),
            rtt_stats=rtt_stats,
            app_goodput_mbps=18.5,
            app_pps=1850,
            overhead_ratio=1.15,
            cpu_stats=cpu_stats,
            wire_bytes_total=1150000,
            wire_bytes_tx=575000,
            wire_bytes_rx=575000,
            app_payload_bytes=1000000
        )
        
        notes = result.get_notes_with_params()
        assert "nodelay=1" in notes
        assert "interval=10" in notes
        assert "resend=2" in notes
        assert "nc=1" in notes
        assert "app_pps=1850.0" in notes
        assert "client=20.00%" in notes
        assert "server=15.00%" in notes


if __name__ == '__main__':
    pytest.main([__file__])