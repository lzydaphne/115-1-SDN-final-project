# 校準（T12）

這份只放實測數字。原因（CPU、TCP RTO、queue 深度、ACK 占 pps）要等表格有數字之後另寫，不先寫推論。

既有觀察記在 [architecture.md](architecture.md) 第 6 節。這裡不重抄那些數字，也不把它們當成這次的量測。

## 量測環境

下列四格是這次量測那台機器。數字只來自 `python3 -m workload.calibrate report` 的輸出。

| 項目 | 值 |
|---|---|
| 機器 | mininet-vm |
| Docker image / OS | Ubuntu 20.04.1 LTS |
| git commit | 6a4e3de |
| 日期（Asia/Taipei） | 2026-12-15 |

## 結果

`sudo` 跑完下面的設定後，對每個 `results/<name>_ecmp/<timestamp>/` 執行：

```bash
python3 -m workload.calibrate report results/<name>_ecmp/<timestamp>
```

把印出的欄位貼進對應的列。沒跑的列保持「未量測」。不要填工具沒印出來的數字。

這些設定的 `rcv_pkts` 都是 0，socket buffer 不另外夾住，量到的是 bmv2 / `rate_pps` / queue。T43 的夾住與否用另一張表。

| 設定 | flows_finished / flows_expected | iter_times_s | iter_time_median_s | fct_mean_s | fct_p99_s | fct_min_s | fct_max_s |
|---|---|---|---|---|---|---|---|
| t12_single_unlimited | 1 / 1 | [24.741165] | 24.741164922714233 | 24.741165 | 24.741165 | 24.741165 | 24.741165 |
| t12_perm2_unlimited | 20 / 32 | [72.031947, 80.015178, 71.059495] | 75.5373364686966 | 51.61564035 | 72.031947 | 32.409152 | 72.031947 |
| t12_perm2_4x2 | 20 / 32 | [70.94224, 80.30411, 69.373701] | 74.83890545368195 | 52.9950108 | 70.942241 | 31.701763 | 70.942241 |
| t12_perm2_q16 | 21 / 32 | [71.156173, 74.847261, 72.103675] | 73.47546803951263 | 52.888917619047625 | 71.156173 | 37.575149 | 71.156173 |
| t12_perm2_q256 | 21 / 32 | [72.072356, 75.944022, 72.528281] | 74.23615157604218 | 52.22899695238096 | 72.072355 | 36.737607 | 72.072355 |
| t12_perm2_pps500 | 30 / 32 | [72.797424, 79.280419, 90.086951, 65.816338] | 79.28041911125183 | 53.03416980000001 | 72.797425 | 33.548039 | 72.797425 |
| t12_perm2_pps2000 | 18 / 32 | [71.622575, 81.329593, 64.726302] | 73.02794754505157 | 53.83854055555557 | 71.622575 | 37.141956 | 71.622575 |

`port_stats.csv` 有的話，同一支 `report` 會印每個 port 的 `d_packets`、`d_bytes`、`packets_per_s`、`bytes_per_s`（第一筆和最後一筆樣本的差）。那是計數器的差，不是對原因的判斷。有需要再把那幾行貼在這張表下面。

各次 `report` 印出的 `port_deltas`：

#### t12_single_unlimited

```
port_deltas:
  {"bytes_per_s": 7394.190871369294, "d_bytes": 153252, "d_packets": 2322, "dt_s": 20.726000000000003, "packets_per_s": 112.03319502074687, "port": 1, "switch": "leaf1"}
  {"bytes_per_s": 339820.9012834121, "d_bytes": 7043128, "d_packets": 4652, "dt_s": 20.726000000000003, "packets_per_s": 224.45237865482966, "port": 3, "switch": "leaf1"}
  {"bytes_per_s": 338725.1761073048, "d_bytes": 7020418, "d_packets": 4637, "dt_s": 20.726000000000003, "packets_per_s": 223.72865000482483, "port": 1, "switch": "leaf2"}
  {"bytes_per_s": 7381.453247129209, "d_bytes": 152988, "d_packets": 2318, "dt_s": 20.726000000000003, "packets_per_s": 111.84020071407892, "port": 3, "switch": "leaf2"}
  {"bytes_per_s": 7387.822059249252, "d_bytes": 153120, "d_packets": 2320, "dt_s": 20.726000000000003, "packets_per_s": 111.9366978674129, "port": 1, "switch": "spine1"}
  {"bytes_per_s": 339017.36948760005, "d_bytes": 7026474, "d_packets": 4641, "dt_s": 20.726000000000003, "packets_per_s": 223.92164431149277, "port": 2, "switch": "spine1"}
```

#### t12_perm2_unlimited

