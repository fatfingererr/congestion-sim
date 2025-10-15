## 重傳超時時間 Retransmission Timeout (RTO)

**定義**  
- RTO = **重傳超時時間**。  
- 當發送端送了一個封包出去，一直沒有收到對端的 ACK，在超過某個時間後，發送端就會認定「封包可能丟了」，重新發送。  

**如何計算**  
- RTO 通常是根據 **RTT 的動態估計值**（RTT Estimate）再加上「安全邊界」。  
- TCP 常用 Jacobson/Karels 演算法：  
  ```
  RTO = SRTT + 4 × RTTVAR
  ```  
  - **SRTT**：平滑 RTT（smoothed RTT，平均值）  
  - **RTTVAR**：RTT 變異（抖動程度）  
- 這樣做是為了避免「一點點抖動就誤判丟包」。  

**特點**  
- 如果網路抖動很大，RTO 會被拉長 → 重傳更慢。  
- 如果設太短 → 容易誤判丟包，造成 **假重傳**（spurious retransmission）。  
- 如果設太長 → 真丟包時，重傳反應太慢，效能大幅下降。  