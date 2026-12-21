# 校準（T12）

這份只放實測數字。原因（CPU、TCP RTO、queue 深度、ACK 占 pps）要等表格有數字之後另寫，不先寫推論。

既有觀察記在 [architecture.md](architecture.md) 第 6 節。這裡不重抄那些數字，也不把它們當成這次的量測。

## 量測環境

下列四格是這次量測那台機器。數字只來自 `python3 -m workload.calibrate report` 的輸出。

| 項目 | 值 |
|---|---|
| 機器 | mininet-vm |
| Docker image / OS | Ubuntu 20.04.1 LTS |
| git commit | f294426 |
| 日期（Asia/Taipei） | 2026-12-18 |

## 結果

`sudo` 跑完下面的設定後，對每個 `results/<name>_ecmp/<timestamp>/` 執行：

```bash
python3 -m workload.calibrate report results/<name>_ecmp/<timestamp>
```

把印出的欄位貼進對應的列。沒跑的列保持「未量測」。不要填工具沒印出來的數字。

這些設定的 `rcv_pkts` 都是 0，socket buffer 不另外夾住，量到的是 bmv2 / `rate_pps` / queue。T43 的夾住與否用另一張表。

| 設定 | flows_finished / flows_expected | iter_times_s | iter_time_median_s | fct_mean_s | fct_p99_s | fct_min_s | fct_max_s |
|---|---|---|---|---|---|---|---|
| t12_single_unlimited | 1 / 1 | [9.182798] | 9.182798147201538 | 9.182798 | 9.182798 | 9.182798 | 9.182798 |
| t12_perm2_unlimited | 32 / 32 | [22.057037, 24.06787, 26.769778, 25.191187] | 25.191186904907227 | 18.133258937499996 | 22.056713 | 10.802434 | 22.056713 |
| t12_perm2_4x2 | 32 / 32 | [23.436973, 23.964652, 26.263541, 24.105575] | 24.10557508468628 | 18.674049500000002 | 23.43677 | 12.568821 | 23.43677 |
| t12_perm2_q16 | 32 / 32 | [22.226344, 23.498306, 27.510269, 25.74553] | 25.745530128479004 | 18.343764187500003 | 23.121074 | 11.508693 | 23.121074 |
| t12_perm2_q256 | 32 / 32 | [22.543684, 25.16806, 26.227666, 26.18359] | 26.183590173721313 | 19.07394784375 | 22.937829 | 10.94141 | 22.937829 |
| t12_perm2_pps500 | 32 / 32 | [25.117273, 26.769522, 30.171692, 24.734231] | 26.769521951675415 | 18.962377125 | 25.116947 | 12.311554 | 25.116947 |
| t12_perm2_pps2000 | 32 / 32 | [22.960623, 25.103048, 27.1141, 25.444009] | 25.44400906562805 | 19.029249593750002 | 22.960052 | 12.169184 | 22.960052 |

`port_stats.csv` 有的話，同一支 `report` 會印每個 port 的 `d_packets`、`d_bytes`、`packets_per_s`、`bytes_per_s`（第一筆和最後一筆樣本的差）。那是計數器的差，不是對原因的判斷。有需要再把那幾行貼在這張表下面。

各次 `report` 印出的 `port_deltas`：

#### t12_single_unlimited

```
port_deltas:
  {"bytes_per_s": 20077.170418006433, "d_bytes": 131124, "d_packets": 1986, "dt_s": 6.531, "packets_per_s": 304.0881947634359, "port": 1, "switch": "leaf1"}
  {"bytes_per_s": 919206.8595927117, "d_bytes": 6003340, "d_packets": 3970, "dt_s": 6.531, "packets_per_s": 607.870157709386, "port": 3, "switch": "leaf1"}
  {"bytes_per_s": 925929.5666819783, "d_bytes": 6047246, "d_packets": 3999, "dt_s": 6.531, "packets_per_s": 612.3105190629307, "port": 1, "switch": "leaf2"}
  {"bytes_per_s": 20257.234726688104, "d_bytes": 132300, "d_packets": 2004, "dt_s": 6.531, "packets_per_s": 306.8442811208085, "port": 3, "switch": "leaf2"}
  {"bytes_per_s": 20933.3838001514, "d_bytes": 165918, "d_packets": 2513, "dt_s": 7.926, "packets_per_s": 317.05778450668686, "port": 1, "switch": "spine1"}
  {"bytes_per_s": 956479.9394398183, "d_bytes": 7581060, "d_packets": 5014, "dt_s": 7.926, "packets_per_s": 632.6015644713601, "port": 2, "switch": "spine1"}
```

#### t12_perm2_unlimited

