# CongestionSim - TCP/KCP 網路壅塞效能模擬測試

<div align="center" style="margin:1rem 0;">
  <img src="./assets/logo.png" alt="congestion-sim logo" style="display:block; margin:0 auto;"/>
</div>

一套完整的網路協定效能測試系統，專為 Linux (CentOS) 環境設計，用於評估 TCP 和 KCP（Normal/Fast 模式）在各種網路條件下的效能表現。

## 功能特色

- **完整測試矩陣**：3 種協定 × 2 種延遲 × 2 種封包遺失率 = 12 種測試情境
- **支援協定**：TCP、KCP Normal 模式、KCP Fast 模式
- **網路模擬**：使用 Python 實作的 NetEm 中繼器，可設定延遲、封包遺失率和抖動
- **完整效能指標**：RTT 統計（P50/P99/最大值）、吞吐量、協定額外負擔、CPU 使用率
- **即時監控**：使用 scapy 進行封包擷取、使用 psutil 監控 CPU
- **多種輸出格式**：CSV、Markdown、Excel 報告，包含詳細分析
- **完整可追溯性**：JSON 日誌、時間序列資料、pcap 檔案，可完整重現測試
- **Linux 最佳化**：使用 uvloop 提供高效能 asyncio，專為 CentOS 7/8/Stream 設計

## 系統需求

### 作業系統
- **Linux (CentOS 7/8/Stream)** - 主要目標平台
- **Python 3.10+** - 需要現代化 asyncio 功能
- **記憶體**：建議 4GB 以上
- **網路**：封包擷取需要提升權限

### 系統相依套件
```bash
# CentOS/RHEL
sudo dnf install -y libpcap-devel tcpdump gcc make python3-devel

# 封包擷取權限：
sudo dnf install -y wireshark
sudo usermod -a -G wireshark $USER
```

### 安裝 Python 3.10+

CentOS 8 推薦安裝更高版本的 Python 是用原始碼的方式，這裡以 `3.12.7` 為例

```bash
# 安裝依賴
sudo dnf -y groupinstall "Development Tools"
sudo dnf install -y \
  gcc gcc-c++ make wget tar \
  zlib-devel bzip2 bzip2-devel xz xz-devel \
  readline-devel ncurses-devel sqlite sqlite-devel \
  openssl-devel libffi-devel gdbm-devel libuuid-devel \
  tk-devel tcl-devel

# 下載原始碼
wget https://www.python.org/ftp/python/3.12.7/Python-3.12.7.tgz
tar xvf Python-3.12.7.tgz
cd Python-3.12.7

# 編譯 Python (會花一點時間)
sudo rm -rf /opt/python3.12
make distclean || true
./configure --prefix=/opt/python3.12 --with-openssl=/usr --with-lto
make -j"$(nproc)"
sudo make altinstall # 避免覆蓋系統 Python

# 設置軟連結
sudo ln -sf /opt/python3.12/bin/python3.12 /usr/local/bin/python3.12
sudo ln -sf /opt/python3.12/bin/pip3 /usr/local/bin/pip3.12
/opt/python3.12/bin/python3.12 -m ensurepip --upgrade
/opt/python3.12/bin/python3.12 -m pip install --upgrade pip setuptools wheel

# 確認安裝完成
python3.12 -V
pip3.12 list
which python3.12

# 確認可以執行
/opt/python3.12/bin/python3.12 -m test --list-tests | head -n1  # 快速看能跑起
/opt/python3.12/bin/python3.12 - <<'PY'
import ssl, hashlib, bz2, readline, ctypes, sqlite3, uuid
print("OK: core modules present")
PY
```

## 快速開始

### 1. 環境設定
```bash
# 複製專案並設定
git clone <repository-url>
cd congestion-sim

# 建立 Python 虛擬環境
/opt/python3.12/bin/python3.12 -m venv venv
source venv/bin/activate
pip install -r requirements.txt

# 建立專案的測試環境
./scripts/setup_env.sh
```

