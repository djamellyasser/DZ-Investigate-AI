# DZ-BankSim data dictionary

Money columns ending in `_dzd` use signed 64-bit integers in **centimes**. Divide by 100 for display in DZD. Timestamps are microsecond-resolution Parquet timestamps with timezone `Africa/Algiers`. Calendar dates use Parquet Date32. Identifiers are synthetic strings. All fields are required except the three nullable transaction fields described below.

## Institutions

| Field | Definition |
| --- | --- |
| `institution_id`, `institution_name` | Fictional code and display name such as DZ-BANK-01 |
| `institution_type` | Commercial bank, Public-style bank, Private-style bank, or Postal financial institution |
| `country` | Algeria |
| `supported_payment_channels` | List of enabled simulated channels |
| `source` | Synthetic provenance constant |

## Customers

| Field | Definition |
| --- | --- |
| `customer_id` | Unique synthetic customer key |
| `first_name`, `last_name` | Fictional Arabic-script or French-transliterated name |
| `age` | Simulated age in whole years |
| `wilaya`, `municipality` | Synthetic residence selected from Algeria locality names |
| `occupation`, `employment_status` | Simulated economic role and employment condition |
| `customer_type` | Configured behavior segment |
| `monthly_income_dzd` | Monthly income or business revenue proxy in centimes |
| `income_source` | Simulated economic origin |
| `registration_date` | Date the profile was registered |

## Accounts

| Field | Definition |
| --- | --- |
| `account_id` | Unique fictional account key |
| `customer_id`, `institution_id` | Foreign keys to owner and institution |
| `account_type` | Current, savings, business, or postal current account |
| `opening_date` | Account creation date |
| `opening_balance_dzd` | Balance at the start of the observed history, in centimes |
| `current_balance_dzd` | Balance after all completed movements, in centimes |
| `currency`, `account_status` | DZD and active |

## Merchants

| Field | Definition |
| --- | --- |
| `merchant_id`, `merchant_name` | Unique fictional key and representative business display name |
| `merchant_category` | Configured retail or service category from the simulation's ten-category vocabulary |
| `wilaya` | Location of the simulated merchant |
| `account_id` | Business settlement account |
| `supported_payment_channels` | List of accepted channels consistent with the settlement institution |

## Transactions

| Field | Definition |
| --- | --- |
| `transaction_id`, `timestamp` | Unique key and local timestamp. File order resolves timestamp ties |
| `sender_account_id` | Tracked debit account. Null for external funding |
| `receiver_account_id` | Tracked credit account. Null for payments out of the observed ledger |
| `amount_dzd`, `currency` | Positive attempted amount in centimes and the DZD currency code |
| `transaction_type` | Economic purpose such as salary, withdrawal, card purchase, or bill payment |
| `payment_channel` | Interface or route such as Bank transfer, ATM, TPE, Branch, Internet, Mobile, or QR |
| `payment_instrument` | CIB, Edahabia, Account transfer, Mobile wallet, or Cash |
| `merchant_id` | Settlement merchant key for bill and merchant purchases. Null otherwise |
| `transaction_status` | completed, failed, or rejected. Only completed transactions post |
| `description` | Short French or Arabic description of purpose |
| `source` | Synthetic provenance constant |

## Isolated evaluation

`case_id` is a separate synthetic case identifier. `scenario_kind` is an evaluation category. `transaction_id` references the operational transaction key. `ledger_amount_minor`, nullable `reported_amount_minor`, and `monthly_income_minor` are centimes. `evidence` describes an observed or fictional supporting record. `expected_review` describes the expected evidence reasoning. Operational exports contain none of the evaluation-only fields.
