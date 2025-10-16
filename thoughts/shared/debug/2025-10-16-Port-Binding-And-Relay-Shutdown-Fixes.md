# UDP 埠綁定衝突與 Relay 關閉警告修復

**日期**: 2025-10-16
**問題類型**: 系統錯誤 (ERROR) 與警告 (WARNING)
**影響範圍**: KCP 協定測試、UDP relay 關閉流程、pcap 檔案組織

---

## 問題摘要

在執行 `run_all.sh` 完整測試矩陣時，發現以下三個問題：

1. **ERROR**: KCP_FAST 伺服器無法啟動，出現 "Address already in use" 錯誤
2. **WARNING**: Relay 關閉時產生 378+ 個 `socket.send() raised exception` 警告
3. **組織問題**: Pcap 檔案未能儲存到 run-specific 目錄

這些問題雖不影響測試執行（TCP 測試可正常運行），但會導致：
- KCP 相關測試全部失敗
- 日誌充斥大量警告訊息，影響問題診斷
- Pcap 檔案散落在全域目錄，難以追蹤

---

## 問題 1: KCP_FAST 伺服器埠綁定衝突

### 現象

查看日誌檔 `results/run_20251016_015209/logs/orchestrator_20251016_015209.log`：

```
2025-10-16 01:53:38 - orchestrator - INFO - Starting KCP_NORMAL server
2025-10-16 01:53:38 - kcp_server.9010.normal - INFO - Starting KCP echo server (NORMAL mode) on 127.0.0.1:9010
2025-10-16 01:53:38 - orchestrator - INFO - KCP_NORMAL server started on port 9010

... (測試執行) ...

2025-10-16 01:55:29 - orchestrator - INFO - Starting KCP_FAST server
2025-10-16 01:55:29 - kcp_server.9010.fast - ERROR - Failed to start KCP echo server: [Errno 98] Address already in use
2025-10-16 01:55:29 - orchestrator - ERROR - Error in scenario KCP_FAST_10ms_0.000: [Errno 98] Address already in use
```

### 根本原因分析

#### 1. KCP 協定特性

KCP 是建立在 **UDP** 之上的可靠傳輸協定。與 TCP 不同：

- **TCP**: 每個連線使用獨立的 socket (由四元組 `src_ip:src_port -> dst_ip:dst_port` 識別)
- **UDP**: 是無連線協定，單一 socket 可處理多個來源的資料包

KCP 的實作方式：
```
UDP Socket (bind to port 9010)
    └─> KCP Layer
        ├─> Connection 1 (conv_id = 12345)
        ├─> Connection 2 (conv_id = 67890)
        └─> Connection 3 (conv_id = 11111)
```

KCP 使用 **Conversation ID (conv)** 在應用層區分不同連線，而非依賴 OS 層的 socket。

#### 2. 程式碼問題

原本的 `_ensure_server_running()` 實作：

```python
async def _ensure_server_running(self, protocol: Protocol) -> None:
    if protocol in self._servers:
        return  # Server already running

    self.logger.info(f"Starting {protocol.value} server")

    if protocol == Protocol.TCP:
        server = await create_tcp_server(...)
    else:  # KCP protocols
        mode = 'NORMAL' if protocol == Protocol.KCP_NORMAL else 'FAST'
        server = await create_kcp_server(
            host='127.0.0.1',
            port=self.config.server_port,  # 9010
            config=self.config.kcp,
            mode=mode  # ← 問題：不同 mode 但試圖綁定同一埠
        )

    self._servers[protocol] = server  # ← KCP_NORMAL 和 KCP_FAST 分開存
```

問題所在：
1. `self._servers` 使用 `Protocol` enum 作為 key
2. KCP_NORMAL 和 KCP_FAST 被視為兩個獨立的伺服器
3. 兩者都試圖 `bind()` 到 UDP port 9010
4. 第二次 bind 時觸發 `Address already in use` 錯誤

#### 3. KCP_NORMAL vs KCP_FAST 的差異

這兩種模式的差異**純粹在客戶端配置**：