```
port_deltas:
  {"bytes_per_s": 130778.23231375494, "d_bytes": 10453758, "d_packets": 10449, "dt_s": 79.93499999999999, "packets_per_s": 130.71870895102273, "port": 1, "switch": "leaf1"}
  {"bytes_per_s": 131517.5329955589, "d_bytes": 10512854, "d_packets": 10533, "dt_s": 79.93499999999999, "packets_per_s": 131.76956276975045, "port": 2, "switch": "leaf1"}
  {"bytes_per_s": 130790.94264089575, "d_bytes": 10454774, "d_packets": 12118, "dt_s": 79.93499999999999, "packets_per_s": 151.59817351598176, "port": 3, "switch": "leaf1"}
  {"bytes_per_s": 172743.0764206401, "d_bytes": 10578786, "d_packets": 8746, "dt_s": 61.239999999999995, "packets_per_s": 142.81515349444808, "port": 4, "switch": "leaf1"}
  {"bytes_per_s": 131491.8120973291, "d_bytes": 10510798, "d_packets": 10437, "dt_s": 79.93499999999999, "packets_per_s": 130.56858697691877, "port": 1, "switch": "leaf2"}
  {"bytes_per_s": 131167.88640770628, "d_bytes": 10484905, "d_packets": 10315, "dt_s": 79.93499999999999, "packets_per_s": 129.04234690686184, "port": 2, "switch": "leaf2"}
  {"bytes_per_s": 131662.9636579721, "d_bytes": 10524479, "d_packets": 11353, "dt_s": 79.93499999999999, "packets_per_s": 142.02789766685433, "port": 3, "switch": "leaf2"}
  {"bytes_per_s": 123088.52192406332, "d_bytes": 9839081, "d_packets": 9221, "dt_s": 79.93499999999999, "packets_per_s": 115.35622693438421, "port": 4, "switch": "leaf2"}
  {"bytes_per_s": 128262.788515669, "d_bytes": 10252686, "d_packets": 10297, "dt_s": 79.93499999999999, "packets_per_s": 128.81716394570591, "port": 1, "switch": "leaf3"}
  {"bytes_per_s": 125431.62569587793, "d_bytes": 10026377, "d_packets": 10019, "dt_s": 79.93499999999999, "packets_per_s": 125.3393382122975, "port": 2, "switch": "leaf3"}
  {"bytes_per_s": 224578.5951085257, "d_bytes": 17951690, "d_packets": 15595, "dt_s": 79.93499999999999, "packets_per_s": 195.09601551260403, "port": 3, "switch": "leaf3"}
  {"bytes_per_s": 30144.229686620383, "d_bytes": 2409579, "d_packets": 4718, "dt_s": 79.93499999999999, "packets_per_s": 59.02295615187341, "port": 4, "switch": "leaf3"}
  {"bytes_per_s": 129886.35766560333, "d_bytes": 10382466, "d_packets": 10291, "dt_s": 79.93499999999999, "packets_per_s": 128.74210295865393, "port": 1, "switch": "leaf4"}
  {"bytes_per_s": 125716.19440795649, "d_bytes": 10049124, "d_packets": 10166, "dt_s": 79.93499999999999, "packets_per_s": 127.17833239507101, "port": 2, "switch": "leaf4"}
  {"bytes_per_s": 63804.903984487406, "d_bytes": 5100245, "d_packets": 6081, "dt_s": 79.93499999999999, "packets_per_s": 76.07431037718148, "port": 3, "switch": "leaf4"}
  {"bytes_per_s": 194424.9452680303, "d_bytes": 15541358, "d_packets": 14451, "dt_s": 79.93499999999999, "packets_per_s": 180.78438731469322, "port": 4, "switch": "leaf4"}
  {"bytes_per_s": 67236.88283830395, "d_bytes": 5516719, "d_packets": 8113, "dt_s": 82.04899999999999, "packets_per_s": 98.87993759826446, "port": 1, "switch": "spine1"}
  {"bytes_per_s": 130165.16959377934, "d_bytes": 10679922, "d_packets": 10717, "dt_s": 82.04899999999999, "packets_per_s": 130.61707028726738, "port": 2, "switch": "spine1"}
  {"bytes_per_s": 129596.15595558753, "d_bytes": 10633235, "d_packets": 9812, "dt_s": 82.04899999999999, "packets_per_s": 119.58707601555169, "port": 3, "switch": "spine1"}
  {"bytes_per_s": 227252.10544918283, "d_bytes": 18645808, "d_packets": 17753, "dt_s": 82.04899999999999, "packets_per_s": 216.37070531024145, "port": 4, "switch": "spine1"}
  {"bytes_per_s": 192384.09974527417, "d_bytes": 15784923, "d_packets": 13192, "dt_s": 82.04899999999999, "packets_per_s": 160.78197174858929, "port": 1, "switch": "spine2"}
  {"bytes_per_s": 130381.36966934394, "d_bytes": 10697661, "d_packets": 10547, "dt_s": 82.04899999999999, "packets_per_s": 128.54513766164123, "port": 2, "switch": "spine2"}
  {"bytes_per_s": 128471.15747906739, "d_bytes": 10540930, "d_packets": 11327, "dt_s": 82.04899999999999, "packets_per_s": 138.05165206157298, "port": 3, "switch": "spine2"}
  {"bytes_per_s": 40646.86791025964, "d_bytes": 2579938, "d_packets": 3438, "dt_s": 63.471999999999994, "packets_per_s": 54.165616334761786, "port": 4, "switch": "spine2"}
```

#### t12_perm2_4x2

```
port_deltas:
  {"bytes_per_s": 130120.81344117034, "d_bytes": 10602374, "d_packets": 10639, "dt_s": 81.481, "packets_per_s": 130.5703170064187, "port": 1, "switch": "leaf1"}
  {"bytes_per_s": 130407.62877235185, "d_bytes": 10625744, "d_packets": 10598, "dt_s": 81.481, "packets_per_s": 130.06713221487217, "port": 2, "switch": "leaf1"}
  {"bytes_per_s": 130172.45738270272, "d_bytes": 10606582, "d_packets": 12356, "dt_s": 81.481, "packets_per_s": 151.6427142524024, "port": 3, "switch": "leaf1"}
  {"bytes_per_s": 170951.21793629255, "d_bytes": 10583248, "d_packets": 8835, "dt_s": 61.908, "packets_per_s": 142.7117658460942, "port": 4, "switch": "leaf1"}
  {"bytes_per_s": 129636.03784931457, "d_bytes": 10562874, "d_packets": 10589, "dt_s": 81.481, "packets_per_s": 129.95667701672784, "port": 1, "switch": "leaf2"}
  {"bytes_per_s": 129551.90780672796, "d_bytes": 10556019, "d_packets": 10310, "dt_s": 81.481, "packets_per_s": 126.5325658742529, "port": 2, "switch": "leaf2"}
  {"bytes_per_s": 130120.82571397013, "d_bytes": 10602375, "d_packets": 11429, "dt_s": 81.481, "packets_per_s": 140.26582884353408, "port": 3, "switch": "leaf2"}
  {"bytes_per_s": 118854.37095764658, "d_bytes": 9684373, "d_packets": 9159, "dt_s": 81.481, "packets_per_s": 112.40657331156957, "port": 4, "switch": "leaf2"}
  {"bytes_per_s": 128305.34725887017, "d_bytes": 10454448, "d_packets": 10460, "dt_s": 81.481, "packets_per_s": 128.37348584332545, "port": 1, "switch": "leaf3"}
  {"bytes_per_s": 120365.47170506009, "d_bytes": 9807499, "d_packets": 9840, "dt_s": 81.481, "packets_per_s": 120.76434997115894, "port": 2, "switch": "leaf3"}
  {"bytes_per_s": 223832.1080988206, "d_bytes": 18238064, "d_packets": 15788, "dt_s": 81.481, "packets_per_s": 193.76296314478222, "port": 3, "switch": "leaf3"}
  {"bytes_per_s": 26256.759244486446, "d_bytes": 2139427, "d_packets": 4530, "dt_s": 81.481, "packets_per_s": 55.59578306599085, "port": 4, "switch": "leaf3"}
  {"bytes_per_s": 128718.52333672882, "d_bytes": 10488114, "d_packets": 10451, "dt_s": 81.481, "packets_per_s": 128.2630306451811, "port": 1, "switch": "leaf4"}
  {"bytes_per_s": 121276.12572256109, "d_bytes": 9881700, "d_packets": 10080, "dt_s": 81.481, "packets_per_s": 123.709821921675, "port": 2, "switch": "leaf4"}
  {"bytes_per_s": 63709.245100084685, "d_bytes": 5191093, "d_packets": 6127, "dt_s": 81.481, "packets_per_s": 75.19544433671653, "port": 3, "switch": "leaf4"}
  {"bytes_per_s": 192646.06472674612, "d_bytes": 15696994, "d_packets": 14551, "dt_s": 81.481, "packets_per_s": 178.58150979983066, "port": 4, "switch": "leaf4"}
  {"bytes_per_s": 64409.62923871823, "d_bytes": 5248161, "d_packets": 7708, "dt_s": 81.481, "packets_per_s": 94.59874081074116, "port": 1, "switch": "spine1"}
  {"bytes_per_s": 124159.64457971798, "d_bytes": 10116652, "d_packets": 10374, "dt_s": 81.481, "packets_per_s": 127.31802506105718, "port": 2, "switch": "spine1"}
  {"bytes_per_s": 126812.12798075625, "d_bytes": 10332779, "d_packets": 9604, "dt_s": 81.481, "packets_per_s": 117.86796921981812, "port": 3, "switch": "spine1"}
  {"bytes_per_s": 222509.9839226323, "d_bytes": 18130336, "d_packets": 17249, "dt_s": 81.481, "packets_per_s": 211.69352364354882, "port": 4, "switch": "spine1"}
  {"bytes_per_s": 190176.59331623325, "d_bytes": 15495779, "d_packets": 13060, "dt_s": 81.481, "packets_per_s": 160.28276530724955, "port": 1, "switch": "spine2"}
  {"bytes_per_s": 131030.28926989115, "d_bytes": 10676479, "d_packets": 10248, "dt_s": 81.481, "packets_per_s": 125.77165228703625, "port": 2, "switch": "spine2"}
  {"bytes_per_s": 120823.1612277709, "d_bytes": 9844792, "d_packets": 10580, "dt_s": 81.481, "packets_per_s": 129.84622181858347, "port": 3, "switch": "spine2"}
  {"bytes_per_s": 36784.93894165536, "d_bytes": 2277282, "d_packets": 3108, "dt_s": 61.908, "packets_per_s": 50.203527815468114, "port": 4, "switch": "spine2"}
```

