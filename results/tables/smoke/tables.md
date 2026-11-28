# Benchmark tables (smoke)

All latencies in microseconds. Host: Intel(R) Core(TM) i5-9300H CPU @ 2.40GHz, Ubuntu 26.04.1 LTS, Python 3.14.7, OpenSSL 4.0.2 25 Aug 2026.

## summary_end_to_end

| operation | profile | n | mean | median | sd | variance | min | max | p95 | p99 | iqr | ci95_mean_low | ci95_mean_high | runs | run_mean_sd |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| conceal_total | B | 100 | 104.650 | 103.937 | 2.035 | 4.142 | 103.153 | 112.309 | 109.531 | 110.465 | 0.668 | nan | nan | 1 | nan |
| deconceal_total | B | 100 | 107.608 | 106.890 | 2.331 | 5.435 | 105.978 | 122.511 | 112.682 | 113.403 | 0.697 | nan | nan | 1 | nan |
| conceal_total | A | 100 | 89.701 | 89.119 | 2.093 | 4.382 | 88.465 | 104.123 | 94.352 | 94.695 | 0.587 | nan | nan | 1 | nan |
| deconceal_total | A | 100 | 55.948 | 55.488 | 1.762 | 3.104 | 54.748 | 65.958 | 60.638 | 63.364 | 0.427 | nan | nan | 1 | nan |

## summary_phases

| phase | profile | n | mean | median | sd | variance | min | max | p95 | p99 | iqr | ci95_mean_low | ci95_mean_high | runs | run_mean_sd |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| conceal:ephemeral_keygen | B | 100 | 27.086 | 27.044 | 0.563 | 0.317 | 26.425 | 32.024 | 27.554 | 27.766 | 0.334 | nan | nan | 1 | nan |
| conceal:shared_secret | B | 100 | 52.116 | 51.888 | 0.990 | 0.980 | 51.668 | 56.465 | 52.627 | 56.433 | 0.182 | nan | nan | 1 | nan |
| conceal:kdf | B | 100 | 7.149 | 6.998 | 0.788 | 0.621 | 6.805 | 11.590 | 7.463 | 11.546 | 0.147 | nan | nan | 1 | nan |
| conceal:aes_encrypt | B | 100 | 12.004 | 11.995 | 0.181 | 0.033 | 11.579 | 12.598 | 12.305 | 12.537 | 0.212 | nan | nan | 1 | nan |
| conceal:mac_generate | B | 100 | 4.944 | 4.896 | 0.487 | 0.237 | 4.677 | 9.650 | 5.064 | 5.256 | 0.145 | nan | nan | 1 | nan |
| deconceal:parse_validate | B | 100 | 30.501 | 30.365 | 0.810 | 0.656 | 29.832 | 35.170 | 30.947 | 34.803 | 0.302 | nan | nan | 1 | nan |
| deconceal:shared_secret | B | 100 | 52.070 | 51.835 | 1.031 | 1.063 | 51.591 | 56.703 | 52.434 | 56.613 | 0.129 | nan | nan | 1 | nan |
| deconceal:kdf | B | 100 | 6.812 | 6.731 | 0.491 | 0.241 | 6.477 | 11.378 | 7.165 | 7.465 | 0.141 | nan | nan | 1 | nan |
| deconceal:mac_verify | B | 100 | 4.623 | 4.604 | 0.115 | 0.013 | 4.401 | 4.935 | 4.865 | 4.928 | 0.131 | nan | nan | 1 | nan |
| deconceal:aes_decrypt | B | 100 | 12.206 | 12.194 | 0.157 | 0.025 | 11.829 | 12.674 | 12.493 | 12.650 | 0.191 | nan | nan | 1 | nan |
| conceal:ephemeral_keygen | A | 100 | 36.972 | 36.830 | 0.740 | 0.548 | 36.521 | 41.413 | 37.193 | 41.018 | 0.187 | nan | nan | 1 | nan |
| conceal:shared_secret | A | 100 | 30.552 | 30.438 | 0.705 | 0.497 | 30.233 | 34.626 | 30.583 | 34.493 | 0.098 | nan | nan | 1 | nan |
| conceal:kdf | A | 100 | 6.485 | 6.424 | 0.478 | 0.228 | 6.217 | 11.010 | 6.832 | 7.010 | 0.139 | nan | nan | 1 | nan |
| conceal:aes_encrypt | A | 100 | 10.815 | 10.730 | 0.477 | 0.228 | 10.465 | 15.058 | 11.233 | 11.879 | 0.203 | nan | nan | 1 | nan |
| conceal:mac_generate | A | 100 | 4.627 | 4.577 | 0.401 | 0.161 | 4.363 | 8.457 | 4.803 | 4.881 | 0.149 | nan | nan | 1 | nan |
| deconceal:parse_validate | A | 100 | 4.932 | 4.880 | 0.449 | 0.201 | 4.637 | 9.228 | 5.074 | 5.374 | 0.139 | nan | nan | 1 | nan |
| deconceal:shared_secret | A | 100 | 30.361 | 30.278 | 0.592 | 0.351 | 30.052 | 34.539 | 30.405 | 34.381 | 0.075 | nan | nan | 1 | nan |
| deconceal:kdf | A | 100 | 5.940 | 5.925 | 0.099 | 0.010 | 5.789 | 6.465 | 6.107 | 6.282 | 0.110 | nan | nan | 1 | nan |
| deconceal:mac_verify | A | 100 | 3.918 | 3.899 | 0.105 | 0.011 | 3.756 | 4.309 | 4.111 | 4.264 | 0.119 | nan | nan | 1 | nan |
| deconceal:aes_decrypt | A | 100 | 10.735 | 10.588 | 0.765 | 0.585 | 10.263 | 15.255 | 11.033 | 15.195 | 0.207 | nan | nan | 1 | nan |

