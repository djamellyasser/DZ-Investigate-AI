CREATE SCHEMA regulatory_read;
REVOKE ALL ON SCHEMA regulatory, regulatory_read FROM PUBLIC;

CREATE FUNCTION regulatory_read.eligible(day date, research boolean)
RETURNS TABLE(chunk_id varchar, metadata jsonb)
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
 SELECT c.chunk_id, jsonb_build_object(
   'chunk_id',c.chunk_id,'article_id',c.article_id,'article_number',a.number,'structure',coalesce(a.structure,'{}'),
   'document_id',d.document_id,'document_number',d.number,'document_title',d.title,'issuing_authority',d.authority,
   'document_type',d.document_type,'authority_category',d.category,'version_id',v.version_id,'language',v.language,
   'publication_date',v.publication_date,'effective_from',coalesce(a.effective_from,v.effective_from),
   'effective_until',coalesce(a.effective_until,v.effective_until),'source_url',v.source_url,
   'source_sha256',v.sha256,'content_hash',c.content_hash,'pdf_pages',jsonb_build_array(c.start_page,c.end_page),
   'printed_pages',(SELECT jsonb_agg(p.printed_page ORDER BY p.pdf_page) FROM regulatory.pages p
                     WHERE p.version_id=v.version_id AND p.pdf_page BETWEEN c.start_page AND c.end_page),
   'applicability_status',v.legal_status,'metadata_basis',v.metadata_basis,'text',c.original_text)
 FROM regulatory.chunks c
 JOIN regulatory.versions v USING(version_id)
 JOIN regulatory.documents d USING(document_id)
 LEFT JOIN regulatory.articles a USING(article_id)
 WHERE v.verification_status='verified'
   AND (v.signature_date IS NULL OR v.signature_date <= day)
   AND (v.publication_date <= day OR (research AND v.publication_date IS NULL AND v.acquired_at::date <= day))
   AND (research OR (v.legal_status='verified' AND d.category='binding'
        AND coalesce(a.effective_from,v.effective_from) <= day))
   AND (coalesce(a.effective_from,v.effective_from) IS NULL OR coalesce(a.effective_from,v.effective_from) <= day)
   AND (coalesce(a.effective_until,v.effective_until) IS NULL OR day < coalesce(a.effective_until,v.effective_until))
   AND NOT EXISTS (
     SELECT FROM regulatory.amendments m JOIN regulatory.versions av ON av.version_id=m.version_id
     WHERE m.affected_document_id=d.document_id AND av.verification_status='verified'
       AND av.publication_date <= day AND m.relationship_type IN ('amends','repeals')
       AND (m.affected_article=a.number OR (m.affected_article IS NULL AND m.relationship_type='repeals'))
       AND ((m.verification_status='verified' AND m.effective_date <= day)
            OR (NOT research AND (m.verification_status<>'verified' OR m.effective_date IS NULL)))
   )
$$;

CREATE FUNCTION regulatory_read.rank_passages(
 day date, research boolean, query text, lang text, dtype text, doc text, article text,
 query_vector text, model_config text, lexical_limit integer, dense_limit integer, rrf integer
) RETURNS SETOF jsonb
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
 WITH eligible AS MATERIALIZED (
   SELECT e.chunk_id,e.metadata FROM regulatory_read.eligible(day,research) e
   WHERE (lang IS NULL OR e.metadata->>'language'=lang)
     AND (dtype IS NULL OR e.metadata->>'document_type'=dtype)
     AND (doc IS NULL OR e.metadata->>'document_number'=doc)
     AND (article IS NULL OR e.metadata->>'article_number'=article)
 ), lexical AS (
   SELECT e.chunk_id, ts_rank_cd(c.lexical, websearch_to_tsquery('simple',query)) AS score
   FROM eligible e JOIN regulatory.chunks c USING(chunk_id)
   WHERE lexical_limit>0 AND (c.lexical @@ websearch_to_tsquery('simple',query) OR article IS NOT NULL OR doc IS NOT NULL)
   ORDER BY score DESC,e.chunk_id LIMIT least(lexical_limit,100)
 ), dense AS (
   SELECT e.chunk_id,1-(v.vector OPERATOR(public.<=>) query_vector::public.vector) AS score
   FROM eligible e JOIN regulatory.embeddings v USING(chunk_id)
   WHERE dense_limit>0 AND query_vector IS NOT NULL AND v.configuration_hash=model_config
   ORDER BY score DESC,e.chunk_id LIMIT least(dense_limit,100)
 ), ranks AS (
   SELECT coalesce(l.chunk_id,s.chunk_id) AS chunk_id,l.score AS lexical_score,s.score AS semantic_score,
          coalesce(1.0/(rrf+l.rank),0)+coalesce(1.0/(rrf+s.rank),0) AS score
   FROM (SELECT *,row_number() OVER(ORDER BY score DESC,chunk_id) AS rank FROM lexical) l
   FULL JOIN (SELECT *,row_number() OVER(ORDER BY score DESC,chunk_id) AS rank FROM dense) s USING(chunk_id)
 )
 SELECT e.metadata || jsonb_build_object('lexical_score',r.lexical_score,'semantic_score',r.semantic_score,'rrf_score',r.score)
 FROM ranks r JOIN eligible e USING(chunk_id)
 ORDER BY r.score DESC,e.chunk_id
$$;

CREATE FUNCTION regulatory_read.citation_at(id text, day date, research boolean)
RETURNS jsonb LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
 SELECT e.metadata || jsonb_build_object('file_path',v.file_path,'page_fragments',c.page_fragments,
   'amendments',coalesce((SELECT jsonb_agg(jsonb_build_object('relationship',m.relationship_type,
     'affected_article',m.affected_article,'effective_date',m.effective_date,'verification_status',m.verification_status,
     'source_reference',m.source_reference)) FROM regulatory.amendments m
     JOIN regulatory.versions av ON av.version_id=m.version_id
     WHERE m.affected_document_id=v.document_id AND av.publication_date<=day), '[]'))
 FROM regulatory_read.eligible(day,research) e JOIN regulatory.chunks c USING(chunk_id)
 JOIN regulatory.versions v USING(version_id) WHERE e.chunk_id=id
$$;

REVOKE ALL ON ALL FUNCTIONS IN SCHEMA regulatory_read FROM PUBLIC;
DO $$ BEGIN
 IF EXISTS(SELECT FROM pg_roles WHERE rolname='dz_toolkit_reader') THEN
   GRANT USAGE ON SCHEMA regulatory_read TO dz_toolkit_reader;
   GRANT EXECUTE ON FUNCTION regulatory_read.rank_passages(date,boolean,text,text,text,text,text,text,text,integer,integer,integer),
     regulatory_read.citation_at(text,date,boolean) TO dz_toolkit_reader;
 END IF;
END $$;
