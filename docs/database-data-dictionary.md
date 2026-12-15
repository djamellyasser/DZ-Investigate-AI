# Database data dictionary

All tables are in the `banking` schema. The PostgreSQL contract is listed below. The [schema guide](database-schema.md) documents composite keys, indexes, temporal rules and source checks.

## `account_profiles`

| Column | PostgreSQL type | Nullable | Key or reference |
| --- | --- | --- | --- |
| `account_id` | TEXT | No | PK, `banking.accounts.account_id` |
| `customer_id` | TEXT | No | `banking.accounts.customer_id` |
| `institution_id` | TEXT | No | `banking.accounts.institution_id` |
| `account_purpose` | TEXT | No | — |
| `account_opening_reason` | TEXT | No | — |
| `expected_usage` | TEXT | No | — |
| `expected_monthly_activity` | TEXT | No | — |
| `account_metadata_status` | TEXT | No | — |
| `source` | TEXT | No | — |
| `authorized_payment_channels` | TEXT[] | No | — |
| `last_profile_review_date` | DATE | No | — |

## `accounts`

| Column | PostgreSQL type | Nullable | Key or reference |
| --- | --- | --- | --- |
| `account_id` | TEXT | No | PK |
| `customer_id` | TEXT | No | `banking.customers.customer_id` |
| `institution_id` | TEXT | No | `banking.institutions.institution_id` |
| `account_type` | TEXT | No | — |
| `opening_date` | DATE | No | — |
| `opening_balance_centimes` | BIGINT | No | — |
| `current_balance_centimes` | BIGINT | No | — |
| `currency` | TEXT | No | — |
| `account_status` | TEXT | No | — |
| `source` | TEXT | No | — |

## `agent_runs`

| Column | PostgreSQL type | Nullable | Key or reference |
| --- | --- | --- | --- |
| `run_id` | TEXT | No | PK |
| `investigation_id` | TEXT | No | `banking.investigations.investigation_id` |
| `agent_name` | TEXT | No | — |
| `run_status` | TEXT | No | — |
| `started_at` | TIMESTAMP WITH TIME ZONE | No | — |
| `completed_at` | TIMESTAMP WITH TIME ZONE | Yes | — |
| `execution_metadata` | JSONB | No | — |

## `alerts`

| Column | PostgreSQL type | Nullable | Key or reference |
| --- | --- | --- | --- |
| `alert_id` | TEXT | No | PK |
| `account_id` | TEXT | No | `banking.accounts.account_id` |
| `triggering_transaction_id` | TEXT | Yes | `banking.transactions.transaction_id` |
| `alert_type` | TEXT | No | — |
| `priority` | TEXT | No | — |
| `trigger_reason` | TEXT | No | — |
| `status` | TEXT | No | — |
| `created_at` | TIMESTAMP WITH TIME ZONE | No | — |

## `audit_logs`

| Column | PostgreSQL type | Nullable | Key or reference |
| --- | --- | --- | --- |
| `audit_id` | TEXT | No | PK |
| `actor_type` | TEXT | No | — |
| `actor_reference` | TEXT | No | — |
| `action` | TEXT | No | — |
| `resource_type` | TEXT | No | — |
| `resource_reference` | TEXT | No | — |
| `timestamp` | TIMESTAMP WITH TIME ZONE | No | — |
| `metadata` | JSONB | No | — |

## `customer_complaints`

| Column | PostgreSQL type | Nullable | Key or reference |
| --- | --- | --- | --- |
| `complaint_id` | TEXT | No | PK |
| `customer_id` | TEXT | No | `banking.accounts.customer_id`, `banking.customers.customer_id` |
| `account_id` | TEXT | No | `banking.accounts.account_id` |
| `transaction_id` | TEXT | Yes | `banking.transactions.transaction_id` |
| `complaint_type` | TEXT | No | — |
| `complaint_description` | TEXT | No | — |
| `complaint_channel` | TEXT | No | — |
| `complaint_status` | TEXT | No | — |
| `source` | TEXT | No | — |
| `resolution_summary` | TEXT | Yes | — |
| `submission_date` | DATE | No | — |
| `resolution_date` | DATE | Yes | — |

## `customers`

| Column | PostgreSQL type | Nullable | Key or reference |
| --- | --- | --- | --- |
| `customer_id` | TEXT | No | PK |
| `first_name` | TEXT | No | — |
| `last_name` | TEXT | No | — |
| `age` | INTEGER | No | — |
| `wilaya` | TEXT | No | — |
| `municipality` | TEXT | No | — |
| `occupation` | TEXT | No | — |
| `employment_status` | TEXT | No | — |
| `customer_type` | TEXT | No | — |
| `monthly_income_centimes` | BIGINT | No | — |
| `income_source` | TEXT | No | — |
| `registration_date` | DATE | No | — |
| `source` | TEXT | No | — |