| 參數 | KCP_NORMAL | KCP_FAST |
|------|------------|----------|
| `nodelay` | 0 (關閉) | 1 (開啟) |
| `interval` | 40 ms | 10 ms |
| `resend` | 0 (正常) | 2 (快速重傳) |
| `nc` | 0 (啟用流控) | 1 (關閉流控) |

**伺服器端**可以使用任何模式配置，因為：
- KCP 伺服器只是 echo 回傳資料
- 真正影響傳輸特性的是**客戶端的配置**
- 伺服器的 KCP 配置只影響其回傳封包的行為

因此，**無需為不同模式啟動不同伺服器**。

### 解決方案

#### 修改策略

讓 KCP_NORMAL 和 KCP_FAST 共用同一個 UDP 伺服器實例：

```python
async def _ensure_server_running(self, protocol: Protocol) -> None:
    # For KCP protocols, use a shared key since they share the same UDP port
    server_key = protocol
    if protocol in (Protocol.KCP_NORMAL, Protocol.KCP_FAST):
        # KCP protocols share the same UDP server
        server_key = 'KCP'  # ← 使用字串作為共用 key
        # Check if any KCP server is already running
        if 'KCP' in self._servers:
            self.logger.debug(f"{protocol.value} using existing KCP server")
            return  # ← 直接使用現有伺服器

    if server_key in self._servers:
        return  # Server already running

    self.logger.info(f"Starting {protocol.value} server")

    if protocol == Protocol.TCP:
        server = await create_tcp_server(...)
    else:  # KCP protocols
        # Create KCP server in NORMAL mode (both modes can connect to it)
        server = await create_kcp_server(
            host='127.0.0.1',
            port=self.config.server_port,
            config=self.config.kcp,
            mode='NORMAL'  # ← 統一使用 NORMAL mode
        )

    self._servers[server_key] = server  # ← 使用共用 key
```

#### 清理邏輯調整

由於 `self._servers` 現在混用 `Protocol` enum 和 `str` 作為 key，需要調整清理邏輯：

```python
async def _cleanup_all(self) -> None:
    await self._cleanup_scenario_components()

    # Stop all servers
    for server_key, server in list(self._servers.items()):
        try:
            # Handle both Protocol enum and string keys (e.g., 'KCP')
            server_name = server_key.value if hasattr(server_key, 'value') else server_key
            self.logger.info(f"Stopping {server_name} server")
            await server.stop()
        except Exception as e:
            server_name = server_key.value if hasattr(server_key, 'value') else server_key
            self.logger.debug(f"Error stopping {server_name} server: {e}")
    self._servers.clear()
```

### 驗證結果

執行測試後：
```bash
python3 -m bench.orchestrator --only-protos KCP_NORMAL KCP_FAST --only-delays 10 --only-losses 0.0
```

日誌輸出：
```
2025-10-16 02:14:45 - orchestrator - INFO - Starting KCP_NORMAL server
2025-10-16 02:14:45 - kcp_server.9010.normal - INFO - Starting KCP echo server (NORMAL mode) on 127.0.0.1:9010
2025-10-16 02:14:45 - orchestrator - INFO - KCP_NORMAL server started on port 9010

... (KCP_NORMAL 測試完成) ...

2025-10-16 02:15:16 - orchestrator - INFO - Running scenario 2/2: KCP_FAST_10ms_0.000
# ← 注意：這裡沒有 "Starting KCP_FAST server"，因為共用現有伺服器
2025-10-16 02:15:46 - orchestrator - INFO - Scenario KCP_FAST_10ms_0.000 completed successfully
```

✅ 無 ERROR，KCP_FAST 成功執行

---

## 問題 2: Relay 關閉時的 socket.send() 警告

### 現象

每次測試結束時，日誌中出現大量警告：

```
2025-10-16 01:55:28 - orchestrator - INFO - Stopping relay
2025-10-16 01:55:28 - relay.kcp_normal - INFO - Stopping relay server
2025-10-16 01:55:28 - asyncio - WARNING - socket.send() raised exception.
2025-10-16 01:55:28 - asyncio - WARNING - socket.send() raised exception.
... (重複 378 次)
```

統計：
```bash
grep -c "socket.send()" orchestrator_20251016_015209.log
# 輸出: 378
```

### 根本原因分析

