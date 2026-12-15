# Toolkit access control

The registry authenticates its own frozen context with a runtime-local seal over alert ID, owner, accounts, identity, capability list and historical cutoff. A caller supplies tool arguments only. Scope checks run before a tool opens its database transaction. The context creation entry point is trusted application code and is absent from the tool catalog. A customer ID alone grants no account access.

`dz_toolkit_reader` can execute the approved toolkit and historical functions. It has no direct banking table privileges. `dz_toolkit_draft_writer` can execute the fixed draft-save function only. Configure distinct deployment credentials through `TOOLKIT_READER_DATABASE_URL` and `TOOLKIT_DRAFT_DATABASE_URL` when needed. The local authorized administrator switches to these groups inside each transaction. There is no public endpoint, arbitrary SQL tool, evaluation lookup, or file-open capability.

Drafts use a stable target and trusted writer identity, start at revision one, and can move from DRAFT to READY_FOR_REVIEW. An exact replay returns the same revision. Other changes need the current revision. Once ready, the toolkit leaves the draft immutable. Source references must resolve at the cutoff before a save. The writer has no approval or alert-state privileges. The draft service is tested in an isolated disposable database.

Structured invocation logs include the invocation ID, approved argument names, scope identifiers, elapsed time, counts and error category. They exclude argument values, document bodies, database credentials and customer-profile payloads.