```
port_deltas:
  {"bytes_per_s": 48135.16491370172, "d_bytes": 8082183, "d_packets": 8812, "dt_s": 167.90599999999998, "packets_per_s": 52.48174573868713, "port": 1, "switch": "leaf1"}
  {"bytes_per_s": 45477.30277655355, "d_bytes": 7635912, "d_packets": 7839, "dt_s": 167.90599999999998, "packets_per_s": 46.68683668242946, "port": 2, "switch": "leaf1"}
  {"bytes_per_s": 63928.62077591034, "d_bytes": 10733999, "d_packets": 11170, "dt_s": 167.90599999999998, "packets_per_s": 66.5253177373054, "port": 3, "switch": "leaf1"}
  {"bytes_per_s": 47850.45890490845, "d_bytes": 5333460, "d_packets": 5491, "dt_s": 111.46099999999998, "packets_per_s": 49.26386807941792, "port": 4, "switch": "leaf1"}
  {"bytes_per_s": 50849.618238776464, "d_bytes": 8537956, "d_packets": 8507, "dt_s": 167.90599999999998, "packets_per_s": 50.66525317737306, "port": 1, "switch": "leaf2"}
  {"bytes_per_s": 44953.736018963, "d_bytes": 7548002, "d_packets": 7580, "dt_s": 167.90599999999998, "packets_per_s": 45.144306933641445, "port": 2, "switch": "leaf2"}
  {"bytes_per_s": 52261.95013876813, "d_bytes": 8775095, "d_packets": 9778, "dt_s": 167.90599999999998, "packets_per_s": 58.234964801734314, "port": 3, "switch": "leaf2"}
  {"bytes_per_s": 31495.503436446586, "d_bytes": 5288284, "d_packets": 5713, "dt_s": 167.90599999999998, "packets_per_s": 34.024990173073036, "port": 4, "switch": "leaf2"}
  {"bytes_per_s": 42830.70289328553, "d_bytes": 7191532, "d_packets": 7557, "dt_s": 167.90599999999998, "packets_per_s": 45.00732552737842, "port": 1, "switch": "leaf3"}
  {"bytes_per_s": 40583.6896835134, "d_bytes": 6814245, "d_packets": 7547, "dt_s": 167.90599999999998, "packets_per_s": 44.94776839422058, "port": 2, "switch": "leaf3"}
  {"bytes_per_s": 89240.36663371173, "d_bytes": 14983993, "d_packets": 12690, "dt_s": 167.90599999999998, "packets_per_s": 75.57800197729684, "port": 3, "switch": "leaf3"}
  {"bytes_per_s": 1081.4205567400809, "d_bytes": 181577, "d_packets": 2751, "dt_s": 167.90599999999998, "packets_per_s": 16.384167331721322, "port": 4, "switch": "leaf3"}
  {"bytes_per_s": 43475.78406965803, "d_bytes": 7299845, "d_packets": 7823, "dt_s": 167.90599999999998, "packets_per_s": 46.59154526937692, "port": 1, "switch": "leaf4"}
  {"bytes_per_s": 47177.08717973152, "d_bytes": 7921316, "d_packets": 8247, "dt_s": 167.90599999999998, "packets_per_s": 49.11676771526926, "port": 2, "switch": "leaf4"}
  {"bytes_per_s": 31454.2660774481, "d_bytes": 5281360, "d_packets": 6193, "dt_s": 167.90599999999998, "packets_per_s": 36.88373256464927, "port": 3, "switch": "leaf4"}
  {"bytes_per_s": 61222.570962324164, "d_bytes": 10279637, "d_packets": 10027, "dt_s": 167.90599999999998, "packets_per_s": 59.71793741736449, "port": 4, "switch": "leaf4"}
  {"bytes_per_s": 31652.4781723107, "d_bytes": 5314641, "d_packets": 7297, "dt_s": 167.90599999999998, "packets_per_s": 43.45884006527462, "port": 1, "switch": "spine1"}
  {"bytes_per_s": 61319.11307517302, "d_bytes": 10295847, "d_packets": 9491, "dt_s": 167.90599999999998, "packets_per_s": 56.52567508010435, "port": 2, "switch": "spine1"}
  {"bytes_per_s": 52571.14099555704, "d_bytes": 8827010, "d_packets": 8700, "dt_s": 167.90599999999998, "packets_per_s": 51.81470584731934, "port": 3, "switch": "spine1"}
  {"bytes_per_s": 89740.44405798483, "d_bytes": 15067959, "d_packets": 14122, "dt_s": 167.90599999999998, "packets_per_s": 84.10658344549928, "port": 4, "switch": "spine1"}
  {"bytes_per_s": 60674.78231867831, "d_bytes": 10187660, "d_packets": 9285, "dt_s": 167.90599999999998, "packets_per_s": 55.298798137052884, "port": 1, "switch": "spine2"}
  {"bytes_per_s": 36137.285147642135, "d_bytes": 6067667, "d_packets": 6714, "dt_s": 167.90599999999998, "packets_per_s": 39.986659202172646, "port": 2, "switch": "spine2"}
  {"bytes_per_s": 29358.63518873656, "d_bytes": 4929491, "d_packets": 6166, "dt_s": 167.90599999999998, "packets_per_s": 36.72292830512311, "port": 3, "switch": "spine2"}
  {"bytes_per_s": 1075.503958144545, "d_bytes": 125806, "d_packets": 1906, "dt_s": 116.97399999999999, "packets_per_s": 16.29421922820456, "port": 4, "switch": "spine2"}
```

#### t12_perm2_4x2

