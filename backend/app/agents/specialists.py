"""Agent roles with fixed tool routing and independently replayable claims."""


from app.agents.contracts import Assessment, Draft, Fact, Finding, HypothesisCheck, Plan, Selection
from app.agents.report_analysis import anchor_arguments, compose, customer_context, fallback_review, transaction_context, trigger_context
from app.agents.report_localization import localize
from app.services.llm.base import LLMError
from app.tools.schemas import Source

from app.agents.planning import profile
BRANCHES = list(profile(None)[1])
RULE_FIELDS = {"R01": "amount_centimes", "R09": "complaint_count", "R10": "receipts_centimes"}
QUERIES = {
    "R01": "vigilance clientèle opérations inhabituelles origine des fonds",
    "R09": "réclamations clientèle opérations de paiement contestées",
    "R10": "vigilance clientèle activité professionnelle opérations cohérence profil",
}


def ask(run, role, schema, data, instruction, fallback, limitations):
    try:
        return run.ask(role, schema, data, instruction)
    except LLMError as exc:
        limitations.append(f"{role} completion unavailable ({exc.code}).")
        return fallback


def read(run, name, arguments, limitations):
    try:
        result = run.tool(name, arguments)
    except LLMError as exc:
        limitations.append(f"{name} unavailable ({exc.code}).")
        return {}
    if result["status"] not in {"success", "partial", "no_data", "insufficient_data"}:
        limitations.append(f"{name} unavailable ({result['status']}).")
    elif result["status"] == "partial":
        limitations.append(f"{name} returned a bounded subset.")
    return result


def fact(identifier, description, value, kind, *, ref=None, field=None, params=None):
    refs = [Source.model_validate(ref)] if ref else []
    args = {"claim_type": kind, "claimed_value": value,
            "source_references": [r.model_dump(mode="json") for r in refs]}
    if field is not None:
        args["field"] = field
    if params is not None:
        args["calculation_parameters"] = params
    return Fact(id=identifier, description=description, value=value, references=refs, verification_arguments=args)


def supervisor(run):
    limitations = []
    raw = read(run, "get_alert", {"alert_id": run.context.alert_id}, limitations).get("data") or {}
    alert = raw.get("alert", {})
    if not alert:
        return alert, Plan(branches=list(profile(None)[1])), Finding(limitations=limitations)
    rule = alert["alert_type"]
    fallback = Plan(branches=list(profile(rule)[1]))
    observed = []
    for hit in raw.get("rule_hits", []):
        if hit["rule_id"] != rule or rule not in RULE_FIELDS:
            continue
        field = RULE_FIELDS[rule]
        values = hit["observed_values"]
        value = len(values.get("complaints", [])) if field == "complaint_count" else values.get(field)
        if value is not None:
            observed.append(fact("alert-observation", f"{rule} monitoring observation ({field})", value,
                                 "rule_observation", field=field,
                                 ref={"source_type": "monitoring_rule_hit", "record_id": hit["rule_hit_id"]}))
    plan = ask(run, "Supervisor Agent", Plan, {"rule": rule, "priority": alert["priority"]},
               "Plan relevant specialist work and identify information gaps.", fallback, limitations)
    plan = plan.model_copy(update={"branches": list(dict.fromkeys([*fallback.branches, *plan.branches]))})
    trigger = trigger_context(raw)
    if alert.get("triggering_transaction_id"):
        result = read(run, "verify_evidence", anchor_arguments(alert), limitations).get("data") or {}
        movement = result.get("historical_availability", {}).get("movement")
        if result.get("verification_status") == "verified" and movement:
            trigger["anchor"] = movement
    return alert, plan, Finding(context={"trigger": trigger}, facts=observed, missing=plan.missing, limitations=limitations)


def observation(alert):
    return {"start_date": alert["observation_start"], "end_date": alert["observation_end"]}


def select(run, role, candidates, context, gaps, limitations):
    offered = {item.id: item for item in candidates}
    selection = ask(run, role, Selection, {
        "candidates": [{"id": item.id, "description": item.description,
                        "value": item.value} for item in candidates],
        "context": context,
    }, "Select relevant candidate IDs and identify unresolved gaps.",
        Selection(facts=list(offered)), limitations)
    if set(selection.facts) - offered.keys():
        limitations.append(f"{role} returned evidence identifiers outside its candidate set.")
    return Finding(facts=[offered[key] for key in dict.fromkeys(selection.facts) if key in offered],
                   missing=list(dict.fromkeys([*gaps, *selection.missing])), limitations=limitations)