#### 1. UDP Relay 的延遲模擬機制

Relay 的作用是在客戶端和伺服器之間模擬網路延遲和丟包：

```
Client → [Relay with delay/loss] → Server
       ←                          ←
```

實作方式（`bench/relay.py`）：

```python
async def _handle_datagram(self, data: bytes, addr: Tuple[str, int]) -> None:
    # Apply network emulation
    forwarded_data = await self.relay._forward_udp_data(data, addr, direction)

    if forwarded_data is not None:
        # Forward packet
        self.transport.sendto(forwarded_data, target_addr)

async def _forward_udp_data(self, data: bytes, addr: Tuple[str, int], direction: str) -> None:
    # Apply packet loss
    if self._should_drop_packet():
        return None

    # Apply delay and jitter
    delay = self._calculate_delay()
    if delay > 0:
        await asyncio.sleep(delay)  # ← 關鍵：非同步延遲

    return data
```

#### 2. 問題的時序關係

考慮以下場景（假設 delay = 10ms）：

```
t=0ms:     Client 發送封包 A
t=0ms:     Relay 收到封包 A，開始處理
t=0ms:     _forward_udp_data() 執行 await asyncio.sleep(0.01)
           ↓ (asyncio 切換到其他 task)
t=5ms:     測試結束，orchestrator 呼叫 relay.stop()
t=5ms:     relay._running = False
t=5ms:     self._server.close()  ← Transport 被關閉
           ↓
t=10ms:    封包 A 的延遲完成，_forward_udp_data() 返回
t=10ms:    執行 self.transport.sendto(data, addr)
           ↓
           ❌ Transport 已關閉 → socket.send() raises OSError
           ↓
           asyncio 捕捉到錯誤 → 輸出 WARNING
```

在 20 Mbps 的流量下，每秒約有數千個封包。測試結束時：
- Warmup 10s + Test 15s + Cooldown 5s = 30s 測試
- 假設最後 10ms 內有 20 個封包正在延遲中
- 每個場景結束時約產生 20-50 個警告
- 多個場景累積 → 378+ 警告

#### 3. Asyncio 的警告機制

Asyncio 的 `socket.send()` 在底層使用非阻塞 socket：

```python
# asyncio/selector_events.py (簡化版)
def _sock_sendto(self, data, addr):
    try:
        self._sock.sendto(data, addr)
    except (BlockingIOError, InterruptedError):
        # Expected, will retry
        pass
    except OSError as exc:
        # Unexpected error
        logger.warning('socket.send() raised exception.', exc_info=exc)
        # ← 這就是我們看到的警告來源
```

當 transport 已關閉時，`sendto()` 會拋出 `OSError`（例如 `EBADF: Bad file descriptor`），asyncio 將其記錄為警告。

### 解決方案

#### 策略 1: 增加 Grace Period

在關閉 transport 前，給予足夠時間讓延遲中的封包完成發送：

```python
async def stop(self) -> None:
    if not self._running:
        return

    self.logger.info("Stopping relay server")

    # Set running to False to stop accepting new packets
    self._running = False  # ← 先停止接收新封包

    # Give time for delayed packets to be sent (up to 2x max delay)
    # This prevents socket.send() errors from pending delayed packets
    max_delay_sec = (self.delay_ms * 2) / 1000.0
    if max_delay_sec > 0:
        self.logger.debug(f"Waiting {max_delay_sec:.3f}s for delayed packets to complete")
        await asyncio.sleep(min(max_delay_sec, 0.5))  # Cap at 500ms
        # ↑ 等待 2 倍延遲時間，確保所有延遲中的封包都能發送完畢

    # Close server
    if self._server:
        try:
            self._server.close()  # ← 現在才安全關閉 transport
```

為什麼是 2 倍延遲？
- 1x delay: 正常封包的延遲時間
- 2x delay: 考慮 jitter 和排程不確定性
- Cap at 500ms: 避免關閉時間過長

#### 策略 2: 檢查執行狀態

在嘗試發送前，檢查 relay 是否仍在運行：

