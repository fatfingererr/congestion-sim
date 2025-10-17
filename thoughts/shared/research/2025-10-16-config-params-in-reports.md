---
title: 將 config.yml 配置參數整合到報表中的研究分析
date: 2025-10-16
author: Claude Code
tags: [報表, 配置, 整合, CSV, Excel, Markdown]
status: 已完成
related_files:
  - /home/user/congestion-sim/config.yml
  - /home/user/congestion-sim/bench/reports.py
  - /home/user/congestion-sim/bench/orchestrator.py
  - /home/user/congestion-sim/bench/models.py
  - /home/user/congestion-sim/scripts/run_all.sh
last_updated: 2025-10-16
last_updated_by: Claude Code
---

# 將 config.yml 配置參數整合到報表中的研究分析

## 研究問題

如何將 `config.yml` 的配置參數整合到 `scripts/run_all.sh` 執行後生成的 Markdown (MD) 和 Excel (XLSX) 報表中，以表格形式呈現這些參數？

## 摘要

本研究分析了 CongestionSim 基準測試系統的配置管理和報表生成機制。系統目前已有完整的配置管理（透過 `config.yml`）和多格式報表生成功能（CSV、Markdown、Excel），並且在 Excel 報表中已經實現了部分配置參數的展示。研究發現，系統架構完善，只需在現有的報表生成邏輯中增強配置參數的呈現內容，即可滿足需求。

主要發現：
1. **Excel 報表已包含 Configuration 工作表**：現有實作已在 Excel 中建立 "Configuration" 工作表，展示基本配置參數
2. **Markdown 報表包含測試設定區段**：MD 報表中有「測試設定」表格，但內容較為簡化
3. **配置參數已完整載入**：`TestConfig` 模型透過 Pydantic 完整驗證和載入所有配置
4. **報表生成流程清晰**：orchestrator → TestSuite → ReportGenerator → 輸出檔案

## 詳細發現

### 1. config.yml 結構分析

**檔案位置**：`/home/user/congestion-sim/config.yml`

**配置結構**（58 行）：

```yaml
# 測試時間參數（第 5-7 行）
duration_sec: 15          # 主要測試持續時間（秒）
warmup_sec: 10            # 預熱期間（秒）
cooldown_sec: 5           # 冷卻期間（秒）

# 流量生成參數（第 10-12 行）
payload_bytes: 1024       # 每個資料載荷的大小（位元組）
target_goodput_mbps: 20.0 # 目標應用層吞吐量（Mbps）
rtt_probe_interval_ms: 100 # RTT 探針封包間隔（毫秒）

# 網路配置（第 15-17 行）
server_port: 9010         # 伺服器監聽埠
relay_port: 9011          # 轉接器（NetEm）埠
client_bind_port: 0       # 客戶端綁定埠（0 表示隨機）

# KCP 協定配置（第 20-37 行）
kcp:
  mtu: 1400               # 最大傳輸單元
  snd_wnd: 128           # 傳送窗口大小
  rcv_wnd: 512           # 接收窗口大小

  normal:                 # KCP Normal 模式參數
    nodelay: 0
    interval: 40
    resend: 0
    nc: 0

  fast:                   # KCP Fast 模式參數
    nodelay: 1
    interval: 10
    resend: 2
    nc: 1

# 封包擷取配置（第 40-43 行）
capture:
  interface: "lo"         # 網路介面
  include_eth_header: true # 包含乙太網標頭
  filter_expression: ""   # BPF 過濾表達式

# 測試矩陣配置（第 46-54 行）
matrix:
  delays_ms: [10, 100]    # 模擬的單向延遲（毫秒）
  losses: [0.0, 0.05]     # 封包丟失率
  protos: ["TCP", "KCP_NORMAL", "KCP_FAST"] # 測試協定

# 系統監控（第 57-58 行）
cpu_sample_interval_ms: 500  # CPU 取樣間隔（毫秒）
log_level: "INFO"           # 日誌層級
```

**配置參數類別**：
- **測試時間控制**：duration_sec、warmup_sec、cooldown_sec
- **流量特性**：payload_bytes、target_goodput_mbps、rtt_probe_interval_ms
- **網路設定**：server_port、relay_port、client_bind_port
- **KCP 協定細節**：mtu、snd_wnd、rcv_wnd、normal/fast 模式參數
- **擷取配置**：interface、include_eth_header、filter_expression
- **測試矩陣**：delays_ms、losses、protos
- **監控設定**：cpu_sample_interval_ms、log_level

### 2. run_all.sh 執行流程追蹤

**檔案位置**：`/home/user/congestion-sim/scripts/run_all.sh`（350 行）

**執行流程**：

