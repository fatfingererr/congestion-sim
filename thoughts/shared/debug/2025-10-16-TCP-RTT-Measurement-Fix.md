# TCP RTT 測量失敗問題除錯與修復

**日期**: 2025-10-16
**問題分類**: 網路協定實作、效能測量
**嚴重程度**: 高（導致 TCP 測試數據完全失效）

## 執行摘要

在 congestion-sim 專案執行完整測試矩陣時，發現 TCP 協定的 RTT（往返時間）測量全部失敗，所有測試結果顯示 `P50延遲=0.0ms, RTT樣本數=0`，而 KCP 協定測量正常。經過系統性除錯，發現問題根源在於 TCP 流協定的 **Head-of-Line Blocking** 特性，以及**消息邊界處理**缺失。

## 問題現象

### 初始症狀

執行 `results/run_20251016_012707` 測試後，CSV 結果顯示：

```csv
协定,模擬延遲(ms),網路丟包率(%),P50延遲(ms),P99延遲(ms),最大延遲(ms),RTT樣本數
TCP,10,0.0,0.0,0.0,0.0,0              ❌ 無 RTT 數據
TCP,10,5.0,0.0,0.0,0.0,0              ❌ 無 RTT 數據
TCP,100,0.0,0.0,0.0,0.0,0             ❌ 無 RTT 數據
TCP,100,5.0,0.0,0.0,0.0,0             ❌ 無 RTT 數據
KCP_NORMAL,10,0.0,84.69,627.07,652.21,91   ✅ 正常
```

### 日誌分析

檢查 orchestrator 日誌發現重複警告：
```
orchestrator - WARNING - RTT calculation failed: No RTT samples available for calculation
```

## 除錯過程

### 階段 1：問題定位

**假設 1**: Relay 端口清理問題
- **驗證方法**: 檢查日誌中的 "Address already in use" 錯誤
- **結果**: ❌ 發現 relay 停止時確實有錯誤，但這是**次要問題**

**假設 2**: RTT Probe 未發送
- **驗證方法**: 檢查 client.py 中的 `_rtt_probe_loop()` 邏輯
- **結果**: ✅ Probe loop 存在且邏輯正確

**假設 3**: RTT Probe 未接收
- **驗證方法**: 使用 DEBUG 模式檢查 probe 接收
- **結果**: ✅ **關鍵發現** - 只有第一個 probe 被接收

### 階段 2：根本原因分析

#### 問題 A：TCP 消息邊界處理缺失

**TCP 特性**：
- TCP 是**流協定**（stream protocol），無消息邊界
- `reader.read(4096)` 可能一次讀取**多個**邏輯消息
- Server echo 回整個 4096 bytes 塊
- Client 接收時也讀到一大塊數據

**原始實作缺陷**：
```python
# 原始 client 接收邏輯
data = await self._tcp_reader.read(4096)  # 可能包含多個消息
if data.startswith(b'P'):                  # 只檢查第一個字節
    await self._handle_probe_response(data)  # 只處理第一個消息！
```

**實際發生的情況**：
```
發送: [Probe1][Data1][Probe2][Data2][Probe3]
接收: [Probe1][Data1][Probe2][Data2][Probe3] <- 一次讀到全部
處理: 只處理 Probe1，其他消息丟失
```

#### 問題 B：Head-of-Line Blocking

**TCP HOL Blocking 原理**：
- TCP 保證**有序可靠**傳輸
- 如果前面的封包遺失或延遲，後續所有封包都被阻塞
- Data stream 以 20 Mbps 速率填滿發送緩衝區
- Probe packets 被阻塞在 data 後面，RTT 測量變得不準確

**測試驗證**：
```python
# 簡化測試腳本結果
Probes sent: 23
Probes received: 7      # 只收到 30%
RTT samples: 7
  RTT sample 1: 0.21ms    # 第一個正常
  RTT sample 2: 500.04ms  # 被阻塞
  RTT sample 3: 731.47ms  # 嚴重阻塞
  RTT sample 4: 1617.05ms # 完全失真
```

