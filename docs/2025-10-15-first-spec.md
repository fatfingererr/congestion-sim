一、測試矩陣（對應你的表格）

協定：TCP, KCP(Normal), KCP(Fast)

模擬延遲（單向）：10ms, 100ms

網路丟包率（單向）：0%, 5%

共 3 × 2 × 2 = 12 組情境（與表格 12 列一致）

注意：延遲統一用 RTT（往返時間）統計。因為我們對單向各加一半的延遲（例如 10ms 單向 ≈ 20ms RTT 的基線，尚未含排隊與擁塞造成的抖動），最終仍以實測 RTT 分佈（P50 / P99 / Max / Std）作為輸出。

二、量測指標與嚴格定義（對應欄位）

P50 延遲、P99 延遲、最大延遲、延遲標準差

定義：在持續負載期間，用「RTT 探針」測得的往返延遲樣本的統計值。

產生方式：用應用層「Ping 流」（內嵌 sequence/timestamp）與資料流同時傳送，伺服器回 echo，客戶端計算 RTT。

應用層吞吐率（「應用吞包率」欄位）

定義：有效負載（payload，不含任何協定頭）在測試期間的平均吞吐量（Mbps）與封包率（pps）。

將兩者都輸出：app_goodput_mbps（主要寫入表格）、app_pps（可做備註）。

協定層帶寬開銷（「協定層帶寬開銷」欄）

定義：IP 層「實際上線流量」與應用層有效負載的比值：

開銷比 = total_wire_bytes / total_app_payload_bytes


量測方法：以 pcap 抓整段測試的IP 層收/發 bytes（含 TCP/UDP/IP header；是否含乙太頭按需在 config 設定，預設不含乙太頭）。

平均 CPU 佔用率（「平均 CPU 佔用率」欄）

定義：測試期間 client 與 server 兩個進程的 CPU 平均占用（%）。表格欄位填較高者，並於報告欄附註兩端分別的均值。

備註要求對應
(1) 皆使用 RTT 為標準 → 本 spec 以 RTT 探針統一延遲統計。
(2) 在持續數據流負載下進行 → 有「資料流」與「RTT 探針」並行且全程不間斷。
(3) 紀錄 KCP 參數、數據流 → 於結果檔寫入 KCP 參數（nodelay/interval/resend/nc、mtu、rcvwnd/sndwnd 等）與每秒流量。
(4) 開銷比 → 以上公式，以 pcap 實測 bytes 計算。

三、系統架構（四個進程/模組）

Echo Server（TCP / KCP）

負責回應資料流與 RTT 探針（原封不動 echo）。

KCP 版本需可設定：

mode=normal/fast（對應 ikcp：nodelay, interval, resend, nc）

mtu, snd_wnd, rcv_wnd

Traffic Client

兩條邏輯流同時發送：

Data Stream：固定大小 message（如 1024B，可在 config 設定）以固定速率或固定總吞吐目標（Mbps）持續灌流。

RTT Probe Stream：每 probe_interval_ms 發送一個帶 timestamp 的探針，回來即記一筆 RTT。

收集端到端成功回包量，累計 total_app_payload_bytes。

NetEm Relay（純 Python 中繼）

避免需要 root/tc。跑在 client 與 server 中間的雙向代理，對每個方向實施：

固定延遲（單向）：delay_ms

丟包率（單向）：loss_rate

抖動（可選）：jitter_ms（預設 0）

對 TCP 與 UDP（KCP）通用。

注意：雖是用應用層代理實現，但測量仍以 pcap 於 Relay 兩側網卡（或 RawSocket/loopback）擷取 IP bytes 作為「協定層實際流量」。

Orchestrator（測試編排器）

讀取 config.yml，逐一跑完 12 組情境。

啟/停 Server、Relay、Client；開始/停止 pcap；彙總指標；輸出報表（CSV/Markdown/Excel）。

四、依賴與開發建議