#### t12_perm2_q16

```
port_deltas:
  {"bytes_per_s": 128459.43623446257, "d_bytes": 10613704, "d_packets": 10574, "dt_s": 82.62299999999999, "packets_per_s": 127.97889207605633, "port": 1, "switch": "leaf1"}
  {"bytes_per_s": 129053.65334107938, "d_bytes": 10662800, "d_packets": 10658, "dt_s": 82.62299999999999, "packets_per_s": 128.99555813756461, "port": 2, "switch": "leaf1"}
  {"bytes_per_s": 129564.23756096972, "d_bytes": 10704986, "d_packets": 12396, "dt_s": 82.62299999999999, "packets_per_s": 150.03086307686723, "port": 3, "switch": "leaf1"}
  {"bytes_per_s": 167524.0278216883, "d_bytes": 10597570, "d_packets": 8804, "dt_s": 63.25999999999999, "packets_per_s": 139.17167246285175, "port": 4, "switch": "leaf1"}
  {"bytes_per_s": 128455.15171320336, "d_bytes": 10613350, "d_packets": 10571, "dt_s": 82.62299999999999, "packets_per_s": 127.9425825738596, "port": 1, "switch": "leaf2"}
  {"bytes_per_s": 128443.39953765902, "d_bytes": 10612379, "d_packets": 10492, "dt_s": 82.62299999999999, "packets_per_s": 126.98643234934583, "port": 2, "switch": "leaf2"}
  {"bytes_per_s": 129299.06926642703, "d_bytes": 10683077, "d_packets": 11466, "dt_s": 82.62299999999999, "packets_per_s": 138.7749173958825, "port": 3, "switch": "leaf2"}
  {"bytes_per_s": 121763.29835517956, "d_bytes": 10060449, "d_packets": 9359, "dt_s": 82.62299999999999, "packets_per_s": 113.27354368638274, "port": 4, "switch": "leaf2"}
  {"bytes_per_s": 126137.46777531682, "d_bytes": 10421856, "d_packets": 10526, "dt_s": 82.62299999999999, "packets_per_s": 127.39794004090872, "port": 1, "switch": "leaf3"}
  {"bytes_per_s": 123707.28489645742, "d_bytes": 10221067, "d_packets": 10240, "dt_s": 82.62299999999999, "packets_per_s": 123.93643416482095, "port": 2, "switch": "leaf3"}
  {"bytes_per_s": 221592.3653220048, "d_bytes": 18308626, "d_packets": 15839, "dt_s": 82.62299999999999, "packets_per_s": 191.7020684313085, "port": 3, "switch": "leaf3"}
  {"bytes_per_s": 30597.787540999485, "d_bytes": 2528081, "d_packets": 4937, "dt_s": 82.62299999999999, "packets_per_s": 59.75333744841026, "port": 4, "switch": "leaf3"}
  {"bytes_per_s": 126898.0792273338, "d_bytes": 10484700, "d_packets": 10418, "dt_s": 82.62299999999999, "packets_per_s": 126.09079796182662, "port": 1, "switch": "leaf4"}
  {"bytes_per_s": 124323.29980755966, "d_bytes": 10271964, "d_packets": 10312, "dt_s": 82.62299999999999, "packets_per_s": 124.80786221754235, "port": 2, "switch": "leaf4"}
  {"bytes_per_s": 63231.38835433234, "d_bytes": 5224367, "d_packets": 6222, "dt_s": 82.62299999999999, "packets_per_s": 75.30590755600741, "port": 3, "switch": "leaf4"}
  {"bytes_per_s": 190000.121031674, "d_bytes": 15698380, "d_packets": 14764, "dt_s": 82.62299999999999, "packets_per_s": 178.69116347748206, "port": 4, "switch": "leaf4"}
  {"bytes_per_s": 64134.429880299685, "d_bytes": 5298979, "d_packets": 7797, "dt_s": 82.62299999999999, "packets_per_s": 94.36839620928798, "port": 1, "switch": "spine1"}
  {"bytes_per_s": 124056.98171211408, "d_bytes": 10249960, "d_packets": 10438, "dt_s": 82.62299999999999, "packets_per_s": 126.33286130980478, "port": 2, "switch": "spine1"}
  {"bytes_per_s": 125953.99586071676, "d_bytes": 10406697, "d_packets": 9665, "dt_s": 82.62299999999999, "packets_per_s": 116.97711291044868, "port": 3, "switch": "spine1"}
  {"bytes_per_s": 219648.45139973133, "d_bytes": 18148014, "d_packets": 17222, "dt_s": 82.62299999999999, "packets_per_s": 208.44074894399867, "port": 4, "switch": "spine1"}
  {"bytes_per_s": 186588.8796097939, "d_bytes": 15416533, "d_packets": 12943, "dt_s": 82.62299999999999, "packets_per_s": 156.65129564407007, "port": 1, "switch": "spine2"}
  {"bytes_per_s": 129275.75856601674, "d_bytes": 10681151, "d_packets": 10300, "dt_s": 82.62299999999999, "packets_per_s": 124.66262420875545, "port": 2, "switch": "spine2"}
  {"bytes_per_s": 121156.40923229611, "d_bytes": 10010306, "d_packets": 10925, "dt_s": 82.62299999999999, "packets_per_s": 132.22710383307313, "port": 3, "switch": "spine2"}
  {"bytes_per_s": 41922.036041732536, "d_bytes": 2651988, "d_packets": 3323, "dt_s": 63.25999999999999, "packets_per_s": 52.52924438823902, "port": 4, "switch": "spine2"}
```

