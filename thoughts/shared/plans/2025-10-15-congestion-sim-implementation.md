# TCP/KCP 網路壅塞基準測試系統實施計劃

**建立日期**: 2025-10-15
**最後更新**: 2025-10-15 (移除 Windows 支援，專注於 Linux/CentOS)
**專案**: CongestionSim
**規格來源**: docs/2025-10-15-first-spec.md
**目標平台**: Linux (主要為 CentOS)

---

## 🔄 更新摘要（2025-10-15）

本計劃已更新為 **Linux/CentOS 專用版本**，移除所有 Windows 相關考量：

### 主要變更
1. ✅ **平台專注**：只支援 Linux (主要為 CentOS 7/8/Stream)
2. ✅ **效能優化**：強制使用 uvloop，無需考慮跨平台
3. ✅ **工具選擇**：優先使用 Linux 原生工具（scapy + libpcap）
4. ✅ **權限處理**：簡化為 Linux capabilities 或 sudo 方案
5. ✅ **環境設定**：針對 CentOS 優化安裝與設定流程

### 移除內容
- ❌ Windows Npcap 支援
- ❌ pyshark 作為主要 pcap 工具
- ❌ 跨平台相容性考量
- ❌ Windows 特定的權限處理

### 新增內容
- ✅ CentOS 特定設定指引（SELinux、firewalld）
- ✅ Linux 效能調校建議（socket buffer、CPU affinity）
- ✅ setcap 詳細設定步驟
- ✅ loopback 單機測試模式

---

## 📋 專案概述

建立一個全面的網路協定基準測試系統，用於評估 TCP 和 KCP（Normal/Fast 模式）在不同網路條件下的效能表現。系統將模擬各種延遲與丟包情境，收集延遲、吞吐量、協定開銷與 CPU 使用率等關鍵指標。

**本系統專為 Linux (CentOS) 環境設計與優化。**

### 測試矩陣
- **協定**: TCP, KCP(Normal), KCP(Fast) - 3 種
- **模擬延遲**（單向）: 10ms, 100ms - 2 種
- **網路丟包率**（單向）: 0%, 5% - 2 種
- **總計**: 3 × 2 × 2 = 12 組測試情境

### 核心指標
1. **延遲統計**: P50、P99、最大值、標準差（RTT）
2. **應用層吞吐率**: Mbps 與 pps
3. **協定層帶寬開銷**: wire_bytes / app_payload_bytes
4. **平均 CPU 佔用率**: 取客戶端與伺服器較高者

---

## 🏗️ 系統架構

### 四大核心模組

```
┌─────────────────────────────────────────────────────────────┐
│                      Orchestrator                            │
│              (測試編排器與結果彙整)                           │
└─────────────────────────────────────────────────────────────┘
                            │
          ┌─────────────────┼─────────────────┐
          ▼                 ▼                 ▼
    ┌──────────┐      ┌──────────┐     ┌──────────┐
    │  Server  │◄────►│  Relay   │◄───►│  Client  │
    │(TCP/KCP) │      │ (NetEm)  │     │(流量產生)│
    └──────────┘      └──────────┘     └──────────┘
                           │
                           ▼
                    ┌──────────────┐
                    │Packet Capture│
                    │   (pcap)     │
                    └──────────────┘
```

1. **Echo Server** (TCP/KCP)
   - 回應資料流與 RTT 探針
   - 支援 KCP Normal/Fast 模式參數設定

2. **Traffic Client**
   - 資料流：固定大小訊息，固定速率持續傳送
   - RTT 探針流：定期發送帶時間戳的探針

3. **NetEm Relay**
   - Python 實作的應用層代理
   - 實施單向延遲、丟包、抖動

4. **Orchestrator**
   - 測試編排與進程管理
   - 指標收集與報表產生

---

## 📂 專案結構

```
congestion-sim/
├── README.md
├── config.yml                    # 測試設定檔
├── requirements.txt              # Python 依賴套件
├── bench/
│   ├── __init__.py
│   ├── orchestrator.py          # 測試編排器（主程式）
│   ├── relay.py                 # NetEm Relay（延遲/丟包/抖動）
│   ├── server_tcp.py            # TCP Echo Server
│   ├── server_kcp.py            # KCP Echo Server
│   ├── client.py                # Traffic Client（資料流 + RTT 探針）
│   ├── kcp_adapter.py           # KCP 參數設定封裝（Normal/Fast）
│   ├── capture.py               # pcap 控制與 bytes 統計
│   ├── metrics.py               # RTT 統計、吞吐、CPU、開銷比計算
│   ├── models.py                # Pydantic 設定/資料模型
│   └── utils.py                 # 通用工具函式
├── results/
│   ├── raw_pcaps/               # 每輪測試 pcap
│   ├── logs/                    # KCP/TCP runtime 日誌
│   ├── csv/                     # CSV 結果檔
│   └── report.md                # Markdown 報表
├── scripts/
│   ├── run_all.sh               # 執行完整測試矩陣
│   └── setup_env.sh             # 環境設定腳本
├── tests/                       # 單元測試
│   ├── test_relay.py
│   ├── test_client.py
│   └── test_metrics.py
└── docs/
    └── 2025-10-15-first-spec.md
```

