CREATE SCHEMA toolkit_read;
CREATE SCHEMA toolkit_draft;
REVOKE ALL ON SCHEMA toolkit_read, toolkit_draft FROM PUBLIC;

CREATE TABLE banking.investigation_drafts (
 draft_id text PRIMARY KEY, alert_id text NOT NULL REFERENCES banking.alerts(alert_id) ON DELETE RESTRICT,
 investigation_id text REFERENCES banking.investigations(investigation_id) ON DELETE RESTRICT,
 owner_identity text NOT NULL, revision integer NOT NULL, draft_status text NOT NULL,
 payload jsonb NOT NULL, updated_at timestamptz NOT NULL,
 UNIQUE NULLS NOT DISTINCT (alert_id, investigation_id, owner_identity),
 CHECK (revision > 0 AND draft_status IN ('DRAFT','READY_FOR_REVIEW'))
);

CREATE FUNCTION toolkit_read.demo_alerts()
RETURNS TABLE(alert_id text, alert_type text)
LANGUAGE sql STABLE SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
 SELECT DISTINCT ON (a.alert_type) a.alert_id,a.alert_type FROM banking.alerts a
 WHERE a.synthetic AND a.alert_type IN ('R01','R09','R10')
 ORDER BY a.alert_type,a.alert_id
$$;

CREATE FUNCTION toolkit_read.identity()
RETURNS jsonb LANGUAGE sql STABLE SECURITY DEFINER SET search_path=pg_catalog,pg_temp SET timezone='UTC' AS $$
 SELECT monitoring_read.ledger_identity() || jsonb_build_object(
   'alert_count',count(*),'open_alert_count',count(*) FILTER (WHERE status='OPEN'),
   'alerts_sha256',encode(sha256(convert_to(string_agg(to_jsonb(a)::text,E'\n' ORDER BY a.alert_id),'UTF8')),'hex'),
   'investigation_count',(SELECT count(*) FROM banking.investigations),
   'draft_count',(SELECT count(*) FROM banking.investigation_drafts))
 FROM banking.alerts a
$$;

CREATE FUNCTION toolkit_read.alert_at(aid text, cutoff timestamptz, evidence_limit integer)
RETURNS jsonb LANGUAGE sql STABLE SECURITY DEFINER SET search_path=pg_catalog,pg_temp SET timezone='UTC' AS $$
 SELECT (to_jsonb(a) - 'created_at' - 'status') || jsonb_build_object(
   'status',CASE WHEN a.status='OPEN' THEN a.status END,
   'rule_hits',(SELECT coalesce(jsonb_agg(to_jsonb(h) ORDER BY h.rule_hit_id),'[]') FROM banking.alert_rule_hits h WHERE h.alert_id=aid),
   'transactions',(SELECT coalesce(jsonb_agg(to_jsonb(x) ORDER BY x.relationship_type,x.transaction_id),'[]') FROM
       (SELECT l.transaction_id,l.relationship_type FROM banking.alert_transactions l
        JOIN banking.transactions t USING(transaction_id)
        WHERE l.alert_id=aid AND t.timestamp < coalesce(cutoff,a.monitoring_timestamp)
        ORDER BY l.relationship_type,l.transaction_id LIMIT greatest(0,least(evidence_limit,5000))) x),
   'transaction_reference_count',(SELECT count(*) FROM banking.alert_transactions WHERE alert_id=aid),
   'references',(SELECT coalesce(jsonb_agg(to_jsonb(r) ORDER BY r.reference_id),'[]') FROM banking.alert_source_references r WHERE r.alert_id=aid))
 FROM banking.alerts a WHERE a.alert_id=aid AND a.synthetic
 AND (cutoff IS NULL OR a.monitoring_timestamp<=cutoff)
$$;

CREATE FUNCTION toolkit_read.activity(ids text[], lo timestamptz, hi timestamptz, filters jsonb,
                                     before_at timestamptz, before_id text, max_rows integer)
