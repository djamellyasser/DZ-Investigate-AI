# DZ-BankSim data quality report

Generated from seed **42**. The observation window is **2025-01-01** through **2025-06-30** in Africa/Algiers. Every financial record is synthetic.

| Operational table | Rows |
| --- | ---: |
| Institutions | 10 |
| Customers | 1,000 |
| Accounts | 1,500 |
| Merchants | 200 |
| Transactions | 100,000 |

| Transaction status | Rows |
| --- | ---: |
| Completed | 95,738 |
| Rejected | 3,184 |
| Failed | 1,078 |

| Channel | Attempts |
| --- | ---: |
| Internet | 24,029 |
| ATM | 23,845 |
| Bank transfer | 21,823 |
| TPE | 12,848 |
| Branch | 8,674 |
| Mobile | 5,600 |
| QR | 3,181 |

Validation passed with **0** duplicate identifiers and **0** invalid transactions. Recorded failed and rejected attempts passed validation and left all balances unchanged.

| Expected nullable transaction field | Missing values |
| --- | ---: |
| sender_account_id | 14,674 |
| receiver_account_id | 25,783 |
| merchant_id | 59,942 |

Source and destination nulls represent money entering or leaving the observed ledger. Merchant IDs are present for merchant and bill payments. Required fields across all five tables contain zero nulls.

| Reconciliation | Centimes |
| --- | ---: |
| Opening balance total | 19,412,197,364 |
| Net completed movement from external counterparties | 16,268,163,153 |
| Closing balance total | 35,680,360,517 |
| Unreconciled difference | **0** |

- 1,000 customers and 1,500 accounts have at least one attempted movement.
- The median attempted amount is 5,926.96 DZD. Median monthly income is 70,011.00 DZD. Median closing balance is 100,515.16 DZD.
- Daily attempts range from 387 to 785 with a median of 543.
- The completed internal graph has 20,483 distinct directed account pairs and 1 weak components, including isolates.
- 50 fictional evaluation cases are stored outside the five operational Parquet files.

| Export | SHA-256 |
| --- | --- |
| `institutions.parquet` | `96e7e9c7bb36029bf40cf4d1605cb4ee1d9bc343927b503ddb909853cc14a9f2` |
| `customers.parquet` | `87df0ee9e43d8f735c57760f13bc6ac039d19d46b2053a612bc1ade8192a7749` |
| `accounts.parquet` | `faf014c3df53481a1001bbbc7da7f5e8ba73ec01a5336b4de9e5940953c61252` |
| `merchants.parquet` | `f8f8b05eedfbe25d8bf46ab12cfad605e10671f4160d16c8309aea0c016edf04` |
| `transactions.parquet` | `9d1f12c7a97841ea5856f73577aa9cce7799a29370a1f2a906650817de6c8739` |

The machine-readable checks and figures are under `data/reports/`.