---

## 🚀 實施階段

### ✅ 檢查點說明
- [ ] 待完成
- [→] 進行中
- [✓] 已完成

---

## 階段 1: 專案基礎建設

**目標**: 建立專案骨架、依賴管理、設定檔架構

### 1.1 建立專案目錄結構
- [ ] 建立 `bench/` 目錄與所有子模組檔案
- [ ] 建立 `results/` 與其子目錄（raw_pcaps, logs, csv）
- [ ] 建立 `tests/` 目錄
- [ ] 在 `bench/` 中建立 `__init__.py`

**檔案路徑**:
- `bench/__init__.py`
- `bench/orchestrator.py`
- `bench/relay.py`
- `bench/server_tcp.py`
- `bench/server_kcp.py`
- `bench/client.py`
- `bench/kcp_adapter.py`
- `bench/capture.py`
- `bench/metrics.py`
- `bench/models.py`
- `bench/utils.py`

### 1.2 依賴管理
- [ ] 建立 `requirements.txt` 包含以下套件：
  ```
  uvloop           # Linux asyncio 加速（必需，非可選）
  psutil           # CPU 量測
  scapy            # pcap 擷取與解析（Linux 優先選擇）
  pydantic>=2.0    # 設定驗證
  pandas           # 結果彙整
  openpyxl         # Excel 輸出
  pyyaml           # YAML 設定檔解析
  numpy            # 統計計算
  ```
- [ ] 研究 KCP Python 綁定套件（`kcp` 或 `ikcp`）的可用性
- [ ] 若 KCP 套件不可用，規劃備援方案（C 擴充或 Go/C++ sidecar）
- [ ] 確認 CentOS 上 libpcap 開發套件安裝：`yum install libpcap-devel`

### 1.3 設定檔架構（config.yml）
- [ ] 使用 Pydantic 定義設定模型在 `bench/models.py`
- [ ] 建立範例 `config.yml` 包含：
  - 測試時長參數（duration_sec, warmup_sec, cooldown_sec）
  - 資料流參數（payload_bytes, target_goodput_mbps）
  - RTT 探針參數（rtt_probe_interval_ms）
  - KCP 參數（mtu, snd_wnd, rcv_wnd, normal/fast 模式）
  - 測試矩陣（delays_ms, losses, protos）
  - 擷取參數（include_eth_header）
  - CPU 取樣間隔（cpu_sample_interval_ms）

**成功標準**:
- ✓ 目錄結構完整
- ✓ `requirements.txt` 可成功安裝所有套件
- ✓ `config.yml` 可被 Pydantic 模型正確解析驗證

---

## 階段 2: 資料模型與工具函式

**目標**: 定義核心資料結構、通用工具函式

### 2.1 Pydantic 模型定義（bench/models.py）
- [ ] `TestConfig`: 完整測試設定
  - `duration_sec`, `warmup_sec`, `cooldown_sec`
  - `payload_bytes`, `target_goodput_mbps`
  - `rtt_probe_interval_ms`
  - `capture`: CaptureConfig
  - `kcp`: KCPConfig
  - `matrix`: TestMatrix
  - `cpu_sample_interval_ms`
  - `log_level`

- [ ] `KCPConfig`: KCP 參數設定
  - `mtu`, `snd_wnd`, `rcv_wnd`
  - `normal`: KCPModeParams
  - `fast`: KCPModeParams

- [ ] `KCPModeParams`: 單一 KCP 模式參數
  - `nodelay`, `interval`, `resend`, `nc`

- [ ] `TestMatrix`: 測試矩陣
  - `delays_ms`: List[int]
  - `losses`: List[float]
  - `protos`: List[str]

- [ ] `TestScenario`: 單一測試情境
  - `proto`, `delay_ms`, `loss_rate`
  - `kcp_params`: Optional[KCPModeParams]

- [ ] `TestResult`: 測試結果
  - 延遲統計: `p50_ms`, `p99_ms`, `max_ms`, `std_ms`
  - 吞吐: `app_goodput_mbps`, `app_pps`
  - 開銷: `overhead_ratio`
  - CPU: `cpu_avg_percent`, `cpu_client_percent`, `cpu_server_percent`
  - 原始資料: `wire_bytes_total`, `app_payload_bytes`
  - 備註: `notes`

