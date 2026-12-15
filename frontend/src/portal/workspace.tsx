import { Activity, ArrowRight, BookOpen, Bot, Check, Circle, Clock3, Download, FileCheck2, Fingerprint, RotateCcw, Send, Shield, TriangleAlert, Users, Workflow } from 'lucide-react'
import { useEffect, useState, type FormEvent } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { api, label, params, record, rows, str, url, type Draft, type EventEntry, type Fact, type Investigation, type Page, type Revision, type Row, type ToolResult } from './api'
import { ActivityEvents } from './dashboard'
import { useData } from './hooks'
import { HypothesisAssessments, RelatedCases, ReplayControls } from './investigation-intelligence'
import { InvestigationPlan } from './investigation-plan'
import { GraphExplorer, Regulations } from './intelligence'
import { usePreferences } from './preferences'
import { Badge, Detail, Drawer, Empty, Heading, Load, Pager, Panel, RecordList, Table, TextValues } from './ui'

const stages = [
  {key:'supervisor',name:'Supervisor', icon:Workflow}, {key:'customer',name:'Customer Intelligence',icon:Users},
  {key:'transaction',name:'Transaction Intelligence',icon:Activity}, {key:'compliance',name:'Compliance',icon:BookOpen},
  {key:'verify',name:'Evidence & Counter-Hypothesis',icon:Fingerprint}, {key:'report',name:'Report Writer',icon:FileCheck2},
]

function StageList({ events, status }: { events: EventEntry[]; status: string }) {
  return <div className="stage-list">{stages.map(({key,name,icon:Icon}) => {
    const trace = events.findLast(event => event.payload.agent === key && event.kind.startsWith('agent.'))
    const phase = trace?.kind === 'agent.finished' ? 'done' : trace?.kind === 'agent.failed' ? 'error' :
      trace?.kind === 'agent.started' ? 'active' : 'pending'
    return <div key={key} className={phase}><span className="stage-icon"><Icon size={17}/></span>
      <div><strong>{name}</strong><small>{phase === 'done' ? `${trace?.payload.duration_ms ?? 0} ms` : phase === 'active' ? 'Running' : phase === 'error' ? 'Failed' :
        !['running','queued'].includes(status) ? 'No execution recorded' : 'Queued by workflow'}</small></div>
      {phase === 'done' ? <Check size={16}/> : phase === 'active' ? <span className="pulse"/> : phase === 'error' ? <TriangleAlert size={16}/> : <Circle size={12}/>}
    </div>
  })}</div>
}

export function CaseStream({ id, enabled, onComplete, add, onError }: { id: string; enabled: boolean; onComplete: () => void; add: (entry: EventEntry) => void; onError?: (message: string) => void }) {
  useEffect(() => {
    if (!enabled) return
    let source: EventSource | undefined
    let timer: ReturnType<typeof setTimeout> | undefined
    let wake: (() => void) | undefined
    let stopped = false
    const controller = new AbortController()
    const poll = async () => {
      let cursor = 0
      while (!stopped) {
        try {
          const result = await api<{events: EventEntry[]; status: string}>(`/investigations/${id}/events?poll=true&after=${cursor}`, undefined, controller.signal)
          result.events.forEach(entry => { add(entry); cursor = Math.max(cursor, entry.seq) })
          onError?.('')
          if (!['queued', 'running'].includes(result.status)) { onComplete(); return }
        } catch (error) {
          if (controller.signal.aborted) return
          onError?.(`Investigation event polling failed: ${(error as Error).message}`)
        }
        await new Promise<void>(resolve => {
          wake = resolve
          timer = setTimeout(() => { wake = undefined; resolve() }, 1500)
        })
      }
    }
    const cleanup = () => { stopped = true; controller.abort(); if (timer) clearTimeout(timer); wake?.(); source?.close() }
    const sourceInstance = new EventSource(url(`/investigations/${id}/events`), {withCredentials:true})
    source = sourceInstance
    sourceInstance.onmessage = message => {
      try { add(JSON.parse(message.data) as EventEntry) } catch { /* Reconnect uses the last persisted event id. */ }
    }
    sourceInstance.addEventListener('settled', () => { sourceInstance.close(); onComplete() })
    sourceInstance.onerror = () => {
      sourceInstance.close()
      source = undefined
      void poll()
    }
    return cleanup
  }, [id, enabled, add, onComplete, onError])
  return null
}