Python 3.10+

套件建議：

asyncio（核心 IO）

uvloop（可選，加速 Linux/macOS）

psutil（CPU 量測）

scapy 或 pyshark（pcap 擷取與解析）

pydantic（設定驗證）

pandas（結果彙整/輸出）

KCP 實作：採用 Python 綁定的 ikcp（常見套件名：kcp 或 ikcp，以實際可用者為準）。若套件不可用，備援方案是在同專案附上已編譯的 C 擴充或以 Ḡo/Cpp 的小型 sidecar 提供 KCP socket，Python 走 UDP 封裝呼叫（預留 adapter 介面）。

pcap 權限：

Linux 建議以 scapy 的 sniff() 或安裝 dumpcap（可無 root）。

Windows 可用 Npcap + pyshark。

五、專案結構
tcp-kcp-encap-benchmark/
├─ README.md
├─ config.yml
├─ bench/
│  ├─ orchestrator.py
│  ├─ relay.py              # NetEm Relay（延遲/丟包/抖動）
│  ├─ server_tcp.py
│  ├─ server_kcp.py
│  ├─ client.py
│  ├─ kcp_adapter.py        # 封裝 KCP 參數設定（Normal/Fast）
│  ├─ capture.py            # pcap 控制與 bytes 統計
│  ├─ metrics.py            # RTT 統計、吞吐、CPU、開銷比計算
│  └─ models.py             # Pydantic 設定/資料模型
├─ results/
│  ├─ raw_pcaps/            # 每輪測試 pcap
│  ├─ logs/                 # KCP/TCP runtime 日誌
│  ├─ csv/
│  └─ report.md
└─ scripts/
   └─ run_all.sh

六、設定檔 config.yml（示例）
duration_sec: 60               # 每個情境持續時間（建議 60~120s）
warmup_sec: 10                 # 前段 warmup 不計入統計
cooldown_sec: 5

payload_bytes: 1024            # 單筆資料流 payload 大小
target_goodput_mbps: 20        # 目標應用層吞吐（Client 以速率整流器達成）
rtt_probe_interval_ms: 100     # 探針間隔

capture:
  include_eth_header: false    # 協定層 bytes 計算是否含乙太層

kcp:
  mtu: 1400
  snd_wnd: 128
  rcv_wnd: 512
  normal:    { nodelay: 0, interval: 40, resend: 2,  nc: 1 }
  fast:      { nodelay: 1, interval: 10, resend: 2,  nc: 1 }

matrix:
  delays_ms: [10, 100]         # 單向
  losses: [0.0, 0.05]          # 單向
  protos: ["TCP", "KCP_NORMAL", "KCP_FAST"]

cpu_sample_interval_ms: 200
log_level: INFO

七、關鍵流程（偽碼）

Orchestrator

for proto in protos:
  start server(proto, kcp_params_from_config(proto))
  for delay in delays_ms:
    for loss in losses:
      start relay(delay=delay, loss=loss)
      start packet_capture()  # 在 relay 的 client-side 介面抓
      wait warmup_sec
      start client(
        proto=proto, payload_bytes, target_goodput_mbps,
        rtt_probe_interval_ms
      )
      run for duration_sec
      stop client
      stop packet_capture()
      collect:
        - rtt_samples (P50/P99/Max/Std)
        - app_goodput_mbps & pps
        - wire_bytes (from pcap)
        - app_payload_bytes
        - cpu_avg_client, cpu_avg_server
        - kcp_params (若為 KCP)
      compute:
        overhead_ratio = wire_bytes / app_payload_bytes
        cpu_avg = max(cpu_avg_client, cpu_avg_server)
      append CSV row with:
        協定, 模擬延遲, 網路丟包率,
        P50 延遲, P99 延遲, 最大延遲, 延遲標準差,
        應用吞吐率(Mbps), 協定層帶寬開銷, 平均CPU佔用率,
        以及備註欄（實際 KCP 參數、平均 pps 等）
      stop relay
  stop server