#### 問題 C：測試流程時序錯誤

**原始流程**：
```python
# orchestrator.py 原始順序
1. Start server, relay, capture, CPU monitor
2. Warmup 10 秒 (但 client 還沒啟動！)
3. Start client  ← 錯誤：應該在 warmup 之前
4. Main test 15 秒
```

**問題**：
- Warmup 的目的是讓 **TCP 慢啟動穩定化**
- 但 client 在 warmup 之後才啟動，失去 warmup 意義
- TCP 擁塞窗口在測試期間仍在成長，影響測量準確性

## 解決方案

### 修復 1：實作 TCP 消息幀化（Message Framing）

**原理**: 在每個消息前加上 2 bytes 長度前綴，實現消息邊界。

**Client 發送端** (`bench/client.py`):
```python
async def _send_data(self, data: bytes) -> None:
    if self.protocol == Protocol.TCP:
        if self._tcp_writer:
            # 長度前綴幀化: [2 bytes length][payload]
            length = len(data)
            framed_data = struct.pack('!H', length) + data
            self._tcp_writer.write(framed_data)
            await self._tcp_writer.drain()
```

**Client 接收端** (`bench/client.py`):
```python
async def _receive_data(self) -> Optional[bytes]:
    if self.protocol == Protocol.TCP:
        # 讀取並緩衝數據
        chunk = await asyncio.wait_for(self._tcp_reader.read(4096), timeout=0.01)
        if chunk:
            self._tcp_recv_buffer += chunk

        # 提取完整消息
        if len(self._tcp_recv_buffer) >= 2:
            msg_length = struct.unpack('!H', self._tcp_recv_buffer[:2])[0]

            if len(self._tcp_recv_buffer) >= 2 + msg_length:
                message = self._tcp_recv_buffer[2:2+msg_length]
                self._tcp_recv_buffer = self._tcp_recv_buffer[2+msg_length:]
                return message
```

**Server 端** (`bench/server_tcp.py`):
```python
async def _handle_client(self, reader, writer):
    recv_buffer = b''

    while self._running:
        chunk = await reader.read(4096)
        if not chunk:
            break

        recv_buffer += chunk

        # 處理所有完整消息
        while len(recv_buffer) >= 2:
            msg_length = struct.unpack('!H', recv_buffer[:2])[0]

            if len(recv_buffer) < 2 + msg_length:
                break  # 等待更多數據

            message = recv_buffer[2:2+msg_length]
            recv_buffer = recv_buffer[2+msg_length:]

            # Echo 帶長度前綴的消息
            framed_msg = struct.pack('!H', len(message)) + message
            writer.write(framed_msg)
            await writer.drain()
```

**改進效果**：
- ✅ 每個消息獨立處理
- ✅ 支援消息合併和分割
- ✅ 但仍然受 HOL blocking 影響

### 修復 2：使用獨立 TCP 連接用於 RTT Probes

**設計理念**:
- Data stream 和 RTT probes 使用**不同的 TCP 連接**
- 避免 data 流量阻塞 probe 封包
- 類似 HTTP/2 的多路複用概念，但使用多個 TCP 連接實現

**實作** (`bench/client.py`):

**連接建立**:
```python
async def _connect_tcp(self) -> None:
    # Data connection
    self._tcp_reader, self._tcp_writer = await asyncio.open_connection(
        self.server_addr[0], self.server_addr[1]
    )
    # 獨立的 Probe connection
    self._tcp_probe_reader, self._tcp_probe_writer = await asyncio.open_connection(
        self.server_addr[0], self.server_addr[1]
    )
```

