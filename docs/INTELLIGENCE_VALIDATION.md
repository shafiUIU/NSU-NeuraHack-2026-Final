# Intelligence Validation & Role Evidence

Generated automatically by [`backend/engine/train.py`](../backend/engine/train.py) using a strict zero-leakage temporal split.

## 1. Zero-Leakage Temporal Split & Model Metrics
- **Train window (generated baseline `< 2025-11-28`):** `336` DMA-day rows (`25` physical leak rows)
- **Unseen Evaluation window (`>= 2025-11-28`, original `Data_Pack` rows):** `32` DMA-day rows (`3` physical leak rows)
- **LightGBM Unseen ROC-AUC:** `0.9483` | **PR-AUC:** `0.5000` | **F1 (`thr=0.50`):** `0.6667`
- **`ground_truth_tag` leakage check:** Excluded from `TEMPORAL_FEATURES`, `HYDRAULIC_FEATURES`, and `RANKER_FEATURES`.

## 2. Top Predictive Features (LightGBM Impact Ranker)
| Feature | Split Importance |
|---|---|
| `nf_zscore_14d` | 176 |
| `nf_pct_vs_baseline` | 149 |
| `nf_cusum_pos` | 6 |
| `apparent_loss_kl` | 4 |
| `heat_anomaly_c` | 4 |
| `apparent_loss_zscore_14d` | 3 |
| `reports_raw_24h` | 1 |
| `night_to_avg_ratio` | 0 |

## 3. Holdout Injection Validation (`samples/holdout_injection.csv`)
- **Positive leak injection (`DMA-BRD-005`, `night_flow=14.2`):** Rank #3, score `66`, ML risk `99.96%` (`Sustained night-flow uplift suspected`)
- **Negative control (`DMA-UTT-011`, `night_flow=11.1`):** Rank #7, score `9`, ML risk `0.04%` (`Nominal baseline`)

## 4. Scenario Replay Behavior (A-E)
| Scenario | Top DMA | Pattern | Confidence | Review Required | Degraded Mode |
|---|---|---|---|---|---|
| **base** | `DMA-GUL-014` | Night-flow uplift + report cluster | `0.78` | `False` | `False` |
| **A** | `DMA-JTR-002` | Consumption spike: billing artifact suspected | `0.52` | `True` | `False` |
| **B** | `DMA-DHN-003` | Report-driven suspicion (verify-first) | `0.38` | `True` | `False` |
| **C** | `DMA-GUL-014` | Night-flow uplift + report cluster | `0.35` | `True` | `True` |
| **D** | `DMA-MDP-007` | Heat demand surge + suspected leak overlap | `0.64` | `False` | `False` |
| **E** | `DMA-GUL-014` | Closed: metrics normalizing after repair | `0.88` | `False` | `False` |