```
port_deltas:
  {"bytes_per_s": 47413.335606292174, "d_bytes": 8065767, "d_packets": 8570, "dt_s": 170.116, "packets_per_s": 50.37738954595687, "port": 1, "switch": "leaf1"}
  {"bytes_per_s": 44651.66121940323, "d_bytes": 7595962, "d_packets": 7782, "dt_s": 170.116, "packets_per_s": 45.74525617813727, "port": 2, "switch": "leaf1"}
  {"bytes_per_s": 63050.929953678664, "d_bytes": 10725972, "d_packets": 10976, "dt_s": 170.116, "packets_per_s": 64.52068000658373, "port": 3, "switch": "leaf1"}
  {"bytes_per_s": 48480.33302497687, "d_bytes": 5240724, "d_packets": 5347, "dt_s": 108.10000000000001, "packets_per_s": 49.46345975948196, "port": 4, "switch": "leaf1"}
  {"bytes_per_s": 49965.464741705655, "d_bytes": 8499925, "d_packets": 8633, "dt_s": 170.116, "packets_per_s": 50.74772508170895, "port": 1, "switch": "leaf2"}
  {"bytes_per_s": 44230.113569564295, "d_bytes": 7524250, "d_packets": 7596, "dt_s": 170.116, "packets_per_s": 44.651884596393046, "port": 2, "switch": "leaf2"}
  {"bytes_per_s": 51508.729337628436, "d_bytes": 8762459, "d_packets": 9660, "dt_s": 170.116, "packets_per_s": 56.7847821486515, "port": 3, "switch": "leaf2"}
  {"bytes_per_s": 31136.048343483268, "d_bytes": 5296740, "d_packets": 5753, "dt_s": 170.116, "packets_per_s": 33.818100590185516, "port": 4, "switch": "leaf2"}
  {"bytes_per_s": 42249.24169390298, "d_bytes": 7187272, "d_packets": 7755, "dt_s": 170.116, "packets_per_s": 45.58654094852923, "port": 1, "switch": "leaf3"}
  {"bytes_per_s": 40138.88170424886, "d_bytes": 6828266, "d_packets": 7406, "dt_s": 170.116, "packets_per_s": 43.534999647299486, "port": 2, "switch": "leaf3"}
  {"bytes_per_s": 87593.4950269228, "d_bytes": 14901055, "d_packets": 12709, "dt_s": 170.116, "packets_per_s": 74.70784641068447, "port": 3, "switch": "leaf3"}
  {"bytes_per_s": 1103.4588163370875, "d_bytes": 187716, "d_packets": 2844, "dt_s": 170.116, "packets_per_s": 16.718004185379385, "port": 4, "switch": "leaf3"}
  {"bytes_per_s": 42558.08977403654, "d_bytes": 7239812, "d_packets": 7798, "dt_s": 170.116, "packets_per_s": 45.83930964753462, "port": 1, "switch": "leaf4"}
  {"bytes_per_s": 46299.32516635707, "d_bytes": 7876256, "d_packets": 8015, "dt_s": 170.116, "packets_per_s": 47.114909826236214, "port": 2, "switch": "leaf4"}
  {"bytes_per_s": 30996.11441604552, "d_bytes": 5272935, "d_packets": 6065, "dt_s": 170.116, "packets_per_s": 35.65214324343389, "port": 3, "switch": "leaf4"}
  {"bytes_per_s": 60186.913635401725, "d_bytes": 10238757, "d_packets": 9997, "dt_s": 170.116, "packets_per_s": 58.765783347833235, "port": 4, "switch": "leaf4"}
  {"bytes_per_s": 31305.738437301603, "d_bytes": 5325607, "d_packets": 7148, "dt_s": 170.116, "packets_per_s": 42.01838745326718, "port": 1, "switch": "spine1"}
  {"bytes_per_s": 60709.52173810811, "d_bytes": 10327661, "d_packets": 9564, "dt_s": 170.116, "packets_per_s": 56.22046133226739, "port": 2, "switch": "spine1"}
  {"bytes_per_s": 51575.095816971945, "d_bytes": 8773749, "d_packets": 8618, "dt_s": 170.116, "packets_per_s": 50.65954995414893, "port": 3, "switch": "spine1"}
  {"bytes_per_s": 88311.69319758282, "d_bytes": 15023232, "d_packets": 13924, "dt_s": 170.116, "packets_per_s": 81.85003174304592, "port": 4, "switch": "spine1"}
  {"bytes_per_s": 59885.19598391685, "d_bytes": 10187430, "d_packets": 9224, "dt_s": 170.116, "packets_per_s": 54.22182510757365, "port": 1, "switch": "spine2"}
  {"bytes_per_s": 35210.091937266334, "d_bytes": 5989800, "d_packets": 6780, "dt_s": 170.116, "packets_per_s": 39.855157657128075, "port": 2, "switch": "spine2"}
  {"bytes_per_s": 29492.328763902275, "d_bytes": 5017117, "d_packets": 6343, "dt_s": 170.116, "packets_per_s": 37.286322274212885, "port": 3, "switch": "spine2"}
  {"bytes_per_s": 1028.2024549014798, "d_bytes": 117358, "d_packets": 1778, "dt_s": 114.13900000000001, "packets_per_s": 15.577497612560123, "port": 4, "switch": "spine2"}
```

#### t12_perm2_q16

```
port_deltas:
  {"bytes_per_s": 48363.91549089846, "d_bytes": 7938840, "d_packets": 8337, "dt_s": 164.148, "packets_per_s": 50.78953139849404, "port": 1, "switch": "leaf1"}
  {"bytes_per_s": 45231.09632770427, "d_bytes": 7424594, "d_packets": 7692, "dt_s": 164.148, "packets_per_s": 46.86015059580379, "port": 2, "switch": "leaf1"}
  {"bytes_per_s": 63072.635670248805, "d_bytes": 10353247, "d_packets": 10694, "dt_s": 164.148, "packets_per_s": 65.14852450227843, "port": 3, "switch": "leaf1"}
  {"bytes_per_s": 44323.78194239462, "d_bytes": 4775134, "d_packets": 5138, "dt_s": 107.733, "packets_per_s": 47.69197924498528, "port": 4, "switch": "leaf1"}
  {"bytes_per_s": 47117.10163998343, "d_bytes": 7734178, "d_packets": 7850, "dt_s": 164.148, "packets_per_s": 47.8226965908814, "port": 1, "switch": "leaf2"}
  {"bytes_per_s": 45089.57769817482, "d_bytes": 7401364, "d_packets": 7453, "dt_s": 164.148, "packets_per_s": 45.4041474766674, "port": 2, "switch": "leaf2"}
  {"bytes_per_s": 51527.152325949755, "d_bytes": 8458079, "d_packets": 9466, "dt_s": 164.148, "packets_per_s": 57.667470819016984, "port": 3, "switch": "leaf2"}
  {"bytes_per_s": 31353.236104003703, "d_bytes": 5146571, "d_packets": 5365, "dt_s": 164.148, "packets_per_s": 32.683919389818946, "port": 4, "switch": "leaf2"}
  {"bytes_per_s": 42078.928771596366, "d_bytes": 6907172, "d_packets": 7351, "dt_s": 164.148, "packets_per_s": 44.78275702414894, "port": 1, "switch": "leaf3"}
  {"bytes_per_s": 40312.48629285767, "d_bytes": 6617214, "d_packets": 7192, "dt_s": 164.148, "packets_per_s": 43.81411896581134, "port": 2, "switch": "leaf3"}
  {"bytes_per_s": 87693.79462436338, "d_bytes": 14394761, "d_packets": 12044, "dt_s": 164.148, "packets_per_s": 73.37280990325803, "port": 3, "switch": "leaf3"}
  {"bytes_per_s": 1101.3536564563688, "d_bytes": 180785, "d_packets": 2739, "dt_s": 164.148, "packets_per_s": 16.68616126909862, "port": 4, "switch": "leaf3"}
  {"bytes_per_s": 43211.43723956429, "d_bytes": 7093071, "d_packets": 7616, "dt_s": 164.148, "packets_per_s": 46.39715378804494, "port": 1, "switch": "leaf4"}
  {"bytes_per_s": 45485.756756098155, "d_bytes": 7466396, "d_packets": 7721, "dt_s": 164.148, "packets_per_s": 47.03682043034335, "port": 2, "switch": "leaf4"}
  {"bytes_per_s": 31663.772936618174, "d_bytes": 5197545, "d_packets": 5910, "dt_s": 164.148, "packets_per_s": 36.00409386651071, "port": 3, "switch": "leaf4"}
  {"bytes_per_s": 60490.977654311966, "d_bytes": 9929473, "d_packets": 9743, "dt_s": 164.148, "packets_per_s": 59.3549723420328, "port": 4, "switch": "leaf4"}
  {"bytes_per_s": 32046.780953773425, "d_bytes": 5260415, "d_packets": 7104, "dt_s": 164.148, "packets_per_s": 43.27801739893267, "port": 1, "switch": "spine1"}
  {"bytes_per_s": 61958.32419523844, "d_bytes": 10170335, "d_packets": 9253, "dt_s": 164.148, "packets_per_s": 56.369861344640206, "port": 2, "switch": "spine1"}
  {"bytes_per_s": 51288.20942076662, "d_bytes": 8418857, "d_packets": 8264, "dt_s": 164.148, "packets_per_s": 50.34481078051515, "port": 3, "switch": "spine1"}
  {"bytes_per_s": 87831.46306991253, "d_bytes": 14417359, "d_packets": 13352, "dt_s": 164.148, "packets_per_s": 81.34122864731827, "port": 4, "switch": "spine1"}
  {"bytes_per_s": 60173.61161878305, "d_bytes": 9877378, "d_packets": 8880, "dt_s": 164.148, "packets_per_s": 54.09752174866584, "port": 1, "switch": "spine2"}
  {"bytes_per_s": 31580.55535248678, "d_bytes": 5183885, "d_packets": 6115, "dt_s": 164.148, "packets_per_s": 37.252966834807616, "port": 2, "switch": "spine2"}
  {"bytes_per_s": 29567.627994249095, "d_bytes": 4853467, "d_packets": 6036, "dt_s": 164.148, "packets_per_s": 36.771693837268806, "port": 3, "switch": "spine2"}
  {"bytes_per_s": 1118.6040778955523, "d_bytes": 127060, "d_packets": 1925, "dt_s": 113.58800000000001, "packets_per_s": 16.947212733739477, "port": 4, "switch": "spine2"}
```

