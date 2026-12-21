# 期末報告講稿（15 分鐘）

投影片：Claude Slides 簡報〈Congestion-Aware Load Balancing in P4〉（連結見 PR 說明），投影片英文、講稿中文。每張投影片的講者備註和這份講稿內容相同。
Demo 的操作步驟、出狀況時的處理和備案圖見 [demo.md](../demo.md)；每個數字的出處見 [results.md](../results.md)。

## 時間分配

| # | 投影片 | 秒數 | 結束時間 |
|---|---|---|---|
| 1 | Congestion-aware load balancing for a GPU-cluster fabric | 20 | 0:20 |
| 2 | One hash collision slows the whole iteration | 55 | 1:15 |
| 3 | Three ways for a leaf to pick an uplink | 55 | 2:10 |
| 4 | A small leaf-spine fabric, all in software | 50 | 3:00 |
| 5 | HULA-lite: probes carry path load, leaves pick the least-loaded uplink | 65 | 4:05 |
| 6 | Four fixes before CA could win in bmv2 | 60 | 5:05 |
| 7 | Half the leaves collide, exactly as the hash predicts | 40 | 5:45 |
| 8 | CA cuts perm2 iteration time by 30% | 55 | 6:40 |
| 9 | CA steers traffic around a slow link | 40 | 7:20 |
| 10 | Data-plane failover: faster, if the timeout is right | 55 | 8:15 |
| 11 | Watch the uplinks: ECMP, then CA, then a broken link | 210 | 11:45 |
| 12 | 2.6 s per iteration with ECMP, 1.95 s with CA, no stall on failure | 15 | 12:00 |
| 13 | Six of eight met in full | 35 | 12:35 |
| 14 | What the numbers do and do not show | 45 | 13:20 |
| 15 | Questions? | 20 | 13:40 |

合計約 13:40，留約 1 分鐘緩衝。超時的話，優先縮短第 4、6 張；demo 順利時第 12 張只停幾秒。

## 逐張講稿

### 1. Congestion-aware load balancing for a GPU-cluster fabric（0:00–0:20）

大家好，我們的題目是 P4 Congestion-Aware Load Balancing：在模擬的 GPU cluster 網路上，比較 ECMP、flowlet switching，和我們用 P4 實作的壅塞感知選路。中間會有三分半鐘的 demo。

### 2. One hash collision slows the whole iteration（0:20–1:15）

GPU 訓練最常見的流量是 all-reduce、all-to-all 這類 collective：flow 少、每條很大、而且同時開始。資料中心常用的 ECMP 用 hash 決定每條 flow 走哪條 uplink，完全不看負載。右邊的例子，leaf1 的兩條大 flow 剛好都 hash 到 spine1，另一條 link 是空的，這兩條 flow 就慢一倍；而下一輪要等最慢的那條，所以一次撞流就拖慢整個 iteration。

### 3. Three ways for a leaf to pick an uplink（1:15–2:10）

我們比較三種選路。ECMP 是 baseline。Flowlet 是 flow 停頓超過 timeout 就重新 hash，它不看壅塞，用來把「flowlet 的效果」和「感知壅塞的效果」分開。第三種 CA 是我們參考 HULA 做的：probe 回報每條路徑多忙，新的 flowlet 選最不忙的那條，收不到 probe 的路徑就立刻避開。斷線恢復也比兩種：controller 改 ECMP 表，或交換器自己在 data plane 換路。

### 4. A small leaf-spine fabric, all in software（2:10–3:00）

環境全部是軟體：4 台 leaf、2 台 spine，每台 leaf 接 2 台 host。交換器是 bmv2 跑同一支 P4 程式，Python controller 透過 P4Runtime 控制。Fabric link 用 set_queue_rate 限制在每秒 500 個封包。流量是 perm2：同一台 leaf 的兩台 host 送給同一台目的 leaf，撞流的影響最明顯。總共跑了 300 次，三種模式用同一組 seed，可以成對比較。

### 5. HULA-lite: probes carry path load, leaves pick the least-loaded uplink（3:00–4:05）

CA 分四步。controller 每 50 毫秒在每台 leaf 送出 probe，spine 複製給其他 leaf。probe 每經過一個 port，就把路徑成本更新成這段 port 的負載，取最大值。收到的 leaf 記下往每個目的 leaf、每條 uplink 的成本和時間。新 flowlet 出現時，選「probe 成本」和「本地 uplink 負載」較大值最小的那條，並先預扣一筆負載。已經在走的 flow，如果它的路一段時間收不到 probe，就立刻換路，這就是 data-plane failover。