RETURNS SETOF jsonb LANGUAGE sql STABLE SECURITY DEFINER SET search_path=pg_catalog,pg_temp SET timezone='UTC' AS $$
 SELECT to_jsonb(t) || jsonb_build_object('own_transfer',coalesce(s.customer_id=d.customer_id,false))
 FROM banking.transactions t
 LEFT JOIN banking.accounts s ON s.account_id=t.sender_account_id
 LEFT JOIN banking.accounts d ON d.account_id=t.receiver_account_id
 WHERE t.timestamp>=lo AND t.timestamp<hi
   AND (before_at IS NULL OR (t.timestamp,t.transaction_id)<(before_at,before_id))
   AND ((coalesce(filters->>'direction','both') IN ('both','outgoing') AND t.sender_account_id=ANY(ids))
       OR (coalesce(filters->>'direction','both') IN ('both','incoming') AND t.receiver_account_id=ANY(ids)))
   AND (filters->>'transaction_status' IS NULL OR t.transaction_status=filters->>'transaction_status')
   AND (filters->>'payment_channel' IS NULL OR t.payment_channel=filters->>'payment_channel')
   AND (filters->>'transaction_type' IS NULL OR t.transaction_type=filters->>'transaction_type')
   AND (filters->>'counterparty_account_id' IS NULL OR
        (t.sender_account_id=ANY(ids) AND t.receiver_account_id=filters->>'counterparty_account_id') OR
        (t.receiver_account_id=ANY(ids) AND t.sender_account_id=filters->>'counterparty_account_id'))
   AND (filters->>'minimum_amount_centimes' IS NULL OR t.amount_centimes>=(filters->>'minimum_amount_centimes')::bigint)
   AND (filters->>'maximum_amount_centimes' IS NULL OR t.amount_centimes<=(filters->>'maximum_amount_centimes')::bigint)
 ORDER BY t.timestamp DESC,t.transaction_id DESC
 LIMIT greatest(0,least(max_rows,120001))
$$;

CREATE FUNCTION toolkit_read.account_context(aid text, day date)
RETURNS jsonb LANGUAGE sql STABLE SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
 SELECT jsonb_build_object('institution',to_jsonb(i),'profile',to_jsonb(p),'merchants',
    (SELECT coalesce(jsonb_agg(to_jsonb(m) ORDER BY m.merchant_id),'[]') FROM banking.merchants m
      WHERE m.settlement_account_id=a.account_id),
    'supported_payment_channels',ARRAY(SELECT channel FROM unnest(i.supported_payment_channels) channel
       WHERE a.account_type<>'Savings account' OR channel IN ('Bank transfer','Branch')))
 FROM banking.accounts a JOIN banking.institutions i USING (institution_id)
 LEFT JOIN banking.account_profiles p ON p.account_id=a.account_id AND p.last_profile_review_date<=day
 WHERE a.account_id=aid AND a.opening_date<=day
$$;

CREATE FUNCTION toolkit_read.financial(cid text, day date)
RETURNS SETOF jsonb LANGUAGE sql STABLE SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
 SELECT to_jsonb(f) FROM banking.financial_profiles f
 WHERE f.customer_id=cid AND f.profile_period_end<=day AND f.available_from<=day ORDER BY f.profile_period_end DESC
$$;

CREATE FUNCTION toolkit_read.profile_refs(pid text, cid text, day date, cutoff timestamptz, offset_rows integer, max_rows integer)
RETURNS TABLE(transaction_id text, reference_type text, ordinal integer)
LANGUAGE sql STABLE SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
 SELECT r.transaction_id,r.reference_type,r.ordinal FROM banking.financial_profile_transactions r
 JOIN banking.financial_profiles f USING(financial_profile_id) JOIN banking.transactions t USING(transaction_id)
 WHERE r.financial_profile_id=pid AND f.customer_id=cid AND f.available_from<=day AND t.timestamp<cutoff
 ORDER BY r.reference_type,r.ordinal OFFSET greatest(offset_rows,0) LIMIT greatest(0,least(max_rows,201))