## summary_hn_keygen

| operation | profile | n | mean | median | sd | variance | min | max | p95 | p99 | iqr | ci95_mean_low | ci95_mean_high | runs | run_mean_sd |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| hn_keygen | B | 100 | 22.241 | 22.134 | 0.588 | 0.346 | 21.908 | 26.267 | 22.425 | 25.807 | 0.189 | nan | nan | 1 | nan |
| hn_keygen | A | 100 | 33.516 | 33.391 | 0.621 | 0.386 | 33.152 | 36.638 | 33.853 | 36.506 | 0.150 | nan | nan | 1 | nan |

## comparison_end_to_end

| operation | median_A_us | median_B_us | pct_diff_median_B_vs_A | mean_A_us | mean_B_us | pct_diff_mean_B_vs_A | welch_t_run_means | welch_p_run_means | hedges_g_run_means | mannwhitney_u_pooled | mannwhitney_p_pooled | cliffs_delta_pooled |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| conceal_total | 89.119 | 103.937 | 16.627 | 89.701 | 104.650 | 16.665 | nan | nan | nan | 9933.000 | 0.000 | 0.987 |
| deconceal_total | 55.488 | 106.890 | 92.636 | 55.948 | 107.608 | 92.337 | nan | nan | nan | 10000.000 | 0.000 | 1.000 |

## comparison_phases