### 2. 組態設定
檢視並自訂 `config.yml`：
```yaml
# 測試時間設定
duration_sec: 60       # 主要測試時間
warmup_sec: 10         # 暖機時間
cooldown_sec: 5        # 冷卻時間

# 流量參數
payload_bytes: 1024        # 訊息大小
target_goodput_mbps: 20.0  # 目標吞吐量

# 測試矩陣
matrix:
  delays_ms: [10, 100]     # 模擬延遲
  losses: [0.0, 0.05]      # 封包遺失率（0%, 5%）
  protos: ["TCP", "KCP_NORMAL", "KCP_FAST"]
```

### 3. 執行完整測試套件
```bash
# 啟動虛擬環境
source venv/bin/activate

# 用 root 執行完整測試矩陣
sudo -E ./scripts/run_all.sh

# 或直接執行協調器
python -m bench.orchestrator --config config.yml
```


### 4. 檢視結果
結果會儲存在 `results/` 下的時間戳記目錄中：
- **CSV**：`results/run_YYYYMMDD_HHMMSS/csv/benchmark_results_*.csv`
- **Markdown**：`results/run_YYYYMMDD_HHMMSS/benchmark_report_*.md`
- **Excel**：`results/run_YYYYMMDD_HHMMSS/benchmark_results_*.xlsx`
- **日誌**：`results/run_YYYYMMDD_HHMMSS/logs/`
- **封包擷取檔**：`results/run_YYYYMMDD_HHMMSS/raw_pcaps/`

## 使用範例

### 基本使用
```bash
# 使用預設組態執行
python -m bench.orchestrator --config config.yml

# 僅執行特定協定
python -m bench.orchestrator --config config.yml --only-protos TCP KCP_FAST

# 執行特定網路條件
python -m bench.orchestrator --config config.yml --only-delays 100 --only-losses 0.05

# 重複測試以確保統計顯著性
python -m bench.orchestrator --config config.yml --repeat 3
```

### 進階使用
```bash
# 自訂輸出檔案
python -m bench.orchestrator \
  --config config.yml \
  --out-csv results/custom_results.csv \
  --out-md results/custom_report.md \
  --out-excel results/custom_results.xlsx

# Loopback 測試（單機測試）
python -m bench.orchestrator --config config.yml --interface lo

# 除錯模式（詳細日誌）
python -m bench.orchestrator --config config.yml --log-level DEBUG
```

### 腳本使用
```bash
# 完整自動化執行
./scripts/run_all.sh --config config.yml --output /data/results

# 篩選測試執行
./scripts/run_all.sh --only-protos "KCP_FAST" --only-delays "100"

# 測試執行（顯示將執行的內容）
./scripts/run_all.sh --dry-run
```

## 測試結果格式

### CSV 輸出
```csv
協定,模擬延遲(ms),網路丟包率(%),P50延遲(ms),P99延遲(ms),最大延遲(ms),延遲標準差(ms),應用吞吐率(Mbps),協定層頻寬額外負擔,平均CPU佔用率(%),備註
TCP,10,0.0,20.5,25.3,45.2,3.1,19.8,1.04,12.3,"app_pps=2000.0; client=15.20%, server=9.80%"
KCP_NORMAL,10,0.0,22.1,28.7,52.1,4.2,19.5,1.12,18.5,"nodelay=0, interval=40, resend=0, nc=0; app_pps=1950.0; client=22.10%, server=14.90%"
KCP_FAST,10,0.0,18.9,24.1,38.5,2.8,19.9,1.08,21.2,"nodelay=1, interval=10, resend=2, nc=1; app_pps=1990.0; client=25.30%, server=17.10%"
```

### 關鍵指標說明
- **P50/P99 延遲**：第 50/99 百分位數 RTT（毫秒）
- **應用吞吐率**：應用層有效吞吐量（Mbps）
- **協定層頻寬額外負擔**：線路位元組與應用層負載位元組的比值
- **平均 CPU 佔用率**：客戶端與伺服器端 CPU 使用率的最大值

## 系統架構