```bash
main() 函數執行步驟：
├─ check_prerequisites()       # 檢查前置條件
├─ prepare_output()            # 準備輸出目錄（第 134-145 行）
│  └─ 建立 ${OUTPUT_DIR}/${RUN_ID}/{csv,logs,raw_pcaps}
├─ generate_paths()            # 生成檔案路徑（第 147-153 行）
│  ├─ CSV_FILE="${RUN_DIR}/csv/benchmark_results_${TIMESTAMP}.csv"
│  ├─ MD_FILE="${RUN_DIR}/benchmark_report_${TIMESTAMP}.md"
│  └─ EXCEL_FILE="${RUN_DIR}/benchmark_results_${TIMESTAMP}.xlsx"
├─ show_config()               # 顯示測試配置（第 185-213 行）
└─ run_benchmark()             # 執行基準測試（第 215-240 行）
   └─ build_command()          # 建構 orchestrator 命令（第 155-183 行）
      └─ python3 -m bench.orchestrator \
           --config $CONFIG_FILE \
           --out-csv $CSV_FILE \
           --out-md $MD_FILE \
           --out-excel $EXCEL_FILE \
           --pcap-dir ${RUN_DIR}/raw_pcaps
```

**關鍵參數傳遞**（第 157-163 行）：
- `--config config.yml`：指定配置檔案
- `--out-csv`：CSV 報表輸出路徑
- `--out-md`：Markdown 報表輸出路徑
- `--out-excel`：Excel 報表輸出路徑

### 3. 報表生成機制分析

#### 3.1 Orchestrator 模組

**檔案位置**：`/home/user/congestion-sim/bench/orchestrator.py`（606 行）

**職責**：協調測試執行並收集結果

**關鍵流程**（第 526-599 行 main 函數）：

```python
async def main():
    # 1. 載入配置（第 552 行）
    config = load_config(args.config)

    # 2. 建立 orchestrator 實例（第 576 行）
    orchestrator = TestOrchestrator(config, pcap_dir=pcap_dir)

    # 3. 執行完整測試矩陣（第 582 行）
    test_suite = await orchestrator.run_full_test_matrix()

    # 4. 匯出報表（第 585-590 行）
    if args.out_csv:
        await export_csv(test_suite, args.out_csv)
    if args.out_md:
        await export_markdown(test_suite, args.out_md)
    if args.out_excel:
        await export_excel(test_suite, args.out_excel)
```

**TestSuite 資料結構**（第 42-58 行）：
```python
self.test_suite = TestSuite(
    config=config,              # ← 完整的配置物件
    suite_start_time=datetime.now()
)
```

#### 3.2 Reports 模組

**檔案位置**：`/home/user/congestion-sim/bench/reports.py`（413 行）

**核心類別**：`ReportGenerator`（第 26-332 行）

**報表生成方法**：

##### 3.2.1 CSV 報表生成

**方法**：`generate_csv_report()`（第 37-56 行）

**流程**：
```python
def generate_csv_report(self, test_suite: TestSuite, output_path: str):
    # 1. 轉換結果為 DataFrame
    df = self._create_results_dataframe(test_suite.results)

    # 2. 儲存為 CSV
    df.to_csv(output_path, index=False, encoding='utf-8')
```

**當前欄位**（第 119-160 行）：
- 基本情境資訊：協定、模擬延遲、網路丟包率
- RTT 統計：P50/P99/最大延遲、標準差
- 吞吐量：應用吞吐率、封包率
- 協定開銷：協定層帶寬開銷
- CPU 使用：平均/客戶端/伺服器 CPU
- 原始資料：Wire 層總位元組、應用層載荷位元組、RTT 樣本數
- 元資料：測試 ID、開始時間、備註

**備註欄位內容**（第 156 行）：
```python
'備註': result.get_notes_with_params()
```

實際包含（來自 `models.py` 第 163-177 行）：
- KCP 參數（如果適用）：nodelay、interval、resend、nc
- app_pps（應用封包率）
- client/server CPU 百分比

##### 3.2.2 Markdown 報表生成

**方法**：`generate_markdown_report()`（第 58-78 行）

**內容結構**（第 231-332 行 `_generate_markdown_content()`）：

```markdown
# CongestionSim 測試報告

**產生時間**: YYYY-MM-DD HH:MM:SS
**測試開始時間**: ...
**測試結束時間**: ...
**總測試時間**: ...

## 測試摘要
- 總測試數量
- 測試協定
- 平均吞吐率
- 平均協定開銷
- 平均CPU使用率

## 測試設定                        ← 配置參數區段（第 257-269 行）
| 設定項目 | 值 |
|---------|-----|
| 測試持續時間 | {duration_sec} 秒 |
| 預熱時間 | {warmup_sec} 秒 |
| 載荷大小 | {payload_bytes} |
| 目標吞吐率 | {target_goodput_mbps} Mbps |
| 測試延遲 | {delays_ms} ms |
| 測試丟包率 | {losses} |

## 詳細測試結果                    ← 測試結果表格（第 272-293 行）
...

## 協定比較                        ← 協定比較表格（第 296-326 行）
...
```

