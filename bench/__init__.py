"""
CongestionSim - TCP/KCP Network Congestion Benchmark System

A comprehensive network protocol benchmark system designed for Linux (CentOS) environments
to evaluate TCP and KCP (Normal/Fast modes) performance under various network conditions.

This system simulates different delay and packet loss scenarios, collecting key metrics
including latency, throughput, protocol overhead, and CPU usage.
"""

__version__ = "1.0.0"
__author__ = "CongestionSim Team"

import uvloop

# Force uvloop installation for Linux performance optimization
try:
    uvloop.install()
except ImportError:
    import warnings
    warnings.warn("uvloop not available - asyncio performance may be degraded")