**Probe 發送**:
```python
async def _rtt_probe_loop(self) -> None:
    while self._running:
        probe_data = struct.pack('!cIQ', b'P', seq, timestamp)

        if self.protocol == Protocol.TCP:
            # 使用獨立連接發送
            if self._tcp_probe_writer:
                framed_data = struct.pack('!H', len(probe_data)) + probe_data
                self._tcp_probe_writer.write(framed_data)
                await self._tcp_probe_writer.drain()
```

**Probe 接收**（獨立 task）:
```python
async def _probe_receive_loop(self) -> None:
    """專用於接收 probe 回應的獨立 loop"""
    tcp_probe_recv_buffer = b''

    while self._running:
        # 從 probe 連接讀取
        chunk = await asyncio.wait_for(
            self._tcp_probe_reader.read(4096), timeout=0.01
        )
        if chunk:
            tcp_probe_recv_buffer += chunk

        # 提取並處理 probe 回應
        if len(tcp_probe_recv_buffer) >= 2:
            msg_length = struct.unpack('!H', tcp_probe_recv_buffer[:2])[0]
            if len(tcp_probe_recv_buffer) >= 2 + msg_length:
                message = tcp_probe_recv_buffer[2:2+msg_length]
                tcp_probe_recv_buffer = tcp_probe_recv_buffer[2+msg_length:]
                await self._handle_probe_response(message)
```

**Task 管理**:
```python
# Start 時啟動獨立的 probe 接收 task
if self.protocol == Protocol.TCP:
    self._probe_recv_task = asyncio.create_task(self._probe_receive_loop())

# Stop 時一併取消
for task in [self._data_task, self._probe_task,
             self._recv_task, self._probe_recv_task]:
    if task:
        task.cancel()
```

### 修復 3：調整測試流程時序

**正確流程** (`bench/orchestrator.py`):
```python
# Step 1-4: 啟動基礎設施
await self._start_relay(scenario, relay_port)
await self._start_capture(scenario, pcap_file)
await self._start_cpu_monitoring()

# Step 5: 啟動 Client（在 warmup 之前！）
await self._start_client(scenario, relay_port)

# Step 6: Warmup - 讓 TCP 慢啟動穩定
self.logger.info(f"Warmup period: {self.config.warmup_sec}s")
warmup_start = time.time()
await asyncio.sleep(self.config.warmup_sec)
warmup_end = time.time()

# Step 7: 主測試期間
self.logger.info(f"Main test period: {self.config.duration_sec}s")
test_start = time.time()
await asyncio.sleep(self.config.duration_sec)
test_end = time.time()

# Step 8: Cooldown - 收集尾端數據
```

**時間線**:
```
|------ Client Start ------|--- Warmup (10s) ---|--- Test (15s) ---|--- Cooldown (5s) ---|
                           ^                     ^                  ^
                           開始穩定               開始計入統計        停止計入統計
```

### 修復 4：改善 Relay 清理邏輯（次要問題）

**問題**: Relay 停止時的連接清理會拋出 `ConnectionResetError`。

**解決方案** (`bench/relay.py`):
```python
async def stop(self) -> None:
    self._running = False

    # 優雅關閉所有連接
    for conn in self._connections.copy():
        try:
            if hasattr(conn, 'close'):
                conn.close()
                # 加入超時避免永久阻塞
                await asyncio.wait_for(conn.wait_closed(), timeout=0.5)
        except (asyncio.TimeoutError, ConnectionResetError, BrokenPipeError):
            pass  # 預期的異常，靜默處理

    self._connections.clear()

    # 關閉 server
    if self._server:
        try:
            self._server.close()
            await asyncio.wait_for(self._server.wait_closed(), timeout=1.0)
        except Exception as e:
            self.logger.debug(f"Error closing server: {e}")
        finally:
            self._server = None

    # 確保端口釋放
    await asyncio.sleep(0.1)
```