$$;

CREATE FUNCTION toolkit_read.missing_documents(cid text, day date)
RETURNS SETOF jsonb LANGUAGE sql STABLE SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
 SELECT jsonb_build_object('document_id',document_id,'account_id',account_id,'document_type',document_type,
   'document_title',document_title,'requested_date',requested_date,'document_status','missing')
 FROM banking.documents WHERE customer_id=cid AND requested_date<=day
 AND (submission_date IS NULL OR submission_date>day) ORDER BY document_id
$$;

-- Caller permissions remain scoped by the application; predicates also constrain resolution here.
CREATE FUNCTION toolkit_read.resolve(kind text, rid text, aid text, cid text, ids text[], cutoff timestamptz, day date)
RETURNS jsonb LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path=pg_catalog,pg_temp SET timezone='UTC' AS $$
DECLARE value jsonb; known boolean := false;
DECLARE source_stamp timestamptz := ((day+1)::timestamp AT TIME ZONE 'Africa/Algiers') - interval '1 microsecond';
BEGIN
 CASE kind
 WHEN 'transaction' THEN
  SELECT to_jsonb(t),true INTO value,known FROM banking.transactions t WHERE t.transaction_id=rid
  AND (t.sender_account_id=ANY(ids) OR t.receiver_account_id=ANY(ids));
  IF known AND (value->>'timestamp')::timestamptz>=cutoff THEN value:=NULL; END IF;
 WHEN 'customer' THEN
  SELECT to_jsonb(c),true INTO value,known FROM banking.customers c WHERE c.customer_id=rid AND rid=cid;
  IF known AND (value->>'registration_date')::date>day THEN value:=NULL; END IF;
 WHEN 'account' THEN
  SELECT EXISTS(SELECT FROM banking.accounts a WHERE a.account_id=rid AND rid=ANY(ids)) INTO known;
  IF known THEN SELECT * INTO value FROM banking_read.account_at(rid,cutoff-interval '1 microsecond');
    IF (value->>'opening_date')::date>day THEN value:=NULL; END IF;
  END IF;
 WHEN 'institution' THEN
  SELECT to_jsonb(i),true INTO value,known FROM banking.institutions i WHERE i.institution_id=rid
  AND EXISTS(SELECT FROM banking.accounts a WHERE a.account_id=ANY(ids) AND a.institution_id=rid AND a.opening_date<=day);
 WHEN 'merchant' THEN
  SELECT to_jsonb(m),true INTO value,known FROM banking.merchants m WHERE m.merchant_id=rid AND
  (m.settlement_account_id=ANY(ids) OR EXISTS (SELECT FROM banking.transactions t WHERE t.merchant_id=rid AND t.timestamp<cutoff
     AND (t.sender_account_id=ANY(ids) OR t.receiver_account_id=ANY(ids))));
 WHEN 'alert' THEN
  IF rid=aid THEN value:=toolkit_read.alert_at(rid,cutoff,0); known:=true; END IF;
 WHEN 'monitoring_rule_hit' THEN
  SELECT to_jsonb(h),true INTO value,known FROM banking.alert_rule_hits h JOIN banking.alerts a USING(alert_id)
  WHERE h.rule_hit_id=rid AND h.alert_id=aid;
  IF known AND toolkit_read.alert_at(aid,cutoff,0) IS NULL THEN value:=NULL; END IF;
 WHEN 'kyc_profile' THEN
  SELECT EXISTS(SELECT FROM banking.kyc_profiles k WHERE k.kyc_id=rid AND k.customer_id=cid) INTO known;
  SELECT k.item INTO value FROM banking_read.kyc_at(cid,source_stamp) k(item) WHERE k.item->>'kyc_id'=rid;
 WHEN 'financial_profile' THEN
  SELECT EXISTS(SELECT FROM banking.financial_profiles f WHERE f.financial_profile_id=rid AND f.customer_id=cid) INTO known;
  SELECT f.item INTO value FROM toolkit_read.financial(cid,day) f(item) WHERE f.item->>'financial_profile_id'=rid;
 WHEN 'complaint' THEN
  SELECT EXISTS(SELECT FROM banking.customer_complaints c WHERE c.complaint_id=rid AND c.customer_id=cid AND c.account_id=ANY(ids)) INTO known;
  SELECT c.item INTO value FROM banking_read.complaints_at(cid,source_stamp) c(item)
  WHERE c.item->>'complaint_id'=rid AND c.item->>'account_id'=ANY(ids);
 WHEN 'document' THEN
  SELECT EXISTS(SELECT FROM banking.documents d WHERE d.document_id=rid AND d.customer_id=cid AND (d.account_id IS NULL OR d.account_id=ANY(ids))) INTO known;
  SELECT d.item INTO value FROM banking_read.documents_at(cid,source_stamp) d(item)
  WHERE d.item->>'document_id'=rid AND (d.item->>'account_id' IS NULL OR d.item->>'account_id'=ANY(ids));
 ELSE NULL;
 END CASE;
 RETURN jsonb_build_object('state',CASE WHEN value IS NOT NULL THEN 'available' WHEN known THEN 'unavailable_at_cutoff' ELSE 'missing_source' END, 'record',value);
