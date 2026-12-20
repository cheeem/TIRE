# Findings computed from the data

Every number below is computed by `tools/paper_report.py`; nothing is hand-entered.

Seeds per condition: 5. Conditions compared: 16.

## Win / tie / loss, paired per-seed ratios, 95% CI

| TIRE policy | vs baseline | mean (W/T/L) | p99 (W/T/L) |
|---|---|---|---|
| TIRE P2C | Peak-EWMA | 0/0/16 | 0/0/16 |
| TIRE P2C | Least-request | 3/6/7 | 2/1/13 |
| TIRE P2C | Static WRR | 2/1/13 | 2/1/13 |
| TIRE P2C | Static hash | 15/1/0 | 14/2/0 |
| TIRE P2C | Round robin | 16/0/0 | 15/1/0 |
| TIRE P2C | Random | 16/0/0 | 15/1/0 |
| TIRE sticky P2C | Peak-EWMA | 0/0/16 | 0/0/16 |
| TIRE sticky P2C | Least-request | 2/2/12 | 2/2/12 |
| TIRE sticky P2C | Static WRR | 1/1/14 | 2/1/13 |
| TIRE sticky P2C | Static hash | 13/1/2 | 13/2/1 |
| TIRE sticky P2C | Round robin | 16/0/0 | 15/1/0 |
| TIRE sticky P2C | Random | 16/0/0 | 15/1/0 |

## Where TIRE P2C is significantly better / worse than each main baseline (mean latency)

**vs Peak-EWMA**
- better in: none
- worse in: Steady load (baseline setup) (2.77x), Stale telemetry (250 ms reports) (8.16x), Gray failure (10% of nodes 8x slower) (1.98x), Crash (5% of nodes die) (1.98x), Telemetry period 10 ms (2.24x), Telemetry period 25 ms (2.51x), Telemetry period 100 ms (4.06x), Telemetry period 500 ms (13.36x), 1 client proxies (4.40x), 4 client proxies (3.56x), 64 client proxies (2.17x), Offered load 0.5 (2.23x), Offered load 0.6 (2.37x), Offered load 0.7 (2.43x), Offered load 0.9 (3.87x), Offered load 0.95 (3.43x)

**vs Least-request**
- better in: Gray failure (10% of nodes 8x slower) (0.87x), Telemetry period 10 ms (0.82x), 64 client proxies (0.41x)
- worse in: Stale telemetry (250 ms reports) (2.97x), Telemetry period 100 ms (1.48x), Telemetry period 500 ms (4.81x), 1 client proxies (3.59x), 4 client proxies (2.22x), Offered load 0.9 (1.44x), Offered load 0.95 (1.61x)

**vs Static WRR**
- better in: Gray failure (10% of nodes 8x slower) (0.18x), Crash (5% of nodes die) (0.89x)
- worse in: Steady load (baseline setup) (3.25x), Stale telemetry (250 ms reports) (9.55x), Telemetry period 10 ms (2.58x), Telemetry period 25 ms (2.89x), Telemetry period 100 ms (4.76x), Telemetry period 500 ms (15.33x), 1 client proxies (5.04x), 4 client proxies (4.58x), Offered load 0.5 (1.97x), Offered load 0.6 (2.25x), Offered load 0.7 (2.65x), Offered load 0.9 (4.65x), Offered load 0.95 (4.64x)

## Crossover points

- client proxies, TIRE P2C / Least-request mean-latency ratio: 1: 3.59x (TIRE worse); 4: 2.22x (TIRE worse); 16: 1.01x (tie); 64: 0.41x (TIRE better)
- client proxies, TIRE P2C / Peak-EWMA mean-latency ratio: 1: 4.40x (TIRE worse); 4: 3.56x (TIRE worse); 16: 2.77x (TIRE worse); 64: 2.17x (TIRE worse)
- telemetry period (ms), TIRE P2C / Least-request mean-latency ratio: 10: 0.82x (TIRE better); 25: 0.92x (tie); 50: 1.01x (tie); 100: 1.48x (TIRE worse); 250: 2.97x (TIRE worse); 500: 4.81x (TIRE worse)
- telemetry period (ms), TIRE P2C / Peak-EWMA mean-latency ratio: 10: 2.24x (TIRE worse); 25: 2.51x (TIRE worse); 50: 2.77x (TIRE worse); 100: 4.06x (TIRE worse); 250: 8.16x (TIRE worse); 500: 13.36x (TIRE worse)
- offered load, TIRE P2C / Least-request mean-latency ratio: 0.5: 1.03x (tie); 0.6: 0.97x (tie); 0.7: 0.94x (tie); 0.8: 1.01x (tie); 0.9: 1.44x (TIRE worse); 0.95: 1.61x (TIRE worse)
- offered load, TIRE P2C / Peak-EWMA mean-latency ratio: 0.5: 2.23x (TIRE worse); 0.6: 2.37x (TIRE worse); 0.7: 2.43x (TIRE worse); 0.8: 2.77x (TIRE worse); 0.9: 3.87x (TIRE worse); 0.95: 3.43x (TIRE worse)

## Distance from the oracle (mean latency multiple), geometric mean over all conditions

- Linkerd-style peak-EWMA (per proxy): geo-mean 4.6x, worst case 10.4x
- Static weighted round robin: geo-mean 5.3x, worst case 72.4x
- Envoy-style least-request (per proxy): geo-mean 11.0x, worst case 31.7x
- TIRE: power of two choices: geo-mean 14.8x, worst case 61.0x
- TIRE: sticky power of two choices: geo-mean 21.1x, worst case 114.2x
- TIRE: weighted random: geo-mean 26.0x, worst case 62.6x
- TIRE: weighted round robin: geo-mean 27.6x, worst case 66.0x
- Static-weight rendezvous hash: geo-mean 52.2x, worst case 202.0x
- TIRE: weighted rendezvous: geo-mean 53.5x, worst case 195.9x
- TIRE: random on eligible: geo-mean 66.5x, worst case 115.5x
- TIRE: round robin on eligible: geo-mean 69.2x, worst case 118.5x
- TIRE: always best score: geo-mean 101.7x, worst case 204.7x
- Round robin: geo-mean 119.4x, worst case 198.1x
- Random: geo-mean 121.5x, worst case 197.4x