### 2.2 工具函式（bench/utils.py）
- [ ] `load_config(path: str) -> TestConfig`: 載入並驗證 YAML 設定
- [ ] `setup_logging(level: str)`: 設定 logging
- [ ] `ensure_directory(path: str)`: 確保目錄存在
- [ ] `generate_test_id() -> str`: 產生唯一測試 ID（時間戳 + UUID）
- [ ] `format_timestamp() -> str`: 格式化時間戳用於檔名

**成功標準**:
- ✓ 所有模型可正確驗證有效/無效的設定
- ✓ `load_config()` 可載入 `config.yml`
- ✓ 工具函式有對應的單元測試

---

## 階段 3: NetEm Relay（網路模擬層）

**目標**: 實作應用層代理，模擬延遲、丟包、抖動

### 3.1 Relay 核心邏輯（bench/relay.py）
- [ ] 使用 `asyncio` 實作雙向 UDP/TCP 代理
- [ ] 支援參數：
  - `client_addr`, `server_addr`
  - `delay_ms`（單向延遲）
  - `loss_rate`（單向丟包率，0.0-1.0）
  - `jitter_ms`（可選，預設 0）

- [ ] 實作延遲邏輯：
  - 使用 `asyncio.sleep(delay_ms / 1000)` 模擬延遲
  - 若有 `jitter_ms`，加上隨機抖動 `random.uniform(-jitter_ms, jitter_ms)`

- [ ] 實作丟包邏輯：
  - `if random.random() < loss_rate: drop_packet()`

- [ ] 實作雙向轉發：
  - `client → server` 方向：apply delay + loss
  - `server → client` 方向：apply delay + loss

### 3.2 TCP 與 UDP 支援
- [ ] TCP Relay: 使用 `asyncio.StreamReader/StreamWriter`
- [ ] UDP Relay: 使用 `asyncio.DatagramProtocol`
- [ ] 統一介面: `async def start_relay(proto, ...)`

### 3.3 Relay 控制介面
- [ ] `async def start()`：啟動 relay
- [ ] `async def stop()`：停止 relay
- [ ] `get_stats() -> dict`：回傳轉發統計（bytes, packets）

**成功標準**:
- ✓ TCP Relay 可正確轉發封包並施加延遲
- ✓ UDP Relay 可正確轉發封包並施加丟包
- ✓ 單元測試驗證延遲與丟包行為

---

## 階段 4: Echo Server（TCP & KCP）

**目標**: 實作 TCP 與 KCP Echo Server，回應所有收到的資料

### 4.1 TCP Echo Server（bench/server_tcp.py）
- [ ] 使用 `asyncio.start_server()` 建立 TCP 伺服器
- [ ] 實作 echo 邏輯：收到資料後原封不動回傳
- [ ] 支援多客戶端並行連線
- [ ] 記錄連線狀態與統計資訊

### 4.2 KCP Echo Server（bench/server_kcp.py）
- [ ] 整合 KCP Python 綁定（或備援方案）
- [ ] 實作 KCP 參數設定：
  - `ikcp_nodelay(nodelay, interval, resend, nc)`
  - `ikcp_wndsize(snd_wnd, rcv_wnd)`
  - `ikcp_setmtu(mtu)`

- [ ] 實作 echo 邏輯：透過 KCP 回傳所有收到的資料
- [ ] 處理 KCP update 迴圈（定期呼叫 `ikcp_update()`）

### 4.3 KCP Adapter（bench/kcp_adapter.py）
- [ ] 封裝 KCP 參數設定邏輯
- [ ] `setup_kcp_normal(kcp_instance, config)`: 設定 Normal 模式
- [ ] `setup_kcp_fast(kcp_instance, config)`: 設定 Fast 模式
- [ ] `get_kcp_params(mode) -> dict`: 取得目前 KCP 參數（用於報表）

### 4.4 Server 控制介面
- [ ] `async def start_server(proto, port, kcp_config=None)`
- [ ] `async def stop_server()`
- [ ] `get_stats() -> dict`: 回傳伺服器統計（連線數、bytes）

**成功標準**:
- ✓ TCP Server 可正確 echo 資料
- ✓ KCP Server 可使用 Normal/Fast 參數並正確 echo
- ✓ 可獨立啟動測試 server 並驗證功能

---

## 階段 5: Traffic Client（流量產生與 RTT 探針）

**目標**: 實作客戶端，同時發送資料流與 RTT 探針

### 5.1 資料流產生（bench/client.py）
- [ ] 使用 token bucket 或 rate limiter 控制流量速率
- [ ] 實作固定大小 payload 傳送（依 `payload_bytes` 設定）
- [ ] 達成目標吞吐量（`target_goodput_mbps`）
- [ ] 記錄成功回應的 bytes 數（`total_app_payload_bytes`）

### 5.2 RTT 探針流
- [ ] 定期發送帶 sequence number 與 timestamp 的探針
- [ ] 間隔：`rtt_probe_interval_ms`
- [ ] 接收 echo 後計算 RTT：`RTT = current_time - probe_timestamp`
- [ ] 儲存所有 RTT 樣本至 list

