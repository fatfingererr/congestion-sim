#!/usr/bin/env python3
"""
Installation validation script for CongestionSim.

This script performs basic validation to ensure the system is properly
installed and configured.
"""

import sys
import traceback
from pathlib import Path

def test_imports():
    """Test that all required modules can be imported."""
    print("Testing imports...")
    
    try:
        import bench
        print("✓ bench package imported")
    except ImportError as e:
        print(f"✗ Failed to import bench package: {e}")
        return False
    
    try:
        from bench.models import TestConfig, Protocol, TestScenario
        print("✓ Data models imported")
    except ImportError as e:
        print(f"✗ Failed to import data models: {e}")
        return False
    
    try:
        from bench.utils import load_config, check_pcap_permissions
        print("✓ Utilities imported")
    except ImportError as e:
        print(f"✗ Failed to import utilities: {e}")
        return False
    
    try:
        from bench.orchestrator import TestOrchestrator
        print("✓ Orchestrator imported")
    except ImportError as e:
        print(f"✗ Failed to import orchestrator: {e}")
        return False
    
    return True

def test_dependencies():
    """Test that all required dependencies are available."""
    print("\nTesting dependencies...")
    
    # Test uvloop
    try:
        import uvloop
        print(f"✓ uvloop available (version: {uvloop.__version__})")
    except ImportError:
        print("✗ uvloop not available - performance will be degraded")
        return False
    
    # Test psutil
    try:
        import psutil
        print(f"✓ psutil available (version: {psutil.__version__})")
    except ImportError:
        print("✗ psutil not available - CPU monitoring will not work")
        return False
    
    # Test scapy
    try:
        import scapy
        print(f"✓ scapy available")
    except ImportError:
        print("⚠ scapy not available - packet capture will use fallback")
    
    # Test pandas
    try:
        import pandas as pd
        print(f"✓ pandas available (version: {pd.__version__})")
    except ImportError:
        print("✗ pandas not available - report generation will fail")
        return False
    
    # Test openpyxl
    try:
        import openpyxl
        print(f"✓ openpyxl available")
    except ImportError:
        print("⚠ openpyxl not available - Excel reports will not work")
    
    # Test numpy
    try:
        import numpy as np
        print(f"✓ numpy available (version: {np.__version__})")
    except ImportError:
        print("✗ numpy not available - metrics calculation will fail")
        return False
    
    return True

def test_configuration():
    """Test configuration loading."""
    print("\nTesting configuration...")
    
    config_file = Path("config.yml")
    if not config_file.exists():
        print("✗ config.yml not found")
        return False
    
    try:
        from bench.utils import load_config
        config = load_config("config.yml")
        print("✓ Configuration loaded successfully")
        
        # Validate basic config structure
        assert hasattr(config, 'duration_sec')
        assert hasattr(config, 'matrix')
        assert hasattr(config, 'kcp')
        print("✓ Configuration structure valid")
        
        return True
    except Exception as e:
        print(f"✗ Configuration loading failed: {e}")
        return False

def test_permissions():
    """Test packet capture permissions."""
    print("\nTesting permissions...")
    
    try:
        from bench.utils import check_pcap_permissions
        has_permission, msg = check_pcap_permissions()
        
        if has_permission:
            print(f"✓ Packet capture permissions: {msg}")
        else:
            print(f"⚠ Packet capture permissions: {msg}")
            print("  Run with sudo or set capabilities for packet capture")
        
        return True
    except Exception as e:
        print(f"✗ Permission check failed: {e}")
        return False

def test_basic_functionality():
    """Test basic system functionality."""
    print("\nTesting basic functionality...")
    
    try:
        # Test creating test scenario
        from bench.models import TestScenario, Protocol
        scenario = TestScenario(
            proto=Protocol.TCP,
            delay_ms=10,
            loss_rate=0.0
        )
        print("✓ Test scenario creation works")
        
        # Test metrics calculator
        from bench.metrics import MetricsCalculator
        calculator = MetricsCalculator()
        print("✓ Metrics calculator creation works")
        
        # Test utility functions
        from bench.utils import generate_test_id, format_timestamp
        test_id = generate_test_id()
        timestamp = format_timestamp()
        print("✓ Utility functions work")
        
        return True
    except Exception as e:
        print(f"✗ Basic functionality test failed: {e}")
        traceback.print_exc()
        return False

def test_network_interfaces():
    """Test network interface detection."""
    print("\nTesting network interfaces...")
    
    try:
        from bench.utils import get_available_interfaces, validate_network_interface
        
        interfaces = get_available_interfaces()
        print(f"✓ Available interfaces: {', '.join(interfaces)}")
        
        # Test loopback interface
        if validate_network_interface('lo'):
            print("✓ Loopback interface available")
        else:
            print("⚠ Loopback interface not found")
        
        return True
    except Exception as e:
        print(f"✗ Network interface test failed: {e}")
        return False

def main():
    """Main validation function."""
    print("CongestionSim Installation Validation")
    print("=" * 40)
    
    # Change to project root if script is in scripts/ directory
    script_path = Path(__file__)
    if script_path.parent.name == 'scripts':
        import os
        os.chdir(script_path.parent.parent)
        print(f"Changed to project root: {Path.cwd()}")
    
    tests = [
        ("Imports", test_imports),
        ("Dependencies", test_dependencies),
        ("Configuration", test_configuration),
        ("Permissions", test_permissions),
        ("Basic Functionality", test_basic_functionality),
        ("Network Interfaces", test_network_interfaces),
    ]
    
    results = []
    
    for test_name, test_func in tests:
        try:
            result = test_func()
            results.append((test_name, result))
        except Exception as e:
            print(f"✗ {test_name} test crashed: {e}")
            results.append((test_name, False))
    
    # Summary
    print("\n" + "=" * 40)
    print("Validation Summary:")
    
    passed = 0
    total = len(results)
    
    for test_name, result in results:
        status = "PASS" if result else "FAIL"
        icon = "✓" if result else "✗"
        print(f"  {icon} {test_name}: {status}")
        if result:
            passed += 1
    
    print(f"\nOverall: {passed}/{total} tests passed")
    
    if passed == total:
        print("\n🎉 All tests passed! CongestionSim is ready to use.")
        print("\nNext steps:")
        print("1. Review configuration: config.yml")
        print("2. Run tests: python -m pytest tests/")
        print("3. Run benchmark: python -m bench.orchestrator --config config.yml")
        return 0
    else:
        print(f"\n⚠ {total - passed} tests failed. Please check the issues above.")
        print("\nCommon solutions:")
        print("1. Install missing dependencies: pip install -r requirements.txt")
        print("2. Set up packet capture permissions: ./scripts/setup_env.sh")
        print("3. Ensure you're in the project root directory")
        return 1

if __name__ == "__main__":
    sys.exit(main())