#### t12_perm2_q256

```
port_deltas:
  {"bytes_per_s": 46942.46970535386, "d_bytes": 7550086, "d_packets": 8152, "dt_s": 160.83700000000002, "packets_per_s": 50.68485485304998, "port": 1, "switch": "leaf1"}
  {"bytes_per_s": 46029.03979043939, "d_bytes": 7766664, "d_packets": 8043, "dt_s": 168.734, "packets_per_s": 47.6667417355127, "port": 2, "switch": "leaf1"}
  {"bytes_per_s": 63641.80307466189, "d_bytes": 10738536, "d_packets": 11188, "dt_s": 168.734, "packets_per_s": 66.30554600732513, "port": 3, "switch": "leaf1"}
  {"bytes_per_s": 44779.20903554109, "d_bytes": 5051050, "d_packets": 5316, "dt_s": 112.799, "packets_per_s": 47.128077376572485, "port": 4, "switch": "leaf1"}
  {"bytes_per_s": 47435.00420780637, "d_bytes": 8003898, "d_packets": 8094, "dt_s": 168.734, "packets_per_s": 47.96899261559614, "port": 1, "switch": "leaf2"}
  {"bytes_per_s": 46082.484857823554, "d_bytes": 7775682, "d_packets": 7756, "dt_s": 168.734, "packets_per_s": 45.965839724062725, "port": 2, "switch": "leaf2"}
  {"bytes_per_s": 51592.702122867944, "d_bytes": 8705443, "d_packets": 9820, "dt_s": 168.734, "packets_per_s": 58.198110635675086, "port": 3, "switch": "leaf2"}
  {"bytes_per_s": 31351.25108158403, "d_bytes": 5290022, "d_packets": 5556, "dt_s": 168.734, "packets_per_s": 32.92756646556118, "port": 4, "switch": "leaf2"}
  {"bytes_per_s": 42167.56551732312, "d_bytes": 7115102, "d_packets": 7466, "dt_s": 168.734, "packets_per_s": 44.24715824907843, "port": 1, "switch": "leaf3"}
  {"bytes_per_s": 40371.30631645074, "d_bytes": 6812012, "d_packets": 7423, "dt_s": 168.734, "packets_per_s": 43.992319271753175, "port": 2, "switch": "leaf3"}
  {"bytes_per_s": 88020.96198750696, "d_bytes": 14852129, "d_packets": 12392, "dt_s": 168.734, "packets_per_s": 73.44103737243235, "port": 3, "switch": "leaf3"}
  {"bytes_per_s": 1103.4942572332784, "d_bytes": 186197, "d_packets": 2821, "dt_s": 168.734, "packets_per_s": 16.718622210105845, "port": 4, "switch": "leaf3"}
  {"bytes_per_s": 43410.67597520357, "d_bytes": 7324857, "d_packets": 7771, "dt_s": 168.734, "packets_per_s": 46.05473704173433, "port": 1, "switch": "leaf4"}
  {"bytes_per_s": 46066.24035464103, "d_bytes": 7772941, "d_packets": 8117, "dt_s": 168.734, "packets_per_s": 48.10530183602593, "port": 2, "switch": "leaf4"}
  {"bytes_per_s": 31094.82973200422, "d_bytes": 5246755, "d_packets": 6085, "dt_s": 168.734, "packets_per_s": 36.062678535446324, "port": 3, "switch": "leaf4"}
  {"bytes_per_s": 61586.72822312041, "d_bytes": 10391775, "d_packets": 10078, "dt_s": 168.734, "packets_per_s": 59.727144499626625, "port": 4, "switch": "leaf4"}
  {"bytes_per_s": 31514.413218438487, "d_bytes": 5317553, "d_packets": 7443, "dt_s": 168.734, "packets_per_s": 44.11084902864864, "port": 1, "switch": "spine1"}
  {"bytes_per_s": 61107.06200291583, "d_bytes": 10310839, "d_packets": 9411, "dt_s": 168.734, "packets_per_s": 55.77417710716275, "port": 2, "switch": "spine1"}
  {"bytes_per_s": 51758.91640096246, "d_bytes": 8733489, "d_packets": 8504, "dt_s": 168.734, "packets_per_s": 50.39885263195325, "port": 3, "switch": "spine1"}
  {"bytes_per_s": 88809.10782651984, "d_bytes": 14985116, "d_packets": 13952, "dt_s": 168.734, "packets_per_s": 82.6863584102789, "port": 4, "switch": "spine1"}
  {"bytes_per_s": 60633.71934524162, "d_bytes": 10230970, "d_packets": 9180, "dt_s": 168.734, "packets_per_s": 54.40515841502009, "port": 1, "switch": "spine2"}
  {"bytes_per_s": 34467.712494221676, "d_bytes": 5815875, "d_packets": 6602, "dt_s": 168.734, "packets_per_s": 39.126672751194185, "port": 2, "switch": "spine2"}
  {"bytes_per_s": 29572.62318204985, "d_bytes": 4989907, "d_packets": 6202, "dt_s": 168.734, "packets_per_s": 36.756077613284816, "port": 3, "switch": "spine2"}
  {"bytes_per_s": 1040.4170249736255, "d_bytes": 117358, "d_packets": 1778, "dt_s": 112.799, "packets_per_s": 15.7625510864458, "port": 4, "switch": "spine2"}
```