**當前配置欄位**（第 261-268 行）：
```python
content.append(f"| 測試持續時間 | {config.duration_sec} 秒 |")
content.append(f"| 預熱時間 | {config.warmup_sec} 秒 |")
content.append(f"| 載荷大小 | {format_bytes(config.payload_bytes)} |")
content.append(f"| 目標吞吐率 | {config.target_goodput_mbps} Mbps |")
content.append(f"| 測試延遲 | {', '.join(map(str, config.matrix.delays_ms))} ms |")
content.append(f"| 測試丟包率 | {', '.join(f'{l:.1%}' for l in config.matrix.losses)} |")
```

**缺少的配置參數**：
- cooldown_sec（冷卻時間）
- rtt_probe_interval_ms（RTT 探針間隔）
- cpu_sample_interval_ms（CPU 取樣間隔）
- 網路配置（server_port、relay_port、client_bind_port）
- KCP 配置（mtu、snd_wnd、rcv_wnd、normal/fast 模式參數）
- 擷取配置（interface、include_eth_header、filter_expression）
- log_level（日誌層級）

##### 3.2.3 Excel 報表生成

**方法**：`generate_excel_report()`（第 80-117 行）

**工作表結構**：

```python
with pd.ExcelWriter(output_path, engine='openpyxl') as writer:
    # 1. Summary 工作表（第 101-103 行）
    summary_df = self._create_summary_dataframe(test_suite)
    summary_df.to_excel(writer, sheet_name='Summary', index=False)

    # 2. Detailed Results 工作表（第 105-107 行）
    results_df = self._create_results_dataframe(test_suite.results)
    results_df.to_excel(writer, sheet_name='Detailed Results', index=False)

    # 3. Configuration 工作表（第 109-111 行）← 配置參數工作表
    config_df = self._create_config_dataframe(test_suite.config)
    config_df.to_excel(writer, sheet_name='Configuration', index=False)

    # 4. Protocol Comparison 工作表（第 113-115 行）
    comparison_df = self._create_protocol_comparison_dataframe(test_suite.results)
    comparison_df.to_excel(writer, sheet_name='Protocol Comparison', index=False)
```

**Configuration 工作表內容**（第 178-195 行 `_create_config_dataframe()`）：

```python
data = [
    ['測試持續時間(秒)', config.duration_sec],
    ['預熱時間(秒)', config.warmup_sec],
    ['冷卻時間(秒)', config.cooldown_sec],                    # ✓ 已包含
    ['載荷大小(位元組)', config.payload_bytes],
    ['目標吞吐率(Mbps)', config.target_goodput_mbps],
    ['RTT探針間隔(ms)', config.rtt_probe_interval_ms],        # ✓ 已包含
    ['CPU取樣間隔(ms)', config.cpu_sample_interval_ms],        # ✓ 已包含
    ['網路介面', config.capture.interface],                    # ✓ 已包含
    ['包含乙太網標頭', config.capture.include_eth_header],      # ✓ 已包含
    ['測試延遲(ms)', ', '.join(map(str, config.matrix.delays_ms))],
    ['測試丟包率', ', '.join(f'{l:.1%}' for l in config.matrix.losses)],
    ['測試協定', ', '.join(p.value for p in config.matrix.protos)],
]

return pd.DataFrame(data, columns=['設定項目', '值'])
```

**優點**：
- ✓ 已包含 cooldown_sec、rtt_probe_interval_ms、cpu_sample_interval_ms
- ✓ 已包含 capture 配置（interface、include_eth_header）
- ✓ 使用 DataFrame 格式，易於閱讀和處理

**缺少的配置參數**：
- 網路埠配置（server_port、relay_port、client_bind_port）
- KCP 配置（mtu、snd_wnd、rcv_wnd）
- KCP Normal 模式參數（nodelay、interval、resend、nc）
- KCP Fast 模式參數（nodelay、interval、resend、nc）
- capture.filter_expression（BPF 過濾表達式）
- log_level（日誌層級）

### 4. 資料模型分析

**檔案位置**：`/home/user/congestion-sim/bench/models.py`（202 行）

**TestConfig 資料模型**（第 78-103 行）：