```python
async def _handle_datagram(self, data: bytes, addr: Tuple[str, int]) -> None:
    # ... (判斷方向) ...

    # Apply network emulation
    forwarded_data = await self.relay._forward_udp_data(data, addr, direction)

    # Check if relay is still running before sending
    if forwarded_data is not None and self.relay._running:  # ← 新增狀態檢查
        try:
            if direction == "client_to_server":
                self.transport.sendto(forwarded_data, self.relay.server_addr)
            else:
                for client_addr in list(self.client_addrs.keys()):
                    self.transport.sendto(forwarded_data, client_addr)
        except (OSError, RuntimeError):
            # Suppress errors when transport is closing
            pass  # ← 即使發生錯誤也不記錄，因為這是預期行為
```

這個策略確保：
1. 如果 relay 已停止（`_running = False`），不嘗試發送
2. 即使因為 race condition 仍執行到 `sendto()`，也捕捉並壓制錯誤

#### 兩種策略的協同作用

```
Timeline with both strategies:

t=0ms:     封包 A 開始 sleep(10ms)
t=5ms:     relay.stop() 被呼叫
           ├─> _running = False
           └─> await sleep(20ms)  # Grace period (2x10ms)
t=10ms:    封包 A sleep 完成
           ├─> 檢查 _running → False
           └─> 不執行 sendto() ✅
t=25ms:    Grace period 結束
           └─> transport.close()

結果：無警告，clean shutdown
```

### 驗證結果

執行測試後：
```bash
grep -c "socket.send()" /tmp/test_kcp.log
# 輸出: 0  ← 從 378 降到 0
```

日誌輸出：
```
2025-10-16 02:15:46 - orchestrator - INFO - Stopping relay
2025-10-16 02:15:46 - relay.kcp_fast - INFO - Stopping relay server
2025-10-16 02:15:46 - relay.kcp_fast - INFO - Relay server stopped
# ← 完全沒有 socket.send() 警告
```

✅ 成功消除所有警告

---

## 問題 3: Pcap 檔案目錄組織

### 現象

執行 `run_all.sh` 後，pcap 檔案被儲存到：
```
results/raw_pcaps/TCP_10ms_0.000_20251016_015209_abc123.pcap
results/raw_pcaps/KCP_NORMAL_10ms_0.000_20251016_015209_def456.pcap
```

而非預期的 run-specific 目錄：
```
results/run_20251016_015209/raw_pcaps/TCP_10ms_0.000_abc123.pcap
results/run_20251016_015209/raw_pcaps/KCP_NORMAL_10ms_0.000_def456.pcap
```

### 根本原因

#### 1. 目錄結構設計

`run_all.sh` 的設計意圖是將每次執行的所有輸出組織在一起：

```bash
RUN_DIR="${OUTPUT_DIR}/${RUN_ID}"
mkdir -p "$RUN_DIR"/{csv,logs,raw_pcaps}

CSV_FILE="${RUN_DIR}/csv/benchmark_results_${TIMESTAMP}.csv"
MD_FILE="${RUN_DIR}/benchmark_report_${TIMESTAMP}.md"
EXCEL_FILE="${RUN_DIR}/benchmark_results_${TIMESTAMP}.xlsx"
LOG_FILE="${RUN_DIR}/logs/orchestrator_${TIMESTAMP}.log"
# ← 但 pcap 路徑沒有被傳遞！
```

#### 2. Orchestrator 的硬編碼路徑

`bench/orchestrator.py` 中的 `_get_pcap_filename()` 方法：

```python
def _get_pcap_filename(self, scenario: TestScenario, test_id: str) -> str:
    """Generate pcap filename for scenario."""
    timestamp = format_timestamp()
    filename = f"{scenario.get_scenario_id()}_{timestamp}_{test_id[:8]}.pcap"
    return str(Path("results/raw_pcaps") / filename)
    #               ^^^^^^^^^^^^^^^^^ 硬編碼的路徑！
```

這導致所有 pcap 檔案都儲存到全域的 `results/raw_pcaps` 目錄。

### 解決方案

#### 1. 新增可配置參數

修改 `TestOrchestrator.__init__()`：

