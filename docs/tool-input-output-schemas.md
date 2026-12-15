# Tool contracts

Every invocation returns a typed envelope with the tool name, status, data or error, evidence references, limitations, authorized cutoff, record count, pagination flag, duration and database query count. Invalid schemas and unauthorized capabilities produce errors. Empty periods and unavailable features have explicit statuses. A successful execution can return a contradicted claim. A successful execution status conveys completion of the check, while the verification status conveys the factual result.

For `get_transactions`, submit one `account_id` or `customer_id`, `start_date`, `end_date`, and optional filters, limit and cursor. Date inputs indicate midnight in Africa/Algiers. Datetime inputs require a timezone. The upper bound is exclusive and the interval must fit the trusted historical cutoff. An authenticated cursor binds to the entire query, one trusted context, and one runtime authority. A cursor cannot expand access or be moved to a different query.

For `verify_evidence`, use a listed structured claim type and the appropriate typed references. Supported numeric rule recomputations are R01 maximum completed non-own amount, R09 linked complaint count, and R10 completed business receipt count or sum. Financial snapshot values support the documented count, amount, counterparty, activity and KYC declaration fields. A claim for an unsupported field returns `not_verifiable`. Missing and later-than-cutoff records are distinct within scope; outside-scope evidence does not expose record existence.

`search_regulations` defines future passage, title, article, publication, URL, page, and retrieval metadata fields. Its current response is `unavailable` with no passages.

Configuration caps pages at 200 by default, edges at 300, nodes at 100, traversal at two hops, complete calculations at 120,000 movements, references at 200 and SQL statements at ten seconds. Approved reads also enforce a tool deadline. A write uses its separate database timeout and transaction so a committed draft is not misreported as a timeout. A limit breach in complete calculations returns insufficient data instead of calculating from a truncated collection.