#### t12_perm2_q256

```
port_deltas:
  {"bytes_per_s": 128460.46657650695, "d_bytes": 10638582, "d_packets": 10683, "dt_s": 82.816, "packets_per_s": 128.99681221020091, "port": 1, "switch": "leaf1"}
  {"bytes_per_s": 128693.24768160742, "d_bytes": 10657860, "d_packets": 10646, "dt_s": 82.816, "packets_per_s": 128.55003863987636, "port": 2, "switch": "leaf1"}
  {"bytes_per_s": 129096.81704018547, "d_bytes": 10691282, "d_packets": 12468, "dt_s": 82.816, "packets_per_s": 150.55061823802163, "port": 3, "switch": "leaf1"}
  {"bytes_per_s": 174028.40591158948, "d_bytes": 10574314, "d_packets": 8700, "dt_s": 60.762, "packets_per_s": 143.18159375925742, "port": 4, "switch": "leaf1"}
  {"bytes_per_s": 128261.53158809891, "d_bytes": 10622107, "d_packets": 10682, "dt_s": 82.816, "packets_per_s": 128.9847372488408, "port": 1, "switch": "leaf2"}
  {"bytes_per_s": 128024.71744590417, "d_bytes": 10602495, "d_packets": 10290, "dt_s": 82.816, "packets_per_s": 124.25135239567233, "port": 2, "switch": "leaf2"}
  {"bytes_per_s": 128940.36176584235, "d_bytes": 10678325, "d_packets": 11578, "dt_s": 82.816, "packets_per_s": 139.80390262751158, "port": 3, "switch": "leaf2"}
  {"bytes_per_s": 116031.76922333849, "d_bytes": 9609287, "d_packets": 9086, "dt_s": 82.816, "packets_per_s": 109.71309891808346, "port": 4, "switch": "leaf2"}
  {"bytes_per_s": 127444.75705177743, "d_bytes": 10554465, "d_packets": 10539, "dt_s": 82.816, "packets_per_s": 127.25801777434312, "port": 1, "switch": "leaf3"}
  {"bytes_per_s": 117164.83529752704, "d_bytes": 9703123, "d_packets": 9772, "dt_s": 82.816, "packets_per_s": 117.99652241112828, "port": 2, "switch": "leaf3"}
  {"bytes_per_s": 220025.41779366304, "d_bytes": 18221625, "d_packets": 15835, "dt_s": 82.816, "packets_per_s": 191.20701313755796, "port": 3, "switch": "leaf3"}
  {"bytes_per_s": 24305.170498454405, "d_bytes": 2012857, "d_packets": 4455, "dt_s": 82.816, "packets_per_s": 53.793952859350846, "port": 4, "switch": "leaf3"}
  {"bytes_per_s": 126889.70730293663, "d_bytes": 10508498, "d_packets": 10467, "dt_s": 82.816, "packets_per_s": 126.38862055641421, "port": 1, "switch": "leaf4"}
  {"bytes_per_s": 118221.55139103555, "d_bytes": 9790636, "d_packets": 10096, "dt_s": 82.816, "packets_per_s": 121.90880989180835, "port": 2, "switch": "leaf4"}
  {"bytes_per_s": 63046.69387557959, "d_bytes": 5221275, "d_packets": 6160, "dt_s": 82.816, "packets_per_s": 74.38176197836167, "port": 3, "switch": "leaf4"}
  {"bytes_per_s": 190079.71889489953, "d_bytes": 15741642, "d_packets": 14613, "dt_s": 82.816, "packets_per_s": 176.45141035548687, "port": 4, "switch": "leaf4"}
  {"bytes_per_s": 64052.07930834621, "d_bytes": 5304537, "d_packets": 7846, "dt_s": 82.816, "packets_per_s": 94.74014683153014, "port": 1, "switch": "spine1"}
  {"bytes_per_s": 124606.4045595054, "d_bytes": 10319404, "d_packets": 10542, "dt_s": 82.816, "packets_per_s": 127.29424265842349, "port": 2, "switch": "spine1"}
  {"bytes_per_s": 125966.75763137557, "d_bytes": 10432063, "d_packets": 9704, "dt_s": 82.816, "packets_per_s": 117.17542503863987, "port": 3, "switch": "spine1"}
  {"bytes_per_s": 219705.539992272, "d_bytes": 18195134, "d_packets": 17396, "dt_s": 82.816, "packets_per_s": 210.05602782071097, "port": 4, "switch": "spine1"}
  {"bytes_per_s": 187380.37335780525, "d_bytes": 15518093, "d_packets": 13069, "dt_s": 82.816, "packets_per_s": 157.80767001545595, "port": 1, "switch": "spine2"}
  {"bytes_per_s": 128937.34302550231, "d_bytes": 10678075, "d_packets": 10272, "dt_s": 82.816, "packets_per_s": 124.0340030911901, "port": 2, "switch": "spine2"}
  {"bytes_per_s": 118054.21657650695, "d_bytes": 9776778, "d_packets": 10581, "dt_s": 82.816, "packets_per_s": 127.7651661514683, "port": 3, "switch": "spine2"}
  {"bytes_per_s": 34415.35311205295, "d_bytes": 2168064, "d_packets": 3099, "dt_s": 62.997, "packets_per_s": 49.19281870565265, "port": 4, "switch": "spine2"}
```

#### t12_perm2_pps500