```python
class TestConfig(BaseModel):
    """完整測試配置"""
    # 測試時間
    duration_sec: int
    warmup_sec: int
    cooldown_sec: int

    # 流量參數
    payload_bytes: int
    target_goodput_mbps: float
    rtt_probe_interval_ms: int

    # 協定配置
    kcp: KCPConfig                    # ← 包含 KCP 完整配置
    capture: CaptureConfig            # ← 包含擷取配置
    matrix: TestMatrix                # ← 包含測試矩陣

    # 系統監控
    cpu_sample_interval_ms: int
    log_level: LogLevel

    # 網路配置
    server_port: int
    relay_port: int
    client_bind_port: int
```

**KCPConfig 結構**（第 38-51 行）：
```python
class KCPConfig(BaseModel):
    mtu: int
    snd_wnd: int
    rcv_wnd: int
    normal: KCPModeParams             # ← nodelay, interval, resend, nc
    fast: KCPModeParams               # ← nodelay, interval, resend, nc
```

**所有配置參數都透過 Pydantic 完整載入和驗證**，在 `test_suite.config` 中可存取。

### 5. 報表範例分析

#### 5.1 現有 Markdown 報表

**檔案**：`/home/user/congestion-sim/results/run_20251016_023703/benchmark_report_20251016_023703.md`

**測試設定區段**（第 16-26 行）：
```markdown
## 測試設定

| 設定項目 | 值 |
|---------|-----|
| 測試持續時間 | 15 秒 |
| 預熱時間 | 10 秒 |
| 載荷大小 | 4.0 KB |
| 目標吞吐率 | 20.0 Mbps |
| 測試延遲 | 10, 100 ms |
| 測試丟包率 | 0.0%, 5.0% |
```

**觀察**：
- 當前只顯示基本測試參數
- 格式清晰，易於閱讀
- 缺少網路配置、KCP 配置、系統監控等詳細參數

#### 5.2 現有 CSV 報表

**檔案**：`/home/user/congestion-sim/results/run_20251016_023703/csv/benchmark_results_20251016_023703.csv`

**備註欄位範例**（第 2 行）：
```
TCP,10,0.0,...,"app_pps=327.9; client=16.27%, server=16.27%"
```

**備註欄位範例**（第 6 行，KCP）：
```
KCP_NORMAL,10,0.0,...,"nodelay=0, interval=40, resend=0, nc=0; app_pps=250.5; client=26.24%, server=26.25%"
```

**觀察**：
- KCP 測試的備註欄位已包含協定參數
- 格式：以分號分隔的鍵值對
- 混合了測試結果（app_pps、CPU）和配置參數（KCP 模式參數）

### 6. 資料流程圖

```
配置載入與報表生成資料流程
═══════════════════════════════

1. 配置載入階段
   ┌─────────────┐
   │ config.yml  │ ← YAML 配置檔案
   └──────┬──────┘
          │ load_config() (utils.py 第 18-40 行)
          ↓
   ┌─────────────┐
   │ TestConfig  │ ← Pydantic 模型（models.py 第 78-103 行）
   │   ├─ kcp: KCPConfig
   │   ├─ capture: CaptureConfig
   │   ├─ matrix: TestMatrix
   │   └─ 其他參數...
   └──────┬──────┘
          │
          ↓
   ┌─────────────────┐
   │ TestOrchestrator│ ← orchestrator.py 第 42 行
   │   ├─ self.config = config
   │   └─ self.test_suite = TestSuite(config=config, ...)
   └─────────────────┘

2. 測試執行階段
   ┌─────────────────┐
   │ run_all.sh      │ ← scripts/run_all.sh
   └────────┬────────┘
            │ build_command() (第 155-183 行)
            │
            ↓ python3 -m bench.orchestrator \
              --config config.yml \
              --out-csv ... --out-md ... --out-excel ...
            │
   ┌────────┴────────────────┐
   │ orchestrator.main()     │ ← orchestrator.py 第 526-599 行
   │   ├─ config = load_config(args.config)
   │   ├─ orchestrator = TestOrchestrator(config)
   │   ├─ test_suite = await orchestrator.run_full_test_matrix()
   │   └─ await export_xxx(test_suite, args.out_xxx)
   └──────────┬──────────────┘
              │
              ↓ test_suite 物件包含
              │   ├─ config: TestConfig (完整配置)
              │   ├─ results: List[TestResult]
              │   └─ suite_start_time, suite_end_time
              │
   ┌──────────┴──────────────┐
   │ ReportGenerator         │ ← reports.py 第 26-332 行
   └─────────────────────────┘

3. 報表生成階段

   CSV 路徑：
   ┌──────────────────────────┐
   │ generate_csv_report()    │ ← reports.py 第 37-56 行
   │   └─ _create_results_dataframe()
   │      └─ 遍歷 test_suite.results
   │         └─ 為每個結果建立一列
   │            └─ '備註': result.get_notes_with_params()
   └──────────┬───────────────┘
              ↓
         CSV 檔案
         - 主要包含測試結果
         - 備註欄位含部分配置（僅 KCP 參數）

   Markdown 路徑：
   ┌──────────────────────────┐
   │ generate_markdown_report()│ ← reports.py 第 58-78 行
   │   └─ _generate_markdown_content()
   │      ├─ 標題與時間資訊
   │      ├─ 測試摘要 (get_summary_stats())
   │      ├─ 測試設定 ← 配置參數表格（第 257-269 行）
   │      │  └─ 使用 test_suite.config
   │      ├─ 詳細測試結果表格
   │      └─ 協定比較表格
   └──────────┬───────────────┘
              ↓
         MD 檔案
         - 測試設定區段：基本參數（6 項）
         - 缺少：網路配置、KCP 配置、監控配置

   Excel 路徑：
   ┌──────────────────────────┐
   │ generate_excel_report()  │ ← reports.py 第 80-117 行
   │   ├─ Summary 工作表
   │   │  └─ _create_summary_dataframe()
   │   ├─ Detailed Results 工作表
   │   │  └─ _create_results_dataframe()
   │   ├─ Configuration 工作表 ← 配置參數工作表
   │   │  └─ _create_config_dataframe() (第 178-195 行)
   │   │     └─ 使用 test_suite.config
   │   └─ Protocol Comparison 工作表
   │      └─ _create_protocol_comparison_dataframe()
   └──────────┬───────────────┘
              ↓
         XLSX 檔案
         - Configuration 工作表：12 項配置參數
         - 缺少：網路埠、KCP 詳細配置、log_level
```