def customer(run, alert, round_number=0):
    notes, candidates, gaps = [], [], []
    cid = run.context.customer_id
    profile = read(run, "get_customer_profile", {"customer_id": cid}, notes).get("data") or {}
    documents = read(run, "get_kyc_documents", {"customer_id": cid, "limit": min(4, run.context.limits.max_page_size)}, notes).get("data") or {}
    args = {"customer_id": cid, "account_id": alert["account_id"], "limit": min(4, run.context.limits.max_page_size), **observation(alert)}
    if round_number and alert.get("baseline_start"):
        args["start_date"] = alert["baseline_start"]
    if round_number == 2 and alert.get("triggering_transaction_id"):
        args["transaction_id"] = alert["triggering_transaction_id"]
    complaints = read(run, "get_customer_complaints", args, notes).get("data") or {}
    profile_type = profile.get("customer", {}).get("customer_type")
    if profile_type:
        candidates.append(fact("customer-type", "Recorded customer type", profile_type, "customer_field",
                               field="customer_type", ref={"source_type": "customer", "record_id": cid}))
    kyc = documents.get("kyc") or {}
    status = kyc.get("verification_status")
    if status:
        candidates.append(fact("historical-kyc-status", "Historical KYC verification status recorded by the bank",
                               status, "kyc_verification_status",
                               ref={"source_type": "kyc_profile", "record_id": kyc["kyc_id"]}))
    for document in documents.get("documents", [])[:2]:
        identifier = document["document_id"]
        candidates.append(fact(identifier, "Supporting document exists at the cutoff", True, "document_exists",
                               ref={"source_type": "document", "record_id": identifier}))
    for complaint in complaints.get("complaints", [])[:2]:
        if complaint.get("transaction_id"):
            identifier = complaint["complaint_id"]
            candidates.append(fact(identifier, "Transaction reference recorded on a complaint", complaint["transaction_id"],
                                   "complaint_reference", ref={"source_type": "complaint", "record_id": identifier}))
    if not kyc or documents.get("missing_documents"):
        gaps.append("identity_documentation")
    finding = select(run, "Customer Intelligence Agent", candidates, {
        "kyc_status": (profile.get("simulated_verification") or {}).get("verification_status"),
        "document_types": [d["document_type"] for d in documents.get("documents", [])[:4]],
    }, gaps, notes)
    return finding.model_copy(update={"context": {"customer": customer_context(profile)}})


def transaction(run, alert, round_number=0):
    notes, candidates = [], []
    aid = alert["account_id"]
    args = {"account_id": aid, **observation(alert)}
    stats = read(run, "calculate_statistics", args, notes).get("data") or {}
    activity = read(run, "get_transactions", {**args, "limit": min(3, run.context.limits.max_page_size),
                    "transaction_status": "completed"}, notes).get("data") or {}
    graph = read(run, "build_transaction_graph", {"root_account_id": aid, **observation(alert),
                 "max_nodes": min(20, run.context.graph.max_nodes), "max_edges": min(30, run.context.graph.max_edges),
                 "max_hops": run.context.graph.max_hops if round_number else run.context.graph.default_hops}, notes).get("data") or {}
    comparison = {}
    if alert.get("baseline_start") and alert.get("baseline_end"):
        comparison = read(run, "compare_activity", {
            "account_id": aid, "observation_start": args["start_date"], "observation_end": args["end_date"],
            "baseline_start": alert["baseline_start"], "baseline_end": alert["baseline_end"],
        }, notes).get("data") or {}
    for field, label in [("attempts", "Transaction attempts in the observation window"),
                         ("external_inflow_centimes", "External inflow in centimes in the observation window")]:
        if field in stats.get("figures", {}):
            candidates.append(fact(field, label, stats["figures"][field], "financial_aggregate", field=field, params=args))
    for movement in activity.get("transactions", [])[:1]:
        identifier = movement["transaction_id"]
        candidates.append(fact(identifier, "Amount in centimes of a sampled completed transaction",
                               movement["amount_centimes"], "transaction_amount",
                               ref={"source_type": "transaction", "record_id": identifier}))
    if comparison.get("sufficient"):
        baseline = {"account_id": aid, "start_date": alert["baseline_start"], "end_date": alert["baseline_end"]}
        candidates.append(fact("baseline-attempts", "Transaction attempts in the historical baseline",
                               comparison["baseline"]["figures"]["attempts"], "transaction_count", params=baseline))
    if round_number and "external_outflow_centimes" in stats.get("figures", {}):
        field = "external_outflow_centimes"
        candidates.append(fact(field, "External outflow in centimes in the observation window",
                               stats["figures"][field], "financial_aggregate", field=field, params=args))
    graph_info = graph.get("analytics", {})
    finding = select(run, "Transaction Intelligence Agent", candidates, {
        "graph_review_context": {key: graph_info.get(key) for key in
                                 ("repeated_directed_relationships", "completed_transactions")},
        "graph_limit": graph.get("metadata", {}).get("truncated"),
        "graph_connectivity_is_not_evidence_of_fraud": True,
    }, [], notes)
    return finding.model_copy(update={"context": {"transactions": transaction_context(alert, stats, comparison, graph)}})