### 5.3 並行任務架構
```python
async def run_client():
    await asyncio.gather(
        send_data_stream(),
        send_rtt_probes(),
        recv_loop()
    )
```

- [ ] `send_data_stream()`: 持續發送資料 payload
- [ ] `send_rtt_probes()`: 定期發送 RTT 探針
- [ ] `recv_loop()`: 接收所有回應，累加 bytes，計算 RTT

### 5.4 TCP 與 KCP Client 實作
- [ ] TCP Client: 使用 `asyncio.open_connection()`
- [ ] KCP Client: 使用 KCP 綁定與 UDP socket

### 5.5 Client 控制介面
- [ ] `async def start_client(proto, server_addr, config)`
- [ ] `async def stop_client()`
- [ ] `get_metrics() -> dict`: 回傳 RTT samples, app_payload_bytes, pps

**成功標準**:
- ✓ 資料流可達到目標吞吐量
- ✓ RTT 探針可正確記錄延遲樣本
- ✓ TCP 與 KCP 客戶端都能正常運作

---

## 階段 6: 封包擷取與協定層統計

**目標**: 使用 pcap 擷取封包，計算協定層 wire bytes

### 6.1 封包擷取（bench/capture.py）
- [ ] 使用 `scapy.sniff()` 或 `pyshark` 擷取封包
- [ ] 過濾條件：特定 IP、port、protocol
- [ ] 支援即時擷取或寫入 pcap 檔案

### 6.2 Bytes 統計
- [ ] 計算 IP 層總流量：
  - `wire_bytes = IP_header + L4_header + payload`
  - 可選是否包含乙太層頭（依 `include_eth_header`）

- [ ] 分別統計 Tx/Rx 方向：
  - `wire_bytes_tx`: client → server
  - `wire_bytes_rx`: server → client
  - `wire_bytes_total`: Tx + Rx

### 6.3 Capture 控制介面
- [ ] `async def start_capture(interface, filter, pcap_file)`
- [ ] `async def stop_capture()`
- [ ] `get_wire_bytes() -> dict`: 回傳 wire_bytes_tx, wire_bytes_rx, wire_bytes_total

### 6.4 權限處理（Linux 專用）
- [ ] 主要方案：使用 `scapy` 的 `sniff()` 搭配適當權限
- [ ] 權限設定選項：
  - 選項 1: 使用 `sudo` 執行（開發/測試環境）
  - 選項 2: 設定 CAP_NET_RAW capability：`sudo setcap cap_net_raw+ep $(which python3)`
  - 選項 3: 將使用者加入 `wireshark` 群組（需安裝 wireshark）
- [ ] 備援方案：使用 `tcpdump` 寫入 pcap，事後用 scapy 解析
- [ ] 提供清晰的權限不足錯誤提示與設定指引

**成功標準**:
- ✓ 可在 relay 與 client/server 之間擷取封包
- ✓ wire_bytes 統計準確
- ✓ 擷取的 pcap 可用 Wireshark 開啟驗證

---

## 階段 7: 指標計算與統計

**目標**: 實作所有指標的計算邏輯

### 7.1 RTT 統計（bench/metrics.py）
- [ ] 過濾 warmup 與 cooldown 期間的樣本
- [ ] 計算百分位數：
  - `p50_ms = numpy.percentile(rtt_samples, 50)`
  - `p99_ms = numpy.percentile(rtt_samples, 99)`
  - `max_ms = max(rtt_samples)`
  - `std_ms = numpy.std(rtt_samples)`

### 7.2 吞吐量計算
- [ ] 應用層吞吐率（Mbps）：
  ```python
  app_goodput_mbps = (app_payload_bytes * 8) / (duration_sec * 1e6)
  ```
- [ ] 封包率（pps）：
  ```python
  app_pps = packet_count / duration_sec
  ```

### 7.3 協定層開銷比
- [ ] 計算開銷比：
  ```python
  overhead_ratio = wire_bytes_total / app_payload_bytes
  ```
- [ ] 驗證 `overhead_ratio >= 1.0`（守恆檢查）

### 7.4 CPU 使用率
- [ ] 使用 `psutil.Process(pid).cpu_percent(interval=...)`
- [ ] 週期性取樣（依 `cpu_sample_interval_ms`）
- [ ] 計算測試期間平均值：
  - `cpu_avg_client`
  - `cpu_avg_server`
  - `cpu_avg = max(cpu_avg_client, cpu_avg_server)`

### 7.5 指標彙整函式
- [ ] `calculate_rtt_stats(samples, warmup_end, cooldown_start) -> RTTStats`
- [ ] `calculate_goodput(app_bytes, duration_sec) -> float`
- [ ] `calculate_overhead(wire_bytes, app_bytes) -> float`
- [ ] `calculate_cpu_avg(cpu_samples) -> CPUStats`