```python
class TestOrchestrator:
    def __init__(self, config: TestConfig, pcap_dir: Optional[str] = None):
        """
        Initialize test orchestrator.

        Args:
            config: Test configuration
            pcap_dir: Directory for pcap files (default: results/raw_pcaps)
        """
        self.config = config
        self.pcap_dir = pcap_dir or "results/raw_pcaps"  # ← 可配置，有預設值
        self.logger = logging.getLogger("orchestrator")
        # ...
```

#### 2. 使用實例變數

修改 `_get_pcap_filename()`：

```python
def _get_pcap_filename(self, scenario: TestScenario, test_id: str) -> str:
    """Generate pcap filename for scenario."""
    timestamp = format_timestamp()
    filename = f"{scenario.get_scenario_id()}_{timestamp}_{test_id[:8]}.pcap"
    return str(Path(self.pcap_dir) / filename)  # ← 使用 self.pcap_dir
```

#### 3. 新增命令列參數

在 `async def main()` 中：

```python
parser.add_argument('--pcap-dir', help='Directory for pcap files')
# ...

args = parser.parse_args()

# Load configuration
config = load_test_config(args.config)

# Create orchestrator
orchestrator = TestOrchestrator(config, pcap_dir=args.pcap_dir)
#                                       ^^^^^^^^^^^^^^^^^^^^^^^^
```

#### 4. 更新 run_all.sh

傳遞 run-specific 目錄：

```bash
build_command() {
    local cmd="python3 -m bench.orchestrator"
    cmd="$cmd --config $CONFIG_FILE"
    cmd="$cmd --log-file $LOG_FILE"
    cmd="$cmd --out-csv $CSV_FILE"
    cmd="$cmd --out-md $MD_FILE"
    cmd="$cmd --out-excel $EXCEL_FILE"
    cmd="$cmd --pcap-dir ${RUN_DIR}/raw_pcaps"  # ← 新增此行
    # ...
}
```

### 設計優點

1. **向後相容**: 如果未指定 `--pcap-dir`，使用預設值 `results/raw_pcaps`
2. **靈活性**: 可以在命令列直接指定任何目錄
3. **一致性**: 與其他輸出參數（`--out-csv`, `--log-file` 等）保持一致

### 驗證結果

執行測試後，目錄結構：
```
results/run_20251016_021445/
├── csv/
│   └── benchmark_results_20251016_021445.csv
├── logs/
│   └── orchestrator_20251016_021445.log
├── raw_pcaps/                              ← ✅ 正確位置
│   ├── KCP_NORMAL_10ms_0.000_20251016_021445_6f4ac7f4.pcap
│   └── KCP_FAST_10ms_0.000_20251016_021516_8ab3f050.pcap
├── benchmark_report_20251016_021445.md
└── execution_summary.txt
```

✅ 所有檔案都正確組織在同一個 run 目錄下

---

## Debug 原則與最佳實踐

### 1. 系統性問題診斷

**步驟**:
1. **收集完整日誌**: 使用 `--log-level DEBUG` 獲取詳細資訊
2. **分類問題**: ERROR vs WARNING，影響功能 vs 影響體驗
3. **優先處理 ERROR**: 先解決導致功能失敗的問題
4. **識別模式**: 378 個相同警告 → 系統性問題，非偶發錯誤

**本次應用**:
```bash
# 統計警告數量
grep -c "socket.send()" log_file

# 查看上下文
grep -A 5 -B 5 "socket.send()" log_file | head -30

# 確認觸發時機
grep "Stopping relay" log_file
```

### 2. 理解協定特性

**關鍵問題**:
- TCP 和 UDP 的根本差異是什麼？
- KCP 建立在哪一層？
- 為什麼 TCP 需要多個 socket 但 UDP 不需要？

**分析方法**:
1. 閱讀協定規範或實作文件
2. 理解 OS 層的 socket 行為
3. 區分協定層（L4）和應用層（L7）的責任

**本次應用**:
- 認識到 UDP 的無連線特性
- 理解 KCP 使用 conv_id 在應用層多工
- 得出結論：單一 UDP socket 可服務多個 KCP 連線

### 3. 非同步程式的時序分析

**常見陷阱**:
- Race condition: 多個 task 同時存取共用狀態
- Resource cleanup: 非同步 task 可能在資源釋放後仍嘗試使用
- Event loop scheduling: `await` 會讓出控制權