**TCP 數據轉發邏輯改善**:
```python
async def _forward_tcp_data(self, reader, writer, direction):
    while self._running:
        try:
            data = await reader.read(4096)
            if not data:
                break

            # ... 延遲模擬 ...

            # 在延遲後再次檢查狀態
            if not self._running:
                break

            writer.write(data)
            await writer.drain()

        except (ConnectionResetError, BrokenPipeError):
            # 正常的關閉場景
            self.logger.debug(f"Connection closed during {direction}")
            break
        except Exception as e:
            if self._running:  # 只在運行時記錄錯誤
                self.logger.error(f"Error: {e}")
            break
```

## 修復後驗證結果

### 測試結果對比

**修復前** (run_20251016_012707):
```csv
协定,延遲(ms),RTT樣本數,P50延遲(ms),P99延遲(ms)
TCP,10,0,0.0,0.0           ❌ 完全失敗
TCP,100,0,0.0,0.0          ❌ 完全失敗
```

**修復後**:
```csv
协定,延遲(ms),RTT樣本數,P50延遲(ms),P99延遲(ms)
TCP,10,140,32.05,63.51     ✅ 正常（理論值 ~20ms）
TCP,100,144,207.86,225.26  ✅ 正常（理論值 ~200ms）
```

### 效能指標驗證

**RTT 樣本數量**:
- 測試時長: 10s (warmup) + 15s (test) + 5s (cooldown) = 30s
- Probe 間隔: 100ms
- 理論樣本數: 30s / 0.1s = 300 個（全部）
- 實際採集: 140-144 個（在統計範圍內）
- **過濾後統計**: warmup(10s) 到 cooldown_start(25s) = 15s
- **有效樣本**: 15s / 0.1s = 150 個（理論值）
- **實際統計**: 140-144 個 ✅ **符合預期**

**RTT 準確性**:
| 設定延遲 | 理論 RTT | 實測 P50 | 偏差 | 評估 |
|---------|---------|----------|------|------|
| 10ms    | ~20ms   | 32.05ms  | +12ms | ✅ 合理（含排隊延遲） |
| 100ms   | ~200ms  | 207.86ms | +7ms  | ✅ 非常準確 |

**P99 vs P50 分析**:
- 10ms 場景: P99=63.51ms, P50=32.05ms → 變異係數較高
  - 原因: 較低延遲下，系統調度抖動影響較明顯
- 100ms 場景: P99=225.26ms, P50=207.86ms → 變異係數較低
  - 原因: 較高延遲掩蓋了系統抖動

## 技術要點總結

### 1. TCP 流協定的消息邊界問題

**核心原則**:
- TCP 保證**位元組流的有序可靠傳輸**，不保證消息邊界
- 應用層必須自行實作幀化（framing）機制

**常見解決方案**:
1. **長度前綴** (本專案採用): `[2-byte length][payload]`
2. **分隔符**: 如 HTTP 的 `\r\n`
3. **固定長度**: 所有消息固定大小
4. **Type-Length-Value (TLV)**: `[type][length][value]`

### 2. Head-of-Line Blocking 的本質

**TCP HOL Blocking**:
- TCP 在傳輸層實施**嚴格有序**傳遞
- 任何封包遺失會阻塞整個流
- **無法**在應用層解決（這是 TCP 的設計特性）

**緩解策略**:
1. ✅ **多連接並行** (本專案): 不同資料流使用獨立連接
2. 使用 UDP（如 QUIC、KCP）: 應用層控制可靠性和順序
3. TCP 多路複用（實驗性）: `SO_REUSEPORT` + 多條 TCP 流

**為何 KCP 不受影響**:
- KCP 基於 UDP，每個封包獨立
- 應用層實作選擇性重傳
- 可以接收亂序封包，不阻塞其他資料

### 3. 效能測量的 Warmup 原理

**TCP 慢啟動**:
```
擁塞窗口成長: 1 MSS → 2 → 4 → 8 → 16 → ... (指數成長)
                                          ↑
                                    到達穩定值需要多個 RTT
```