**成功標準**:
- ✓ 所有指標計算準確
- ✓ 單元測試涵蓋各種邊界情況
- ✓ 守恆檢查可偵測錯誤

---

## 階段 8: Orchestrator（測試編排器）

**目標**: 實作測試編排邏輯，自動執行完整測試矩陣

### 8.1 測試流程編排（bench/orchestrator.py）
```python
for proto in protos:
    start_server(proto, kcp_params)
    for delay in delays_ms:
        for loss in losses:
            # 建立測試情境
            scenario = TestScenario(proto, delay, loss)

            # 啟動元件
            start_relay(delay, loss)
            start_capture()
            await asyncio.sleep(warmup_sec)

            # 執行測試
            start_client(proto, config)
            await asyncio.sleep(duration_sec)

            # 收集指標
            stop_client()
            stop_capture()

            # 計算結果
            result = collect_and_compute_metrics()
            results.append(result)

            # 清理
            stop_relay()
    stop_server()
```

### 8.2 進程管理
- [ ] 使用 `asyncio.create_subprocess_exec()` 啟動 server/client/relay
- [ ] 或使用 `multiprocessing` 在同進程內執行
- [ ] 追蹤所有子進程 PID（用於 CPU 監控）
- [ ] 確保所有進程正確關閉（graceful shutdown）

### 8.3 指標收集
- [ ] 從 client 取得：RTT samples, app_payload_bytes, pps
- [ ] 從 capture 取得：wire_bytes_total, wire_bytes_tx, wire_bytes_rx
- [ ] 從 CPU monitor 取得：cpu_avg_client, cpu_avg_server
- [ ] 若為 KCP，取得：實際 KCP 參數

### 8.4 結果儲存
- [ ] 每輪測試儲存：
  - JSON log 至 `results/logs/{test_id}.json`
  - pcap 至 `results/raw_pcaps/{proto}_{delay}ms_{loss}_{timestamp}.pcap`
- [ ] 所有結果彙整至記憶體 list

### 8.5 CLI 介面
- [ ] `python -m bench.orchestrator --config config.yml --out results/csv/summary.csv`
- [ ] 支援過濾參數：
  - `--only-protos KCP_FAST`
  - `--only-delays 100`
  - `--only-losses 0.05`
- [ ] 支援重複測試：`--repeat 3`

**成功標準**:
- ✓ 可一鍵執行完整 12 組測試
- ✓ 所有進程正確啟動與關閉
- ✓ 測試失敗時有適當錯誤處理
- ✓ 可中斷測試並清理資源

---

## 階段 9: 報表產生

**目標**: 將測試結果輸出為 CSV、Markdown、Excel 格式

### 9.1 CSV 輸出
- [ ] 使用 `pandas.DataFrame` 彙整所有結果
- [ ] CSV 欄位（對應規格要求）：
  ```
  協定,模擬延遲(ms),網路丟包率(%),
  P50延遲(ms),P99延遲(ms),最大延遲(ms),延遲標準差(ms),
  應用吞吐率(Mbps),協定層帶寬開銷,平均CPU佔用率(%),
  備註(KCP參數/pps/觀測說明)
  ```

- [ ] 備註欄內容：
  - KCP 參數：`nodelay={}, interval={}, resend={}, nc={}, mtu={}, snd_wnd={}, rcv_wnd={}`
  - pps：`app_pps={}`
  - CPU 詳細：`client={:.2f}%, server={:.2f}%`

### 9.2 Markdown 報表
- [ ] 產生 `results/report.md` 包含：
  - 測試摘要（日期、設定、測試次數）
  - 完整測試矩陣表格
  - 每組情境的詳細資訊
  - 關鍵發現與觀察

### 9.3 Excel 輸出
- [ ] 使用 `openpyxl` 產生 Excel 檔案
- [ ] 包含多個工作表：
  - Summary：摘要表格
  - Details：詳細指標
  - Charts：自動產生圖表（可選）

### 9.4 報表函式
- [ ] `export_csv(results: List[TestResult], path: str)`
- [ ] `export_markdown(results: List[TestResult], path: str)`
- [ ] `export_excel(results: List[TestResult], path: str)`

**成功標準**:
- ✓ CSV 格式符合規格要求
- ✓ Markdown 報表可讀性高
- ✓ Excel 可直接用於分析

---

## 階段 10: 日誌與可追溯性

**目標**: 完善日誌系統，確保測試結果可追溯