## 程式碼參考

### 關鍵檔案清單

| 檔案路徑 | 行數 | 作用 |
|---------|------|------|
| `/home/user/congestion-sim/config.yml` | 58 | YAML 配置檔案，定義所有測試參數 |
| `/home/user/congestion-sim/scripts/run_all.sh` | 350 | 主執行腳本，協調測試執行和報表生成 |
| `/home/user/congestion-sim/bench/orchestrator.py` | 606 | 測試協調器，載入配置並執行測試矩陣 |
| `/home/user/congestion-sim/bench/reports.py` | 413 | 報表生成模組，產生 CSV/MD/Excel 報表 |
| `/home/user/congestion-sim/bench/models.py` | 202 | 資料模型定義，包含 TestConfig 等結構 |
| `/home/user/congestion-sim/bench/utils.py` | 268 | 工具函數，包含 load_config() |

### 重要程式碼位置

#### 1. 配置載入

**檔案**：`bench/utils.py`
```python
# 第 18-40 行：load_config() 函數
def load_config(path: str) -> TestConfig:
    """載入並驗證 YAML 配置檔案"""
    config_path = Path(path)
    if not config_path.exists():
        raise FileNotFoundError(f"Configuration file not found: {path}")

    with open(config_path, 'r', encoding='utf-8') as f:
        config_data = yaml.safe_load(f)

    return TestConfig(**config_data)
```

#### 2. Markdown 配置區段生成

**檔案**：`bench/reports.py`
```python
# 第 257-269 行：_generate_markdown_content() 中的測試設定區段
content.append("## 測試設定")
content.append("")
content.append("| 設定項目 | 值 |")
content.append("|---------|-----|")
content.append(f"| 測試持續時間 | {config.duration_sec} 秒 |")
content.append(f"| 預熱時間 | {config.warmup_sec} 秒 |")
content.append(f"| 載荷大小 | {format_bytes(config.payload_bytes)} |")
content.append(f"| 目標吞吐率 | {config.target_goodput_mbps} Mbps |")
content.append(f"| 測試延遲 | {', '.join(map(str, config.matrix.delays_ms))} ms |")
content.append(f"| 測試丟包率 | {', '.join(f'{l:.1%}' for l in config.matrix.losses)} |")
content.append("")
```

#### 3. Excel Configuration 工作表生成

**檔案**：`bench/reports.py`
```python
# 第 178-195 行：_create_config_dataframe() 方法
def _create_config_dataframe(self, config) -> pd.DataFrame:
    """建立配置 DataFrame"""
    data = [
        ['測試持續時間(秒)', config.duration_sec],
        ['預熱時間(秒)', config.warmup_sec],
        ['冷卻時間(秒)', config.cooldown_sec],
        ['載荷大小(位元組)', config.payload_bytes],
        ['目標吞吐率(Mbps)', config.target_goodput_mbps],
        ['RTT探針間隔(ms)', config.rtt_probe_interval_ms],
        ['CPU取樣間隔(ms)', config.cpu_sample_interval_ms],
        ['網路介面', config.capture.interface],
        ['包含乙太網標頭', config.capture.include_eth_header],
        ['測試延遲(ms)', ', '.join(map(str, config.matrix.delays_ms))],
        ['測試丟包率', ', '.join(f'{l:.1%}' for l in config.matrix.losses)],
        ['測試協定', ', '.join(p.value for p in config.matrix.protos)],
    ]

    return pd.DataFrame(data, columns=['設定項目', '值'])
```