### 6. Four fixes before CA could win in bmv2（4:05–5:05）

這頁是過程中最大的收穫：CA 一開始在 bmv2 上沒有贏，我們找到四個原因。一，bmv2 的容量以封包數計算，ACK 跟資料封包佔一樣的名額，所以負載也要用封包數算。二，probe 跟資料搶 queue，吃掉 18% 的吞吐量，我們讓它走另一個 priority queue，真實網路上它只佔 0.5%。三，每個封包都評估四條路太花 CPU，改成只有新 flowlet 才評估。四，同時開始的 flow 會一起擠到同一條，選路時預扣負載就解決了。

### 7. Half the leaves collide, exactly as the hash predicts（5:05–5:45）

E1 確認問題真的存在。我們用 bmv2 的 crc16 算出 ECMP 的實際路徑，同一台 leaf 兩條 flow 撞在一起的比例是 0.51，分布和 Binomial(4, 1/2) 一致，完全看運氣。沒有任何撞流的 iteration 中位數 2.17 秒，當作理想值；只要有撞，就變成 1.52 倍。

### 8. CA cuts perm2 iteration time by 30%（5:45–6:40）

E2 是主要結果。perm2 下，ECMP 是理想值的 1.53 倍，flowlet 幾乎一樣，CA 是 1.06 倍，幾乎等於沒有撞流。換算成秒數，CA 2.31 秒、ECMP 3.33 秒，少了 30.5%；uplink 的平均程度 Jain index 從 0.89 到 0.98，TCP 重傳只剩 0.28 倍。右邊 all-to-all 每台 leaf 有 12 條 flow，ECMP 本來就比較平均，所以差距只有 13 到 17%。

### 9. CA steers traffic around a slow link（6:40–7:20）

E3 把 spine2 到 leaf4 的 link 降速。ECMP 不管多慢都大約對半分，0.47；依容量分配的理想值是 0.33。CA 是 0.35，幾乎貼著理想值，iteration time 是 ECMP 的 0.57 倍，降到 25% 時是 0.38 倍。就算不告訴 CA 每條 link 的容量，它還是比 ECMP 好很多。

### 10. Data-plane failover: faster, if the timeout is right（7:20–8:15）

E4 在第 5 秒讓一條 link 斷線，用 UDP 量中斷時間。ECMP 靠 controller 改表，中位數 185 毫秒。CA 的 data-plane failover 取決於 probe timeout：200 毫秒時是 220 毫秒；100 毫秒時降到 121 毫秒，達到目標。但 60 毫秒時，沒斷線的 10 次全部誤判，100 毫秒只有 1 次，這是速度和誤判的取捨。本地或遠端斷線的結果差不多。

### 11. Watch the uplinks: ECMP, then CA, then a broken link（8:15–11:45）

（切到終端機和 dashboard。指令照 demo.md 第 3 節；括號是操作時機。）

現在切到 demo。左邊是終端機，右邊是 dashboard。我先打 make demo，網路和 controller 大約十秒會起來，流量開始跑，現在是 ECMP。請看 dashboard 的 port 表：有些 leaf 的兩條 uplink，一條接近每秒 500 個封包、另一條幾乎沒在用，這就是撞流；終端機每一行是一個 iteration 花的時間，在兩秒到三秒多之間跳。（大約 45 秒後）現在我打 ca，切換到我們的 CA。dashboard 上方的模式變成 ca，probe 開始增加。再看 port 表，每台 leaf 的兩條 uplink 慢慢拉平，終端機的時間穩定在 1.9 到 2 秒左右。（大約 1 分鐘後）最後模擬斷線：打 fail leaf1 spine1。leaf1 往 spine1 那個 port 掉到 0，流量全部移到 spine2，終端機還是一直有新的 iteration 完成，沒有停住，只是 leaf1 只剩一條 uplink，所以變慢到 3.4 秒左右。打 restore 之後，又回到 1.9 秒。demo 到這裡。

### 12. 2.6 s per iteration with ECMP, 1.95 s with CA, no stall on failure（11:45–12:00）