### 10.1 JSON 日誌格式
每輪測試一個 JSON 檔案 `results/logs/{test_id}.json`：
```json
{
  "test_id": "20251015_143022_abc123",
  "start_time": "2025-10-15T14:30:22Z",
  "end_time": "2025-10-15T14:31:22Z",
  "scenario": {
    "proto": "KCP_FAST",
    "delay_ms": 100,
    "loss_rate": 0.05
  },
  "kcp_params": {
    "nodelay": 1,
    "interval": 10,
    "resend": 2,
    "nc": 1,
    "mtu": 1400,
    "snd_wnd": 128,
    "rcv_wnd": 512
  },
  "timeseries": {
    "app_payload_bytes_per_sec": [1024000, 1025000, ...],
    "wire_bytes_tx_per_sec": [1200000, 1201000, ...],
    "wire_bytes_rx_per_sec": [1200000, 1201000, ...],
    "rtt_p50_per_sec": [105.2, 106.1, ...],
    "rtt_p99_per_sec": [120.5, 121.3, ...],
    "cpu_client_per_sec": [15.2, 15.5, ...],
    "cpu_server_per_sec": [12.1, 12.3, ...]
  },
  "final_metrics": {
    "p50_ms": 105.5,
    "p99_ms": 120.8,
    "max_ms": 150.2,
    "std_ms": 8.3,
    "app_goodput_mbps": 20.1,
    "app_pps": 2500,
    "overhead_ratio": 1.17,
    "cpu_avg_percent": 15.5
  }
}
```

### 10.2 Runtime 日誌
- [ ] 使用 Python `logging` 模組
- [ ] 日誌等級：DEBUG, INFO, WARNING, ERROR
- [ ] 每個模組有獨立 logger
- [ ] 日誌同時輸出至 console 與檔案

### 10.3 pcap 檔案管理
- [ ] 檔名格式：`{proto}_{delay}ms_{loss}_{timestamp}.pcap`
- [ ] 範例：`KCP_FAST_100ms_0.05_20251015_143022.pcap`

**成功標準**:
- ✓ JSON 日誌包含完整測試資訊
- ✓ 時序資料可用於問題診斷
- ✓ pcap 檔名清晰易識別

---

## 階段 11: 測試與驗證

**目標**: 建立測試套件，確保系統正確性

### 11.1 單元測試
- [ ] `tests/test_relay.py`: 測試延遲與丟包邏輯
- [ ] `tests/test_client.py`: 測試流量控制與 RTT 探針
- [ ] `tests/test_metrics.py`: 測試指標計算準確性
- [ ] `tests/test_models.py`: 測試 Pydantic 模型驗證

### 11.2 整合測試
- [ ] 基線驗證：TCP @ 10ms/0%
  - 預期 P50 RTT ≈ 20ms（+處理延遲）
  - overhead_ratio ≈ 1.04（TCP header overhead）

- [ ] 守恆檢查：
  - `overhead_ratio >= 1.0` 必然成立
  - 若 < 1，代表統計錯誤

- [ ] KCP 參數驗證：
  - Normal vs Fast 模式延遲差異顯著
  - Fast 模式 CPU 使用率較高

### 11.3 再現性測試
- [ ] 支援 `--seed` 參數控制丟包亂數種子
- [ ] 同設定重複測試 3 次，計算變異係數（CV）
- [ ] CV < 10% 視為可接受

### 11.4 效能測試
- [ ] 確認 20Mbps 目標吞吐可達成
- [ ] CPU 使用率在合理範圍（< 80%）
- [ ] 記憶體無洩漏

**成功標準**:
- ✓ 所有單元測試通過
- ✓ 基線驗證通過
- ✓ 重複測試結果穩定

---

## 階段 12: 文件與部署

**目標**: 完善文件，確保系統易用

### 12.1 README 更新
- [ ] 系統需求說明：
  - 作業系統：Linux (CentOS 7/8/Stream 測試通過)
  - Python：3.10+
  - 記憶體：建議 4GB+
  - 權限：需要 CAP_NET_RAW 或 root（pcap 擷取）

- [ ] 安裝說明（CentOS）：
  ```bash
  # 1. 安裝系統依賴
  sudo yum install -y libpcap-devel tcpdump gcc make python3-devel

  # 2. 建立虛擬環境
  python3 -m venv venv
  source venv/bin/activate

  # 3. 安裝 Python 套件
  pip install -r requirements.txt

  # 4. 設定 pcap 權限
  sudo setcap cap_net_raw,cap_net_admin+eip $(readlink -f $(which python3))
  ```

- [ ] 快速開始：
  ```bash
  # 執行完整測試矩陣
  python -m bench.orchestrator --config config.yml

  # 只測試特定情境
  python -m bench.orchestrator --config config.yml \
    --only-protos KCP_FAST --only-delays 100

  # 使用 loopback 介面單機測試
  python -m bench.orchestrator --config config.yml --interface lo
  ```

- [ ] 設定檔說明：`config.yml` 各參數意義
- [ ] 效能調校建議：uvloop、socket buffer、CPU affinity