```
port_deltas:
  {"bytes_per_s": 125377.60090692237, "d_bytes": 10617226, "d_packets": 10579, "dt_s": 84.682, "packets_per_s": 124.92619446871826, "port": 1, "switch": "leaf1"}
  {"bytes_per_s": 126084.00840792611, "d_bytes": 10677046, "d_packets": 10695, "dt_s": 84.682, "packets_per_s": 126.29602512930728, "port": 2, "switch": "leaf1"}
  {"bytes_per_s": 126741.881391559, "d_bytes": 10732756, "d_packets": 12417, "dt_s": 84.682, "packets_per_s": 146.6309251080513, "port": 3, "switch": "leaf1"}
  {"bytes_per_s": 168803.93972287848, "d_bytes": 10574554, "d_packets": 8704, "dt_s": 62.644000000000005, "packets_per_s": 138.9438733158802, "port": 4, "switch": "leaf1"}
  {"bytes_per_s": 125625.64653645402, "d_bytes": 10638231, "d_packets": 10568, "dt_s": 84.682, "packets_per_s": 124.7962967336624, "port": 1, "switch": "leaf2"}
  {"bytes_per_s": 125626.30783401431, "d_bytes": 10638287, "d_packets": 10284, "dt_s": 84.682, "packets_per_s": 121.4425733922203, "port": 2, "switch": "leaf2"}
  {"bytes_per_s": 126026.86521338655, "d_bytes": 10672207, "d_packets": 11529, "dt_s": 84.682, "packets_per_s": 136.1446352235422, "port": 3, "switch": "leaf2"}
  {"bytes_per_s": 111055.98592380907, "d_bytes": 9404443, "d_packets": 8922, "dt_s": 84.682, "packets_per_s": 105.35887201530431, "port": 4, "switch": "leaf2"}
  {"bytes_per_s": 123310.0068491533, "d_bytes": 10442138, "d_packets": 10449, "dt_s": 84.682, "packets_per_s": 123.39103941805814, "port": 1, "switch": "leaf3"}
  {"bytes_per_s": 112835.30148083418, "d_bytes": 9555119, "d_packets": 9658, "dt_s": 84.682, "packets_per_s": 114.05021137904158, "port": 2, "switch": "leaf3"}
  {"bytes_per_s": 215825.44106185494, "d_bytes": 18276530, "d_packets": 15917, "dt_s": 84.682, "packets_per_s": 187.96202262582366, "port": 3, "switch": "leaf3"}
  {"bytes_per_s": 21823.61068467915, "d_bytes": 1848067, "d_packets": 4262, "dt_s": 84.682, "packets_per_s": 50.32946789164167, "port": 4, "switch": "leaf3"}
  {"bytes_per_s": 124246.52228336601, "d_bytes": 10521444, "d_packets": 10422, "dt_s": 84.682, "packets_per_s": 123.07219952292104, "port": 1, "switch": "leaf4"}
  {"bytes_per_s": 113966.60447320563, "d_bytes": 9650920, "d_packets": 10078, "dt_s": 84.682, "packets_per_s": 119.00994308117427, "port": 2, "switch": "leaf4"}
  {"bytes_per_s": 62218.87768356912, "d_bytes": 5268819, "d_packets": 6288, "dt_s": 84.682, "packets_per_s": 74.25426891192933, "port": 3, "switch": "leaf4"}
  {"bytes_per_s": 185198.8143879455, "d_bytes": 15683006, "d_packets": 14427, "dt_s": 84.682, "packets_per_s": 170.36678396825772, "port": 4, "switch": "leaf4"}
  {"bytes_per_s": 63479.547011171206, "d_bytes": 5375575, "d_packets": 7949, "dt_s": 84.682, "packets_per_s": 93.86882690536359, "port": 1, "switch": "spine1"}
  {"bytes_per_s": 122721.6173448903, "d_bytes": 10392312, "d_packets": 10506, "dt_s": 84.682, "packets_per_s": 124.06414586334758, "port": 2, "switch": "spine1"}
  {"bytes_per_s": 123601.36746888359, "d_bytes": 10466811, "d_packets": 9748, "dt_s": 84.682, "packets_per_s": 115.1130110294986, "port": 3, "switch": "spine1"}
  {"bytes_per_s": 215522.73210363477, "d_bytes": 18250896, "d_packets": 17481, "dt_s": 84.682, "packets_per_s": 206.43111877376538, "port": 4, "switch": "spine1"}
  {"bytes_per_s": 182619.05717862118, "d_bytes": 15464547, "d_packets": 12938, "dt_s": 84.682, "packets_per_s": 152.78335419569683, "port": 1, "switch": "spine2"}
  {"bytes_per_s": 126016.37892350204, "d_bytes": 10671319, "d_packets": 10170, "dt_s": 84.682, "packets_per_s": 120.09636050164143, "port": 2, "switch": "spine2"}
  {"bytes_per_s": 112500.38969320516, "d_bytes": 9526758, "d_packets": 10347, "dt_s": 84.682, "packets_per_s": 122.1865331475402, "port": 3, "switch": "spine2"}
  {"bytes_per_s": 31467.842546784257, "d_bytes": 2048116, "d_packets": 3015, "dt_s": 65.086, "packets_per_s": 46.32332606090404, "port": 4, "switch": "spine2"}
```

#### t12_perm2_pps2000

```
port_deltas:
  {"bytes_per_s": 126542.45585684071, "d_bytes": 10649560, "d_packets": 10608, "dt_s": 84.158, "packets_per_s": 126.04862282848927, "port": 1, "switch": "leaf1"}
  {"bytes_per_s": 126725.56382043299, "d_bytes": 10664970, "d_packets": 10687, "dt_s": 84.158, "packets_per_s": 126.98733334917655, "port": 2, "switch": "leaf1"}
  {"bytes_per_s": 127075.04931200837, "d_bytes": 10694382, "d_packets": 12406, "dt_s": 84.158, "packets_per_s": 147.41319898286557, "port": 3, "switch": "leaf1"}
  {"bytes_per_s": 170705.45888885303, "d_bytes": 10575886, "d_packets": 8724, "dt_s": 61.954, "packets_per_s": 140.8141524356781, "port": 4, "switch": "leaf1"}
  {"bytes_per_s": 125945.9825566197, "d_bytes": 10599362, "d_packets": 10593, "dt_s": 84.158, "packets_per_s": 125.87038665367523, "port": 1, "switch": "leaf2"}
  {"bytes_per_s": 125864.90886190262, "d_bytes": 10592539, "d_packets": 10490, "dt_s": 84.158, "packets_per_s": 124.64649825328549, "port": 2, "switch": "leaf2"}
  {"bytes_per_s": 126806.23351315383, "d_bytes": 10671759, "d_packets": 11565, "dt_s": 84.158, "packets_per_s": 137.42009078162505, "port": 3, "switch": "leaf2"}
  {"bytes_per_s": 118531.74980394021, "d_bytes": 9975395, "d_packets": 9320, "dt_s": 84.158, "packets_per_s": 110.74407661779034, "port": 4, "switch": "leaf2"}
  {"bytes_per_s": 124938.99569856699, "d_bytes": 10514616, "d_packets": 10516, "dt_s": 84.158, "packets_per_s": 124.95544095629648, "port": 1, "switch": "leaf3"}
  {"bytes_per_s": 120364.84944984433, "d_bytes": 10129665, "d_packets": 10223, "dt_s": 84.158, "packets_per_s": 121.47389434159557, "port": 2, "switch": "leaf3"}
  {"bytes_per_s": 217124.7653223698, "d_bytes": 18272786, "d_packets": 15853, "dt_s": 84.158, "packets_per_s": 188.371871955132, "port": 3, "switch": "leaf3"}
  {"bytes_per_s": 29777.95337341667, "d_bytes": 2506053, "d_packets": 4929, "dt_s": 84.158, "packets_per_s": 58.56840704389363, "port": 4, "switch": "leaf3"}
  {"bytes_per_s": 125002.18636374439, "d_bytes": 10519934, "d_packets": 10451, "dt_s": 84.158, "packets_per_s": 124.18308419876898, "port": 1, "switch": "leaf4"}
  {"bytes_per_s": 122085.48206944081, "d_bytes": 10274470, "d_packets": 10385, "dt_s": 84.158, "packets_per_s": 123.3988450295872, "port": 2, "switch": "leaf4"}
  {"bytes_per_s": 62087.609021126926, "d_bytes": 5225169, "d_packets": 6161, "dt_s": 84.158, "packets_per_s": 73.20753820195347, "port": 3, "switch": "leaf4"}
  {"bytes_per_s": 186531.3576843556, "d_bytes": 15698106, "d_packets": 14677, "dt_s": 84.158, "packets_per_s": 174.39815584971126, "port": 4, "switch": "leaf4"}
  {"bytes_per_s": 62869.99453409064, "d_bytes": 5291013, "d_packets": 7830, "dt_s": 84.158, "packets_per_s": 93.03928325292901, "port": 1, "switch": "spine1"}
  {"bytes_per_s": 121439.17393474179, "d_bytes": 10220078, "d_packets": 10441, "dt_s": 84.158, "packets_per_s": 124.06426008222628, "port": 2, "switch": "spine1"}
  {"bytes_per_s": 123774.24606098053, "d_bytes": 10416593, "d_packets": 9689, "dt_s": 84.158, "packets_per_s": 115.12868651821573, "port": 3, "switch": "spine1"}
  {"bytes_per_s": 216376.22091779747, "d_bytes": 18209790, "d_packets": 17312, "dt_s": 84.158, "packets_per_s": 205.708310558711, "port": 4, "switch": "spine1"}
  {"bytes_per_s": 183491.80113595855, "d_bytes": 15442303, "d_packets": 12952, "dt_s": 84.158, "packets_per_s": 153.9009957460966, "port": 1, "switch": "spine2"}
  {"bytes_per_s": 126977.74424297154, "d_bytes": 10686193, "d_packets": 10395, "dt_s": 84.158, "packets_per_s": 123.51766914612989, "port": 2, "switch": "spine2"}
  {"bytes_per_s": 120293.68568644692, "d_bytes": 10123676, "d_packets": 10944, "dt_s": 84.158, "packets_per_s": 130.04111314432376, "port": 3, "switch": "spine2"}
  {"bytes_per_s": 40916.38419844108, "d_bytes": 2619426, "d_packets": 3422, "dt_s": 64.019, "packets_per_s": 53.4528811759009, "port": 4, "switch": "spine2"}
```

