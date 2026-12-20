# Suggested captions and how to read each figure

**fig_policy_key**: Policies compared. Colour encodes family and is identical in every figure. *Read it first.*

**fig_sweep_clients** (headline): Response time as the number of independent client proxies grows (total traffic constant).
Per-proxy feedback policies get slower because each proxy sees a smaller share of traffic; TIRE's decisions use fleet-wide telemetry and stay flat.
*How to read: lower is better; both axes are on a log scale; find where the TIRE lines cross the orange lines.*

**fig_sweep_period**: Response time versus how often nodes report telemetry. Feedback-based and static policies do not use telemetry, so their lines are flat. TIRE degrades as the data it decides on gets older.
**fig_sweep_load**: Response time versus offered load (fraction of total fleet capacity).

**fig_steady_stale / fig_failure_scenarios**: Each bar is the mean response time as a multiple of the oracle (1x = best possible). Whiskers: 95% CI over seeds.
**fig_failures**: What happens when nodes fail: failed requests, how long until the router stops sending traffic to dead nodes, and tail latency under gray failure.
**fig_forest_tire-p2c / fig_forest_tire-sp2c**: One row per condition. Each dot is the ratio of TIRE's latency to the baseline's, paired per seed. Left of the 1x line = TIRE is faster. Green/red = the 95% CI excludes 1.
**fig_heatmap_regret**: The whole evaluation on one page: distance from the oracle for every policy in every condition.
**fig_strategies**: Which TIRE selection strategy is worth using: quality vs per-decision cost, and tail latency across three scenarios.
**fig_affinity**: The price of session affinity: fraction of requests that moved node versus latency.
**fig_lb_cost, fig_ingest, fig_backend_latency**: Component evaluations of the decision path, the ingest protocol and the backend reaction time.