### 12.2 設計文件
- [ ] 系統架構圖
- [ ] 資料流程圖
- [ ] 指標計算公式說明
- [ ] KCP 參數調校指南

### 12.3 腳本工具（Linux/CentOS 專用）
- [ ] `scripts/setup_env.sh`: 環境設定腳本
  - 檢測 CentOS 版本與 Python 版本
  - 安裝系統依賴：`yum install libpcap-devel tcpdump`
  - 建立 Python 虛擬環境與安裝套件
  - 自動設定 pcap 擷取權限（setcap 或 wireshark 群組）
  - 驗證 uvloop 可正常載入
- [ ] `scripts/run_all.sh`: 執行完整測試並產生報表
  - 檢查權限與環境
  - 啟動完整測試矩陣
  - 自動產生所有格式報表
- [ ] `scripts/analyze_results.py`: 結果分析與視覺化工具

### 12.4 故障排除（CentOS 環境）
- [ ] 常見問題 FAQ
- [ ] CentOS 權限設定指引：
  - SELinux 相關問題處理
  - pcap 擷取權限設定（setcap 詳細步驟）
  - 防火牆設定（firewalld 規則）
- [ ] KCP 綁定安裝問題：
  - CentOS 編譯工具鏈設定（gcc, make）
  - 若無 Python 綁定，使用 sidecar 方案指引
- [ ] 網路介面選擇與 loopback 測試

**成功標準**:
- ✓ 新使用者可依 README 完成安裝與執行
- ✓ 文件涵蓋所有關鍵操作
- ✓ 提供故障排除指引

---

## 🎯 里程碑與時程估算

### Milestone 1: 基礎架構完成（預估 2-3 天）
- 階段 1: 專案基礎建設 ✓
- 階段 2: 資料模型與工具函式 ✓

### Milestone 2: 核心元件實作（預估 5-7 天）
- 階段 3: NetEm Relay ✓
- 階段 4: Echo Server (TCP & KCP) ✓
- 階段 5: Traffic Client ✓
- 階段 6: 封包擷取 ✓

### Milestone 3: 測試編排與指標（預估 3-4 天）
- 階段 7: 指標計算與統計 ✓
- 階段 8: Orchestrator ✓
- 階段 9: 報表產生 ✓

### Milestone 4: 完善與發布（預估 2-3 天）
- 階段 10: 日誌與可追溯性 ✓
- 階段 11: 測試與驗證 ✓
- 階段 12: 文件與部署 ✓

**總預估時程**: 12-17 天

---

## ⚠️ 風險與緩解策略

### 風險 1: KCP Python 綁定不可用
- **影響**: 無法測試 KCP 協定
- **緩解**:
  1. 優先嘗試 `pip install kcp` 或 `ikcp`
  2. 若失敗，使用 Go/C++ 實作 KCP sidecar，Python 透過 UDP 封裝呼叫
  3. 預留 `kcp_adapter.py` 介面抽象層

### 風險 2: pcap 擷取權限問題
- **影響**: 無法統計協定層 bytes
- **緩解**:
  1. 優先使用 `scapy` 搭配 CAP_NET_RAW capability
  2. 備援使用 `tcpdump` 子進程方式（需 sudo 或適當權限）
  3. 提供詳細的 CentOS 權限設定指引（setcap、wireshark 群組）
  4. 最後備援：使用 socket 統計（不精確但可用）
  5. 在安裝腳本中自動檢測與設定權限

### 風險 3: 高速率下效能瓶頸
- **影響**: 無法達成 20Mbps 目標吞吐
- **緩解**:
  1. **強制使用** `uvloop` 加速 asyncio（Linux 原生支援）
  2. 優化封包處理邏輯，減少不必要的記憶體拷貝
  3. 考慮使用 SO_REUSEPORT 支援多核並行
  4. 監控系統瓶頸（CPU、網路、記憶體），針對性優化
  5. 若仍不足，可考慮降低目標吞吐或調整測試參數

### 風險 4: 測試結果不穩定
- **影響**: 重複測試變異過大
- **緩解**:
  1. 延長 warmup 時間
  2. 增加測試時長（60s → 120s）
  3. 固定亂數種子（`--seed`）
  4. 執行環境隔離（避免其他進程干擾）

---

## 📊 驗收標準

### 功能性
- [ ] 可執行完整 12 組測試情境
- [ ] TCP 與 KCP (Normal/Fast) 都能正常測試
- [ ] 所有指標計算正確
- [ ] 報表格式符合規格

### 效能
- [ ] 20Mbps 目標吞吐可達成
- [ ] CPU 使用率 < 80%
- [ ] 記憶體穩定無洩漏

### 穩定性
- [ ] 重複測試變異係數 < 10%
- [ ] 基線驗證通過（TCP @ 10ms/0% ≈ 20ms RTT）
- [ ] 無崩潰或資源洩漏