END;
$$;

CREATE FUNCTION toolkit_draft.save(did text, aid text, iid text, actor text, expected integer, stage text, body jsonb)
RETURNS jsonb LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
DECLARE prior banking.investigation_drafts;
BEGIN
 IF stage NOT IN ('DRAFT','READY_FOR_REVIEW') OR NOT EXISTS (SELECT FROM banking.alerts WHERE alert_id=aid AND synthetic AND status IN ('OPEN','IN_REVIEW'))
    OR (iid IS NOT NULL AND NOT EXISTS(SELECT FROM banking.investigations WHERE investigation_id=iid AND alert_id=aid AND completed_at IS NULL AND investigation_status IN ('OPEN','IN_PROGRESS','DRAFT')))
    OR jsonb_typeof(body) <> 'object' THEN RAISE EXCEPTION USING ERRCODE='22023',MESSAGE='Invalid draft scope or state'; END IF;
 PERFORM pg_advisory_xact_lock(hashtextextended(did,0));
 SELECT * INTO prior FROM banking.investigation_drafts WHERE draft_id=did FOR UPDATE;
 IF FOUND THEN
  IF prior.alert_id<>aid OR prior.investigation_id IS DISTINCT FROM iid OR prior.owner_identity<>actor THEN
   RAISE EXCEPTION USING ERRCODE='42501',MESSAGE='Unauthorized draft'; END IF;
  IF prior.payload=body AND prior.draft_status=stage THEN
   RETURN jsonb_build_object('draft_id',did,'revision',prior.revision,'draft_status',stage,'idempotent',true);
  END IF;
  IF expected IS DISTINCT FROM prior.revision OR prior.draft_status<>'DRAFT' THEN
   RAISE EXCEPTION USING ERRCODE='22023',MESSAGE='Draft revision or transition conflict'; END IF;
  UPDATE banking.investigation_drafts SET revision=revision+1,draft_status=stage,payload=body,updated_at=clock_timestamp()
   WHERE draft_id=did RETURNING * INTO prior;
 ELSE
  IF coalesce(expected,0)<>0 OR stage<>'DRAFT' THEN
   RAISE EXCEPTION USING ERRCODE='22023',MESSAGE='Draft creation conflict'; END IF;
  INSERT INTO banking.investigation_drafts VALUES(did,aid,iid,actor,1,stage,body,clock_timestamp()) RETURNING * INTO prior;
 END IF;
 RETURN jsonb_build_object('draft_id',did,'revision',prior.revision,'draft_status',stage,'idempotent',false);
END;
$$;
REVOKE ALL ON ALL FUNCTIONS IN SCHEMA toolkit_read, toolkit_draft FROM PUBLIC;