#### 4. 報表匯出入口

**檔案**：`bench/orchestrator.py`
```python
# 第 585-590 行：main() 函數中的報表匯出
if args.out_csv:
    await export_csv(test_suite, args.out_csv)
if args.out_md:
    await export_markdown(test_suite, args.out_md)
if args.out_excel:
    await export_excel(test_suite, args.out_excel)
```

## 架構文件

### TestConfig 資料結構層次

```
TestConfig (models.py 第 78-103 行)
├── 測試時間參數
│   ├── duration_sec: int         # 主要測試持續時間
│   ├── warmup_sec: int           # 預熱期間
│   └── cooldown_sec: int         # 冷卻期間
│
├── 流量生成參數
│   ├── payload_bytes: int        # 載荷大小
│   ├── target_goodput_mbps: float # 目標吞吐量
│   └── rtt_probe_interval_ms: int # RTT 探針間隔
│
├── KCP 協定配置
│   └── kcp: KCPConfig (models.py 第 38-51 行)
│       ├── mtu: int              # 最大傳輸單元
│       ├── snd_wnd: int          # 傳送窗口
│       ├── rcv_wnd: int          # 接收窗口
│       ├── normal: KCPModeParams # Normal 模式參數
│       │   ├── nodelay: int
│       │   ├── interval: int
│       │   ├── resend: int
│       │   └── nc: int
│       └── fast: KCPModeParams   # Fast 模式參數
│           ├── nodelay: int
│           ├── interval: int
│           ├── resend: int
│           └── nc: int
│
├── 封包擷取配置
│   └── capture: CaptureConfig (models.py 第 54-58 行)
│       ├── interface: str        # 網路介面
│       ├── include_eth_header: bool # 包含乙太網標頭
│       └── filter_expression: str # BPF 過濾表達式
│
├── 測試矩陣配置
│   └── matrix: TestMatrix (models.py 第 61-76 行)
│       ├── delays_ms: List[int]  # 延遲陣列
│       ├── losses: List[float]   # 丟包率陣列
│       └── protos: List[Protocol] # 協定陣列
│
├── 系統監控參數
│   ├── cpu_sample_interval_ms: int # CPU 取樣間隔
│   └── log_level: LogLevel       # 日誌層級
│
└── 網路配置參數
    ├── server_port: int          # 伺服器埠
    ├── relay_port: int           # 轉接器埠
    └── client_bind_port: int     # 客戶端埠
```

### 報表工作表/區段結構

```
報表格式對比
═══════════════════════════════════════════════════════════════

CSV 報表（單一檔案）
├── 欄位結構（一列標題 + 多列資料）
│   ├── 情境資訊：協定、延遲、丟包率
│   ├── RTT 統計：P50/P99/最大/標準差
│   ├── 吞吐量：應用吞吐率、封包率
│   ├── 開銷：協定層帶寬開銷
│   ├── CPU：平均/客戶端/伺服器
│   ├── 原始資料：Wire 層位元組、應用層位元組、RTT 樣本數
│   └── 備註：測試 ID、時間、參數說明
│       └── 包含 KCP 模式參數（僅 KCP 測試）
└── ✗ 缺少：獨立的配置參數區段

Markdown 報表（單一檔案）
├── 標題與元資訊
├── 測試摘要區段
├── 測試設定區段 ← 配置參數表格
│   ├── ✓ 包含：6 項基本參數
│   │   ├── 測試持續時間
│   │   ├── 預熱時間
│   │   ├── 載荷大小
│   │   ├── 目標吞吐率
│   │   ├── 測試延遲
│   │   └── 測試丟包率
│   └── ✗ 缺少：
│       ├── 冷卻時間
│       ├── RTT 探針間隔
│       ├── CPU 取樣間隔
│       ├── 網路配置（server_port、relay_port、client_bind_port）
│       ├── KCP 配置（mtu、snd_wnd、rcv_wnd、模式參數）
│       ├── 擷取配置（interface、include_eth_header、filter_expression）
│       └── 日誌層級
├── 詳細測試結果區段
└── 協定比較區段

Excel 報表（多工作表）
├── Summary 工作表
│   └── 測試套件統計摘要
├── Detailed Results 工作表
│   └── 詳細測試結果（同 CSV 欄位）
├── Configuration 工作表 ← 配置參數工作表
│   ├── ✓ 包含：12 項配置參數
│   │   ├── 測試持續時間
│   │   ├── 預熱時間
│   │   ├── 冷卻時間 ✓
│   │   ├── 載荷大小
│   │   ├── 目標吞吐率
│   │   ├── RTT 探針間隔 ✓
│   │   ├── CPU 取樣間隔 ✓
│   │   ├── 網路介面 ✓
│   │   ├── 包含乙太網標頭 ✓
│   │   ├── 測試延遲
│   │   ├── 測試丟包率
│   │   └── 測試協定
│   └── ✗ 缺少：
│       ├── 網路埠配置（server_port、relay_port、client_bind_port）
│       ├── KCP 配置（mtu、snd_wnd、rcv_wnd）
│       ├── KCP Normal 模式參數（nodelay、interval、resend、nc）
│       ├── KCP Fast 模式參數（nodelay、interval、resend、nc）
│       ├── capture.filter_expression
│       └── log_level
└── Protocol Comparison 工作表
    └── 協定統計比較
```