#### t12_perm2_pps500

```
port_deltas:
  {"bytes_per_s": 46106.473973319386, "d_bytes": 10575903, "d_packets": 11192, "dt_s": 229.38, "packets_per_s": 48.79239689598047, "port": 1, "switch": "leaf1"}
  {"bytes_per_s": 46777.6222861627, "d_bytes": 10729851, "d_packets": 11056, "dt_s": 229.38, "packets_per_s": 48.19949428895283, "port": 2, "switch": "leaf1"}
  {"bytes_per_s": 47374.6926497515, "d_bytes": 10866807, "d_packets": 13131, "dt_s": 229.38, "packets_per_s": 57.245618624117185, "port": 3, "switch": "leaf1"}
  {"bytes_per_s": 60502.2014660951, "d_bytes": 10415938, "d_packets": 9044, "dt_s": 172.158, "packets_per_s": 52.53313816377979, "port": 4, "switch": "leaf1"}
  {"bytes_per_s": 46640.80129043508, "d_bytes": 10698467, "d_packets": 11124, "dt_s": 229.38, "packets_per_s": 48.49594559246665, "port": 1, "switch": "leaf2"}
  {"bytes_per_s": 45866.40073240911, "d_bytes": 10520835, "d_packets": 10444, "dt_s": 229.38, "packets_per_s": 45.53143255732845, "port": 2, "switch": "leaf2"}
  {"bytes_per_s": 46873.3542593077, "d_bytes": 10751810, "d_packets": 12245, "dt_s": 229.38, "packets_per_s": 53.38303252245183, "port": 3, "switch": "leaf2"}
  {"bytes_per_s": 37436.851512773566, "d_bytes": 8587265, "d_packets": 8779, "dt_s": 229.38, "packets_per_s": 38.27273519923271, "port": 4, "switch": "leaf2"}
  {"bytes_per_s": 44941.61217194176, "d_bytes": 10308707, "d_packets": 10874, "dt_s": 229.38, "packets_per_s": 47.406051094254074, "port": 1, "switch": "leaf3"}
  {"bytes_per_s": 38880.53448426192, "d_bytes": 8918417, "d_packets": 9291, "dt_s": 229.38, "packets_per_s": 40.50483913157206, "port": 2, "switch": "leaf3"}
  {"bytes_per_s": 80129.7018048653, "d_bytes": 18380151, "d_packets": 16368, "dt_s": 229.38, "packets_per_s": 71.35757258697359, "port": 3, "switch": "leaf3"}
  {"bytes_per_s": 5123.0490888482, "d_bytes": 1175125, "d_packets": 3807, "dt_s": 229.38, "packets_per_s": 16.596913418781064, "port": 4, "switch": "leaf3"}
  {"bytes_per_s": 46182.77094777226, "d_bytes": 10593404, "d_packets": 10898, "dt_s": 229.38, "packets_per_s": 47.51068096608248, "port": 1, "switch": "leaf4"}
  {"bytes_per_s": 39084.6978812451, "d_bytes": 8965248, "d_packets": 9854, "dt_s": 229.38, "packets_per_s": 42.95928154154678, "port": 2, "switch": "leaf4"}
  {"bytes_per_s": 23055.248931903392, "d_bytes": 5288413, "d_packets": 6343, "dt_s": 229.38, "packets_per_s": 27.652803208649402, "port": 3, "switch": "leaf4"}
  {"bytes_per_s": 68698.07306652715, "d_bytes": 15757964, "d_packets": 14970, "dt_s": 229.38, "packets_per_s": 65.26288255296888, "port": 4, "switch": "leaf4"}
  {"bytes_per_s": 23475.89589327753, "d_bytes": 5384901, "d_packets": 8266, "dt_s": 229.38, "packets_per_s": 36.03627168890051, "port": 1, "switch": "spine1"}
  {"bytes_per_s": 45469.217019792486, "d_bytes": 10429729, "d_packets": 11063, "dt_s": 229.38, "packets_per_s": 48.230011334902784, "port": 2, "switch": "spine1"}
  {"bytes_per_s": 45796.08945854042, "d_bytes": 10504707, "d_packets": 10190, "dt_s": 229.38, "packets_per_s": 44.424099747144474, "port": 3, "switch": "spine1"}
  {"bytes_per_s": 80017.06338826401, "d_bytes": 18354314, "d_packets": 18082, "dt_s": 229.38, "packets_per_s": 78.82988926671898, "port": 4, "switch": "spine1"}
  {"bytes_per_s": 67619.89711395936, "d_bytes": 15510652, "d_packets": 13702, "dt_s": 229.38, "packets_per_s": 59.7349376580347, "port": 1, "switch": "spine2"}
  {"bytes_per_s": 46594.48513383904, "d_bytes": 10687843, "d_packets": 10420, "dt_s": 229.38, "packets_per_s": 45.42680268550004, "port": 2, "switch": "spine2"}
  {"bytes_per_s": 38183.424884471184, "d_bytes": 8758514, "d_packets": 10003, "dt_s": 229.38, "packets_per_s": 43.608858662481474, "port": 3, "switch": "spine2"}
  {"bytes_per_s": 6921.783909286651, "d_bytes": 1231240, "d_packets": 2617, "dt_s": 177.879, "packets_per_s": 14.712248213673341, "port": 4, "switch": "spine2"}
```

#### t12_perm2_pps2000