## `documents`

| Column | PostgreSQL type | Nullable | Key or reference |
| --- | --- | --- | --- |
| `document_id` | TEXT | No | PK |
| `customer_id` | TEXT | No | `banking.accounts.customer_id`, `banking.customers.customer_id` |
| `account_id` | TEXT | Yes | `banking.accounts.account_id` |
| `transaction_id` | TEXT | Yes | `banking.transactions.transaction_id` |
| `document_type` | TEXT | No | — |
| `document_title` | TEXT | No | — |
| `verification_status` | TEXT | No | — |
| `document_status` | TEXT | No | — |
| `extracted_text` | TEXT | Yes | — |
| `content_hash` | TEXT | Yes | — |
| `file_path` | TEXT | Yes | — |
| `file_sha256` | TEXT | Yes | — |
| `verification_source` | TEXT | Yes | — |
| `structured_metadata` | JSONB | Yes | — |
| `source` | TEXT | No | — |
| `issue_date` | DATE | Yes | — |
| `expiration_date` | DATE | Yes | — |
| `submission_date` | DATE | Yes | — |
| `verification_requested_date` | DATE | Yes | — |
| `verification_date` | DATE | Yes | — |
| `requested_date` | DATE | No | — |
| `synthetic` | BOOLEAN | No | — |

## `evidence`

| Column | PostgreSQL type | Nullable | Key or reference |
| --- | --- | --- | --- |
| `evidence_id` | TEXT | No | PK |
| `investigation_id` | TEXT | No | `banking.investigations.investigation_id` |
| `source_type` | TEXT | No | — |
| `source_reference` | TEXT | No | — |
| `observation` | TEXT | No | — |
| `verification_status` | TEXT | No | — |
| `created_at` | TIMESTAMP WITH TIME ZONE | No | — |

## `financial_profile_transactions`

| Column | PostgreSQL type | Nullable | Key or reference |
| --- | --- | --- | --- |
| `financial_profile_id` | TEXT | No | PK, `banking.financial_profiles.financial_profile_id` |
| `reference_type` | TEXT | No | PK |
| `ordinal` | INTEGER | No | PK |
| `transaction_id` | TEXT | No | `banking.transactions.transaction_id` |

## `financial_profiles`

| Column | PostgreSQL type | Nullable | Key or reference |
| --- | --- | --- | --- |
| `financial_profile_id` | TEXT | No | PK |
| `customer_id` | TEXT | No | `banking.customers.customer_id`, `banking.kyc_profiles.customer_id` |
| `declared_kyc_id` | TEXT | Yes | `banking.kyc_profiles.kyc_id` |
| `history_status` | TEXT | No | — |
| `source` | TEXT | No | — |
| `profile_period_start` | DATE | No | — |
| `profile_period_end` | DATE | No | — |
| `available_from` | DATE | No | — |
| `declared_monthly_income_centimes` | BIGINT | Yes | — |
| `observed_average_monthly_inflow_centimes` | BIGINT | No | — |
| `observed_average_monthly_outflow_centimes` | BIGINT | No | — |
| `observed_average_transaction_amount_centimes` | BIGINT | No | — |
| `median_transaction_amount_centimes` | BIGINT | No | — |
| `monthly_transaction_count` | BIGINT | No | — |
| `completed_transaction_count` | BIGINT | No | — |
| `rejected_transaction_count` | BIGINT | No | — |
| `failed_transaction_count` | BIGINT | No | — |
| `unique_counterparty_count` | BIGINT | No | — |
| `observed_salary_frequency` | BIGINT | No | — |
| `coverage_days` | BIGINT | No | — |
| `eligible_calendar_months` | BIGINT | No | — |
| `own_account_transfer_count` | BIGINT | No | — |
| `frequently_used_payment_channels` | TEXT[] | No | — |
| `recurring_income_sources` | TEXT[] | No | — |
| `recurring_counterparties` | TEXT[] | No | — |
| `main_spending_categories` | TEXT[] | No | — |
| `observed_business_activity` | BOOLEAN | No | — |

## `import_runs`

| Column | PostgreSQL type | Nullable | Key or reference |
| --- | --- | --- | --- |
| `release_sha256` | TEXT | No | PK |
| `imported_at` | TIMESTAMP WITH TIME ZONE | No | — |
| `source_hashes` | JSONB | No | — |
| `table_counts` | JSONB | No | — |

## `institutions`