#### t43_perm2_ecmp

```
port_deltas:
  {"bytes_per_s": 126625.47684409426, "d_bytes": 10655154, "d_packets": 10605, "dt_s": 84.147, "packets_per_s": 126.02944846518592, "port": 1, "switch": "leaf1"}
  {"bytes_per_s": 127100.36008413846, "d_bytes": 10695114, "d_packets": 10749, "dt_s": 84.147, "packets_per_s": 127.74073942030019, "port": 2, "switch": "leaf1"}
  {"bytes_per_s": 127603.4320890822, "d_bytes": 10737446, "d_packets": 12510, "dt_s": 84.147, "packets_per_s": 148.6684017255517, "port": 3, "switch": "leaf1"}
  {"bytes_per_s": 172263.52672750977, "d_bytes": 10570090, "d_packets": 8636, "dt_s": 61.36000000000001, "packets_per_s": 140.7431551499348, "port": 4, "switch": "leaf1"}
  {"bytes_per_s": 126610.21783307783, "d_bytes": 10653870, "d_packets": 10585, "dt_s": 84.147, "packets_per_s": 125.7917691658645, "port": 1, "switch": "leaf2"}
  {"bytes_per_s": 126159.49469380964, "d_bytes": 10615943, "d_packets": 10406, "dt_s": 84.147, "packets_per_s": 123.66453943693773, "port": 2, "switch": "leaf2"}
  {"bytes_per_s": 126733.79918475999, "d_bytes": 10664269, "d_packets": 11540, "dt_s": 84.147, "packets_per_s": 137.14095570846257, "port": 3, "switch": "leaf2"}
  {"bytes_per_s": 115216.9536644206, "d_bytes": 9695161, "d_packets": 9125, "dt_s": 84.147, "packets_per_s": 108.44118031540042, "port": 4, "switch": "leaf2"}
  {"bytes_per_s": 124105.69598440823, "d_bytes": 10443122, "d_packets": 10463, "dt_s": 84.147, "packets_per_s": 124.34192544000379, "port": 1, "switch": "leaf3"}
  {"bytes_per_s": 117385.72973486873, "d_bytes": 9877657, "d_packets": 9923, "dt_s": 84.147, "packets_per_s": 117.9245843583253, "port": 2, "switch": "leaf3"}
  {"bytes_per_s": 216547.4229621971, "d_bytes": 18221816, "d_packets": 15804, "dt_s": 84.147, "packets_per_s": 187.8141823237905, "port": 3, "switch": "leaf3"}
  {"bytes_per_s": 25986.606771483235, "d_bytes": 2186695, "d_packets": 4588, "dt_s": 84.147, "packets_per_s": 54.52363126433503, "port": 4, "switch": "leaf3"}
  {"bytes_per_s": 124569.14685015508, "d_bytes": 10482120, "d_packets": 10426, "dt_s": 84.147, "packets_per_s": 123.90221873625916, "port": 1, "switch": "leaf4"}
  {"bytes_per_s": 118127.44364029614, "d_bytes": 9940070, "d_packets": 10203, "dt_s": 84.147, "packets_per_s": 121.25209454882526, "port": 2, "switch": "leaf4"}
  {"bytes_per_s": 62472.185579996905, "d_bytes": 5256847, "d_packets": 6194, "dt_s": 84.147, "packets_per_s": 73.6092789998455, "port": 3, "switch": "leaf4"}
  {"bytes_per_s": 186673.202847398, "d_bytes": 15707990, "d_packets": 14607, "dt_s": 84.147, "packets_per_s": 173.58907625940319, "port": 4, "switch": "leaf4"}
  {"bytes_per_s": 63630.064054571165, "d_bytes": 5354279, "d_packets": 7911, "dt_s": 84.147, "packets_per_s": 94.01404684658989, "port": 1, "switch": "spine1"}
  {"bytes_per_s": 123631.71592570144, "d_bytes": 10403238, "d_packets": 10547, "dt_s": 84.147, "packets_per_s": 125.34017849715379, "port": 2, "switch": "spine1"}
  {"bytes_per_s": 124194.83760561873, "d_bytes": 10450623, "d_packets": 9700, "dt_s": 84.147, "packets_per_s": 115.2744601708914, "port": 3, "switch": "spine1"}
  {"bytes_per_s": 215763.6754726847, "d_bytes": 18155866, "d_packets": 17372, "dt_s": 84.147, "packets_per_s": 206.44823939059026, "port": 4, "switch": "spine1"}
  {"bytes_per_s": 183896.0747263717, "d_bytes": 15474303, "d_packets": 13020, "dt_s": 84.147, "packets_per_s": 154.72922385824805, "port": 1, "switch": "spine2"}
  {"bytes_per_s": 126906.35435606736, "d_bytes": 10678789, "d_packets": 10283, "dt_s": 84.147, "packets_per_s": 122.20281174611097, "port": 2, "switch": "spine2"}
  {"bytes_per_s": 116936.45643932642, "d_bytes": 9839852, "d_packets": 10658, "dt_s": 84.147, "packets_per_s": 126.6592986083877, "port": 3, "switch": "spine2"}
  {"bytes_per_s": 37376.666562098064, "d_bytes": 2382912, "d_packets": 3195, "dt_s": 63.754000000000005, "packets_per_s": 50.114502619443485, "port": 4, "switch": "spine2"}
```