```
port_deltas:
  {"bytes_per_s": 48403.18601705852, "d_bytes": 8064116, "d_packets": 8523, "dt_s": 166.60299999999998, "packets_per_s": 51.15754218111319, "port": 1, "switch": "leaf1"}
  {"bytes_per_s": 43694.29121924576, "d_bytes": 7279600, "d_packets": 7493, "dt_s": 166.60299999999998, "packets_per_s": 44.97518051895825, "port": 2, "switch": "leaf1"}
  {"bytes_per_s": 63402.87389782898, "d_bytes": 10563109, "d_packets": 10845, "dt_s": 166.60299999999998, "packets_per_s": 65.09486623890326, "port": 3, "switch": "leaf1"}
  {"bytes_per_s": 42311.39309344694, "d_bytes": 4668216, "d_packets": 5045, "dt_s": 110.32999999999998, "packets_per_s": 45.72645699265839, "port": 4, "switch": "leaf1"}
  {"bytes_per_s": 47199.77431378787, "d_bytes": 7863624, "d_packets": 7997, "dt_s": 166.60299999999998, "packets_per_s": 48.00033612840105, "port": 1, "switch": "leaf2"}
  {"bytes_per_s": 44235.66202289275, "d_bytes": 7369794, "d_packets": 7340, "dt_s": 166.60299999999998, "packets_per_s": 44.056829708948825, "port": 2, "switch": "leaf2"}
  {"bytes_per_s": 49910.655870542556, "d_bytes": 8315265, "d_packets": 9311, "dt_s": 166.60299999999998, "packets_per_s": 55.88734896730552, "port": 3, "switch": "leaf2"}
  {"bytes_per_s": 31612.17385041086, "d_bytes": 5266683, "d_packets": 5517, "dt_s": 166.60299999999998, "packets_per_s": 33.11464979622216, "port": 4, "switch": "leaf2"}
  {"bytes_per_s": 41312.569401511384, "d_bytes": 6882798, "d_packets": 7294, "dt_s": 166.60299999999998, "packets_per_s": 43.78072423665841, "port": 1, "switch": "leaf3"}
  {"bytes_per_s": 39564.437615169, "d_bytes": 6591554, "d_packets": 7118, "dt_s": 166.60299999999998, "packets_per_s": 42.72432069050378, "port": 2, "switch": "leaf3"}
  {"bytes_per_s": 85500.80730839181, "d_bytes": 14244691, "d_packets": 11905, "dt_s": 166.60299999999998, "packets_per_s": 71.45729668733458, "port": 3, "switch": "leaf3"}
  {"bytes_per_s": 1116.4204726205412, "d_bytes": 185999, "d_packets": 2818, "dt_s": 166.60299999999998, "packets_per_s": 16.914461324225858, "port": 4, "switch": "leaf3"}
  {"bytes_per_s": 41848.580157620214, "d_bytes": 6972099, "d_packets": 7618, "dt_s": 166.60299999999998, "packets_per_s": 45.72546712844307, "port": 1, "switch": "leaf4"}
  {"bytes_per_s": 44776.168496365615, "d_bytes": 7459844, "d_packets": 7637, "dt_s": 166.60299999999998, "packets_per_s": 45.83951069308476, "port": 2, "switch": "leaf4"}
  {"bytes_per_s": 31540.6985468449, "d_bytes": 5254775, "d_packets": 5907, "dt_s": 166.60299999999998, "packets_per_s": 35.45554401781481, "port": 3, "switch": "leaf4"}
  {"bytes_per_s": 59172.86603482531, "d_bytes": 9858377, "d_packets": 9629, "dt_s": 166.60299999999998, "packets_per_s": 57.79607810183491, "port": 4, "switch": "leaf4"}
  {"bytes_per_s": 31880.84848412094, "d_bytes": 5311445, "d_packets": 7219, "dt_s": 166.60299999999998, "packets_per_s": 43.330552270967516, "port": 1, "switch": "spine1"}
  {"bytes_per_s": 61741.89540404435, "d_bytes": 10286385, "d_packets": 9282, "dt_s": 166.60299999999998, "packets_per_s": 55.71328247390504, "port": 2, "switch": "spine1"}
  {"bytes_per_s": 49612.233873339625, "d_bytes": 8265547, "d_packets": 7987, "dt_s": 166.60299999999998, "packets_per_s": 47.94031319964227, "port": 3, "switch": "spine1"}
  {"bytes_per_s": 85886.69471738205, "d_bytes": 14308981, "d_packets": 13297, "dt_s": 166.60299999999998, "packets_per_s": 79.81248837055756, "port": 4, "switch": "spine1"}
  {"bytes_per_s": 58697.8385743354, "d_bytes": 9779236, "d_packets": 8731, "dt_s": 166.60299999999998, "packets_per_s": 52.40601909929594, "port": 1, "switch": "spine2"}
  {"bytes_per_s": 31106.288602246063, "d_bytes": 5182401, "d_packets": 6145, "dt_s": 166.60299999999998, "packets_per_s": 36.88408972227391, "port": 2, "switch": "spine2"}
  {"bytes_per_s": 29644.886346584397, "d_bytes": 4938927, "d_packets": 6182, "dt_s": 166.60299999999998, "packets_per_s": 37.106174558681424, "port": 3, "switch": "spine2"}
  {"bytes_per_s": 1102.6560883063128, "d_bytes": 127864, "d_packets": 1937, "dt_s": 115.95999999999998, "packets_per_s": 16.704035874439466, "port": 4, "switch": "spine2"}
```

#### t43_perm2_ecmp

