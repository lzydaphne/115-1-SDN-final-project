| exp_id | mode | pattern | metric | median | q1 | q3 | n_runs | accept_id | threshold | pass |
|---|---|---|---|---|---|---|---|---|---|---|
| E1 | ecmp | perm2 | leaf_collision_fraction | 0.5083 | 0.5083 | 0.5083 | 1 | A2 | 0.35-0.65 | yes |
| E1 | ecmp | perm2 | iter_time_no_collision_s | 2.1731 | 2.0133 | 2.2475 | 4 |  |  |  |
| E1 | ecmp | perm2 | iter_time_with_collision_s | 3.3151 | 3.0437 | 3.7475 | 86 |  |  |  |
| E1 | ecmp | perm2 | t_ideal_s | 2.1731 | 2.1731 | 2.1731 | 1 |  |  |  |
| E1 | ecmp | perm2 | collided_iter_time_over_t_ideal | 1.5255 | 1.5255 | 1.5255 | 1 | A2 | >=1.7 | no |
| E1 | ecmp | perm2 | jain_index | 0.8911 | 0.8672 | 0.9442 | 30 |  |  |  |
| E2 | ecmp | perm2 | iter_time_s | 3.3268 | 3.0507 | 3.6841 | 30 |  |  |  |
| E2 | ecmp | perm2 | iter_time_norm | 1.5309 | 1.4039 | 1.6953 | 30 |  |  |  |
| E2 | ecmp | perm2 | fct_p50_s | 1.8056 | 1.8056 | 1.8056 | 1 |  |  |  |
| E2 | ecmp | perm2 | fct_p95_s | 2.7112 | 2.7112 | 2.7112 | 1 |  |  |  |
| E2 | ecmp | perm2 | jain_index | 0.8911 | 0.8672 | 0.9442 | 30 |  |  |  |
| E2 | ecmp | perm2 | tcp_retrans_segs | 170.5 | 134.5 | 200.75 | 30 |  |  |  |
| E2 | flowlet | perm2 | iter_time_s | 3.2525 | 3.0568 | 3.5993 | 30 |  |  |  |
| E2 | flowlet | perm2 | iter_time_norm | 1.4967 | 1.4067 | 1.6563 | 30 |  |  |  |
| E2 | flowlet | perm2 | fct_p50_s | 1.7557 | 1.7557 | 1.7557 | 1 |  |  |  |
| E2 | flowlet | perm2 | fct_p95_s | 2.6525 | 2.6525 | 2.6525 | 1 |  |  |  |
| E2 | flowlet | perm2 | jain_index | 0.9102 | 0.8922 | 0.9515 | 30 |  |  |  |
| E2 | flowlet | perm2 | tcp_retrans_segs | 152.0 | 123.75 | 191.75 | 30 |  |  |  |
| E2 | ca | perm2 | iter_time_s | 2.3131 | 1.8355 | 2.5088 | 30 |  |  |  |
| E2 | ca | perm2 | iter_time_norm | 1.0644 | 0.8446 | 1.1545 | 30 | A3 | <=1.2 | yes |
| E2 | ca | perm2 | fct_p50_s | 1.5958 | 1.5958 | 1.5958 | 1 |  |  |  |
| E2 | ca | perm2 | fct_p95_s | 2.1889 | 2.1889 | 2.1889 | 1 |  |  |  |
| E2 | ca | perm2 | jain_index | 0.9804 | 0.9726 | 0.989 | 30 | A3 | >=0.95 |  |
| E2 | ca | perm2 | tcp_retrans_segs | 47.0 | 36.25 | 61.0 | 30 |  |  |  |
| E2 | ca | perm2 | all_stale_events | 0.0 | 0.0 | 0.0 | 30 | A6 | 0 | yes |
| E2 | ca | perm2 | failover_repin_events | 0.0 | 0.0 | 0.0 | 30 | A6 | 0 | yes |
| E2 | ca | perm2 | probe_pps_per_link | 63.7358 | 63.6192 | 63.8123 | 30 |  |  |  |
| E2 | ca | perm2 | probe_byte_share_of_link | 0.0054 | 0.0054 | 0.0054 | 30 | A7 | <=0.01 | yes |
| E2 | flowlet | perm2 | iter_time_reduction_vs_ecmp | 0.0223 | 0.0223 | 0.0223 | 1 |  |  |  |
| E2 | ca | perm2 | iter_time_reduction_vs_ecmp | 0.3047 | 0.3047 | 0.3047 | 1 | A3 | >=0.30 | yes |
| E2 | flowlet | perm2 | retrans_over_ecmp | 0.8915 | 0.8915 | 0.8915 | 1 | A4 | <=2 | yes |
| E2 | ca | perm2 | retrans_over_ecmp | 0.2757 | 0.2757 | 0.2757 | 1 | A4 | <=2 | yes |
| E2 | ecmp | all_to_all | iter_time_s | 6.5358 | 6.356 | 6.8849 | 10 |  |  |  |
| E2 | ecmp | all_to_all | iter_time_norm | 1.0 | 0.9725 | 1.0534 | 10 |  |  |  |
| E2 | ecmp | all_to_all | fct_p50_s | 3.644 | 3.644 | 3.644 | 1 |  |  |  |
| E2 | ecmp | all_to_all | fct_p95_s | 5.5361 | 5.5361 | 5.5361 | 1 |  |  |  |
| E2 | ecmp | all_to_all | jain_index | 0.98 | 0.9776 | 0.9897 | 10 |  |  |  |
| E2 | ecmp | all_to_all | tcp_retrans_segs | 3703.5 | 3478.75 | 3935.5 | 10 |  |  |  |
| E2 | flowlet | all_to_all | iter_time_s | 5.4118 | 5.1995 | 5.6204 | 10 |  |  |  |
| E2 | flowlet | all_to_all | iter_time_norm | 0.828 | 0.7955 | 0.8599 | 10 |  |  |  |
| E2 | flowlet | all_to_all | fct_p50_s | 4.1345 | 4.1345 | 4.1345 | 1 |  |  |  |
| E2 | flowlet | all_to_all | fct_p95_s | 5.092 | 5.092 | 5.092 | 1 |  |  |  |
| E2 | flowlet | all_to_all | jain_index | 0.9944 | 0.9934 | 0.9975 | 10 |  |  |  |
| E2 | flowlet | all_to_all | tcp_retrans_segs | 4142.5 | 3980.25 | 4217.75 | 10 |  |  |  |
| E2 | ca | all_to_all | iter_time_s | 5.6599 | 5.6179 | 5.7686 | 10 |  |  |  |
| E2 | ca | all_to_all | iter_time_norm | 0.866 | 0.8596 | 0.8826 | 10 |  |  |  |
| E2 | ca | all_to_all | fct_p50_s | 4.1535 | 4.1535 | 4.1535 | 1 |  |  |  |
| E2 | ca | all_to_all | fct_p95_s | 4.9429 | 4.9429 | 4.9429 | 1 |  |  |  |
| E2 | ca | all_to_all | jain_index | 0.9979 | 0.9967 | 0.999 | 10 | A3 | >=0.95 |  |
| E2 | ca | all_to_all | tcp_retrans_segs | 2433.0 | 2111.5 | 3103.0 | 10 |  |  |  |
| E2 | ca | all_to_all | all_stale_events | 0.0 | 0.0 | 0.0 | 10 | A6 | 0 | yes |
| E2 | ca | all_to_all | failover_repin_events | 0.0 | 0.0 | 0.0 | 10 | A6 | 0 | yes |
| E2 | ca | all_to_all | probe_pps_per_link | 61.5364 | 61.5134 | 61.6117 | 10 |  |  |  |
| E2 | ca | all_to_all | probe_byte_share_of_link | 0.0053 | 0.0052 | 0.0053 | 10 | A7 | <=0.01 | yes |
| E2 | flowlet | all_to_all | iter_time_reduction_vs_ecmp | 0.172 | 0.172 | 0.172 | 1 |  |  |  |
| E2 | ca | all_to_all | iter_time_reduction_vs_ecmp | 0.134 | 0.134 | 0.134 | 1 |  |  |  |
| E2 | flowlet | all_to_all | retrans_over_ecmp | 1.1185 | 1.1185 | 1.1185 | 1 | A4 | <=2 | yes |
| E2 | ca | all_to_all | retrans_over_ecmp | 0.6569 | 0.6569 | 0.6569 | 1 | A4 | <=2 | yes |
| E2 | flowlet | perm2 | iter_time_s_flowlet_timeout_200ms | 3.4668 | 3.0097 | 3.5794 | 10 |  |  |  |
| E2 | flowlet | perm2 | iter_time_s_flowlet_timeout_50ms | 2.6045 | 2.5096 | 2.7637 | 10 |  |  |  |
| E2 | ca | perm2 | iter_time_s_flowlet_timeout_200ms | 2.3144 | 2.2366 | 2.4013 | 10 |  |  |  |
| E2 | ca | perm2 | iter_time_s_flowlet_timeout_50ms | 2.1871 | 1.9953 | 2.2042 | 10 |  |  |  |
| E3 | ecmp | all_to_all | degraded_share_50pct | 0.4678 | 0.4072 | 0.5719 | 10 |  |  |  |
| E3 | ecmp | all_to_all | iter_time_s_50pct | 13.5666 | 12.0677 | 15.1091 | 10 |  |  |  |
| E3 | ecmp | all_to_all | iter_time_over_ecmp_50pct | 1.0 | 1.0 | 1.0 | 1 |  |  |  |
| E3 | ca | all_to_all | degraded_share_50pct | 0.347 | 0.3265 | 0.3671 | 10 | A5 | <=0.40 | yes |
| E3 | ca | all_to_all | iter_time_s_50pct | 7.7432 | 7.01 | 8.3439 | 10 |  |  |  |
| E3 | ca | all_to_all | iter_time_over_ecmp_50pct | 0.5708 | 0.5708 | 0.5708 | 1 | A5 | <=0.8 | yes |
| E3 | ca_nocap | all_to_all | degraded_share_50pct | 0.3634 | 0.3564 | 0.375 | 10 |  |  |  |
| E3 | ca_nocap | all_to_all | iter_time_s_50pct | 8.4217 | 8.0293 | 8.6993 | 10 |  |  |  |
| E3 | ca_nocap | all_to_all | iter_time_over_ecmp_50pct | 0.6208 | 0.6208 | 0.6208 | 1 |  |  |  |
| E3 | ecmp | all_to_all | degraded_share_25pct | 0.4663 | 0.4117 | 0.5718 | 10 |  |  |  |
| E3 | ecmp | all_to_all | iter_time_s_25pct | 27.4747 | 25.8009 | 29.7645 | 10 |  |  |  |
| E3 | ecmp | all_to_all | iter_time_over_ecmp_25pct | 1.0 | 1.0 | 1.0 | 1 |  |  |  |
| E3 | ca | all_to_all | degraded_share_25pct | 0.2209 | 0.2102 | 0.2449 | 10 |  |  |  |
| E3 | ca | all_to_all | iter_time_s_25pct | 10.575 | 9.7587 | 11.4272 | 10 |  |  |  |
| E3 | ca | all_to_all | iter_time_over_ecmp_25pct | 0.3849 | 0.3849 | 0.3849 | 1 |  |  |  |
| E3 | ca_nocap | all_to_all | degraded_share_25pct | 0.2667 | 0.2497 | 0.2918 | 10 |  |  |  |
| E3 | ca_nocap | all_to_all | iter_time_s_25pct | 16.4399 | 16.1385 | 16.8822 | 10 |  |  |  |
| E3 | ca_nocap | all_to_all | iter_time_over_ecmp_25pct | 0.5984 | 0.5984 | 0.5984 | 1 |  |  |  |
| E4 | ecmp+ctrl_failover | single | local_interruption_ms | 185.2974 | 178.5848 | 207.2066 | 20 | A6 | median<=140, max<=250 | no |
| E4 | ecmp+ctrl_failover | single | local_interruption_max_ms | 255.4562 | 255.4562 | 255.4562 | 1 |  |  |  |
| E4 | ecmp+ctrl_failover | single | local_lost_packets_per_hit_flow | 8.0 | 7.0 | 9.0 | 20 |  |  |  |
| E4 | ecmp+ctrl_failover | single | local_affected_udp_flows_per_run | 2.0 | 1.0 | 3.0 | 10 |  |  |  |
| E4 | ecmp+ctrl_failover | single | local_ctrl_fault_to_update_ms | 165.8266 | 148.8641 | 175.649 | 10 |  |  |  |
| E4 | ca+dp_failover_200ms | single | local_interruption_ms | 220.2867 | 218.702 | 221.6578 | 24 | A6 | median<=140, max<=250 | no |
| E4 | ca+dp_failover_200ms | single | local_interruption_max_ms | 242.9078 | 242.9078 | 242.9078 | 1 |  |  |  |
| E4 | ca+dp_failover_200ms | single | local_lost_packets_per_hit_flow | 10.0 | 10.0 | 10.0 | 24 |  |  |  |
| E4 | ca+dp_failover_200ms | single | local_affected_udp_flows_per_run | 3.0 | 1.5 | 3.0 | 10 |  |  |  |
| E4 | ca+dp_failover_100ms | single | local_interruption_ms | 120.7209 | 118.3181 | 124.2452 | 23 | A6 | median<=140, max<=250 | yes |
| E4 | ca+dp_failover_100ms | single | local_interruption_max_ms | 156.4379 | 156.4379 | 156.4379 | 1 |  |  |  |
| E4 | ca+dp_failover_100ms | single | local_lost_packets_per_hit_flow | 5 | 5.0 | 5.0 | 23 |  |  |  |
| E4 | ca+dp_failover_100ms | single | local_affected_udp_flows_per_run | 3.0 | 1.25 | 3.0 | 10 |  |  |  |
| E4 | ca+dp_failover_60ms | single | local_interruption_ms | 116.3087 | 111.3587 | 118.6097 | 14 | A6 | median<=140, max<=250 | yes |
| E4 | ca+dp_failover_60ms | single | local_interruption_max_ms | 147.2576 | 147.2576 | 147.2576 | 1 |  |  |  |
| E4 | ca+dp_failover_60ms | single | local_lost_packets_per_hit_flow | 3.0 | 3.0 | 3.75 | 14 |  |  |  |
| E4 | ca+dp_failover_60ms | single | local_affected_udp_flows_per_run | 2.0 | 0.5 | 2.0 | 10 |  |  |  |
| E4 | ecmp+ctrl_failover | single | remote_interruption_ms | 183.2168 | 166.0228 | 201.0796 | 23 | A6 | median<=140, max<=250 | no |
| E4 | ecmp+ctrl_failover | single | remote_interruption_max_ms | 219.2934 | 219.2934 | 219.2934 | 1 |  |  |  |
| E4 | ecmp+ctrl_failover | single | remote_lost_packets_per_hit_flow | 8 | 7.0 | 9.0 | 23 |  |  |  |
| E4 | ecmp+ctrl_failover | single | remote_affected_udp_flows_per_run | 2.5 | 2.0 | 3.0 | 10 |  |  |  |
| E4 | ecmp+ctrl_failover | single | remote_ctrl_fault_to_update_ms | 165.6225 | 148.5904 | 181.9668 | 10 |  |  |  |
| E4 | ca+dp_failover_200ms | single | remote_interruption_ms | 220.6719 | 218.8706 | 241.0361 | 18 | A6 | median<=140, max<=250 | no |
| E4 | ca+dp_failover_200ms | single | remote_interruption_max_ms | 243.5789 | 243.5789 | 243.5789 | 1 |  |  |  |
| E4 | ca+dp_failover_200ms | single | remote_lost_packets_per_hit_flow | 10.0 | 10.0 | 11.0 | 18 |  |  |  |
| E4 | ca+dp_failover_200ms | single | remote_affected_udp_flows_per_run | 1.0 | 1.0 | 3.0 | 10 |  |  |  |
| E4 | ca+dp_failover_100ms | single | remote_interruption_ms | 119.5352 | 117.8634 | 124.9199 | 17 | A6 | median<=140, max<=250 | yes |
| E4 | ca+dp_failover_100ms | single | remote_interruption_max_ms | 150.0785 | 150.0785 | 150.0785 | 1 |  |  |  |
| E4 | ca+dp_failover_100ms | single | remote_lost_packets_per_hit_flow | 5 | 5.0 | 5.0 | 17 |  |  |  |
| E4 | ca+dp_failover_100ms | single | remote_affected_udp_flows_per_run | 1.0 | 1.0 | 2.75 | 10 |  |  |  |
| E4 | ca+dp_failover_60ms | single | remote_interruption_ms | 107.1135 | 105.8705 | 107.8547 | 4 | A6 | median<=140, max<=250 | yes |
| E4 | ca+dp_failover_60ms | single | remote_interruption_max_ms | 107.8627 | 107.8627 | 107.8627 | 1 |  |  |  |
| E4 | ca+dp_failover_60ms | single | remote_lost_packets_per_hit_flow | 3.0 | 3.0 | 3.0 | 4 |  |  |  |
| E4 | ca+dp_failover_60ms | single | remote_affected_udp_flows_per_run | 0.0 | 0.0 | 1.0 | 10 |  |  |  |
| E4 | ca_path_timeout_200ms | perm2 | nofail_failover_repin_events | 0.0 | 0.0 | 0.0 | 30 | A6 | 0 | yes |
| E4 | ca_path_timeout_200ms | perm2 | nofail_all_stale_events | 0.0 | 0.0 | 0.0 | 30 | A6 | 0 | yes |
| E4 | ca_path_timeout_200ms | perm2 | nofail_runs_with_false_repin | 0 | 0 | 0 | 1 |  |  |  |
| E4 | ca_path_timeout_200ms | perm2 | nofail_iter_time_s | 2.3131 | 1.8355 | 2.5088 | 30 |  |  |  |
| E4 | ca_path_timeout_100ms | perm2 | nofail_failover_repin_events | 0.0 | 0.0 | 0.0 | 10 | A6 | 0 | no |
| E4 | ca_path_timeout_100ms | perm2 | nofail_all_stale_events | 0.0 | 0.0 | 0.0 | 10 | A6 | 0 | yes |
| E4 | ca_path_timeout_100ms | perm2 | nofail_runs_with_false_repin | 1 | 1 | 1 | 1 |  |  |  |
| E4 | ca_path_timeout_100ms | perm2 | nofail_iter_time_s | 2.6438 | 2.4539 | 2.7145 | 10 |  |  |  |
| E4 | ca_path_timeout_60ms | perm2 | nofail_failover_repin_events | 85.0 | 78.75 | 139.5 | 10 | A6 | 0 | no |
| E4 | ca_path_timeout_60ms | perm2 | nofail_all_stale_events | 51.5 | 44.5 | 93.25 | 10 | A6 | 0 | no |
| E4 | ca_path_timeout_60ms | perm2 | nofail_runs_with_false_repin | 10 | 10 | 10 | 1 |  |  |  |
| E4 | ca_path_timeout_60ms | perm2 | nofail_iter_time_s | 2.8555 | 2.6569 | 2.9279 | 10 |  |  |  |