## 實作建議

### 方案概述

基於現有架構，建議採用**增強現有報表生成邏輯**的方案，在 `reports.py` 中擴展配置參數的呈現內容。

### 具體修改內容

#### 1. Excel 報表強化（優先）

**檔案**：`bench/reports.py`
**方法**：`_create_config_dataframe()`（第 178-195 行）

**修改策略**：將配置參數分組，增加所有缺少的參數

**建議實作**：

```python
def _create_config_dataframe(self, config) -> pd.DataFrame:
    """建立配置 DataFrame，包含完整配置參數"""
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

        # === KCP Normal 模式 ===
        ['=== KCP Normal 模式參數 ===', ''],
        ['nodelay', config.kcp.normal.nodelay],
        ['interval (ms)', config.kcp.normal.interval],
        ['resend (快速重傳)', config.kcp.normal.resend],
        ['nc (流控開關)', config.kcp.normal.nc],
        ['', ''],

        # === KCP Fast 模式 ===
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
```

**預期結果**：
- Configuration 工作表將包含 40+ 個配置項目（包含分組標題和空行）
- 清晰的分組結構，便於閱讀
- 涵蓋 config.yml 中的所有配置參數

#### 2. Markdown 報表強化

**檔案**：`bench/reports.py`
**方法**：`_generate_markdown_content()`（第 257-269 行）

**修改策略**：擴展「測試設定」區段，增加子區段

**建議實作**：

```python
# 在第 257-269 行區段替換為：

# Test configuration
config = test_suite.config
content.append("## 測試設定")
content.append("")

# 基本測試參數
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

# KCP 配置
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
```

**預期結果**：
- Markdown 報表的「測試設定」區段將包含 5 個子區段
- 每個子區段有獨立的表格
- 涵蓋所有配置參數，結構清晰

#### 3. CSV 報表考量（可選）

**問題**：CSV 是平面結構，不適合包含完整的配置參數表格

**建議方案**：
1. **維持現狀**：CSV 仍專注於測試結果，配置參數保留在備註欄位中
2. **新增配置 CSV**：產生額外的 `config_TIMESTAMP.csv` 檔案，包含配置參數
3. **增加元資料列**：在 CSV 檔案開頭加入註釋行（以 `#` 開頭），記錄主要配置

**建議採用方案 1（維持現狀）**，理由：
- CSV 主要用於資料分析和繪圖，重點是測試結果
- 配置參數已在備註欄位中部分體現（特別是 KCP 參數）
- Excel 和 Markdown 報表提供更好的配置參數展示

### 需要修改的檔案清單

| 檔案路徑 | 修改位置 | 修改內容 | 優先級 |
|---------|---------|---------|-------|
| `/home/user/congestion-sim/bench/reports.py` | 第 178-195 行 | 擴展 `_create_config_dataframe()` 方法，增加所有配置參數 | **高** |
| `/home/user/congestion-sim/bench/reports.py` | 第 257-269 行 | 擴展 `_generate_markdown_content()` 中的測試設定區段 | **高** |
| 無 | - | CSV 報表維持現狀，不做修改 | 低 |

### 實作步驟建議

1. **備份現有檔案**
   ```bash
   cp bench/reports.py bench/reports.py.backup
   ```

2. **修改 Excel 配置工作表**
   - 編輯 `bench/reports.py` 第 178-195 行
   - 實作上述的 `_create_config_dataframe()` 增強版本
   - 測試 Excel 報表生成

3. **修改 Markdown 配置區段**
   - 編輯 `bench/reports.py` 第 257-269 行
   - 實作上述的測試設定子區段
   - 測試 Markdown 報表生成