```
port_deltas:
  {"bytes_per_s": 51394.20649253798, "d_bytes": 5720021, "d_packets": 5686, "dt_s": 111.297, "packets_per_s": 51.08852889116508, "port": 1, "switch": "leaf1"}
  {"bytes_per_s": 38726.569449311304, "d_bytes": 4310151, "d_packets": 4455, "dt_s": 111.297, "packets_per_s": 40.02803310062266, "port": 2, "switch": "leaf1"}
  {"bytes_per_s": 66845.45854784946, "d_bytes": 7439699, "d_packets": 7572, "dt_s": 111.297, "packets_per_s": 68.03417881883608, "port": 3, "switch": "leaf1"}
  {"bytes_per_s": 31292.77213669615, "d_bytes": 1719663, "d_packets": 2185, "dt_s": 54.95399999999999, "packets_per_s": 39.76052698620665, "port": 4, "switch": "leaf1"}
  {"bytes_per_s": 42824.12823346542, "d_bytes": 4766197, "d_packets": 4856, "dt_s": 111.297, "packets_per_s": 43.63100532808611, "port": 1, "switch": "leaf2"}
  {"bytes_per_s": 39502.097990062626, "d_bytes": 4396465, "d_packets": 4798, "dt_s": 111.297, "packets_per_s": 43.109877175485416, "port": 2, "switch": "leaf2"}
  {"bytes_per_s": 40990.75446777541, "d_bytes": 4562148, "d_packets": 5619, "dt_s": 111.297, "packets_per_s": 50.48653602522979, "port": 3, "switch": "leaf2"}
  {"bytes_per_s": 46109.45488198244, "d_bytes": 5131844, "d_packets": 4268, "dt_s": 111.297, "packets_per_s": 38.34784405689282, "port": 4, "switch": "leaf2"}
  {"bytes_per_s": 40552.43178162933, "d_bytes": 4513364, "d_packets": 5055, "dt_s": 111.297, "packets_per_s": 45.419013989595406, "port": 1, "switch": "leaf3"}
  {"bytes_per_s": 47452.22243187148, "d_bytes": 5281290, "d_packets": 5468, "dt_s": 111.297, "packets_per_s": 49.129805834838315, "port": 2, "switch": "leaf3"}
  {"bytes_per_s": 92688.76968831145, "d_bytes": 10315982, "d_packets": 7983, "dt_s": 111.297, "packets_per_s": 71.72700072778242, "port": 3, "switch": "leaf3"}
  {"bytes_per_s": 1651.0328220886458, "d_bytes": 183755, "d_packets": 2784, "dt_s": 111.297, "packets_per_s": 25.014151324833556, "port": 4, "switch": "leaf3"}
  {"bytes_per_s": 47140.29129266737, "d_bytes": 5246573, "d_packets": 5659, "dt_s": 111.297, "packets_per_s": 50.84593475116131, "port": 1, "switch": "leaf4"}
  {"bytes_per_s": 47451.3329200248, "d_bytes": 5281191, "d_packets": 5247, "dt_s": 111.297, "packets_per_s": 47.14412787406669, "port": 2, "switch": "leaf4"}
  {"bytes_per_s": 39077.43245550195, "d_bytes": 4349201, "d_packets": 3928, "dt_s": 111.297, "packets_per_s": 35.29295488647493, "port": 3, "switch": "leaf4"}
  {"bytes_per_s": 52130.48869241759, "d_bytes": 5801967, "d_packets": 6840, "dt_s": 111.297, "packets_per_s": 61.45718213428933, "port": 4, "switch": "leaf4"}
  {"bytes_per_s": 40073.4790695167, "d_bytes": 4460058, "d_packets": 5520, "dt_s": 111.297, "packets_per_s": 49.59702417854929, "port": 1, "switch": "spine1"}
  {"bytes_per_s": 64425.70779086588, "d_bytes": 7170388, "d_packets": 5708, "dt_s": 111.297, "packets_per_s": 51.28619819042741, "port": 2, "switch": "spine1"}
  {"bytes_per_s": 41293.287330296414, "d_bytes": 4595819, "d_packets": 4103, "dt_s": 111.297, "packets_per_s": 36.865324312425315, "port": 3, "switch": "spine1"}
  {"bytes_per_s": 93679.96441952614, "d_bytes": 10426299, "d_packets": 9698, "dt_s": 111.297, "packets_per_s": 87.1362211020962, "port": 4, "switch": "spine1"}
  {"bytes_per_s": 50868.61281076759, "d_bytes": 5661524, "d_packets": 4698, "dt_s": 111.297, "packets_per_s": 42.21138036065662, "port": 1, "switch": "spine2"}
  {"bytes_per_s": 18443.956261175055, "d_bytes": 2052757, "d_packets": 3919, "dt_s": 111.297, "packets_per_s": 35.21209017314034, "port": 2, "switch": "spine2"}
  {"bytes_per_s": 44683.154083218775, "d_bytes": 4973101, "d_packets": 6195, "dt_s": 111.297, "packets_per_s": 55.661877678643634, "port": 3, "switch": "spine2"}
  {"bytes_per_s": 1292.4445900207447, "d_bytes": 71025, "d_packets": 1076, "dt_s": 54.95399999999999, "packets_per_s": 19.580012373985518, "port": 4, "switch": "spine2"}
```

#### t43_perm2_ecmp_noclamp

