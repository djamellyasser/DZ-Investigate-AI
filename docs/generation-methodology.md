# DZ-BankSim generation methodology

The generator seeds one NumPy generator and a separate Faker instance with the configured seed. A custom Faker provider samples Arabic-script and French-transliterated Algerian names. Wilaya coverage is seeded before subsequent residence sampling. No names, account identifiers, or transaction descriptions are sourced from financial records.

Each customer has a primary account and can have additional accounts. Merchants settle into existing business accounts. Institution and account channel capabilities determine route eligibility. CIB and Edahabia identify simulated issuer card types. Channel, instrument, and purpose are separate dimensions.

## Behavior and posting

- The calendar schedules normalized salary, pension and other income, business receipts, recurring bills, and business operating expenses. The remaining transaction slots are distributed by customer segment activity, account role, weekday, and configured seasonal factors.
- Stable sets of peers and merchants create repeat relationships. Local counterparties receive preference. Amounts depend on configured route anchors, the customer's income scale, month-level variability, and seasonal variation. The ledger records amounts as integer centimes.
- Events are ordered by local timestamp and deterministic planning order. The ledger debits and credits each completed transaction once. An attempt exceeding the tracked source balance is rejected. Failed and rejected attempts retain their requested amount for analysis and do not move money.
- External sources such as an employer or cash deposit have a null sender. External destinations such as ATM cash and an outside supplier have a null receiver. Their completed net movement closes the aggregate identity `opening + net external = closing`. Validation independently replays the ledger for every account.
- A small configurable group of evaluation cases has controlled transaction observations and fictional supporting evidence. Evaluation metadata is written outside the operational directory and no case outcome appears in transaction descriptions.

## Limitations

The simulation models 15 selected wilayas and a simplified domestic acceptance network. It does not model tax, fees, overdrafts, currency exchange, chargebacks, external counterparty identities, or customer openings during the observation window. The socioeconomic mix, behavioral distributions and calendar effects are assumptions. Aggregate channel sources do not uniquely identify detailed amount distributions or representative customer behavior. Smaller transaction budgets may omit some recurring activity or channels. The evaluation cases measure evidence interpretation in fictional examples. They cannot establish actual fraud, money laundering, or legal conclusions.
