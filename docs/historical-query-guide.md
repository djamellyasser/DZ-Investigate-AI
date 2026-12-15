# Historical data retrieval

Internal callers use `app.repositories.banking.BankingRepository` with a SQLAlchemy session or connection and an explicit timezone-aware `as_of`. Bind parameters carry all identifiers, time bounds and status filters. These methods are internal infrastructure.

- Transaction ranges are inclusive at both ends. Directions and attempt status filters are explicit. Paging is currently a bounded recent-results query, with a maximum of 10,000 rows per call.
- Customer and account metadata honor registration/opening dates. Account details compute the balance from opening funds and completed movements through the requested instant. Account lists omit the release closing balance.
- KYC selects the version recorded by the local cutoff date and in the inclusive-start, exclusive-end validity range. Later reviews and verification results are masked, and release-version flags and future validity limits are projected for historical use.
- Documents appear on their submission date. Later verification dates, results, and provenance are masked. Expiration is evaluated relative to the requested date.
- Complaints appear on their submission date. A later resolution remains open with its summary and resolution date masked.
- Financial profiles appear only when their reporting period has ended and their availability date has arrived. Transaction references remain normalized and are reconstructed in source order.
- Counterparties and monetary totals use only completed movements for sums. Totals separately count all statuses.

Date-only fields represent local calendar dates. Within-day ordering is preserved for transactions and cannot be recovered for documents, KYC reviews, or complaints. Investigations should select an explicit date/time appropriate to that source granularity. The Phase 3 validator compares SQL projections with Phase 2 point-in-time logic on samples.