4. **執行完整測試**
   ```bash
   # 執行快速測試（單一協定、單一情境）
   bash scripts/run_all.sh \
       --only-protos TCP \
       --only-delays 10 \
       --only-losses 0.0

   # 檢查生成的報表
   # - results/run_YYYYMMDD_HHMMSS/benchmark_report_*.md
   # - results/run_YYYYMMDD_HHMMSS/benchmark_results_*.xlsx
   ```

5. **驗證報表內容**
   - 檢查 Excel Configuration 工作表是否包含所有配置參數
   - 檢查 Markdown 測試設定區段是否完整且格式正確
   - 確認分組和排版符合預期

6. **（可選）增加格式化與樣式**
   - 使用 openpyxl 為 Excel 增加樣式（粗體標題、顏色分組）
   - 調整欄寬以適應內容
   - 為 Markdown 增加摺疊區段（如果需要）

### 相容性考量

- **向後相容**：修改不影響現有的測試結果欄位，只是增強配置展示
- **Pydantic 驗證**：所有配置參數都透過 TestConfig 模型驗證，保證資料有效性
- **可選參數處理**：使用 `or` 運算子處理可能為空的欄位（如 filter_expression）
- **型別轉換**：適當格式化布林值、列表等非字串型別

### 進階優化建議（可選）

1. **Excel 樣式強化**
   ```python
   from openpyxl.styles import Font, Alignment, PatternFill

   # 在 generate_excel_report() 中增加樣式設定
   workbook = writer.book
   config_sheet = workbook['Configuration']

   # 為分組標題設定粗體和背景色
   for row in config_sheet.iter_rows():
       if row[0].value and row[0].value.startswith('==='):
           row[0].font = Font(bold=True, size=12)
           row[0].fill = PatternFill(start_color='D9EAD3', end_color='D9EAD3', fill_type='solid')
   ```

2. **Markdown 摺疊區段**
   ```markdown
   <details>
   <summary><b>KCP 協定配置</b></summary>

   | 設定項目 | 值 |
   |---------|-----|
   | MTU | 1400 |
   ...

   </details>
   ```

3. **配置參數驗證報告**
   - 在報表中增加「配置驗證」區段
   - 標記非預設值的參數
   - 顯示參數有效範圍和實際值

4. **配置比較功能**
   - 支援載入多個測試運行的報表
   - 自動比較配置差異
   - 生成配置變更摘要

## 歷史背景

### 現有實作歷史

根據程式碼結構分析，CongestionSim 系統的報表生成模組經歷了以下演進：

1. **初始版本**：基本的 CSV 匯出功能，包含測試結果資料
2. **Markdown 支援**：增加人類可讀的 Markdown 報表格式
3. **Excel 多工作表**：實作 Excel 報表，包含 Summary、Detailed Results、Configuration、Protocol Comparison 四個工作表
4. **配置整合**：在 Excel 的 Configuration 工作表中整合部分配置參數（12 項）

### 當前狀態

- **完成度**：Excel 報表已有良好的基礎，包含獨立的 Configuration 工作表
- **覆蓋度**：配置參數覆蓋約 50%（12/24 項主要配置）
- **缺口**：缺少網路埠配置、KCP 詳細配置、部分監控配置

## 相關研究

### 類似系統的配置參數報表實作

- **iperf3**：在輸出開頭包含完整的測試參數摘要
- **netperf**：支援 `-o` 參數自訂輸出欄位，包括配置參數
- **JMeter**：HTML 報表包含獨立的 Configuration 區段

### 最佳實務

1. **配置參數獨立區段**：將配置與結果分離，便於閱讀和理解
2. **分組組織**：按功能或類別分組配置參數
3. **多格式支援**：不同格式（CSV、MD、Excel）適應不同用途
4. **可追溯性**：確保報表包含完整的測試環境資訊，便於重現

## 開放問題

1. **配置參數的最佳分組方式**：是否需要調整分組邏輯？
2. **Excel 樣式需求**：是否需要增加顏色、字型等視覺樣式？
3. **Markdown 詳細程度**：是否所有子區段都需要獨立表格？還是部分可以合併？
4. **CSV 報表策略**：是否需要產生獨立的配置 CSV 檔案？
5. **配置變更追蹤**：未來是否需要在報表中標記非預設值的配置？

## 總結

CongestionSim 系統已具備完善的配置管理和報表生成架構，將配置參數整合到報表的基礎已經存在。只需在 `bench/reports.py` 中增強現有的報表生成方法，即可實現完整的配置參數展示。建議優先處理 Excel 和 Markdown 報表，CSV 報表維持現狀。

---

**研究完成日期**：2025-10-16
**文件版本**：1.0
**下次更新建議**：實作完成後更新，記錄實際修改內容和遇到的問題
