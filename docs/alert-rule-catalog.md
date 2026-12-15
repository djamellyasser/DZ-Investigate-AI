# Alert rule catalog

The [YAML configuration](../configs/alert_rules.yaml) defines synthetic demonstration parameters. It contains no regulatory or production thresholds.

| ID | Scope | Trigger and traceability |
| --- | --- | --- |
| R01 | Account | Largest completed non-own movement compared with a percentile multiple and an absolute floor. MAD mode also compares median plus the configured MAD multiple. |
| R02 | Account | Completed count must meet the recent minimum and exceed the earlier daily completed rate multiple. Failed and rejected counts are reported separately. |
| R03 | Customer | Null-sender completed funding compares with the entire available declared monthly income. The rule requires regular earlier income months and excludes business accounts from this personal comparison. Own transfers and tracked peer credits are excluded. |
| R04 | Account | Requires a count, completed amount, and share of movements to counterparties unseen during the baseline. A new counterparty alone is insufficient. |
| R05 | Account | Requires elevated completed outgoing rates and a sufficiently large credit followed by a debit within a configured time window. The pair is temporal context and does not trace funds. |
| R06 | Account | Total variation measures completed channel-share movement. The result records authorized channels and flags channels outside the account and institution capabilities separately. |
| R07 | Account | An unsuccessful attempt count, share floor and multiple of the earlier share must be met. Failed and rejected attempts stay outside monetary totals. |
| R08 | Customer | Completed non-own transaction frequency compared with an available declared monthly count, scaled by days in the start month. Missing information is recorded separately from the discrepancy. |
| R09 | Account | A configured complaint type linked to an actual transaction becomes available in the observation window. It can cite an older transaction. No baseline sample is required. |
| R10 | Business account | Completed merchant settlements and business revenue compared with their own earlier daily receipt rate. |

Rules emit observations, baseline values, comparison method, explanations, limitations and source links. The engine records availability states for rules that cannot evaluate. Amounts are integer centimes and ratios and shares are basis points.
