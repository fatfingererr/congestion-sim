"""
Unit tests for report generation with MTU analysis.
"""

import pytest
from datetime import datetime
from bench.reports import ReportGenerator
from bench.models import (
    TestConfig, TestSuite, TestScenario, TestResult,
    Protocol, RTTStats, CPUStats, KCPConfig
)


class TestMTUAnalysisInReports:
    """Test MTU analysis integration in reports."""

    def test_mtu_analysis_section_creation(self):
        """Test MTU analysis section is created correctly."""
        generator = ReportGenerator()
        config = TestConfig(kcp=KCPConfig(mtu=128))

        analysis = generator._create_mtu_analysis_section(config)

        # Check that analysis contains key information
        assert '128 bytes' in analysis
        assert '76 bytes' in analysis  # Available data
        assert '59.' in analysis  # Efficiency percentage
        assert '14' in analysis  # Fragments per KB
        assert '警告' in analysis or 'Warning' in analysis.lower()

    def test_mtu_analysis_standard_mtu(self):
        """Test MTU analysis for standard MTU (no warnings)."""
        generator = ReportGenerator()
        config = TestConfig(kcp=KCPConfig(mtu=1400))

        analysis = generator._create_mtu_analysis_section(config)

        # Should show high efficiency
        assert '96.' in analysis or '95.' in analysis  # ~96.3% efficiency
        assert '優秀' in analysis or 'excellent' in analysis.lower()

    def test_markdown_report_includes_mtu_analysis(self):
        """Test that Markdown reports include MTU analysis."""
        generator = ReportGenerator()

        # Create test suite with low MTU
        config = TestConfig(kcp=KCPConfig(mtu=128))
        test_suite = TestSuite(
            config=config,
            suite_start_time=datetime.now(),
            suite_end_time=datetime.now()
        )

        # Add a dummy result
        scenario = TestScenario(proto=Protocol.KCP_FAST, delay_ms=10, loss_rate=0.0)
        result = TestResult(
            scenario=scenario,
            test_id="test_1",
            start_time=datetime.now(),
            end_time=datetime.now(),
            rtt_stats=RTTStats(p50_ms=20, p99_ms=40, max_ms=60, std_ms=5, sample_count=100),
            app_goodput_mbps=20.0,
            app_pps=2000,
            overhead_ratio=1.68,
            cpu_stats=CPUStats(cpu_client_percent=15, cpu_server_percent=12, cpu_avg_percent=15),
            wire_bytes_total=1680000,
            wire_bytes_tx=840000,
            wire_bytes_rx=840000,
            app_payload_bytes=1000000
        )
        test_suite.add_result(result)

        # Generate Markdown content
        content = generator._generate_markdown_content(test_suite)

        # Verify MTU analysis is included
        assert 'MTU 效能分析' in content
        assert '128 bytes' in content
        assert '76 bytes' in content


if __name__ == '__main__':
    pytest.main([__file__, '-v'])