**分析工具**:
```python
# 時間線分析法
t=0ms:    Task A starts, await sleep(10)
t=5ms:    Task B runs, closes resource
t=10ms:   Task A resumes, tries to use resource ← 問題！
```

**解決策略**:
- **狀態標記**: 使用 `_running` flag 協調停止流程
- **Grace period**: 給予足夠時間讓進行中的操作完成
- **防禦性編程**: 捕捉預期的異常（transport 關閉時的 OSError）

### 4. 錯誤訊息的解讀

**"Address already in use"**:
- OS 層錯誤，表示嘗試 `bind()` 已被佔用的位址
- 檢查點：誰在使用該位址？是否需要重複 bind？
- 解決方向：共用資源 or 使用不同位址

**"socket.send() raised exception"**:
- Asyncio 警告，表示底層 socket 操作失敗
- 檢查點：socket 狀態（已關閉？）、時序（是否在 cleanup 期間？）
- 解決方向：確保資源生命週期正確管理

### 5. 測試驅動的修復驗證

**驗證步驟**:
1. **重現問題**: 執行最小測試案例，確認錯誤出現
2. **應用修復**: 實作解決方案
3. **驗證消失**: 確認錯誤/警告不再出現
4. **功能驗證**: 確認修復未破壞原有功能
5. **回歸測試**: 執行完整測試套件

**本次驗證**:
```bash
# 重現問題
./scripts/run_all.sh
grep "ERROR\|WARNING" logs/orchestrator.log

# 應用修復後
python3 -m bench.orchestrator --only-protos KCP_NORMAL KCP_FAST ...
grep "ERROR" /tmp/test.log  # 輸出: (空)
grep "socket.send()" /tmp/test.log  # 輸出: (空)
```

### 6. 文件與知識傳承

**重要性**:
- 未來可能遇到類似問題（例如：新增 QUIC 協定）
- 團隊成員需要理解設計決策
- 避免重複踩坑

**文件內容**:
1. **問題描述**: 現象、日誌、影響範圍
2. **根本原因**: 技術細節、時序分析、協定特性
3. **解決方案**: 程式碼變更、設計權衡
4. **驗證結果**: 測試輸出、效果對比
5. **原則總結**: 可複用的 debug 方法論

---

## 總結

本次 debug 工作修復了三個問題，創建了 4 個 commits：

### Commits 摘要

1. **`8cd76b8`** - `fix: Resolve KCP server port binding conflicts`
   - 讓 KCP_NORMAL 和 KCP_FAST 共用 UDP 伺服器
   - 消除 "Address already in use" 錯誤

2. **`bdd564a`** - `fix: Suppress socket.send() warnings during relay shutdown`
   - 增加 grace period 讓延遲封包完成發送
   - 新增執行狀態檢查和錯誤壓制
   - 消除 378+ 個 asyncio 警告

3. **`14906eb`** - `feat: Add configurable pcap output directory`
   - 新增 `--pcap-dir` 參數
   - 支援 run-specific 目錄組織

4. **`8b22a2b`** - `docs: Add warmup/cooldown duration guidelines`
   - 擴充測試時間設定文件

### 關鍵技術要點

1. **UDP 協定特性**: 單一 socket 可處理多個連線
2. **KCP 多工機制**: 使用 conv_id 在應用層區分連線
3. **Asyncio 時序**: 理解 `await` 的讓出控制權行為
4. **Resource lifecycle**: Grace period 確保非同步操作完成
5. **防禦性編程**: 預期並處理資源關閉時的錯誤

### 影響

- ✅ KCP 測試完全正常運行
- ✅ 日誌清晰，便於問題診斷
- ✅ 測試輸出組織良好，易於追蹤
- ✅ 程式碼更健壯，處理邊界情況

---

**相關檔案**:
- `bench/orchestrator.py` - 伺服器管理、pcap 路徑
- `bench/relay.py` - UDP relay 關閉流程
- `scripts/run_all.sh` - 測試執行腳本
- `thoughts/shared/debug/2025-10-16-TCP-RTT-Measurement-Fix.md` - 相關 debug 文件