| phase | median_A_us | median_B_us | pct_diff_median_B_vs_A | mean_A_us | mean_B_us | pct_diff_mean_B_vs_A | welch_t_run_means | welch_p_run_means | hedges_g_run_means | mannwhitney_u_pooled | mannwhitney_p_pooled | cliffs_delta_pooled |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| conceal:ephemeral_keygen | 36.830 | 27.044 | -26.569 | 36.972 | 27.086 | -26.741 | nan | nan | nan | 0.000 | 0.000 | -1.000 |
| conceal:shared_secret | 30.438 | 51.888 | 70.471 | 30.552 | 52.116 | 70.582 | nan | nan | nan | 10000.000 | 0.000 | 1.000 |
| conceal:kdf | 6.424 | 6.998 | 8.936 | 6.485 | 7.149 | 10.237 | nan | nan | nan | 9823.000 | 0.000 | 0.965 |
| conceal:aes_encrypt | 10.730 | 11.995 | 11.789 | 10.815 | 12.004 | 11.001 | nan | nan | nan | 9884.000 | 0.000 | 0.977 |
| conceal:mac_generate | 4.577 | 4.896 | 6.981 | 4.627 | 4.944 | 6.857 | nan | nan | nan | 9713.000 | 0.000 | 0.943 |
| deconceal:parse_validate | 4.880 | 30.365 | 522.180 | 4.932 | 30.501 | 518.431 | nan | nan | nan | 10000.000 | 0.000 | 1.000 |
| deconceal:shared_secret | 30.278 | 51.835 | 71.195 | 30.361 | 52.070 | 71.501 | nan | nan | nan | 10000.000 | 0.000 | 1.000 |
| deconceal:kdf | 5.925 | 6.731 | 13.594 | 5.940 | 6.812 | 14.683 | nan | nan | nan | 10000.000 | 0.000 | 1.000 |
| deconceal:mac_verify | 3.899 | 4.604 | 18.054 | 3.918 | 4.623 | 17.995 | nan | nan | nan | 10000.000 | 0.000 | 1.000 |
| deconceal:aes_decrypt | 10.588 | 12.194 | 15.163 | 10.735 | 12.206 | 13.705 | nan | nan | nan | 9700.000 | 0.000 | 0.940 |

## comparison_hn_keygen

| operation | median_A_us | median_B_us | pct_diff_median_B_vs_A | mean_A_us | mean_B_us | pct_diff_mean_B_vs_A | welch_t_run_means | welch_p_run_means | hedges_g_run_means | mannwhitney_u_pooled | mannwhitney_p_pooled | cliffs_delta_pooled |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| hn_keygen | 33.391 | 22.134 | -33.712 | 33.516 | 22.241 | -33.641 | nan | nan | nan | 0.000 | 0.000 | -1.000 |

## sizes_octets

| profile | hn_private_key | hn_public_key | ephemeral_public_key | plaintext_bcd_msin | ciphertext | mac_tag | scheme_output | nas_suci_contents | nas_suci_ie | suci_string_chars | overhead_vs_plain_msin |
|---|---|---|---|---|---|---|---|---|---|---|---|
| A | 32 | 32 | 32 | 5 | 5 | 8 | 45 | 53 | 55 | 113 | 40 |
| B | 32 | 33 | 33 | 5 | 5 | 8 | 46 | 54 | 56 | 115 | 41 |

## throughput

| profile | conceal_ops_per_s_mean | conceal_ops_per_s_std | conceal_ops_per_s_min | conceal_ops_per_s_max | deconceal_ops_per_s_mean | deconceal_ops_per_s_std | deconceal_ops_per_s_min | deconceal_ops_per_s_max |
|---|---|---|---|---|---|---|---|---|
| A | 11329.552 | nan | 11329.552 | 11329.552 | 18357.944 | nan | 18357.944 | 18357.944 |
| B | 9751.921 | nan | 9751.921 | 9751.921 | 9126.642 | nan | 9126.642 | 9126.642 |

## resources

| profile | workload | cpu_time_us_per_op_mean | cpu_time_us_per_op_std | cpu_utilisation_mean | cpu_utilisation_std | peak_rss_mib_mean | peak_rss_mib_std | rss_delta_kib_mean | rss_delta_kib_std | py_peak_kib_mean | py_peak_kib_std |
|---|---|---|---|---|---|---|---|---|---|---|---|
| A | conceal | 87.670 | nan | 1.000 | nan | 78.902 | nan | 0.000 | nan | 0.925 | nan |
| A | deconceal | 54.220 | nan | 1.001 | nan | 79.078 | nan | 0.000 | nan | 0.971 | nan |
| A | hn_keygen | 33.360 | nan | 1.001 | nan | 79.078 | nan | 0.000 | nan | 0.110 | nan |
| B | conceal | 100.860 | nan | 1.000 | nan | 79.078 | nan | 0.000 | nan | 0.902 | nan |
| B | deconceal | 103.620 | nan | 1.000 | nan | 79.078 | nan | 0.000 | nan | 0.979 | nan |
| B | hn_keygen | 21.450 | nan | 1.001 | nan | 79.078 | nan | 0.000 | nan | 0.127 | nan |
