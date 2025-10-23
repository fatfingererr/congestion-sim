# Socket Buffer (sockbuf)

- 在 Linux / Darwin (macOS) 系統中，每個 TCP/UDP socket 都有 發送緩衝區 (send buffer) 與 接收緩衝區 (recv buffer)。
- 這個 buffer 會限制「最多能同時堆在 OS 內核裡、等待發送或等待應用程式讀取的資料量」。
- 預設最大值通常是 4MB，但可以透過 `sysctl` 或 `setsockopt(SO_SNDBUF / SO_RCVBUF)` 調整。

## 頻寬時延乘積 (bandwidth-delay product, BDP)

**定義**：BDP = 帶寬 (Bandwidth) × 延遲 (RTT)。
- 代表「在管道裡能同時存在的資料量」。

**舉例**：
- 網路延遲 100ms
- 帶寬 100 Mbps = 100 × 10^6 bit/s
         = (100 × 10^6) ÷ 8 byte/s
         = 12.5 × 10^6 byte/s = 1.25 * 10^8 byte/s ~= 1.25 MB
- BDP = 12.5MB/s × 100ms = 12.5 * 0.1s = 1.25MB
   - 表示如果你要把 100Mbps 的通道塞滿，至少要能同時放 1.25MB 在「路上」。

## Socket Buffer 最佳化原則

socket buffer 的大小，就決定了「最多能 pipeline（在路上）多少資料」。
- 如果 sockbuf 小於 BDP → 管道餵不滿，帶寬浪費，吞吐量上不去。
- 如果 sockbuf 大於 BDP → 通道能被餵滿，但 buffer 太大會造成延遲加大（因為資料堆積在內核、或丟包後需要重傳更多資料）。
因此，最佳化原則是：
```
socket buffer ≈ BDP
```

KCP 是跑在 UDP 上的協定，它需要依靠 底層 UDP socket 的 buffer 來保證流量能順暢送出。
預設 Linux/Darwin 最大 sockbuf 是 4MB，這其實對一般場景已經算大。
但如果你的網路實際 BDP 比這小（例如區域網只需要 256KB），把 sockbuf 設太大會：
1. 增加 queueing delay
2. 丟包時影響 tail latency (尾端效應)
所以 把 sockbuf 調到接近 BDP 的大小，能讓系統更高效，不會額外增加延遲。

多數應用場景（區域網、一般家庭網路）帶寬延遲積根本不需要 4MB。
假設 100 Mbps + 50ms RTT → BDP ≈ 0.625 MB，遠小於 4MB。
所以預設 4MB 其實已經能 cover 絕大部分需求。
真正需要更大 buffer 的情況（例如跨國高速傳輸、大檔案同步、CDN）才會去調高。

### 調整 Socket Buffer 注意事項

#### 1. 記憶體問題

每一個 socket 都需要一對 send/recv buffer。如果預設值設成 100MB，而系統裡同時開了 1 萬個連線：
```
100MB × 10,000 = 1TB
```
這對伺服器記憶體完全不可接受。
所以作業系統會保守設定，例如 4MB，讓大多數普通應用（瀏覽網頁、聊天程式）能正常用，但不會壓垮系統。

#### 2. 排隊延遲問題

Socket Buffer 太大會造成 資料排隊延遲增加。例如：
```
帶寬 10 Mbps ≈ 1.25 MB/s
```
如果 socket buffer 給你 100MB，那麼在壅塞時最多可能要等 `100MB ÷ 1.25MB/s = 80s` 資料才排得完。
這就是 Bufferbloat，尾端延遲會非常恐怖（對遊戲、VoIP 直接爆炸）。
因此，kernel 通常會把 buffer 設在合理的 延遲帶寬積 (BDP) 附近，避免過度排隊。

#### 3. CPU 與管理開銷 (主要可能)

Socket buffer 代表需要追蹤更多的 packet/segment → metadata 更多，CPU 負擔也會上升。
在高併發伺服器（例如 nginx、redis、proxy server）中，如果 buffer 太大，會拖慢 context switch 與封包處理效率。