```
┌─────────────────────────────────────────────────────────────┐
│                      協調器 (Orchestrator)                   │
│                   (測試協調與結果收集)                         │
└─────────────────────────────────────────────────────────────┘
                            │
          ┌─────────────────┼─────────────────┐
          ▼                 ▼                 ▼
    ┌──────────┐      ┌──────────┐     ┌──────────┐
    │  伺服器   │◄────►│  中繼器   │◄───►│  客戶端   │
    │(TCP/KCP) │      │ (NetEm)  │     │ (流量)   │
    └──────────┘      └──────────┘     └──────────┘
                           │
                           ▼
                    ┌──────────────┐
                    │  封包擷取     │
                    │   (pcap)     │
                    └──────────────┘
```

### 元件說明
1. **Echo 伺服器**：TCP 和 KCP 伺服器，回傳所有接收到的資料
2. **流量客戶端**：同時產生資料串流和 RTT 探測封包
3. **NetEm 中繼器**：基於 Python 的網路模擬器，套用延遲/封包遺失/抖動
4. **封包擷取**：即時封包擷取，用於線路層級統計
5. **協調器**：協調所有元件並收集效能指標

## 組態設定參考

### 測試時間設定
```yaml
duration_sec: 60          # 主要測試時間
warmup_sec: 10           # 暖機時間（不計入結果）
cooldown_sec: 5          # 冷卻時間（不計入結果）
```

### 流量產生
```yaml
payload_bytes: 1024              # 每個資料訊息的大小
target_goodput_mbps: 20.0       # 目標應用層吞吐量
rtt_probe_interval_ms: 100      # RTT 探測封包的間隔
```

### KCP 組態
```yaml
kcp:
  mtu: 1400                     # 最大傳輸單元
  snd_wnd: 128                  # 傳送視窗大小
  rcv_wnd: 512                  # 接收視窗大小

  normal:                       # KCP Normal 模式
    nodelay: 0
    interval: 40
    resend: 0
    nc: 0

  fast:                         # KCP Fast 模式
    nodelay: 1
    interval: 10
    resend: 2
    nc: 1
```

### 測試矩陣
```yaml
matrix:
  delays_ms: [10, 100]          # 單向延遲（毫秒）
  losses: [0.0, 0.05]           # 封包遺失率（0-1.0）
  protos: ["TCP", "KCP_NORMAL", "KCP_FAST"]
```

### 系統監控
```yaml
cpu_sample_interval_ms: 500     # CPU 取樣間隔
capture:
  interface: "lo"               # 封包擷取的網路介面
  include_eth_header: true      # 在線路位元組中包含乙太網路標頭
```

## 效能調校

### Linux 最佳化
```bash
# Socket 緩衝區調校
echo 'net.core.rmem_max = 134217728' >> /etc/sysctl.conf
echo 'net.core.wmem_max = 134217728' >> /etc/sysctl.conf
sysctl -p

# CPU 親和性（選用）
taskset -c 0-3 python -m bench.orchestrator --config config.yml

# 停用不必要的服務
systemctl stop firewalld NetworkManager
```

### 應用程式最佳化
- **uvloop**：自動啟用，提供 2-4 倍 asyncio 效能提升
- **Loopback 測試**：單機測試使用 `interface: "lo"`
- **降低精度**：降低 `cpu_sample_interval_ms` 以減少額外負擔

## 疑難排解

### 常見問題

**封包擷取權限被拒絕**
```bash
# 解決方案 1：設定 capabilities
sudo setcap cap_net_raw,cap_net_admin+eip $(which python3)

# 解決方案 2：使用 sudo 執行
sudo python -m bench.orchestrator --config config.yml

# 解決方案 3：加入 wireshark 群組
sudo usermod -a -G wireshark $USER
# 登出後重新登入
```

**ModuleNotFoundError: No module named 'bench'**
```bash
# 確保虛擬環境已啟動
source venv/bin/activate

# 安裝相依套件
pip install -r requirements.txt
```

**連接埠已被使用**
```bash
# 檢查執行中的程序
ps aux | grep python
pkill -f bench

# 或在 config.yml 中變更連接埠
server_port: 9010
relay_port: 9011
```

**CPU 使用率過高**
```bash
# 增加取樣間隔
cpu_sample_interval_ms: 1000
rtt_probe_interval_ms: 200

# 降低目標吞吐量
target_goodput_mbps: 10.0
```