export function Investigations({ reports = false }: { reports?: boolean }) {
  const { date, t } = usePreferences()
  const [status, setStatus] = useState('')
  const [page, setPage] = useState(1)
  const listing = useData<Page>('/investigations'+params({ status, page }))
  const navigate = useNavigate()
  return <><Heading title={reports?'Reports':'Investigations'} description={reports ? 'Review, version and export investigation reports.' : 'Track assigned cases and continue from the latest checkpoint.'}/>
    <Panel className="flush"><div className="filters"><select aria-label="Investigation status" value={status} onChange={e=>{setStatus(e.target.value);setPage(1)}}>
      <option value="">{t('Status')}</option>{['queued','running','paused','failed','awaiting_review','changes_requested','reviewed'].map(v=><option key={v} value={v}>{label(v)}</option>)}</select>
      <Link to="/alerts" className="button secondary">{t('Alerts')}<ArrowRight size={15}/></Link></div>
      <Load {...listing} retry={listing.reload}/>{listing.data && <><Table items={listing.data.items} onSelect={row=>navigate(reports?`/reports/${row.id}`:`/investigations/${row.id}`)}
        columns={[{key:'alert_id',title:'Alert',render:row=><strong className="mono">{str(row.alert_id)}</strong>},{key:'status',title:'Status',render:row=><Badge value={row.status}/>},
          {key:'analyst',title:'Assigned analyst'},{key:'created_at',title:'Created',render:row=>date(str(row.created_at),true)},
          {key:'updated_at',title:'Last activity',render:row=>date(str(row.updated_at),true)}]}/><Pager data={listing.data} change={setPage}/></>}
    </Panel></>
}

const tabs = ['Overview','Investigation Plan','Customer','Transactions','Financial Graph','Regulations','Evidence','Hypotheses','Related Cases','Timeline','Assistant'] as const
type Tab = typeof tabs[number]

export function Workspace() {
  const { id = '' } = useParams()
  return <CaseWorkspace key={id} id={id}/>
}