def compliance(run, alert, round_number=0):
    notes, candidates, excerpts = [], [], {}
    query = QUERIES.get(alert["alert_type"], "vigilance clientèle établissement bancaire")
    if round_number:
        query = ("obligations banques connaissance du client documentation suivi des opérations"
                 if round_number == 1 else "banque algérie contrôle interne conservation documents surveillance")
    result = read(run, "search_regulations", {"query": query, "top_k": 2}, notes)
    for passage, ref in zip((result.get("data") or {}).get("passages", []), result.get("source_references", [])):
        identifier = ref["record_id"]
        value = {key: passage[key] for key in ("article_number", "source_url", "publication_date")}
        value.update({key: passage["retrieval_metadata"][key] for key in ("pdf_pages", "applicability_status")})
        candidates.append(fact(identifier, "Retrieved regulatory citation", value, "regulatory_citation", ref=ref))
        excerpts[identifier] = passage["passage"][:350]
    finding = select(run, "Compliance Agent", candidates, {"excerpts": excerpts}, ["regulatory_applicability"], notes)
    return finding.model_copy(update={"facts": list({fact.id: fact for fact in [*finding.facts, *candidates]}.values())})


SPECIALISTS = {"customer": customer, "transaction": transaction, "compliance": compliance}


def verify(run, findings):
    notes, checked, rejected, context, citations = [], [], {}, {}, {}
    seen = set()
    for finding in findings:
        notes.extend(finding.limitations)
        context.update(finding.context)
        for candidate in finding.facts:
            if candidate.id in seen:
                continue
            seen.add(candidate.id)
            result = read(run, "verify_evidence", candidate.verification_arguments, notes).get("data") or {}
            refs = result.get("verified_source_references", [])
            historical = result.get("historical_availability", {})
            if result.get("verification_status") != "verified" or not (refs or historical.get("source_set")):
                rejected[candidate.id] = result.get("verification_status", "verification_unavailable")
                continue
            if candidate.verification_arguments["claim_type"] == "regulatory_citation":
                actual = result.get("retrieved_value") or {}
                citations[candidate.id] = {key: actual[key] for key in ("document_title", "text") if key in actual}
            checked.append(candidate.model_copy(update={
                "references": [Source.model_validate(ref) for ref in refs[:3]],
                "provenance": historical.get("source_set"),
            }))
    gaps = list(dict.fromkeys(gap for finding in findings for gap in finding.missing))
    assessment = ask(run, "Evidence and Counter-Hypothesis Agent", Assessment, {
        "verified": [item | {"value": next(f.value for f in checked if f.id == item["id"])} for item in compact(checked)], "rejected": rejected, "missing": gaps,
    }, "Evaluate at least one plausible legitimate explanation. For each check give rationale, supporting and contradictory verified IDs (empty when absent), and specific missing information. Explain hypotheses as possibilities only. Request specific branches when needed.",
        Assessment(facts=[item.id for item in checked[:8]]), notes)
    notes.extend(f"{identifier}: {status}." for identifier, status in rejected.items())
    valid = {fact.id for fact in checked}
    checks = [check.model_copy(update={
        "support": [item for item in check.support if item in valid and item not in check.contradiction],
        "contradiction": [item for item in check.contradiction if item in valid and item not in check.support],
    }) for check in assessment.checks]
    if not checks:
        notes.append("The evidence agent returned no evaluated alternative. A rule-specific analyst check is shown.")
        checks = [HypothesisCheck.model_validate(fallback_review(context.get("trigger", {}).get("rule")))]
    assessment = assessment.model_copy(update={"checks": checks, "alternatives": list(dict.fromkeys(c.hypothesis for c in checks))})
    context["citations"] = citations
    return Finding(context=context, facts=checked, missing=list(dict.fromkeys([*gaps, *assessment.missing])),
                   limitations=list(dict.fromkeys(notes))), assessment


def compact(facts):
    return [{"id": item.id, "description": item.description} for item in facts[:20]]


def report(run, verified, assessment, alert=None, language="en"):
    notes = list(verified.limitations)
    ordered = {item.id: item for item in verified.facts}
    selection = ask(run, "Report Writer Agent", Selection, {
        "verified": compact(verified.facts), "missing": verified.missing,
        "alternatives_to_test": assessment.alternatives,
        "alert_rule": verified.context.get("trigger", {}).get("rule"),
        "customer_activity": verified.context.get("customer", {}).get("occupation"),
        "comparison_available": verified.context.get("transactions", {}).get("comparison_sufficient"),
    }, "Prioritize verified evidence needed to explain the trigger, customer activity, financial comparison, and alternative explanations. "
       "The report is in professional English by default; preserve AML/CFT and banking terminology. Select evidence IDs only; do not state conclusions or legal applicability.",
        Selection(), notes)
    if set(selection.facts) - ordered.keys():
        notes.append("Report ordering included unknown evidence identifiers.")
    ids = list(dict.fromkeys([*(key for key in selection.facts if key in ordered), *ordered]))
    analysis = compose(alert or {}, verified.context, [item.model_dump() for item in assessment.checks],
                       verified.context.get("citations", {}), verified.facts)
    analysis = localize(run, analysis, language)
    if analysis.get("translation_error"):
        notes.append(f"Report translation failed ({analysis['translation_error']}).")
    return Draft(alert_id=run.context.alert_id, analysis=analysis, facts=[ordered[key] for key in ids],
                 alternatives_to_test=list(dict.fromkeys(assessment.alternatives)), uncertainties=notes,
                 missing_information=list(dict.fromkeys([*verified.missing, *selection.missing])))