### SELinux 問題
```bash
# 檢查狀態
getenforce

# 暫時停用（用於測試）
sudo setenforce 0

# 或為正式環境設定政策
```

### KCP 問題
如果無法取得 KCP Python 綁定，系統會使用模擬實作來測試框架。要使用真實的 KCP：

```bash
# 安裝 KCP 綁定（如果有提供）
pip install ikcp

# 或使用替代實作
pip install kcp-python

# 檢查日誌中與 KCP 相關的警告
```

## 測試

### 單元測試
```bash
# 執行所有測試
python -m pytest tests/

# 執行特定測試模組
python -m pytest tests/test_models.py -v
python -m pytest tests/test_metrics.py -v
python -m pytest tests/test_relay.py -v

# 執行涵蓋率測試
pip install pytest-cov
python -m pytest tests/ --cov=bench --cov-report=html
```

### 整合測試
```bash
# 執行整合測試（需要提升權限）
sudo python -m pytest tests/test_integration.py -v

# 測試特定元件
python -m pytest tests/test_integration.py::TestBasicIntegration::test_tcp_echo_basic -v
```

### 驗證測試
```bash
# 使用固定種子測試可重現性
python -m bench.orchestrator --config config.yml --repeat 3

# 驗證基準效能（TCP，無損傷）
python -m bench.orchestrator --config config.yml --only-protos TCP --only-delays 0 --only-losses 0.0
```

## 開發

### 專案結構
```
congestion-sim/
├── bench/                    # 主要套件
│   ├── orchestrator.py      # 測試協調器
│   ├── server_tcp.py        # TCP echo 伺服器
│   ├── server_kcp.py        # KCP echo 伺服器
│   ├── client.py            # 流量客戶端
│   ├── relay.py             # NetEm 中繼器
│   ├── capture.py           # 封包擷取
│   ├── metrics.py           # 效能指標計算
│   ├── models.py            # 資料模型
│   ├── utils.py             # 工具程式
│   ├── reports.py           # 報告產生
│   └── logging_system.py    # 增強日誌系統
├── scripts/                 # 工具腳本
│   ├── setup_env.sh         # 環境設定
│   └── run_all.sh           # 完整測試執行器
├── tests/                   # 測試套件
├── results/                 # 輸出目錄
├── config.yml              # 預設組態
└── requirements.txt        # Python 相依套件
```

### 新增協定
1. 在 `bench/server_<protocol>.py` 實作伺服器
2. 在 `bench/client.py` 新增客戶端支援
3. 更新 `bench/models.py` 中的 `Protocol` 列舉
4. 在 `TestConfig` 新增組態選項

### 新增效能指標
1. 擴充 `bench/models.py` 中的資料模型
2. 在 `bench/metrics.py` 實作計算邏輯
3. 更新 `bench/reports.py` 中的報告產生
4. 在 `tests/test_metrics.py` 新增測試

## 貢獻

### 開發環境設定
```bash
# 複製儲存庫
git clone <repository-url>
cd congestion-sim

# 設定開發環境
./scripts/setup_env.sh

# 安裝開發相依套件
pip install pytest pytest-cov black isort mypy

# 執行提交前檢查
black bench/ tests/
isort bench/ tests/
mypy bench/ --ignore-missing-imports
python -m pytest tests/
```

### 程式碼風格
- **Black**：程式碼格式化
- **isort**：import 排序
- **Type hints**：提供更好的程式碼文件
- **完整測試**：新功能必須包含測試

### 提交變更
1. Fork 儲存庫
2. 建立功能分支：`git checkout -b feature-name`
3. 進行變更並撰寫測試
4. 執行測試套件：`pytest tests/`
5. 提交 pull request

## 授權條款

本專案採用 MIT 授權條款 - 詳見 [LICENSE](LICENSE) 檔案。

## 引用

如果您在研究中使用 CongestionSim，請引用：

```bibtex
@software{congestion_sim,
  title={CongestionSim: TCP/KCP 網路壅塞效能測試系統},
  year={2024},
  url={https://github.com/example/congestion-sim},
  note={完整的網路協定評估效能測試系統}
}
```
