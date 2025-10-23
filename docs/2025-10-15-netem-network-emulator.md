# Network Emulator (NetEm)

NetEm 是 Linux 核心提供的一個 網路模擬 (Network Emulation) 模組，可以透過 `tc`（traffic control）工具來設定，用來模擬真實網路中的各種狀況，例如 延遲、抖動 (jitter)、丟包、重複封包、重排序 等。

它主要的用途是 在受控環境中重現不穩定的網路條件，讓開發者測試應用程式或協議在不同網路品質下的表現。

## 能模擬的條件

1. 延遲 (Latency)
- 模擬網路傳輸延遲，例如 100ms RTT。
- 可搭配 抖動 (jitter) 模擬延遲變動。
```
tc qdisc add dev eth0 root netem delay 100ms 20ms
# 平均延遲 100ms，±20ms 抖動
```

2. 丟包 (Packet Loss)
- 模擬隨機丟包，例如 5%。
```
tc qdisc add dev eth0 root netem loss 5%
```

3. 封包重複 (Packet Duplication)
- 模擬網路中偶爾出現的重複封包。
```
tc qdisc add dev eth0 root netem duplicate 1%
```

4. 封包重排序 (Packet Reordering)
- 模擬 TCP/KCP/QUIC 在亂序網路中的行為。
```
tc qdisc add dev eth0 root netem delay 10ms reorder 25% 50%
# 有 25% 機率重新排序，變異度 50%
```

5. 頻寬限制 (需搭配 TBF/HTB)
- NetEm 本身不限制頻寬，但可以與 Token Bucket Filter (TBF)、HTB 搭配。
- 例如模擬 1Mbps 頻寬：
```
tc qdisc add dev eth0 root handle 1: tbf rate 1mbit burst 32kbit latency 400ms
```

### 常見情境

1. 本地區域網路 (LAN)
- 延遲：1–5ms
- 抖動：1ms
- 丟包：0%
備註：幾乎無損環境，用來測試基準效能。
```
tc qdisc add dev eth0 root netem delay 2ms 1ms loss 0%
```

2. 家用 Wi-Fi (良好狀況)
- 延遲：20–40ms
- 抖動：±5ms
- 丟包：0.1–0.5%
```
tc qdisc add dev eth0 root netem delay 30ms 5ms loss 0.3% duplicate 0.1%
```

3. 家用 Wi-Fi (擁塞/干擾)
- 延遲：50–100ms
- 抖動：±20ms
- 丟包：2–5%
- 重排序：5%
```
tc qdisc add dev eth0 root netem delay 80ms 20ms loss 3% reorder 5%
```

4. 4G 行動網路
- 延遲：50–120ms
- 抖動：±30ms
- 丟包：1–3%
- 重複：0.5%
```
tc qdisc add dev eth0 root netem delay 80ms 30ms loss 2% duplicate 0.5%
```

5. 5G 行動網路
- 延遲：20–40ms
- 抖動：±10ms
- 丟包：0.2–0.5%
```
tc qdisc add dev eth0 root netem delay 30ms 10ms loss 0.3%
```

6. 衛星網路 (Starlink / GEO)
- 延遲：Starlink：30–70ms / 傳統 GEO 衛星：500–700ms
- 抖動：±50ms
- 丟包：1–5%
- 重排序：10%
```
# Starlink
tc qdisc add dev eth0 root netem delay 50ms 20ms loss 2% reorder 5%

# GEO
tc qdisc add dev eth0 root netem delay 600ms 50ms loss 3% reorder 10%
```

7. 跨國 / 海底電纜
- 延遲：150–300ms
- 抖動：±50ms
- 丟包：1–2%
```
tc qdisc add dev eth0 root netem delay 200ms 50ms loss 1.5%
```

8. 擁塞網路 (極端壓測)
- 延遲：100–300ms
- 抖動：±100ms
- 丟包：10–30%
- 重複：2–5%
- 重排序：10–20%
```
tc qdisc add dev eth0 root netem delay 200ms 100ms loss 20% duplicate 3% reorder 15%
```

#### 封包重複 (duplication)

**常見原因**：
- 路由器或交換機重傳控制有 bug（少見）。
- 網路層級的 ACK/重傳機制重複，導致同一封包多次送出。
- 行動網路 (4G/5G) 可能因為基站 handover（切換基站）而造成短暫重複。

**是否常見？**

很少發生，通常比例 <1%。
所以在模擬 Wi-Fi、4G/5G 才可能加一點點（0.1–0.5%），LAN、跨國線路幾乎可以忽略。

#### 封包重排序 (reordering)
**常見原因**：
- 多路徑傳輸 (Multipath) → 例如在網路路由過程中，封包可能走不同路徑。
- 行動網路 handover → 切換基地台時，部分封包先到、部分後到。
- 高負載路由器 → 佇列處理時可能改變順序。

**是否常見？**
- LAN / 家用網路：通常不會發生。
- 跨國、衛星、多路徑傳輸：可能性高，尤其在 QUIC / KCP 這種協議的測試很重要。

## KCP 參數選擇

 | 情境                    | 估計 RTT  | 建議 interval      | 建議 resend | 說明                                                        |
 |-------------------------|-----------|--------------------|-------------|-------------------------------------------------------------|
 | LAN / 專線              | 2–5ms     | 10ms               | 0           | 穩定低延遲，fastresend 沒必要                               |
 | 家用 Wi-Fi（良好）      | 30–50ms   | 10–15ms            | 0（或 2）   | 偶發丟包可接受；若要低延遲又不想進 fast 模式，可試 resend=2 |
 | 家用 Wi-Fi（擁塞/干擾） | 60–100ms  | 15–25ms            | 0（或 3）   | 抖動/亂序較多；若引入快重傳，門檻不要太激進                 |
 | 4G                      | 80–120ms  | 20–30ms            | 0（或 3）   | 移動網路抖動大；保守起見仍以 RTO 為主                       |
 | 5G（良好）              | 20–40ms   | 10–15ms            | 0（或 2）   | 品質好可取小 interval；若對互動延遲敏感可設 2               |
 | 跨國/海纜               | 150–300ms | 30–50ms            | 0           | RTO 本就大；保持低 CPU，避免誤判                            |
 | 衛星（Starlink/GEO）    | 50–600ms  | 40–50ms / 50–100ms | 0           | 高 RTT + 亂序，建議完全靠 RTO                               |