| Column | PostgreSQL type | Nullable | Key or reference |
| --- | --- | --- | --- |
| `institution_id` | TEXT | No | PK |
| `institution_name` | TEXT | No | — |
| `institution_type` | TEXT | No | — |
| `country` | TEXT | No | — |
| `supported_payment_channels` | TEXT[] | No | — |
| `source` | TEXT | No | — |

## `investigations`

| Column | PostgreSQL type | Nullable | Key or reference |
| --- | --- | --- | --- |
| `investigation_id` | TEXT | No | PK |
| `alert_id` | TEXT | No | `banking.alerts.alert_id` |
| `assigned_analyst_id` | TEXT | Yes | `banking.users.user_id` |
| `investigation_status` | TEXT | No | — |
| `created_at` | TIMESTAMP WITH TIME ZONE | No | — |
| `updated_at` | TIMESTAMP WITH TIME ZONE | No | — |
| `completed_at` | TIMESTAMP WITH TIME ZONE | Yes | — |

## `kyc_profiles`

| Column | PostgreSQL type | Nullable | Key or reference |
| --- | --- | --- | --- |
| `kyc_id` | TEXT | No | PK |
| `customer_id` | TEXT | No | `banking.customers.customer_id` |
| `customer_type` | TEXT | No | — |
| `declared_occupation` | TEXT | No | — |
| `employment_status` | TEXT | No | — |
| `employer_name` | TEXT | Yes | — |
| `income_source` | TEXT | No | — |
| `source_of_funds` | TEXT | No | — |
| `account_purpose` | TEXT | No | — |
| `verification_status` | TEXT | No | — |
| `verification_source` | TEXT | No | — |
| `source` | TEXT | No | — |
| `declared_monthly_income_centimes` | BIGINT | No | — |
| `declared_annual_income_centimes` | BIGINT | No | — |
| `expected_monthly_inflow_centimes` | BIGINT | No | — |
| `expected_monthly_outflow_centimes` | BIGINT | No | — |
| `expected_transaction_count` | BIGINT | No | — |
| `expected_payment_channels` | TEXT[] | No | — |
| `verification_date` | DATE | Yes | — |
| `last_review_date` | DATE | No | — |
| `next_review_date` | DATE | No | — |
| `valid_from` | DATE | No | — |
| `recorded_date` | DATE | No | — |
| `valid_until` | DATE | Yes | — |
| `is_current` | BOOLEAN | No | — |
| `synthetic` | BOOLEAN | No | — |

## `merchants`

| Column | PostgreSQL type | Nullable | Key or reference |
| --- | --- | --- | --- |
| `merchant_id` | TEXT | No | PK |
| `merchant_name` | TEXT | No | — |
| `merchant_category` | TEXT | No | — |
| `wilaya` | TEXT | No | — |
| `settlement_account_id` | TEXT | No | `banking.accounts.account_id` |
| `supported_payment_channels` | TEXT[] | No | — |
| `source` | TEXT | No | — |

## `reports`

| Column | PostgreSQL type | Nullable | Key or reference |
| --- | --- | --- | --- |
| `report_id` | TEXT | No | PK |
| `investigation_id` | TEXT | No | `banking.investigations.investigation_id` |
| `report_version` | INTEGER | No | — |
| `report_content` | TEXT | No | — |
| `report_status` | TEXT | No | — |
| `created_at` | TIMESTAMP WITH TIME ZONE | No | — |
| `reviewed_at` | TIMESTAMP WITH TIME ZONE | Yes | — |
| `reviewed_by` | TEXT | Yes | `banking.users.user_id` |

## `transactions`

| Column | PostgreSQL type | Nullable | Key or reference |
| --- | --- | --- | --- |
| `transaction_id` | TEXT | No | PK |
| `timestamp` | TIMESTAMP WITH TIME ZONE | No | — |
| `sender_account_id` | TEXT | Yes | `banking.accounts.account_id` |
| `receiver_account_id` | TEXT | Yes | `banking.accounts.account_id`, `banking.merchants.settlement_account_id` |
| `amount_centimes` | BIGINT | No | — |
| `currency` | TEXT | No | — |
| `transaction_type` | TEXT | No | — |
| `payment_channel` | TEXT | No | — |
| `payment_instrument` | TEXT | No | — |
| `merchant_id` | TEXT | Yes | `banking.merchants.merchant_id` |
| `transaction_status` | TEXT | No | — |
| `description` | TEXT | No | — |
| `source` | TEXT | No | — |

## `users`

| Column | PostgreSQL type | Nullable | Key or reference |
| --- | --- | --- | --- |
| `user_id` | TEXT | No | PK |
| `display_name` | TEXT | No | — |
| `role` | TEXT | No | — |
| `created_at` | TIMESTAMP WITH TIME ZONE | No | — |