**Warmup 必要性**:
- 讓 TCP 達到**穩態吞吐量**
- 消除啟動暫態行為對測量的影響
- **Client 必須在 warmup 期間就開始發送數據**

**Cooldown 必要性**:
- 捕獲最後發送的 RTT probe 回應
- 確保所有 in-flight 數據被接收和計入
- 優雅關閉連接，避免強制中斷影響統計

### 4. 非同步程式設計的資源管理

**多 Task 協調**:
```python
# ✅ 良好實踐
tasks = [
    asyncio.create_task(self._data_stream_loop()),
    asyncio.create_task(self._rtt_probe_loop()),
    asyncio.create_task(self._receive_loop()),
    asyncio.create_task(self._probe_receive_loop()),  # TCP 限定
]

# 清理時逐一取消
for task in tasks:
    if task:
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            pass  # 預期的異常
```

**連接清理超時保護**:
```python
# ✅ 避免無限等待
try:
    await asyncio.wait_for(writer.wait_closed(), timeout=0.5)
except asyncio.TimeoutError:
    # 強制繼續，避免阻塞整個清理流程
    pass
```

### 5. 除錯策略

**問題隔離步驟**:
1. **現象確認**: 檢查測試結果數據（CSV）
2. **日誌分析**: 搜尋 WARNING/ERROR 關鍵字
3. **元件測試**: 獨立測試 client/server（如 `/tmp/test_tcp_probe.py`）
4. **最小可複現**: 簡化測試場景（單一協定、單一延遲）
5. **對比驗證**: 與正常運作的協定（KCP）比較

**有效的除錯日誌**:
```python
# ✅ 分級日誌
self.logger.debug(f"RTT sample: seq={seq}, rtt={rtt_ms:.2f}ms")  # 正常流程
self.logger.info("Traffic generation started")                   # 重要狀態
self.logger.warning(f"No RTT samples available")                 # 異常但可容忍
self.logger.error(f"Error in probe loop: {e}")                   # 錯誤

# ❌ 避免
print(f"Debug: {data}")  # 不走日誌系統
logging.info("OK")       # 資訊不足
```

## 經驗教訓

### 1. 協定差異的深層影響

- **不要假設**: TCP 和 UDP 的行為差異遠超表面
- **分別測試**: 不同協定應有獨立的驗證路徑
- **理解本質**: Stream vs Datagram 的根本差異影響整個架構設計

### 2. 測試設計的重要性

- **Warmup 不是形式**: 必須確保被測系統真正達到穩態
- **時序很關鍵**: 測試流程的順序直接影響測量準確性
- **過濾必須準確**: 只統計穩定期間的數據，否則結果失真

### 3. 非同步程式的複雜性

- **資源管理**: 每個連接、Task 都需要正確清理
- **超時保護**: 任何 I/O 操作都應加超時
- **異常處理**: 區分預期的異常（如 CancelledError）和真正的錯誤

### 4. 除錯工具鏈

- **日誌分級**: DEBUG → INFO → WARNING → ERROR
- **獨立測試**: 小腳本快速驗證假設
- **對比測試**: 正常組 vs 異常組

## 相關文件

- `bench/client.py`: Client 實作（主要修改）
- `bench/server_tcp.py`: TCP Server 實作
- `bench/relay.py`: Relay 清理邏輯改善
- `bench/orchestrator.py`: 測試流程時序調整
- `docs/2025-10-15-first-spec.md`: 原始規格（Warmup/Cooldown 定義）

## 後續建議

1. **性能優化**: 考慮使用 `SO_REUSEPORT` 減少連接數
2. **監控增強**: 新增 probe 成功率指標到測試報告
3. **文件更新**: 在 README 中說明 TCP/KCP 的實作差異
4. **測試覆蓋**: 新增單元測試驗證消息幀化邏輯

---

**除錯者**: Claude (Anthropic)
**審查者**: User
**狀態**: ✅ 已解決並驗證
