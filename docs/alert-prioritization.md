# Technical priority and selection

Configured LOW, MEDIUM and HIGH priorities establish the starting point for each rule. Two independent families can raise LOW to MEDIUM. Three independent families are required to raise MEDIUM to HIGH. Amount, activity, relationship, operations and complaint families prevent related rules from stacking as independent evidence. Missing or insufficient information does not create a triggered result. A configured exceptional concentration of unsuccessful attempts can qualify for CRITICAL only through R07.

Groups are ordered by priority, largest capped rule strength, the monitoring cutoff and stable ID. The default selection reserves representation for triggered rules when the cap permits and fills remaining places from the same order. The count target is a cap. It cannot create or change a rule trigger.

During a run, overlapping observations for the same customer are grouped when they share supporting transactions. Triggered explanations and transaction links are retained. An exact canonical customer/anchor fingerprint is unique even when overlap grouping is disabled. Across runs, a matching fingerprint or overlapping observed evidence reuses the existing alert. The new run records its selection evidence separately for reused alerts, leaving prior evidence and analyst status intact.