這是事先演練留下的紀錄，現場 demo 順利的話快速帶過；出狀況時用這張說明。灰色 ECMP 起伏大，CA 穩定在 1.95 秒，黑色那段斷線時變慢但沒有中斷，恢復後回到 1.9 秒。

### 13. Six of eight met in full（12:00–12:35）

對照我們計畫書的驗收標準，八項中六項完全達成。A2 撞流比例符合，但延遲只有 1.52 倍，沒到預估的 1.7 倍。A6 在 100 毫秒 timeout 時速度達標，但有 1 次誤判，所以算部分達成。所有數字和出處都在 repo 的 docs/results.md。

### 14. What the numbers do and do not show（12:35–13:20）

限制方面：交換器是軟體、跑在共用機器上，CPU 負載會影響 CA，所以我們讓三種模式接連跑來比較；規模很小；probe 成本是推算的。學到的事：模擬器怎麼算容量會直接影響設計；只看當下負載選路，在大家同時開始時會失效；data-plane failover 要快，timeout 就要短，但太短會誤判。

### 15. Questions?（13:20–13:40）

總結：CA 讓 perm2 的 iteration time 少了 30%，會避開變慢的 link，斷線約 120 毫秒恢復，全部在 data plane 完成。程式和重跑方法都在 GitHub。謝謝，歡迎提問。

## Q&A 準備

**Q：為什麼叫 HULA-lite？跟 HULA 原版差在哪？**
HULA 原版在收到 probe 時更新「每個目的地最好的下一跳」（best_hop），選路時直接查。我們在選路當下才比較每條 uplink 的成本，而且把本地 uplink 最新的負載也算進去。只有兩條 uplink 時，這樣做的成本很低，又能看到比 probe 更新的資訊。我們也多了 reservation，處理同時起跑的問題。

**Q：bmv2 的結果能代表真實交換器嗎？**
能代表的是「機制有效」，不是具體數字。真實網路的容量以 bytes 計，probe 只佔約 0.5% 頻寬，也不會有 bmv2 單執行緒的 CPU 限制，所以我們為了 bmv2 做的修改（封包計數、probe 獨立 queue）在硬體上反而是自然成立的情況。

**Q：flowlet 換路不會造成封包亂序嗎？**
flowlet timeout 設 200 ms，大於最大排隊延遲 128 ms（64 個封包 ÷ 500 pps），所以換路後新路徑的封包不會比舊路徑的早到。實測 CA 的 TCP 重傳只有 ECMP 的 0.28 倍，flowlet 是 0.89 倍。

**Q：為什麼 flowlet 幾乎沒有比 ECMP 好？**
timeout 200 ms 時，TCP flow 很少停頓那麼久，所以幾乎不會重選，行為接近 ECMP。改成 50 ms 時 flowlet 從 3.47 s 降到 2.60 s（seed 1–10），但那時 timeout 小於最大排隊延遲，有亂序的風險。

**Q：probe 在大規模網路會不會太多？**
每條 link 每秒的 probe 數大約是（leaf 數 − 1）÷ probe 週期。我們 4 台 leaf、50 ms，約每秒 64 個，以 64 B 計約佔 0.54%。leaf 很多時要拉長週期，或像 HULA 一樣只轉送每個目的地最好的那條。

**Q：預扣負載（reservation）會不會讓 link 看起來比實際忙？**
預扣量是 32 個封包，大約是滿載時 DRE 穩態值的一半，而且會跟 DRE 一樣以 τ = 131 ms 衰減。flow 真正開始送之後，DRE 就由實際流量決定。

**Q：controller failover 為什麼要 185 ms？**
controller 每 50 ms 讀一次 port counter，確認 link 不通之後再用 P4Runtime 改 4 台 leaf 的 ECMP 表（表格更新本身只要幾 ms），中位數加起來約 166 ms 完成更新，UDP 量到的中斷時間是 185 ms。

**Q：CA 會不會來回震盪？**
只有新 flowlet 才重新選路，選定後就固定在那條；只有路徑收不到 probe 時才強制換。E3 的時間序列圖裡沒有看到來回切換。

**Q：共用機器的負載會不會讓結論不可信？**
三種模式在同一個 seed 下接連跑，碰到的負載差不多；每組 10–30 個 seed，報中位數和四分位距。CA 和 ECMP 的差距（2.31 vs 3.33 s）遠大於各自的四分位距，結論不受影響。負載對 CA 的絕對數字影響較大，這點列在限制裡。