function CaseWorkspace({ id }: { id: string }) {
  const { t, date } = usePreferences()
  const [inspectedFact, setInspectedFact] = useState<Fact>()
  const [tab, setTab] = useState<Tab>('Overview')
  const [live, setLive] = useState<Record<number, EventEntry>>({})
  const [failure, setFailure] = useState('')
  const [recovering, setRecovering] = useState(false)
  const state = useData<Investigation>(`/investigations/${id}`)
  const [requestedRecovery, setRequestedRecovery] = useState(false)
  const data = state.data
  const active = !!data && (['queued','running'].includes(data.status) || requestedRecovery)
  // Keep EventSource stable while new events update the rest of the case.
  const [capture] = useState(() => (entry: EventEntry) => setLive(previous => ({ ...previous, [entry.seq]:entry })))
  const finish = state.reload
  const events = [...new Map([...(data?.events || []), ...Object.values(live)].map(entry=>[entry.seq, entry])).values()].sort((a,b)=>a.seq-b.seq)
  async function recover() {
    setRecovering(true);setFailure('')
    try { await api(`/investigations/${id}/recover`,{}); setRequestedRecovery(true); state.reload() }
    catch(err) { setFailure((err as Error).message) } finally { setRecovering(false) }
  }
  const [onSettled] = useState(() => () => { setRequestedRecovery(false); finish() })
  return <><Heading title="Investigation Workspace" parent="Investigations" description={data?.alert_id}
    action={data && <div className="heading-actions"><Badge value={data.status}/>
      {['queued','failed','paused','running'].includes(data.status) && <button className="button secondary" disabled={recovering} onClick={recover}><RotateCcw size={16}/>{t('Resume investigation')}</button>}
      {data.report && <Link className="button primary" to={`/reports/${id}`}><FileCheck2 size={16}/>{t('Review report')}</Link>}</div>}/>
    <Load {...state} retry={state.reload}/><Load error={failure}/>
    {data && <>
      <CaseStream id={id} enabled={active} add={capture} onComplete={onSettled} onError={setFailure}/>
      <div className="case-context"><span><Clock3 size={15}/> Historical cutoff · {date(data.cutoff,true)}</span><span><Users size={15}/> {t('Assigned analyst')} · {data.analyst}</span><span><Shield size={15}/> Scoped evidence</span></div>
      <div className="workspace-grid">
        <div className="workspace-main"><div className="tabs" role="tablist" aria-label="Workspace sections">
          {tabs.map(item=><button key={item} role="tab" aria-selected={tab===item} onClick={()=>setTab(item)}>{t(item)}</button>)}</div>
          {tab === 'Overview' && <><Intel id={id} section="alert" title="Alert details"/><DraftNotes draft={data.summary.draft}/></>}
          {tab === 'Investigation Plan' && <InvestigationPlan id={id} onChange={state.reload}
            eventSequence={events.findLast(item => item.kind.startsWith('plan.') || item.kind === 'tool.started' || item.kind === 'tool.finished')?.seq}/>}
          {tab === 'Customer' && <><Intel id={id} section="customer" title="Customer intelligence"/><Intel id={id} section="documents" title="KYC documents"/>
            <Intel id={id} section="profiles" title="Financial profiles"/><Intel id={id} section="complaints" title="Complaints"/></>}
          {tab === 'Transactions' && <><Intel id={id} section="statistics" title="Transaction analysis"/><Intel id={id} section="transactions" title="Supporting transactions"/></>}
          {tab === 'Financial Graph' && <GraphExplorer alert={data.alert_id} caseId={id}/>}
          {tab === 'Regulations' && <Regulations caseId={id} cutoff={data.cutoff}/>}
          {tab === 'Evidence' && <EvidenceList facts={data.evidence.map(item=>item.fact)} caseId={id}/>}
          {tab === 'Hypotheses' && <HypothesisAssessments id={id} facts={data.evidence.map(item=>item.fact)} inspect={setInspectedFact}
            assessmentSequence={events.findLast(item => item.kind === 'agent.finished' && item.payload.agent === 'verify')?.seq}/>}
          {tab === 'Related Cases' && <RelatedCases id={id}/>}
          {tab === 'Timeline' && <><Panel title="Investigation timeline"><AuditEvents items={events}/></Panel>
            <ReplayControls id={id} cutoff={data.cutoff}/></>}
          {inspectedFact && <Drawer title="Evidence source" close={() => setInspectedFact(undefined)}>
            <FactItem fact={inspectedFact} caseId={id}/>
          </Drawer>}
          {tab === 'Assistant' && <Assistant id={id}/>}
        </div>
        <aside className="workspace-side"><Panel title="Agent execution" action={active && <span className="live-label"><i/>Live</span>}><StageList events={events} status={data.status}/></Panel>
          <Panel title="Tool activity"><ActivityEvents events={events.filter(item=>item.kind.startsWith('tool.')||item.kind==='model.error').slice(-7).reverse()}/></Panel>
          {data.summary.usage && <Panel title="Execution usage"><Detail data={data.summary.usage}/></Panel>}
        </aside>
      </div>
    </>}
  </>
}

function Intel({ id, section, title }: {id:string;section:string;title:string}) {
  const state = useData<ToolResult>(`/investigations/${id}/intel/${section}`)
  const [viewer, setViewer] = useState('')
  const data = state.data?.data
  const values = data && (section==='transactions' ? rows(data.transactions) : section==='complaints' ? rows(data.complaints) :
    section==='profiles' ? rows(data.profiles) : section==='documents' ? rows(data.documents) : null)
  return <Panel title={title}><Load {...state} error={state.error||state.data?.error?.message} retry={state.reload}/>
    {data && (section==='alert' ? <>
      <Detail data={record(data.alert)} fields={['alert_id','alert_type','priority','trigger_reason','customer_id','account_id','observation_start','observation_end']}/>
      <h3>Triggered rules</h3><RecordList items={rows(data.rule_hits)}/>
    </> : section==='customer' ? <><Detail data={record(data.customer)}/><h3>KYC review</h3><Detail data={record(data.simulated_verification)}/>
      <h3>Authorized accounts</h3><RecordList items={rows(data.accounts)}/></> :
      section==='statistics' ? <Detail data={record(data.figures)} fields={['attempts','completed','failed','rejected','external_inflow_centimes','external_outflow_centimes','median_centimes','unique_counterparties']}/> :
      section==='documents' ? <><RecordList items={values || []}/><div className="citation-links">
        {(values||[]).filter(row=>row.document_reference).map(row=><button key={str(row.document_id)} className="button secondary" onClick={()=>setViewer(str(row.document_id))}>PDF · {str(row.document_id)}</button>)}</div>
        {viewer && <Drawer title="Scoped KYC document" close={()=>setViewer('')}><iframe className="pdf-frame" title="Scoped KYC document" src={url(`/investigations/${id}/documents/${viewer}/pdf`)}/></Drawer>}</> :
      <RecordList items={values || []}/>)}
    {state.data?.limitations.slice(0,2).map(note=><p key={note} className="muted small">{note}</p>)}
  </Panel>
}