```
port_deltas:
  {"bytes_per_s": 52895.73446639444, "d_bytes": 5751459, "d_packets": 5921, "dt_s": 108.732, "packets_per_s": 54.45499025125998, "port": 1, "switch": "leaf1"}
  {"bytes_per_s": 38715.070080565056, "d_bytes": 4209567, "d_packets": 4335, "dt_s": 108.732, "packets_per_s": 39.868667917448406, "port": 2, "switch": "leaf1"}
  {"bytes_per_s": 67049.38748482507, "d_bytes": 7290414, "d_packets": 7563, "dt_s": 108.732, "packets_per_s": 69.55634035978369, "port": 3, "switch": "leaf1"}
  {"bytes_per_s": 30314.933011327703, "d_bytes": 1581621, "d_packets": 2068, "dt_s": 52.172999999999995, "packets_per_s": 39.637360320472276, "port": 4, "switch": "leaf1"}
  {"bytes_per_s": 42197.522348526654, "d_bytes": 4588221, "d_packets": 4770, "dt_s": 108.732, "packets_per_s": 43.869330096015894, "port": 1, "switch": "leaf2"}
  {"bytes_per_s": 39304.62973181768, "d_bytes": 4273671, "d_packets": 4619, "dt_s": 108.732, "packets_per_s": 42.48059448920281, "port": 2, "switch": "leaf2"}
  {"bytes_per_s": 41195.2323143141, "d_bytes": 4479240, "d_packets": 5745, "dt_s": 108.732, "packets_per_s": 52.836331530736125, "port": 3, "switch": "leaf2"}
  {"bytes_per_s": 43809.936357282124, "d_bytes": 4763542, "d_packets": 3939, "dt_s": 108.732, "packets_per_s": 36.22668579626973, "port": 4, "switch": "leaf2"}
  {"bytes_per_s": 40526.19284111393, "d_bytes": 4406494, "d_packets": 4862, "dt_s": 108.732, "packets_per_s": 44.71544715447155, "port": 1, "switch": "leaf3"}
  {"bytes_per_s": 45246.937424125375, "d_bytes": 4919790, "d_packets": 5180, "dt_s": 108.732, "packets_per_s": 47.640069160872606, "port": 2, "switch": "leaf3"}
  {"bytes_per_s": 95139.18625611595, "d_bytes": 10344674, "d_packets": 7853, "dt_s": 108.732, "packets_per_s": 72.22344847882869, "port": 3, "switch": "leaf3"}
  {"bytes_per_s": 1601.460471618291, "d_bytes": 174130, "d_packets": 2638, "dt_s": 108.732, "packets_per_s": 24.26148695876099, "port": 4, "switch": "leaf3"}
  {"bytes_per_s": 48294.86259794725, "d_bytes": 5251197, "d_packets": 5647, "dt_s": 108.732, "packets_per_s": 51.93503292498988, "port": 1, "switch": "leaf4"}
  {"bytes_per_s": 48053.3421623809, "d_bytes": 5224936, "d_packets": 5097, "dt_s": 108.732, "packets_per_s": 46.87672442335283, "port": 2, "switch": "leaf4"}
  {"bytes_per_s": 39164.3950263032, "d_bytes": 4258423, "d_packets": 3825, "dt_s": 108.732, "packets_per_s": 35.17823639774859, "port": 3, "switch": "leaf4"}
  {"bytes_per_s": 53568.250377073906, "d_bytes": 5824583, "d_packets": 6766, "dt_s": 108.732, "packets_per_s": 62.22639149468418, "port": 4, "switch": "leaf4"}
  {"bytes_per_s": 40735.6803884781, "d_bytes": 4429272, "d_packets": 5661, "dt_s": 108.732, "packets_per_s": 52.06378986866792, "port": 1, "switch": "spine1"}
  {"bytes_per_s": 64391.10841334658, "d_bytes": 7001374, "d_packets": 5671, "dt_s": 108.732, "packets_per_s": 52.155759114152225, "port": 2, "switch": "spine1"}
  {"bytes_per_s": 40944.64371114299, "d_bytes": 4451993, "d_packets": 3950, "dt_s": 108.732, "packets_per_s": 36.32785196630247, "port": 3, "switch": "spine1"}
  {"bytes_per_s": 94726.52025162785, "d_bytes": 10299804, "d_packets": 9492, "dt_s": 108.732, "packets_per_s": 87.2972078137071, "port": 4, "switch": "spine1"}
  {"bytes_per_s": 52244.93249457381, "d_bytes": 5680696, "d_packets": 4688, "dt_s": 108.732, "packets_per_s": 43.11518228304455, "port": 1, "switch": "spine2"}
  {"bytes_per_s": 17303.792811683772, "d_bytes": 1881476, "d_packets": 3737, "dt_s": 108.732, "packets_per_s": 34.368907037486665, "port": 2, "switch": "spine2"}
  {"bytes_per_s": 44466.05415149174, "d_bytes": 4834883, "d_packets": 5948, "dt_s": 108.732, "packets_per_s": 54.703307214067614, "port": 3, "switch": "spine2"}
  {"bytes_per_s": 1396.485457063712, "d_bytes": 80661, "d_packets": 1222, "dt_s": 57.76, "packets_per_s": 21.15650969529086, "port": 4, "switch": "spine2"}
```

### T43（ECMP FCT，同一 seed）

| 設定 | fct_mean_s | fct_p99_s | iter_time_median_s |
|---|---|---|---|
| t43_perm2_ecmp（預設把 socket buffer 夾在 64 * 1460 bytes） | 54.05504941666667 | 72.031323 | 58.082131147384644 |
| t43_perm2_ecmp_noclamp（`rcv_pkts` = 0） | 54.023211333333336 | 73.745673 | 62.55098080635071 |

## 要在實驗機器上跑的指令

一次只跑一個 Mininet。結束後如果網路清不乾淨，自己執行 `sudo mn -c`（這份環境裡的 agent 不會代跑）。

```bash
python3 -m workload.calibrate commands
```

展開後是：

```bash
sudo python3 -m experiments.run_experiment experiments/configs/t12_single_unlimited.json --mode ecmp
sudo python3 -m experiments.run_experiment experiments/configs/t12_perm2_unlimited.json --mode ecmp
sudo python3 -m experiments.run_experiment experiments/configs/t12_perm2_4x2.json --mode ecmp
sudo python3 -m experiments.run_experiment experiments/configs/t12_perm2_q16.json --mode ecmp
sudo python3 -m experiments.run_experiment experiments/configs/t12_perm2_q256.json --mode ecmp
sudo python3 -m experiments.run_experiment experiments/configs/t12_perm2_pps500.json --mode ecmp
sudo python3 -m experiments.run_experiment experiments/configs/t12_perm2_pps2000.json --mode ecmp
sudo python3 -m experiments.run_experiment experiments/configs/t43_perm2_ecmp.json --mode ecmp
sudo python3 -m experiments.run_experiment experiments/configs/t43_perm2_ecmp_noclamp.json --mode ecmp
python3 -m workload.calibrate report results/<name>_ecmp/<timestamp>
```

`rate_pps` 0 的拓樸（`leafspine_4x2_unlimited.json`）不會呼叫 `set_queue_rate`。queue 16 和 256、500 pps 和 2000 pps 是掃描點，不是新的預設值。`configs/topologies/leafspine_4x2.json` 仍是 1000 pps、queue 64。

## 給角色 D 的修改請求

**修改請求**：`experiments/configs/perm2_4x2.json`、`experiments/configs/ring_4x2.json`、`experiments/configs/ring_4x2_asym.json`、`experiments/configs/a2a_4x2_linkfail.json` → owner：角色 D

- 需要的修改：先不要改。等這份文件的表有實測數字之後，再依數字更新 `size_mb`、`think_s`，以及是否改用某一組 `rate_pps` / `queue_depth_pkts`。基準拓樸 `configs/topologies/leafspine_4x2.json` 目前維持 1000 pps、queue depth 64。
- 原因：T12。上表是這次 `report` 印出的數字。這裡不改 `size_mb`、`think_s`、`rate_pps`、`queue_depth_pkts`。基準拓樸仍是 1000 pps、queue depth 64。
- 是否為 contract：否。實驗設定是 D 的檔案。若之後要改 `docs/interfaces.md` 裡的預設 `rate_pps` / `queue_depth_pkts`，那是 contract，走 collaboration.md 第 2 節。
- 在 owner 改好之前，我這邊的替代做法：掃描用的設定已經放在 `experiments/configs/t12_*.json` 和 `t43_*.json`，不改 D 既有的 config。
