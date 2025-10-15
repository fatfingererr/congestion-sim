# CongestionSim

**English** | [中文](https://github.com/fatfingererr/congestion-sim?tab=readme-ov-file#擁堵模擬測試)

<div align="center" style="margin:1rem 0;">
  <img src="./assets/logo.png" alt="congestion-sim logo" style="display:block; margin:0 auto;"/>
</div>

A simulation and benchmarking toolkit for evaluating transport protocols under network congestion.

- Supports latency and packet loss emulation using tc netem or Python relay
- Benchmark TCP and KCP (Normal/Fast modes) with continuous data streams
- Collect RTT metrics (P50, P99, Max, Std) under load
- Calculate protocol overhead (wire traffic vs. application payload)
- Measure average CPU utilization during tests
- Export results to CSV/Excel for analysis and comparison

### 擁堵模擬測試 

一個用於模擬網路壅塞並評估傳輸協定效能的測試工具。

- 透過 tc netem 或 Python relay 模擬延遲與丟包
- 支援 TCP 與 KCP（Normal/Fast 模式）的持續數據流測試
- 收集延遲統計指標（P50、P99、最大值、標準差）
- 計算協定層流量與應用層有效資料量的開銷比
- 測量測試過程中的平均 CPU 使用率
- 匯出 CSV/Excel 報表，便於結果分析與比較