function DraftNotes({draft}: {draft?: Draft}) {
  if (!draft) return <Panel title="Verified evidence"><Empty text="Verified findings appear after evidence replay."/></Panel>
  return <div className="notes-grid">
    <Panel title="Alternative hypotheses"><TextValues values={draft.alternatives_to_test}/></Panel>
    <Panel title="Missing information"><TextValues values={draft.missing_information}/></Panel>
    <Panel title="Uncertainties and contradictions"><TextValues values={draft.uncertainties}/></Panel>
  </div>
}

function FactItem({ fact, caseId }: { fact: Fact; caseId: string }) {
  const {t,money} = usePreferences()
  const [verification,setVerification] = useState<ToolResult>()
  const [error,setError] = useState('')
  const [busy,setBusy] = useState(false)
  async function verify() { setBusy(true);setError('');try {setVerification(await api(`/investigations/${caseId}/evidence/${encodeURIComponent(fact.id)}/verify`,{}));history.reload()} catch(err){setError((err as Error).message)} finally{setBusy(false)} }
  const history = useData<{seq: number; created_at: string; payload: {result?: ToolResult}}[]>(
    `/investigations/${caseId}/evidence/${encodeURIComponent(fact.id)}/verification-history`)
  const latest = verification || history.data?.[0]?.payload.result
  const status = latest ? str(latest.data?.verification_status || latest.status) : 'verified'
  const citation = fact.verification_arguments.claim_type === 'regulatory_citation' ? record(fact.value) : null
  return <article className="fact"><div className="fact-heading"><Fingerprint size={19}/><h3>{fact.description}</h3><Badge value={status}/></div>
    {citation ? <div className="citation-links"><span>{fact.id} · Article {str(citation.article_number)} · PDF {str(citation.pdf_pages)}</span><a className="text-link" target="_blank" rel="noreferrer" href={str(citation.source_url)}>{t('Official source')}</a>
      {str(record(latest?.data?.retrieved_value).text)&&<p className="passage"><strong>Original retrieved passage:</strong> {str(record(latest?.data?.retrieved_value).text)}</p>}</div>
      : <p className="fact-value">{typeof fact.value === 'object' ? JSON.stringify(fact.value) :
        typeof fact.value === 'number' && fact.description.toLowerCase().includes('centimes') ? money(fact.value) : str(fact.value)}</p>}
    <div className="reference-list">{fact.references.map(ref=><span key={ref.record_id}><small>{label(ref.source_type)}</small>{ref.record_id}</span>)}</div>
    {fact.verification_event && <p className="muted small">Verification audit event #{fact.verification_event}</p>}
    <details><summary>Verification and calculation details</summary><Detail data={fact.verification_arguments}/>{fact.provenance && <Detail data={fact.provenance}/>}</details>
    <button className="button secondary" onClick={verify} disabled={busy}><RotateCcw size={15}/>{busy?'Verifying…':t('Verify again')}</button>
    <Load error={error || verification?.error?.message}/>
    {latest?.data && <Detail data={latest.data} fields={['verification_status','method','claimed_value','retrieved_value','contradictions','missing_references']}/>}
    <details><summary>Verification history</summary><Load {...history} retry={history.reload}/>
      {history.data?.filter(entry => entry.payload.result).map(entry => <div key={entry.seq}>
        <time dateTime={entry.created_at}>{new Date(entry.created_at).toLocaleString()}</time>
        <Detail data={entry.payload.result?.data || { status: entry.payload.result?.status || '' }}/>
      </div>)}
    </details>
  </article>
}

export function EvidenceList({ facts, caseId }: { facts: Fact[]; caseId: string }) {
  return <Panel title="Verified evidence">{facts.length ? facts.map(fact=><FactItem key={fact.id} fact={fact} caseId={caseId}/>) : <Empty text="No verified evidence yet"/>}</Panel>
}
export function EvidenceCenter() {
  const [page,setPage] = useState(1)
  const result = useData<Page<Row & {fact: Fact}>>('/evidence'+params({page}))
  return <><Heading title="Evidence Center" description="Inspect source references and replay scoped factual checks."/>
    <Panel><Load {...result} retry={result.reload}/>{result.data && <>
      {!result.data.items.length && <Empty text="No verified evidence yet"/>}
      {result.data.items.map(item=><div key={str(item.case_id)+item.fact.id}><Link className="text-link small" to={`/investigations/${item.case_id}`}>{str(item.alert_id)}</Link>
        <FactItem fact={item.fact} caseId={str(item.case_id)}/></div>)}
      <Pager data={result.data as Page} change={setPage}/></>}</Panel></>
}

export function AuditEvents({items}:{items:EventEntry[]}) {
  const {date} = usePreferences()
  return items.length ? <div className="audit-list">{items.toReversed().map(item=><details key={item.seq}>
    <summary><span><Activity size={15}/>{label(item.kind.replaceAll('.',' · '))}</span><time>{date(item.created_at,true)}</time></summary>
    {item.case_id && <Link className="text-link small" to={`/investigations/${item.case_id}`}>Open investigation</Link>}<Detail data={item.payload}/>
  </details>)}</div> : <Empty text="No audit activity"/>
}

export function Audit() {
  const [kind,setKind] = useState('')
  const [page,setPage] = useState(1)
  const log = useData<Page<EventEntry>>('/audit'+params({kind,page}))
  return <><Heading title="Audit Trail" description="Inspect model, tool, evidence and reviewer activity."/><Panel>
    <div className="filters compact"><select aria-label="Event category" value={kind} onChange={e=>{setPage(1);setKind(e.target.value)}}>
      <option value="">All event types</option>{['agent','tool','workflow','model','evidence','human','report','assistant'].map(key=><option key={key}>{key}</option>)}</select></div>
    <Load {...log} retry={log.reload}/>{log.data&&<><AuditEvents items={log.data.items.toReversed()}/><Pager data={log.data as unknown as Page} change={setPage}/></>}</Panel></>
}

function Assistant({id}:{id:string}) {
  const [question,setQuestion] = useState('')
  const [result,setResult] = useState<{facts:Fact[];missing:string[];mode:string}>()
  const [busy,setBusy] = useState(false)
  const [error,setError] = useState('')
  async function ask(e:FormEvent) { e.preventDefault();setBusy(true);setError('');try{setResult(await api(`/investigations/${id}/assistant`,{question}))}catch(err){setError((err as Error).message)}finally{setBusy(false)} }
  return <Panel title="Case assistant"><div className="assistant-intro"><Bot size={22}/><p>Ask a question about this investigation. Responses link to verified evidence in the case.</p></div>
    <form onSubmit={ask} className="assistant-form"><textarea minLength={2} maxLength={500} value={question} required onChange={e=>setQuestion(e.target.value)} placeholder="What evidence supports the observed inflow?"/>
      <button className="button primary" disabled={busy}><Send size={16}/>{busy?'Searching…':'Ask assistant'}</button></form><Load error={error}/>
    {result && <><p className="muted small">{label(result.mode)}</p>{result.facts.length ? result.facts.map(fact=><FactItem key={fact.id} fact={fact} caseId={id}/>) :
      <Empty text="No verified case evidence matched the question."/>}{result.missing.length>0&&<><h3>Missing information</h3><TextValues values={result.missing}/></>}</>}
  </Panel>
}

const reportSections = {
  executive_summary: 'Executive summary', financial_findings: 'Financial findings',
  regulatory_references: 'Regulatory references', limitations: 'Limitations',
}

export function ReportWorkspace({caseId, embedded = false, onChange}: {caseId?: string; embedded?: boolean; onChange?: () => void} = {}) {
  const route = useParams()
  const id = caseId ?? route.id ?? '' 
  const {t,date} = usePreferences()
  const report = useData<{case:Investigation;items:Revision[]}>(`/reports/${id}`)
  const [version,setVersion] = useState<number>()
  const [editing,setEditing] = useState<{title:string;observations:string;version:number;sections:Record<string,string>}>()
  const [preview,setPreview] = useState(false)
  const [notes,setNotes] = useState('')
  const [action,setAction] = useState<'reviewed'|'changes_requested'>('reviewed')
  const [error,setError] = useState('')
  const [busy,setBusy] = useState(false)
  const current = report.data?.items[0]
  const selected = report.data?.items.find(item=>item.version===version) ?? current
  const language = selected?.language || String(record(report.data?.case.summary.draft?.analysis).language || 'en')
  const reportAnalysis = record(selected?.analysis || report.data?.case.summary.draft?.analysis)
  const editable = !!current && current.version === selected?.version && ['awaiting_review','changes_requested'].includes(report.data?.case.status ?? '')
  async function save(e:FormEvent) {
    e.preventDefault()
    if (!editing) return
    setBusy(true);setError('')
    try { await api(`/reports/${id}`,editing);setEditing(undefined);setVersion(undefined);report.reload();onChange?.() }
    catch(err){setError((err as Error).message)}finally{setBusy(false)}
  }
  async function restore() {
    if (!current) return
    setBusy(true);setError('')
    try {
      await api(`/reports/${id}`,{version:current.version,title:current.title,restore_original:true})
      setEditing(undefined);setVersion(undefined);report.reload()
    } catch(err){setError((err as Error).message)}finally{setBusy(false)}
  }
  async function review(e:FormEvent) {
    e.preventDefault()
    if (!current) return
    setBusy(true);setError('')
    try {await api(`/investigations/${id}/review`,{version:current.version,disposition:action,notes});setNotes('');setVersion(undefined);report.reload();onChange?.()}
    catch(err){setError((err as Error).message)}finally{setBusy(false)}
  }
  async function changeLanguage(value: string) {
    setBusy(true);setError('')
    try { await api(`/reports/${id}/language`, {language:value});setVersion(undefined);report.reload();onChange?.() }
    catch(err){setError((err as Error).message)}finally{setBusy(false)}
  }
  const reportActions = selected && <div className="heading-actions">
    <label>{t('Report language')}<select aria-label={t('Report language')} value={language} disabled={busy || !editable}
      onChange={event=>void changeLanguage(event.target.value)}><option value="en">English</option><option value="fr">Français</option></select></label>
    <button className="button secondary" onClick={()=>setPreview(true)}>Preview PDF</button>
    <a className="button primary" href={url(`/reports/${id}/pdf?version=${selected.version}`)}><Download size={17}/>{t('Export PDF')}</a>
    {embedded && <Link className="button secondary" to={`/reports/${id}`}>Open report editor <ArrowRight size={14}/></Link>}
  </div>
  return <>
    {embedded?<div className="page-heading"><div><h2 className="report-inline-title">Final investigation report</h2><p>{report.data?.case.alert_id}</p></div>{reportActions}</div>:
      <Heading title={selected?.title||'Reports'} parent="Reports" description={report.data?.case.alert_id} action={reportActions}/>}
    {preview && selected && <Drawer title="Report PDF preview" close={()=>setPreview(false)}><iframe title="Report PDF"
      className="pdf-frame" src={url(`/reports/${id}/pdf?version=${selected.version}&preview=true`)}/></Drawer>}
    <Load {...report} retry={report.reload}/><Load error={error}/>
    {report.data&&!selected&&<Panel><Empty text="A report is available after the workflow reaches human review."/><Link className="text-link" to={`/investigations/${id}`}>{t('Open workspace')}</Link></Panel>}
    {selected&&<div className="report-grid"><div>
      <Panel title={selected.title} action={<Badge value={selected.review?.disposition==='reviewed'?'reviewed':'draft'}/>}>
        <div className="report-meta"><Link className="text-link" to={`/investigations/${id}`}>{t('Open workspace')} <ArrowRight size={14}/></Link><span>v{selected.version} · {date(selected.created_at,true)}</span></div>
        {reportAnalysis.translation_error&&<Panel><p role="alert">Regulatory translation unavailable ({str(reportAnalysis.translation_error)}). The original source remains accessible in Evidence Center; this report does not present it as English.</p></Panel>}
        <h3>Alert summary</h3><Detail data={record(report.data?.case.summary.alert)} fields={['alert_id','alert_type','priority','trigger_reason','customer_id','account_id']}/>
        {rows(reportAnalysis.summary).map((entry,index)=><p className="passage" key={`summary-${index}`}>{str(entry)}</p>)}
        {(['profile','financial','relationships','conclusion','next_steps'] as const).map(section=>{
          const values=rows(reportAnalysis[section])
          return values.length ? <section key={section}><h3>{({profile:'Customer profile',financial:'Verified financial findings',relationships:'Financial relationships',conclusion:'Investigation conclusion',next_steps:'Recommended next steps'})[section]}</h3>
            <TextValues values={values}/></section> : null
        })}
        {rows(reportAnalysis.hypotheses).map((item,index)=>{const hypothesis=record(item);return <section key={`hypothesis-${index}`}><h3>Alternative hypothesis</h3>
          <p><strong>{label(str(hypothesis.hypothesis))}</strong> · {str(hypothesis.rationale)}</p>
          <p>Supporting evidence: {str(hypothesis.support)} · Contradicting evidence: {str(hypothesis.contradiction)} · Missing information: {str(hypothesis.missing)}</p>
        </section>})}
        {Object.values(record(reportAnalysis.citations)).map((entry,index)=>{const citation=record(entry);return <section key={`citation-${index}`}><h3>Regulatory reference</h3>
          <p className="passage">{str(citation.translated_document_title)} · {str(citation.translated_text)}</p>
          {citation.translated_text&&<small>{language==='en'?'Unofficial English translation':'Traduction française non officielle'} · Original remains available in Evidence Center.</small>}
        </section>})}
        <h3>{t('Analyst observations')}</h3><p className="passage">{selected.observations||'No analyst observations recorded.'}</p>
        {Object.entries(selected.sections || {}).filter(([,value])=>value.trim()).map(([key,value])=><div key={key}>
          <h3>{reportSections[key as keyof typeof reportSections]} · Analyst amendment</h3><Badge value="unverified"/><p className="passage">{value}</p>
        </div>)}
        {editable&&!editing&&<div className="heading-actions"><button className="button secondary" onClick={()=>setEditing({title:selected.title,observations:selected.observations,version:selected.version,sections:selected.sections||{}})}>Edit draft sections</button>
          {selected.version>1&&<button className="button secondary" disabled={busy} onClick={()=>void restore()}>Restore original AI draft</button>}</div>}
        {editing&&<form className="review-form" onSubmit={save}><label>Title<input required maxLength={120} value={editing.title} onChange={e=>setEditing({...editing,title:e.target.value})}/></label><label>{t('Analyst observations')}<textarea maxLength={6000} value={editing.observations} onChange={e=>setEditing({...editing,observations:e.target.value})}/></label>
          <p className="muted small">Section amendments are saved as analyst text. Verified AI findings and citations are preserved separately.</p>
          {Object.entries(reportSections).map(([key,title])=><label key={key}>{title}<textarea maxLength={3000} value={editing.sections[key]||''}
            onChange={e=>setEditing({...editing,sections:{...editing.sections,[key]:e.target.value}})}/></label>)}
          <div><button className="button primary" disabled={busy}>{t('Save draft')}</button><button className="button secondary" type="button" onClick={()=>setEditing(undefined)}>{t('Close')}</button></div></form>}
      </Panel>
      <EvidenceList facts={report.data?.case.summary.draft?.facts||[]} caseId={id}/>
      <DraftNotes draft={report.data?.case.summary.draft}/>
    </div><aside>
      <Panel title="Report revisions"><div className="versions">{report.data?.items.map(item=><button key={item.version} disabled={!!editing} className={selected.version===item.version?'selected':''} onClick={()=>setVersion(item.version)}>
        <strong>{item.version===1?'Original AI draft':'Revision '+item.version}</strong><small>{item.author} · {date(item.created_at)}</small>{item.review&&<Badge value={item.review.disposition}/>}</button>)}</div></Panel>
      <Panel title="Human review">
        {selected.review&&<Detail data={selected.review}/>}
        {editable&&!editing ? <form className="review-form" onSubmit={review}><label>Disposition<select value={action} onChange={e=>setAction(e.target.value as typeof action)}>
          <option value="reviewed">{t('Approve report')}</option><option value="changes_requested">{t('Request changes')}</option></select></label>
          <label>{t('Review notes')}<textarea required maxLength={1500} value={notes} onChange={e=>setNotes(e.target.value)}/></label><button className="button primary" disabled={busy}><Check size={16}/> Submit review</button>
        </form>:!selected.review && <p className="muted small">Review uses the latest saved report revision.</p>}
      </Panel>
    </aside></div>}
  </>
}