### 可用性
- [ ] 一鍵執行完整測試
- [ ] 清晰的錯誤訊息
- [ ] 完整的安裝與使用文件

---

## 🔧 技術棧總結（Linux/CentOS 優化）

### 核心技術
- **語言**: Python 3.10+
- **作業系統**: Linux (CentOS 7/8/Stream)
- **並行**: asyncio + **uvloop**（必需，Linux 效能優化）
- **網路**: socket, asyncio streams/datagrams
- **KCP**: Python 綁定（kcp/ikcp）或 Go/C++ sidecar

### 依賴套件
- **設定**: pydantic>=2.0, pyyaml
- **指標**: psutil, numpy, pandas
- **封包**: scapy（主要）
- **輸出**: openpyxl
- **效能**: uvloop（Linux 專用加速）

### 系統依賴（CentOS）
- **pcap**: libpcap-devel, tcpdump
- **編譯**: gcc, make, python3-devel（若需編譯 KCP）
- **權限**: capabilities（cap_net_raw）或 wireshark 群組

### 開發工具
- **測試**: pytest
- **格式**: black, isort
- **型別**: mypy（可選）

---

## 📝 後續優化方向

### 階段 13+（未來增強）
1. **視覺化儀表板**
   - 即時顯示測試進度與指標
   - 使用 Dash 或 Streamlit

2. **自動化分析**
   - 自動比較不同協定效能
   - 產生建議報告

3. **分散式測試**
   - 支援多機器測試
   - 模擬更大規模場景

4. **與 Proxy 整合**
   - 對接 Proxy-Mito / Proxy-RM
   - 評估封包通用性

---

## 🐧 Linux/CentOS 專用優化與注意事項

### 效能優化
1. **uvloop 強制啟用**
   ```python
   import uvloop
   uvloop.install()  # 必須在 asyncio.run() 之前
   ```
   - 可提升 asyncio 效能 2-4 倍
   - Linux 原生支援，無需考慮跨平台

2. **網路緩衝區調校**
   - 增大 socket 緩衝區：`SO_RCVBUF`, `SO_SNDBUF`
   - 系統層級調校：`/proc/sys/net/core/rmem_max`, `wmem_max`

3. **CPU 親和性**
   - 考慮使用 `taskset` 將測試進程綁定到特定 CPU
   - 避免進程在多核心間跳轉造成快取失效

### CentOS 特定設定
1. **SELinux 考量**
   - 開發時可暫時設為 permissive：`setenforce 0`
   - 生產環境需設定適當的 SELinux policy

2. **防火牆設定**
   ```bash
   # 開放測試端口（範例：9000-9100）
   firewall-cmd --zone=public --add-port=9000-9100/tcp --permanent
   firewall-cmd --zone=public --add-port=9000-9100/udp --permanent
   firewall-cmd --reload
   ```

3. **pcap 權限設定（推薦方式）**
   ```bash
   # 方法 1: setcap（推薦）
   sudo setcap cap_net_raw,cap_net_admin+eip $(readlink -f $(which python3))

   # 方法 2: wireshark 群組
   sudo groupadd wireshark
   sudo usermod -a -G wireshark $USER
   sudo chgrp wireshark $(which dumpcap)
   sudo chmod 750 $(which dumpcap)
   sudo setcap cap_net_raw,cap_net_admin+eip $(which dumpcap)
   ```

### loopback 測試模式
- 在單機上使用 `lo` 介面測試
- 優點：無需多台機器，可快速驗證
- 注意：loopback 效能特性與實體網卡不同

### 環境變數設定
```bash
export PYTHONUNBUFFERED=1  # 即時輸出日誌
export MALLOC_ARENA_MAX=2  # 減少記憶體碎片（Python 多執行緒）
```

---

## ✅ 實施檢查清單

開始實施前確認：
- [ ] CentOS 7/8/Stream 系統已就緒
- [ ] Python 3.10+ 已安裝（可能需從 EPEL 或編譯安裝）
- [ ] Git 儲存庫已建立
- [ ] 開發環境已設定（virtualenv 推薦）
- [ ] 系統依賴已安裝（libpcap-devel, tcpdump, gcc, make）
- [ ] pcap 擷取權限已設定
- [ ] 已閱讀完整規格文件
- [ ] 已理解測試矩陣與指標定義

實施期間：
- [ ] 每完成一階段立即測試
- [ ] 定期提交程式碼（每階段 commit）
- [ ] 更新文件與註解
- [ ] 執行單元測試

實施完成：
- [ ] 完整測試通過
- [ ] 報表產生正確
- [ ] 文件完整
- [ ] Code review 完成

---

**計劃建立者**: Claude Code
**最後更新**: 2025-10-15
**版本**: 2.0 (Linux/CentOS 專用版)