generate report.md / xlsx


Client – 負載與探針並行

spawn task send_data_stream()     # 以 token bucket 控速，達成目標 Mbps
spawn task send_rtt_probes()
spawn task recv_loop()            # 收到 echo 後累加 bytes，探針回來計算 RTT


Relay – NetEm（雙向）

on recv from client:
  if random() < loss: drop
  else: delay(delay_ms + jitter()) then forward to server
on recv from server:
  同上


Capture – 協定層 bytes

用 pcap 在 Relay client-facing 介面抓特定連線的封包（以 {src, dst, port} 過濾）。

彙總 IP payload + L4 header + IP header（是否含乙太頭由 include_eth_header 控制）。

輸出 wire_bytes_tx, wire_bytes_rx 與總和 wire_bytes_total。

Metrics – RTT 統計

過濾 warmup/cooldown 之外的探針樣本。

輸出 p50_ms, p99_ms, max_ms, std_ms。

CPU 量測

以 psutil.Process(pid).cpu_percent(interval=...) 週期取樣，期間平均。

八、KCP 參數對映（Normal / Fast）

Normal（建議預設）
ikcp_nodelay(0, 40, 2, 1) → nodelay=0, interval=40ms, resend=2, nc=1

Fast（低延遲、激進重傳）
ikcp_nodelay(1, 10, 2, 1) → nodelay=1, interval=10ms, resend=2, nc=1

其餘：mtu=1400, snd_wnd=128, rcv_wnd=512（可在 config.yml 調整）

務必在結果 CSV 的「備註」欄寫入實際使用參數。

九、輸出格式（對應你的表格）

CSV 欄位（第一列標題）：

協定,模擬延遲,網路丟包率,
P50延遲(ms),P99延遲(ms),最大延遲(ms),延遲標準差(ms),
應用吞吐率(Mbps),協定層帶寬開銷,平均CPU佔用率(%),
備註(KCP參數/pps/觀測說明)


其中「協定層帶寬開銷」= wire_bytes_total / total_app_payload_bytes（保留 3 位小數）。

平均 CPU 取 client/server 較大者，備註欄同時補充 client=..%, server=..%。

十、日誌與可追溯性

results/logs/：每輪一個 JSON Log，包含：

測試 ID、開始/結束時間、proto、delay/loss、seed

KCP 參數

每秒 app payload bytes、wire bytes（Tx/Rx 分開）

每秒 RTT 簡要統計（p50/p99/max）

每秒 CPU 取樣

results/raw_pcaps/：每輪對應一個 pcap，檔名含 proto/延遲/丟包/時間戳。

十一、驗證與校正

基線驗證：TCP @ 10ms/0% 時，P50 RTT 應接近 ~20ms（加上排隊與處理略高），若偏差過大，檢查：

RTT 探針是否被資料流淹沒（可提高探針優先權或獨立 UDP port）。

Relay 延遲是否單向各自生效。

守恆檢查：overhead_ratio >= 1.0 必然成立；若 <1，代表 app bytes 統計或 pcap filter 有誤。

再現性：允許 --seed 控制丟包亂數；每組情境至少重複 3 次取平均/誤差（可選）。

十二、執行指令範例
# 啟動 orchestrator 一鍵跑完整矩陣
python -m bench.orchestrator --config config.yml --out results/csv/summary.csv

# 只跑 KCP(Fast) @ 100ms/5%
python -m bench.orchestrator --config config.yml \
  --only-protos KCP_FAST --only-delays 100 --only-losses 0.05

十三、與 Proxy-Mito / Proxy-RM 的對接（可選）

若要評估「封包通用性/兼容性」，可把 被測 Server 換成你的 Proxy（或把 Relay 放前/後測不同部署），Echo Server 保留在其後端。Orchestrator 需多一層 target_host/port 轉發設定即可。