#### t43_perm2_ecmp_noclamp

```
port_deltas:
  {"bytes_per_s": 127545.31423854134, "d_bytes": 10660620, "d_packets": 10622, "dt_s": 83.583, "packets_per_s": 127.08325855736214, "port": 1, "switch": "leaf1"}
  {"bytes_per_s": 127575.46391012527, "d_bytes": 10663140, "d_packets": 10660, "dt_s": 83.583, "packets_per_s": 127.53789646219926, "port": 2, "switch": "leaf1"}
  {"bytes_per_s": 128386.39436248998, "d_bytes": 10730920, "d_packets": 12389, "dt_s": 83.583, "packets_per_s": 148.22392113228767, "port": 3, "switch": "leaf1"}
  {"bytes_per_s": 174576.9414871668, "d_bytes": 10576744, "d_packets": 8737, "dt_s": 60.585, "packets_per_s": 144.21061318808285, "port": 4, "switch": "leaf1"}
  {"bytes_per_s": 127190.52917459293, "d_bytes": 10630966, "d_packets": 10589, "dt_s": 83.583, "packets_per_s": 126.6884414294773, "port": 1, "switch": "leaf2"}
  {"bytes_per_s": 126866.50395415336, "d_bytes": 10603883, "d_packets": 10354, "dt_s": 83.583, "packets_per_s": 123.87686491272149, "port": 2, "switch": "leaf2"}
  {"bytes_per_s": 127740.31800725029, "d_bytes": 10676919, "d_packets": 11571, "dt_s": 83.583, "packets_per_s": 138.4372420228994, "port": 3, "switch": "leaf2"}
  {"bytes_per_s": 114312.53963126474, "d_bytes": 9554585, "d_packets": 8999, "dt_s": 83.583, "packets_per_s": 107.66543435866146, "port": 4, "switch": "leaf2"}
  {"bytes_per_s": 125826.97438474331, "d_bytes": 10516996, "d_packets": 10508, "dt_s": 83.583, "packets_per_s": 125.71934484285082, "port": 1, "switch": "leaf3"}
  {"bytes_per_s": 116915.7005611189, "d_bytes": 9772165, "d_packets": 9831, "dt_s": 83.583, "packets_per_s": 117.61961164351602, "port": 2, "switch": "leaf3"}
  {"bytes_per_s": 218984.4585621478, "d_bytes": 18303378, "d_packets": 15885, "dt_s": 83.583, "packets_per_s": 190.05060837730161, "port": 3, "switch": "leaf3"}
  {"bytes_per_s": 23292.715025782756, "d_bytes": 1946875, "d_packets": 4442, "dt_s": 83.583, "packets_per_s": 53.144778244379836, "port": 4, "switch": "leaf3"}
  {"bytes_per_s": 126185.61190672744, "d_bytes": 10546972, "d_packets": 10502, "dt_s": 83.583, "packets_per_s": 125.64755991050812, "port": 1, "switch": "leaf4"}
  {"bytes_per_s": 116960.1713267052, "d_bytes": 9775882, "d_packets": 10063, "dt_s": 83.583, "packets_per_s": 120.39529569410048, "port": 2, "switch": "leaf4"}
  {"bytes_per_s": 62930.60789873539, "d_bytes": 5259929, "d_packets": 6197, "dt_s": 83.583, "packets_per_s": 74.14187095461996, "port": 3, "switch": "leaf4"}
  {"bytes_per_s": 188747.87935345704, "d_bytes": 15776114, "d_packets": 14587, "dt_s": 83.583, "packets_per_s": 174.52113468049723, "port": 4, "switch": "leaf4"}
  {"bytes_per_s": 63792.577437995766, "d_bytes": 5331975, "d_packets": 7859, "dt_s": 83.583, "packets_per_s": 94.0262972135482, "port": 1, "switch": "spine1"}
  {"bytes_per_s": 123211.9689410526, "d_bytes": 10298426, "d_packets": 10443, "dt_s": 83.583, "packets_per_s": 124.94167474247156, "port": 2, "switch": "spine1"}
  {"bytes_per_s": 124866.79109388273, "d_bytes": 10436741, "d_packets": 9731, "dt_s": 83.583, "packets_per_s": 116.423196104471, "port": 3, "switch": "spine1"}
  {"bytes_per_s": 218358.66145029492, "d_bytes": 18251072, "d_packets": 17389, "dt_s": 83.583, "packets_per_s": 208.04469808453874, "port": 4, "switch": "spine1"}
  {"bytes_per_s": 185419.72649940779, "d_bytes": 15497937, "d_packets": 12983, "dt_s": 83.583, "packets_per_s": 155.3306294342151, "port": 1, "switch": "spine2"}
  {"bytes_per_s": 127784.58538219494, "d_bytes": 10680619, "d_packets": 10310, "dt_s": 83.583, "packets_per_s": 123.35044207554168, "port": 2, "switch": "spine2"}
  {"bytes_per_s": 117246.64106337413, "d_bytes": 9799826, "d_packets": 10579, "dt_s": 83.583, "packets_per_s": 126.5687998755728, "port": 3, "switch": "spine2"}
  {"bytes_per_s": 34300.61495924107, "d_bytes": 2158572, "d_packets": 3087, "dt_s": 62.931, "packets_per_s": 49.05372550889069, "port": 4, "switch": "spine2"}
```

### T43（ECMP FCT，同一 seed）

| 設定 | fct_mean_s | fct_p99_s | iter_time_median_s |
|---|---|---|---|
| t43_perm2_ecmp（預設把 socket buffer 夾在 64 * 1460 bytes） | 18.90782265625 | 24.371766 | 25.901782989501953 |
| t43_perm2_ecmp_noclamp（`rcv_pkts` = 0） | 19.098964375 | 23.506172 | 26.355371952056885 |

