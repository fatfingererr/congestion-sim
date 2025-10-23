"""
Report Generation module for the congestion simulation system.

This module provides functions to export test results in various formats
including CSV, Markdown, and Excel.
"""

import logging
from datetime import datetime
from pathlib import Path
from typing import List, Dict, Any

import pandas as pd

try:
    import openpyxl
    EXCEL_AVAILABLE = True
except ImportError:
    EXCEL_AVAILABLE = False
    logging.warning("openpyxl not available - Excel export will be disabled")

from .models import TestSuite, TestResult, Protocol
from .utils import ensure_directory, format_bytes, format_duration


class ReportGenerator:
    """
    Report generator for benchmark results.
    
    Generates reports in CSV, Markdown, and Excel formats with consistent
    formatting and comprehensive metrics.
    """
    
    def __init__(self):
        self.logger = logging.getLogger("reports")
    
    def generate_csv_report(self, test_suite: TestSuite, output_path: str) -> None:
        """
        Generate CSV report from test suite results.
        
        Args:
            test_suite: Test suite with results
            output_path: Output CSV file path
        """
        self.logger.info(f"Generating CSV report: {output_path}")
        
        # Ensure output directory exists
        ensure_directory(Path(output_path).parent)
        
        # Convert results to DataFrame
        df = self._create_results_dataframe(test_suite.results)
        
        # Save to CSV
        df.to_csv(output_path, index=False, encoding='utf-8')
        
        self.logger.info(f"CSV report saved: {output_path} ({len(df)} rows)")
    
    def generate_markdown_report(self, test_suite: TestSuite, output_path: str) -> None:
        """
        Generate Markdown report from test suite results.
        
        Args:
            test_suite: Test suite with results
            output_path: Output Markdown file path
        """
        self.logger.info(f"Generating Markdown report: {output_path}")
        
        # Ensure output directory exists
        ensure_directory(Path(output_path).parent)
        
        # Generate Markdown content
        content = self._generate_markdown_content(test_suite)
        
        # Write to file
        with open(output_path, 'w', encoding='utf-8') as f:
            f.write(content)
        
        self.logger.info(f"Markdown report saved: {output_path}")
    
    def generate_excel_report(self, test_suite: TestSuite, output_path: str) -> None:
        """
        Generate Excel report from test suite results.
        
        Args:
            test_suite: Test suite with results
            output_path: Output Excel file path
            
        Raises:
            ImportError: If openpyxl is not available
        """
        if not EXCEL_AVAILABLE:
            raise ImportError("openpyxl not available - cannot generate Excel reports")
        
        self.logger.info(f"Generating Excel report: {output_path}")
        
        # Ensure output directory exists
        ensure_directory(Path(output_path).parent)
        
        # Create Excel workbook with multiple sheets
        with pd.ExcelWriter(output_path, engine='openpyxl') as writer:
            # Summary sheet
            summary_df = self._create_summary_dataframe(test_suite)
            summary_df.to_excel(writer, sheet_name='Summary', index=False)
            
            # Detailed results sheet
            results_df = self._create_results_dataframe(test_suite.results)
            results_df.to_excel(writer, sheet_name='Detailed Results', index=False)
            
            # Configuration sheet
            config_df = self._create_config_dataframe(test_suite.config)
            config_df.to_excel(writer, sheet_name='Configuration', index=False)
            
            # Protocol comparison sheet
            comparison_df = self._create_protocol_comparison_dataframe(test_suite.results)
            comparison_df.to_excel(writer, sheet_name='Protocol Comparison', index=False)
        
        self.logger.info(f"Excel report saved: {output_path}")
    
    def _create_results_dataframe(self, results: List[TestResult]) -> pd.DataFrame:
        """Create DataFrame from test results."""
        data = []
        
        for result in results:
            row = {
                # Basic scenario info
                '协定': result.scenario.proto.value,
                '模擬延遲(ms)': result.scenario.delay_ms,
                '網路丟包率(%)': result.scenario.loss_rate * 100,
                
                # RTT statistics
                'P50延遲(ms)': round(result.rtt_stats.p50_ms, 2),
                'P99延遲(ms)': round(result.rtt_stats.p99_ms, 2),
                '最大延遲(ms)': round(result.rtt_stats.max_ms, 2),
                '延遲標準差(ms)': round(result.rtt_stats.std_ms, 2),
                
                # Throughput
                '應用吞吐率(Mbps)': round(result.app_goodput_mbps, 2),
                '封包率(pps)': round(result.app_pps, 1),
                
                # Protocol overhead
                '協定層帶寬開銷': round(result.overhead_ratio, 3),
                
                # CPU usage
                '平均CPU佔用率(%)': round(result.cpu_stats.cpu_avg_percent, 2),
                '客戶端CPU(%)': round(result.cpu_stats.cpu_client_percent, 2),
                '伺服器CPU(%)': round(result.cpu_stats.cpu_server_percent, 2),
                
                # Additional metrics
                'Wire層總位元組': result.wire_bytes_total,
                '應用層載荷位元組': result.app_payload_bytes,
                'RTT樣本數': result.rtt_stats.sample_count,
                
                # Test metadata
                '測試ID': result.test_id,
                '開始時間': result.start_time.strftime('%Y-%m-%d %H:%M:%S'),
                '備註': result.get_notes_with_params()
            }
            data.append(row)
        
        return pd.DataFrame(data)
    
    def _create_summary_dataframe(self, test_suite: TestSuite) -> pd.DataFrame:
        """Create summary DataFrame."""
        summary_stats = test_suite.get_summary_stats()
        
        data = [
            ['測試套件開始時間', test_suite.suite_start_time.strftime('%Y-%m-%d %H:%M:%S')],
            ['測試套件結束時間', test_suite.suite_end_time.strftime('%Y-%m-%d %H:%M:%S') if test_suite.suite_end_time else 'N/A'],
            ['總測試數量', summary_stats.get('total_tests', 0)],
            ['測試協定', ', '.join(p.value for p in summary_stats.get('protocols_tested', []))],
            ['平均吞吐率(Mbps)', round(summary_stats.get('avg_goodput_mbps', 0), 2)],
            ['平均協定開銷', round(summary_stats.get('avg_overhead_ratio', 0), 3)],
            ['平均CPU使用率(%)', round(summary_stats.get('avg_cpu_percent', 0), 2)],
        ]
        
        return pd.DataFrame(data, columns=['項目', '值'])
    
    def _create_config_dataframe(self, config) -> pd.DataFrame:
        """Create configuration DataFrame with all config parameters organized in groups."""
        data = [
            # === 測試時間參數 ===
            ['=== 測試時間參數 ===', ''],
            ['測試持續時間(秒)', config.duration_sec],
            ['預熱時間(秒)', config.warmup_sec],
            ['冷卻時間(秒)', config.cooldown_sec],
            ['', ''],  # 空行分隔

            # === 流量生成參數 ===
            ['=== 流量生成參數 ===', ''],
            ['載荷大小(位元組)', config.payload_bytes],
            ['目標吞吐率(Mbps)', config.target_goodput_mbps],
            ['RTT探針間隔(ms)', config.rtt_probe_interval_ms],
            ['', ''],

            # === 網路配置 ===
            ['=== 網路配置 ===', ''],
            ['伺服器埠', config.server_port],
            ['轉接器埠', config.relay_port],
            ['客戶端綁定埠', f'{config.client_bind_port} (0表示隨機)'],
            ['', ''],

            # === KCP 協定配置 ===
            ['=== KCP 協定配置 ===', ''],
            ['MTU (最大傳輸單元)', config.kcp.mtu],
            ['傳送窗口大小', config.kcp.snd_wnd],
            ['接收窗口大小', config.kcp.rcv_wnd],
            ['', ''],

            # === KCP Normal 模式參數 ===
            ['=== KCP Normal 模式參數 ===', ''],
            ['nodelay', config.kcp.normal.nodelay],
            ['interval (ms)', config.kcp.normal.interval],
            ['resend (快速重傳)', config.kcp.normal.resend],
            ['nc (流控開關)', config.kcp.normal.nc],
            ['', ''],

            # === KCP Fast 模式參數 ===
            ['=== KCP Fast 模式參數 ===', ''],
            ['nodelay', config.kcp.fast.nodelay],
            ['interval (ms)', config.kcp.fast.interval],
            ['resend (快速重傳)', config.kcp.fast.resend],
            ['nc (流控開關)', config.kcp.fast.nc],
            ['', ''],

            # === 封包擷取配置 ===
            ['=== 封包擷取配置 ===', ''],
            ['網路介面', config.capture.interface],
            ['包含乙太網標頭', '是' if config.capture.include_eth_header else '否'],
            ['BPF過濾表達式', config.capture.filter_expression or '(無)'],
            ['', ''],

            # === 測試矩陣 ===
            ['=== 測試矩陣 ===', ''],
            ['測試延遲(ms)', ', '.join(map(str, config.matrix.delays_ms))],
            ['測試丟包率', ', '.join(f'{l:.1%}' for l in config.matrix.losses)],
            ['測試協定', ', '.join(p.value for p in config.matrix.protos)],
            ['', ''],

            # === 系統監控 ===
            ['=== 系統監控 ===', ''],
            ['CPU取樣間隔(ms)', config.cpu_sample_interval_ms],
            ['日誌層級', config.log_level.value],
        ]

        return pd.DataFrame(data, columns=['設定項目', '值'])
    
    def _create_protocol_comparison_dataframe(self, results: List[TestResult]) -> pd.DataFrame:
        """Create protocol comparison DataFrame."""
        # Group results by protocol
        protocol_groups = {}
        for result in results:
            proto = result.scenario.proto.value
            if proto not in protocol_groups:
                protocol_groups[proto] = []
            protocol_groups[proto].append(result)
        
        # Calculate statistics for each protocol
        comparison_data = []
        for proto, proto_results in protocol_groups.items():
            if not proto_results:
                continue
            
            avg_goodput = sum(r.app_goodput_mbps for r in proto_results) / len(proto_results)
            avg_p50_rtt = sum(r.rtt_stats.p50_ms for r in proto_results) / len(proto_results)
            avg_p99_rtt = sum(r.rtt_stats.p99_ms for r in proto_results) / len(proto_results)
            avg_overhead = sum(r.overhead_ratio for r in proto_results) / len(proto_results)
            avg_cpu = sum(r.cpu_stats.cpu_avg_percent for r in proto_results) / len(proto_results)
            
            comparison_data.append({
                '協定': proto,
                '測試情境數': len(proto_results),
                '平均吞吐率(Mbps)': round(avg_goodput, 2),
                '平均P50延遲(ms)': round(avg_p50_rtt, 2),
                '平均P99延遲(ms)': round(avg_p99_rtt, 2),
                '平均協定開銷': round(avg_overhead, 3),
                '平均CPU使用率(%)': round(avg_cpu, 2)
            })
        
        return pd.DataFrame(comparison_data)

    def _create_mtu_analysis_section(self, config) -> str:
        """
        Create MTU efficiency analysis section for Markdown reports.

        Args:
            config: Test configuration

        Returns:
            Markdown formatted MTU analysis section
        """
        from .kcp_adapter import calculate_mtu_efficiency

        mtu = config.kcp.mtu
        metrics = calculate_mtu_efficiency(mtu)

        content = []
        content.append("### MTU 效能分析")
        content.append("")
        content.append("| 項目 | 值 |")
        content.append("|-----|-----|")
        content.append(f"| 設定 MTU | {metrics['mtu']} bytes |")
        content.append(f"| 協定標頭開銷 | {metrics['header_bytes']} bytes (KCP:24 + UDP:8 + IPv4:20) |")
        content.append(f"| 可用資料空間 | {metrics['available_bytes']} bytes |")
        content.append(f"| 傳輸效率 | {metrics['efficiency_percent']:.1f}% |")
        content.append(f"| 協定開銷比 | {metrics['overhead_ratio']:.2f}x ({metrics['overhead_percent']:.0f}%) |")
        content.append(f"| 1KB 資料分片數 | {metrics['fragments_per_kb']} segments |")
        content.append("")

        # Add warnings if any
        if metrics['warnings']:
            content.append("**警告**:")
            content.append("")
            for warning in metrics['warnings']:
                content.append(f"- {warning}")
            content.append("")

        # Add efficiency interpretation
        if metrics['efficiency_percent'] >= 90:
            content.append("**效率評級：優秀** - 此 MTU 設定提供高效的資料傳輸。")
        elif metrics['efficiency_percent'] >= 70:
            content.append("**效率評級：良好** - 此 MTU 設定提供可接受的效率。")
        elif metrics['efficiency_percent'] >= 50:
            content.append("**效率評級：中等** - 協定開銷較高，建議評估是否可提高 MTU。")
        else:
            content.append("**效率評級：不佳** - 協定開銷過高，嚴重影響傳輸效率。")

        content.append("")

        # Add comparison with standard MTU if non-standard
        if mtu < 576:
            standard_metrics = calculate_mtu_efficiency(576)
            content.append("**與 RFC 791 標準 MTU (576 bytes) 比較**:")
            content.append("")
            content.append("| 項目 | 當前 MTU | 標準 MTU | 差異 |")
            content.append("|-----|----------|----------|------|")
            content.append(
                f"| 可用資料空間 | {metrics['available_bytes']} B | "
                f"{standard_metrics['available_bytes']} B | "
                f"{((metrics['available_bytes'] / standard_metrics['available_bytes']) - 1) * 100:+.0f}% |"
            )
            content.append(
                f"| 傳輸效率 | {metrics['efficiency_percent']:.1f}% | "
                f"{standard_metrics['efficiency_percent']:.1f}% | "
                f"{metrics['efficiency_percent'] - standard_metrics['efficiency_percent']:+.1f}% |"
            )
            content.append(
                f"| 1KB 分片數 | {metrics['fragments_per_kb']} | "
                f"{standard_metrics['fragments_per_kb']} | "
                f"{((metrics['fragments_per_kb'] / standard_metrics['fragments_per_kb']) - 1) * 100:+.0f}% |"
            )
            content.append("")

        return "\n".join(content)

    def _generate_markdown_content(self, test_suite: TestSuite) -> str:
        """Generate Markdown report content."""
        content = []
        
        # Header
        content.append("# CongestionSim 測試報告")
        content.append("")
        content.append(f"**產生時間**: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        content.append(f"**測試開始時間**: {test_suite.suite_start_time.strftime('%Y-%m-%d %H:%M:%S')}")
        if test_suite.suite_end_time:
            duration = test_suite.suite_end_time - test_suite.suite_start_time
            content.append(f"**測試結束時間**: {test_suite.suite_end_time.strftime('%Y-%m-%d %H:%M:%S')}")
            content.append(f"**總測試時間**: {format_duration(duration.total_seconds())}")
        content.append("")
        
        # Summary
        summary_stats = test_suite.get_summary_stats()
        content.append("## 測試摘要")
        content.append("")
        content.append(f"- **總測試數量**: {summary_stats.get('total_tests', 0)}")
        content.append(f"- **測試協定**: {', '.join(p.value for p in summary_stats.get('protocols_tested', []))}")
        content.append(f"- **平均吞吐率**: {summary_stats.get('avg_goodput_mbps', 0):.2f} Mbps")
        content.append(f"- **平均協定開銷**: {summary_stats.get('avg_overhead_ratio', 0):.3f}")
        content.append(f"- **平均CPU使用率**: {summary_stats.get('avg_cpu_percent', 0):.2f}%")
        content.append("")
        
        # Test configuration
        config = test_suite.config
        content.append("## 測試設定")
        content.append("")

        # 測試時間與流量參數
        content.append("### 測試時間與流量參數")
        content.append("")
        content.append("| 設定項目 | 值 |")
        content.append("|---------|-----|")
        content.append(f"| 測試持續時間 | {config.duration_sec} 秒 |")
        content.append(f"| 預熱時間 | {config.warmup_sec} 秒 |")
        content.append(f"| 冷卻時間 | {config.cooldown_sec} 秒 |")
        content.append(f"| 載荷大小 | {format_bytes(config.payload_bytes)} |")
        content.append(f"| 目標吞吐率 | {config.target_goodput_mbps} Mbps |")
        content.append(f"| RTT探針間隔 | {config.rtt_probe_interval_ms} ms |")
        content.append("")

        # 網路配置
        content.append("### 網路配置")
        content.append("")
        content.append("| 設定項目 | 值 |")
        content.append("|---------|-----|")
        content.append(f"| 伺服器埠 | {config.server_port} |")
        content.append(f"| 轉接器埠 | {config.relay_port} |")
        content.append(f"| 客戶端綁定埠 | {config.client_bind_port} (0表示隨機) |")
        content.append(f"| 擷取網路介面 | {config.capture.interface} |")
        content.append(f"| 包含乙太網標頭 | {'是' if config.capture.include_eth_header else '否'} |")
        content.append("")

        # KCP 協定配置
        content.append("### KCP 協定配置")
        content.append("")
        content.append("| 設定項目 | 值 |")
        content.append("|---------|-----|")
        content.append(f"| MTU | {config.kcp.mtu} |")
        content.append(f"| 傳送窗口 | {config.kcp.snd_wnd} |")
        content.append(f"| 接收窗口 | {config.kcp.rcv_wnd} |")
        content.append(f"| Normal模式 | nodelay={config.kcp.normal.nodelay}, interval={config.kcp.normal.interval}, resend={config.kcp.normal.resend}, nc={config.kcp.normal.nc} |")
        content.append(f"| Fast模式 | nodelay={config.kcp.fast.nodelay}, interval={config.kcp.fast.interval}, resend={config.kcp.fast.resend}, nc={config.kcp.fast.nc} |")
        content.append("")

        # MTU 效能分析
        mtu_analysis = self._create_mtu_analysis_section(config)
        content.append(mtu_analysis)

        # 測試矩陣
        content.append("### 測試矩陣")
        content.append("")
        content.append("| 設定項目 | 值 |")
        content.append("|---------|-----|")
        content.append(f"| 測試延遲 | {', '.join(map(str, config.matrix.delays_ms))} ms |")
        content.append(f"| 測試丟包率 | {', '.join(f'{l:.1%}' for l in config.matrix.losses)} |")
        content.append(f"| 測試協定 | {', '.join(p.value for p in config.matrix.protos)} |")
        content.append("")

        # 系統監控
        content.append("### 系統監控")
        content.append("")
        content.append("| 設定項目 | 值 |")
        content.append("|---------|-----|")
        content.append(f"| CPU取樣間隔 | {config.cpu_sample_interval_ms} ms |")
        content.append(f"| 日誌層級 | {config.log_level.value} |")
        content.append("")
        
        # Detailed results table
        content.append("## 詳細測試結果")
        content.append("")
        
        if test_suite.results:
            # Create results table
            content.append("| 協定 | 延遲(ms) | 丟包率(%) | P50延遲(ms) | P99延遲(ms) | 吞吐率(Mbps) | 協定開銷 | CPU(%) |")
            content.append("|------|----------|-----------|-------------|-------------|-------------|----------|--------|")
            
            for result in test_suite.results:
                content.append(
                    f"| {result.scenario.proto.value} "
                    f"| {result.scenario.delay_ms} "
                    f"| {result.scenario.loss_rate*100:.1f} "
                    f"| {result.rtt_stats.p50_ms:.2f} "
                    f"| {result.rtt_stats.p99_ms:.2f} "
                    f"| {result.app_goodput_mbps:.2f} "
                    f"| {result.overhead_ratio:.3f} "
                    f"| {result.cpu_stats.cpu_avg_percent:.2f} |"
                )
        else:
            content.append("*無測試結果*")
        
        content.append("")
        
        # Protocol comparison
        if test_suite.results:
            content.append("## 協定比較")
            content.append("")
            
            # Group by protocol
            protocol_groups = {}
            for result in test_suite.results:
                proto = result.scenario.proto.value
                if proto not in protocol_groups:
                    protocol_groups[proto] = []
                protocol_groups[proto].append(result)
            
            content.append("| 協定 | 平均吞吐率(Mbps) | 平均P50延遲(ms) | 平均P99延遲(ms) | 平均協定開銷 |")
            content.append("|------|------------------|-----------------|-----------------|-------------|")
            
            for proto, proto_results in protocol_groups.items():
                avg_goodput = sum(r.app_goodput_mbps for r in proto_results) / len(proto_results)
                avg_p50 = sum(r.rtt_stats.p50_ms for r in proto_results) / len(proto_results)
                avg_p99 = sum(r.rtt_stats.p99_ms for r in proto_results) / len(proto_results)
                avg_overhead = sum(r.overhead_ratio for r in proto_results) / len(proto_results)
                
                content.append(
                    f"| {proto} "
                    f"| {avg_goodput:.2f} "
                    f"| {avg_p50:.2f} "
                    f"| {avg_p99:.2f} "
                    f"| {avg_overhead:.3f} |"
                )
            
            content.append("")
        
        # Footer
        content.append("---")
        content.append("*此報告由 CongestionSim 自動產生*")
        
        return "\n".join(content)


# Convenience functions for backward compatibility with orchestrator
async def export_csv(test_suite: TestSuite, filename: str) -> None:
    """Export test suite results to CSV."""
    generator = ReportGenerator()
    generator.generate_csv_report(test_suite, filename)


async def export_markdown(test_suite: TestSuite, filename: str) -> None:
    """Export test suite results to Markdown."""
    generator = ReportGenerator()
    generator.generate_markdown_report(test_suite, filename)


async def export_excel(test_suite: TestSuite, filename: str) -> None:
    """Export test suite results to Excel."""
    generator = ReportGenerator()
    generator.generate_excel_report(test_suite, filename)


def main():
    """Main function for testing report generation."""
    from .models import TestConfig, TestScenario, TestResult, Protocol, RTTStats, CPUStats
    from datetime import datetime
    
    # Create test data
    config = TestConfig()
    test_suite = TestSuite(
        config=config,
        suite_start_time=datetime.now()
    )
    
    # Add some dummy results
    for proto in [Protocol.TCP, Protocol.KCP_NORMAL, Protocol.KCP_FAST]:
        for delay in [10, 100]:
            for loss in [0.0, 0.05]:
                scenario = TestScenario(proto=proto, delay_ms=delay, loss_rate=loss)
                result = TestResult(
                    scenario=scenario,
                    test_id=f"test_{proto.value}_{delay}_{loss}",
                    start_time=datetime.now(),
                    end_time=datetime.now(),
                    rtt_stats=RTTStats(p50_ms=delay*2+10, p99_ms=delay*2+20, max_ms=delay*2+50, std_ms=5, sample_count=100),
                    app_goodput_mbps=20.0 * (1 - loss),
                    app_pps=2000,
                    overhead_ratio=1.1 + loss,
                    cpu_stats=CPUStats(cpu_client_percent=15, cpu_server_percent=12, cpu_avg_percent=15),
                    wire_bytes_total=1100000,
                    wire_bytes_tx=550000,
                    wire_bytes_rx=550000,
                    app_payload_bytes=1000000,
                )
                test_suite.add_result(result)
    
    test_suite.suite_end_time = datetime.now()
    
    # Generate reports
    generator = ReportGenerator()
    
    try:
        generator.generate_csv_report(test_suite, "test_report.csv")
        print("CSV report generated: test_report.csv")
    except Exception as e:
        print(f"CSV generation failed: {e}")
    
    try:
        generator.generate_markdown_report(test_suite, "test_report.md")
        print("Markdown report generated: test_report.md")
    except Exception as e:
        print(f"Markdown generation failed: {e}")
    
    try:
        generator.generate_excel_report(test_suite, "test_report.xlsx")
        print("Excel report generated: test_report.xlsx")
    except Exception as e:
        print(f"Excel generation failed: {e}")


if __name__ == '__main__':
    main()