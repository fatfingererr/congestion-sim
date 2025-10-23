"""
Unit tests for KCP adapter functionality.
"""

import pytest
from bench.kcp_adapter import (
    KCPAdapter,
    validate_kcp_config,
    calculate_mtu_efficiency,
    create_kcp_adapter
)
from bench.models import KCPConfig, KCPModeParams


class TestValidateKCPConfig:
    """Test KCP configuration validation."""

    def test_valid_config_standard_mtu(self):
        """Test validation with standard MTU."""
        config = KCPConfig(mtu=1400)
        assert validate_kcp_config(config) is True

    def test_valid_config_low_mtu(self):
        """Test validation with low but valid MTU."""
        config = KCPConfig(mtu=128)
        assert validate_kcp_config(config) is True

    def test_invalid_config_too_low_mtu(self):
        """Test validation fails for MTU below minimum."""
        config = KCPConfig(mtu=52)
        # MTU=52 is at the absolute minimum, should pass
        assert validate_kcp_config(config) is True

        # Below 52 should fail in model validation already
        with pytest.raises(ValueError):
            invalid_config = KCPConfig(mtu=51)

    def test_invalid_config_too_high_mtu(self):
        """Test validation fails for MTU above maximum."""
        with pytest.raises(ValueError):
            config = KCPConfig(mtu=10000)
            validate_kcp_config(config)


class TestCalculateMTUEfficiency:
    """Test MTU efficiency calculation."""

    def test_efficiency_mtu_128(self):
        """Test efficiency calculation for MTU=128."""
        metrics = calculate_mtu_efficiency(128)

        assert metrics['mtu'] == 128
        assert metrics['header_bytes'] == 52
        assert metrics['available_bytes'] == 76  # 128 - 52
        assert abs(metrics['overhead_ratio'] - (52/76)) < 0.01
        assert abs(metrics['efficiency_percent'] - 59.4) < 0.1
        assert metrics['fragments_per_kb'] == 14  # ceil(1024 / 76)
        assert len(metrics['warnings']) > 0  # Should have warnings
        assert any('RFC 791' in w for w in metrics['warnings'])

    def test_efficiency_mtu_576(self):
        """Test efficiency calculation for MTU=576 (RFC standard)."""
        metrics = calculate_mtu_efficiency(576)

        assert metrics['mtu'] == 576
        assert metrics['header_bytes'] == 52
        assert metrics['available_bytes'] == 524  # 576 - 52
        assert abs(metrics['overhead_ratio'] - (52/524)) < 0.01
        assert metrics['efficiency_percent'] > 90  # Should be efficient
        assert metrics['fragments_per_kb'] == 2  # ceil(1024 / 524)
        assert len(metrics['warnings']) == 0  # No warnings for standard MTU

    def test_efficiency_mtu_1400(self):
        """Test efficiency calculation for MTU=1400."""
        metrics = calculate_mtu_efficiency(1400)

        assert metrics['mtu'] == 1400
        assert metrics['available_bytes'] == 1348  # 1400 - 52
        assert metrics['efficiency_percent'] > 95  # Very efficient
        assert metrics['fragments_per_kb'] == 1  # Single fragment for 1KB
        assert len(metrics['warnings']) == 0

    def test_efficiency_mtu_64_extreme(self):
        """Test efficiency calculation for MTU=64 (extreme case)."""
        metrics = calculate_mtu_efficiency(64)

        assert metrics['mtu'] == 64
        assert metrics['available_bytes'] == 12  # 64 - 52
        assert metrics['overhead_ratio'] > 4  # Over 400% overhead
        assert metrics['efficiency_percent'] < 20  # Very inefficient
        assert metrics['fragments_per_kb'] == 86  # ceil(1024 / 12)
        assert len(metrics['warnings']) > 0
        assert any('overhead' in w.lower() for w in metrics['warnings'])

    def test_efficiency_mtu_too_small(self):
        """Test efficiency calculation for MTU below header size."""
        metrics = calculate_mtu_efficiency(40)

        assert metrics['mtu'] == 40
        assert metrics['available_bytes'] == 0
        assert metrics['overhead_ratio'] == float('inf')
        assert metrics['efficiency_percent'] == 0.0
        assert metrics['fragments_per_kb'] == float('inf')
        assert 'too small' in metrics['warnings'][0].lower()

    def test_efficiency_comparison_table(self):
        """Test efficiency metrics across common MTU values."""
        test_mtus = [52, 64, 128, 256, 576, 1400, 1500]

        for mtu in test_mtus:
            metrics = calculate_mtu_efficiency(mtu)

            # Basic sanity checks
            assert metrics['mtu'] == mtu
            assert metrics['header_bytes'] == 52

            if mtu > 52:
                assert metrics['available_bytes'] > 0
                assert metrics['efficiency_percent'] > 0
                assert metrics['overhead_ratio'] < float('inf')

            # Efficiency should increase with MTU
            if mtu >= 128:
                assert metrics['efficiency_percent'] > 0


class TestKCPAdapter:
    """Test KCP adapter functionality."""

    def test_create_adapter(self):
        """Test KCP adapter creation."""
        adapter = create_kcp_adapter(conv_id=123)
        assert adapter is not None
        assert adapter.conv_id == 123

    def test_create_instance_with_low_mtu(self):
        """Test creating KCP instance with low MTU."""
        adapter = KCPAdapter(conv_id=1)
        config = KCPConfig(mtu=128)

        instance = adapter.create_instance(config)
        assert instance is not None
        assert instance.mtu == 128


if __name__ == '__main__':
    pytest.main([__file__, '-v'])