## size_mb 四分之一（t12_perm2_4x2_mb0625）

`experiments/configs/t12_perm2_4x2.json` 的 `size_mb` 是 2.5。新設定 `experiments/configs/t12_perm2_4x2_mb0625.json` 只把 `size_mb` 改成 0.625（2.5 / 4）。拓樸仍是 `configs/topologies/leafspine_4x2.json`。

`python3 -m workload.calibrate report results/t12_perm2_4x2_mb0625_ecmp/20261218-021643` 印出：

```
# measured
name: "t12_perm2_4x2_mb0625"
mode: "ecmp"
git_commit: "41830b7"
flows_finished: 32
flows_expected: 32
jct_s: 18.76905608177185
fct_mean_s: 3.8763001250000007
fct_p50_s: 4.047179
fct_p99_s: 4.563854
iter_times_s: [4.564538, 4.88264, 5.463419, 4.86464]
iter_time_median_s: 4.88264012336731
flows_with_fct: 32
fct_min_s: 2.186483
fct_max_s: 4.563854
port_deltas:
  {"bytes_per_s": 139049.7106109325, "d_bytes": 2162223, "d_packets": 2244, "dt_s": 15.549999999999999, "packets_per_s": 144.30868167202573, "port": 1, "switch": "leaf1"}
  {"bytes_per_s": 158330.86816720257, "d_bytes": 2462045, "d_packets": 2421, "dt_s": 15.549999999999999, "packets_per_s": 155.6913183279743, "port": 2, "switch": "leaf1"}
  {"bytes_per_s": 167526.1736334405, "d_bytes": 2605032, "d_packets": 2862, "dt_s": 15.549999999999999, "packets_per_s": 184.05144694533763, "port": 3, "switch": "leaf1"}
  {"bytes_per_s": 182533.27330031517, "d_bytes": 2027032, "d_packets": 1811, "dt_s": 11.105, "packets_per_s": 163.0796938316074, "port": 4, "switch": "leaf1"}
  {"bytes_per_s": 149877.4919614148, "d_bytes": 2330595, "d_packets": 2294, "dt_s": 15.549999999999999, "packets_per_s": 147.524115755627, "port": 1, "switch": "leaf2"}
  {"bytes_per_s": 144423.85852090034, "d_bytes": 2245791, "d_packets": 2194, "dt_s": 15.549999999999999, "packets_per_s": 141.09324758842445, "port": 2, "switch": "leaf2"}
  {"bytes_per_s": 166547.26688102895, "d_bytes": 2589810, "d_packets": 2705, "dt_s": 15.549999999999999, "packets_per_s": 173.9549839228296, "port": 3, "switch": "leaf2"}
  {"bytes_per_s": 102899.80707395499, "d_bytes": 1600092, "d_packets": 1661, "dt_s": 15.549999999999999, "packets_per_s": 106.81672025723473, "port": 4, "switch": "leaf2"}
  {"bytes_per_s": 134570.48231511255, "d_bytes": 2092571, "d_packets": 2154, "dt_s": 15.549999999999999, "packets_per_s": 138.52090032154342, "port": 1, "switch": "leaf3"}
  {"bytes_per_s": 129810.09646302252, "d_bytes": 2018547, "d_packets": 2042, "dt_s": 15.549999999999999, "packets_per_s": 131.31832797427654, "port": 2, "switch": "leaf3"}
  {"bytes_per_s": 259373.69774919617, "d_bytes": 4033261, "d_packets": 3521, "dt_s": 15.549999999999999, "packets_per_s": 226.4308681672026, "port": 3, "switch": "leaf3"}
  {"bytes_per_s": 13712.218649517687, "d_bytes": 213225, "d_packets": 729, "dt_s": 15.549999999999999, "packets_per_s": 46.88102893890676, "port": 4, "switch": "leaf3"}
  {"bytes_per_s": 144135.11254019293, "d_bytes": 2241301, "d_packets": 2213, "dt_s": 15.549999999999999, "packets_per_s": 142.31511254019293, "port": 1, "switch": "leaf4"}
  {"bytes_per_s": 130542.18649517685, "d_bytes": 2029931, "d_packets": 2192, "dt_s": 15.549999999999999, "packets_per_s": 140.96463022508038, "port": 2, "switch": "leaf4"}
  {"bytes_per_s": 77686.23794212218, "d_bytes": 1208021, "d_packets": 1499, "dt_s": 15.549999999999999, "packets_per_s": 96.39871382636656, "port": 3, "switch": "leaf4"}
  {"bytes_per_s": 215871.18971061095, "d_bytes": 3356797, "d_packets": 3019, "dt_s": 15.549999999999999, "packets_per_s": 194.14790996784566, "port": 4, "switch": "leaf4"}
  {"bytes_per_s": 76752.92604501608, "d_bytes": 1193508, "d_packets": 1732, "dt_s": 15.549999999999999, "packets_per_s": 111.38263665594856, "port": 1, "switch": "spine1"}
  {"bytes_per_s": 146999.5498392283, "d_bytes": 2285843, "d_packets": 2370, "dt_s": 15.549999999999999, "packets_per_s": 152.411575562701, "port": 2, "switch": "spine1"}
  {"bytes_per_s": 157602.63665594856, "d_bytes": 2450721, "d_packets": 2331, "dt_s": 15.549999999999999, "packets_per_s": 149.90353697749197, "port": 3, "switch": "spine1"}
  {"bytes_per_s": 258286.9453376206, "d_bytes": 4016362, "d_packets": 3777, "dt_s": 15.549999999999999, "packets_per_s": 242.89389067524118, "port": 4, "switch": "spine1"}
  {"bytes_per_s": 211974.79099678458, "d_bytes": 3296208, "d_packets": 2825, "dt_s": 15.549999999999999, "packets_per_s": 181.67202572347267, "port": 1, "switch": "spine2"}
  {"bytes_per_s": 145128.03858520903, "d_bytes": 2256741, "d_packets": 2037, "dt_s": 15.549999999999999, "packets_per_s": 130.9967845659164, "port": 2, "switch": "spine2"}
  {"bytes_per_s": 100882.50803858522, "d_bytes": 1568723, "d_packets": 1800, "dt_s": 15.549999999999999, "packets_per_s": 115.7556270096463, "port": 3, "switch": "spine2"}
  {"bytes_per_s": 22544.259342638452, "d_bytes": 250354, "d_packets": 458, "dt_s": 11.105, "packets_per_s": 41.24268347591175, "port": 4, "switch": "spine2"}
```

同一輪滿 size 的 `t12_perm2_4x2` 印出 `iter_times_s` [23.436973, 23.964652, 26.263541, 24.105575]，`iter_time_median_s` 24.10557508468628。

size 比是 0.625 / 2.5 = 0.25。iteration time 比是 4.88264012336731 / 24.10557508468628 = 0.2025523185492944。時間比和 size 比不是同一個數。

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
