import { Activity, ArrowRight, BookOpen, CircleCheck, Clock3, FileCheck2, Fingerprint, ListTree, Play, RotateCcw, Search, Square, Users, Workflow } from 'lucide-react'
import { useCallback, useState } from 'react'
import Markdown from 'react-markdown'
import { Link } from 'react-router-dom'
import { api, label, params, record, rows, str, type EventEntry, type Investigation, type Page, type Row } from './api'
import { useData, useDebounced } from './hooks'
import { GraphExplorer } from './intelligence'
import { usePreferences } from './preferences'
import { Badge, Detail, Empty, Heading, Load, Pager, Panel, RecordList } from './ui'
import { AuditEvents, CaseStream, EvidenceList, ReportWorkspace } from './workspace'

const agents = [
  {key:'supervisor',name:'Supervisor Agent',icon:Workflow,description:'Establishes the investigation plan and selects specialist branches.'},
  {key:'customer',name:'Customer Intelligence Agent',icon:Users,description:'Reviews the customer profile, KYC records and account context.'},
  {key:'transaction',name:'Transaction Intelligence Agent',icon:Activity,description:'Analyzes completed movements, transaction patterns and financial relationships.'},
  {key:'compliance',name:'Compliance Agent',icon:BookOpen,description:'Finds historically eligible official regulations and citations.'},
  {key:'verify',name:'Evidence and Counter-Hypothesis Agent',icon:Fingerprint,description:'Replays evidence checks and considers alternative explanations.'},
  {key:'report',name:'Report Writer Agent',icon:FileCheck2,description:'Assembles verified findings, gaps and limitations into the draft.'},
]
const views = ['Overview','Tool Calls','Findings','Evidence','Raw Output'] as const
type View = typeof views[number]
const liveStates = ['queued','running']

function status(events: EventEntry[]) {
  const stage = events.findLast(event=>/^agent\.(started|finished|failed|skipped)$/.test(event.kind))
  return stage?.kind.split('.')[1]==='finished'?'completed':stage?.kind.endsWith('started')?'running':
    stage?.kind.endsWith('failed')?'failed':stage?.kind.endsWith('skipped')?'skipped':'pending'
}
function seconds(ms: number) {
  if (!Number.isFinite(ms) || ms<0) return '—'
  return ms<1000?`${Math.round(ms)} ms`:ms<60000?`${(ms/1000).toFixed(1)} s`:`${Math.floor(ms/60000)}m ${Math.floor(ms/1000)%60}s`
}
function Json({value}:{value:unknown}) {
  return <pre className="agent-json">{JSON.stringify(value,null,2)}</pre>
}
function AgentCard({ agent, events, terminal }: {agent:typeof agents[number];events:EventEntry[];terminal:boolean}) {
  const [view,setView] = useState<View>('Overview')
  const Icon = agent.icon
  const current = status(events)
  const output = record(events.findLast(item=>item.kind==='agent.finished')?.payload.output)
  const tools = events.filter(item=>item.kind.startsWith('tool.'))
  const closed = events.filter(item=>['agent.finished','agent.failed'].includes(item.kind))
  const took = closed.reduce((sum,item)=>sum+Number(item.payload.duration_ms||0),0)
  const failure = events.filter(item=>['agent.failed','model.error'].includes(item.kind))
  const active = tools.at(-1)
  const tokens = events.filter(item=>item.kind==='model.finished').map(item=>item.payload)
  const sum = (key:string) => tokens.some(item=>typeof item[key]==='number')?tokens.reduce((acc,item)=>acc+Number(item[key]||0),0):null
  const references = Array.from(new Map([...rows(output.facts).flatMap(item=>rows(item.references)),
    ...tools.flatMap(item=>rows(record(item.payload.result).references))].map(item=>[str(item.record_id),item])).values())
  return <details className="agent-card">
    <summary><span className="agent-glyph"><Icon size={21}/></span><span><strong>{agent.name}</strong><small>{agent.description}</small></span>
      <Badge value={current==='running'&&terminal?'interrupted':current}/><span className="muted small">{closed.length?seconds(took):'—'}</span></summary>
    <div className="agent-card-body">
      <div className="tabs" role="tablist" aria-label={agent.name + ' detail tabs'}>{views.map(tab=><button type="button" role="tab" key={tab}
        aria-selected={view===tab} onClick={()=>setView(tab)}>{tab}</button>)}</div>
      {view==='Overview' && <><Detail data={{operation:active?label(active.kind.replace('.',' '))+' · '+str(active.payload.tool):
        current==='running'?'Agent processing':current==='skipped'?'No branch was planned':label(current),
        duration:closed.length?seconds(took):'—',tool_calls:tools.filter(item=>item.kind!=='tool.finished').length,
        prompt_tokens:sum('prompt_tokens'),completion_tokens:sum('completion_tokens')}}/>
        {failure.map(item=><p className="notice error" key={item.seq}>{label(str(item.payload.error))}</p>)}
        {(!events.length || current==='running'&&terminal)&&<p className="muted small">{terminal?'No completed trace for this attempt.':'Waiting for the agent to start.'}</p>}</>}
      {view==='Tool Calls' && (tools.length? <div className="record-list">{tools.filter(item=>item.kind!=='tool.started'||!tools.some(result=>
        result.kind==='tool.finished' && result.seq>item.seq && result.payload.execution_id===item.payload.execution_id && result.payload.tool===item.payload.tool)).map(item=>
        <details key={item.seq}><summary>{str(item.payload.tool)} · {str(item.payload.status)||label(item.kind.split('.')[1])}
          {item.payload.duration_ms!=null&&' · '+seconds(Number(item.payload.duration_ms))}</summary>
          <h3>Sanitized arguments</h3><Json value={item.payload.arguments||{}}/>
          {item.payload.result!=null&&<><h3>Structured result</h3><Json value={item.payload.result}/></>}
          {item.payload.error!=null&&<Load error={str(item.payload.error)}/>}</details>)}</div>:<Empty text="No tool calls recorded"/>)}
      {view==='Findings' && (Object.keys(output).length>0?<><p className="muted small">{agent.key==='verify'||agent.key==='report'?'Verified findings':'Candidate findings pending independent verification'}</p>
        {rows(output.facts).map((fact,i)=><div className="markdown agent-finding" key={str(fact.id)||i}><Markdown>{str(fact.description)}</Markdown>
          {fact.value!=null&&<Json value={fact.value}/>}</div>)}
        {['branches','missing','limitations','alternatives'].map(key=>Array.isArray(output[key])&&output[key].length>0&&
          <div key={key}><h3>{label(key)}</h3><ul className="text-values">{(output[key] as unknown[]).map((item,i)=><li key={i}>{label(str(item))}</li>)}</ul></div>)}</>:<Empty text="No structured findings recorded"/>)}
      {view==='Evidence' && (references.length?<div className="reference-list">{references.map(ref=><span key={str(ref.record_id)}><small>{label(str(ref.source_type))}</small>{str(ref.record_id)}</span>)}</div>:<Empty text="No evidence references recorded"/>)}
      {view==='Raw Output' && (Object.keys(output).length?<Json value={output}/>:<Empty text="No structured output recorded"/>)}
    </div>
  </details>
}

export function FraudInvestigation() {
  const {date}=usePreferences()
  const [q,setQ]=useState('')
  const [page,setPage]=useState(1)
  const [alertId,setAlertId]=useState('')
  const [caseId,setCaseId]=useState('')
  const [live,setLive]=useState<Record<number,EventEntry>>({})
  const [connect,setConnect]=useState(false)
  const [busy,setBusy]=useState(false)
  const [error,setError]=useState('')
  const [graph,setGraph]=useState(false)
  const search=useDebounced(q)
  const alerts=useData<Page>('/directory/alerts'+params({q:search,page,limit:12}))
  const previous=useData<Page>(alertId?'/investigations'+params({alert_id:alertId}):null)
  const alert=useData<Row>(alertId?`/alerts/${alertId}`:null)
  const state=useData<Investigation>(caseId?`/investigations/${caseId}`:null)
  const receive=useCallback((item:EventEntry)=>setLive(old=>({...old,[item.seq]:item})),[])
  const {reload}=state
  const {reload:reloadPrevious}=previous
  const settled=useCallback(()=>{setConnect(false);reload();reloadPrevious()},[reload,reloadPrevious])
  const events=[...new Map([...(state.data?.events||[]),...Object.values(live)].map(item=>[item.seq,item])).values()].sort((a,b)=>a.seq-b.seq)
  const executionEvents=(key:string)=>events.filter(item=>item.payload.agent===key)
  const completed=agents.filter(agent=>status(executionEvents(agent.key))==='completed').length
  const first=events.find(item=>item.kind==='workflow.running')
  const last=events.at(-1)
  const elapsed=first&&last?seconds(Date.parse(last.created_at)-Date.parse(first.created_at)):'—'
  const running=connect||liveStates.includes(state.data?.status||'')
  const cancelPending=state.data?.cancel_requested||events.findLast(item=>item.kind.startsWith('workflow.'))?.kind==='workflow.cancel_requested'
  function choose(item:Row){setAlertId(str(item.alert_id));setCaseId('');setLive({});setConnect(false);setError('')}
  async function control(action:'launch'|'recover'|'cancel'){
    setBusy(true);setError('')
    try {
      if(action==='launch'){
        const row=await api<{id:string;status:string}>('/investigations',{alert_id:alertId,new_run:true})
        setLive({});setCaseId(row.id);setConnect(true);reload()
      } else {
        await api(`/investigations/${caseId}/${action}`,{})
        setConnect(true);reload()
      }
    }catch(err){setError((err as Error).message)}finally{setBusy(false)}
  }
  return <><Heading title="Fraud Investigation" description="Follow the six-agent workflow from a monitoring alert to a human-reviewed report."
    action={<Link className="button secondary" to="/investigations">Previous investigations <ArrowRight size={15}/></Link>}/>
    <div className="fraud-selection">
      <Panel title="Select a banking alert"><label className="search-field"><Search size={16}/><input value={q} onChange={e=>{setQ(e.target.value);setPage(1)}} placeholder="Search alert, customer or category"/></label>
        <Load {...alerts} retry={alerts.reload}/>
        {alerts.data?.items.length===0 && <Empty text="No matching alerts"/>}
        <div className="fraud-alerts">{alerts.data?.items.map(item=><button key={str(item.alert_id)} type="button" disabled={running||busy}
          aria-pressed={alertId===item.alert_id} onClick={()=>choose(item)}><span><strong>{str(item.alert_type)} · {str(item.customer_id)}</strong>
          <small>{str(item.alert_id)}</small></span><Badge value={item.priority}/></button>)}</div><Pager data={alerts.data} change={setPage}/>
      </Panel>
      <Panel title="Alert context"><Load {...alert} retry={alert.reload}/>{!alertId&&<Empty text="Select an alert to inspect its scope"/>}
        {alert.data&&<><Detail data={record(alert.data.alert)} fields={['alert_id','alert_type','priority','customer_id','account_id','trigger_reason','observation_start','observation_end']}/>
          <details className="fraud-support"><summary>Customer and account information</summary><Detail data={record(record(alert.data.customer).customer)} fields={['customer_id','customer_type','occupation','wilaya']}/>
            <Detail data={record(record(alert.data.account).account||alert.data.account)} fields={['account_id','account_type','opening_date','status']}/></details>
          <details className="fraud-support"><summary>Supporting transactions · {rows(alert.data.supporting_transactions).length}</summary>
            <RecordList items={rows(alert.data.supporting_transactions)}/></details>
          <div className="heading-actions fraud-controls">
            <button className="button primary" disabled={busy||running||state.data?.status==='paused'} onClick={()=>void control('launch')}><Play size={16}/> Run all agents</button>
            {state.data&&['paused','failed','queued'].includes(state.data.status)&&<button className="button secondary" disabled={busy||running} onClick={()=>void control('recover')}><RotateCcw size={16}/> Resume investigation</button>}
            {running&&!cancelPending&&<button className="button secondary" disabled={busy} onClick={()=>void control('cancel')}><Square size={15}/> Cancel investigation</button>}
            {state.data?.report&&<Link to={`/reports/${caseId}`} className="button secondary">Open final report <ArrowRight size={15}/></Link>}
          </div>
        </>}
        {!!previous.data?.items.length && <details className="fraud-support"><summary>Previous investigations for this alert</summary>
          <div className="agent-metrics">{previous.data.items.map(item=><button type="button" className="button secondary"
            key={str(item.id)} disabled={running||busy} onClick={()=>{setLive({});setCaseId(str(item.id));setConnect(true);setError('')}}>
            {date(str(item.created_at),true)} <Badge value={item.status}/></button>)}</div></details>}
        <Load error={error||state.error} retry={reload}/>
      </Panel>
    </div>
    {caseId&&<>
      <CaseStream id={caseId} enabled={running} onComplete={settled} add={receive} onError={setError}/>
      <Panel title="Investigation execution" action={<Badge value={cancelPending&&running?'pause requested':state.data?.status||'queued'}/>}>
        <div className="agent-metrics">
          <span><CircleCheck size={18}/><strong>{completed} / {agents.length}</strong> agents completed</span>
          <span><Clock3 size={18}/><strong>{elapsed}</strong> elapsed</span>
          <span><Fingerprint size={18}/><strong>{state.data?.evidence.length ?? rows(record(events.findLast(item=>item.payload.agent==='verify'&&item.kind==='agent.finished')?.payload.output).facts).length}</strong> verified evidence</span>
        </div>
        <progress className="agent-progress" max={agents.length} value={completed} aria-label="Completed investigation agents"/>
        <div className="agent-flow" aria-label="Agent workflow"><span>Supervisor</span><ArrowRight size={14}/><span>Customer · Transaction · Compliance in parallel</span>
          <ArrowRight size={14}/><span>Evidence</span><ArrowRight size={14}/><span>Report</span><ArrowRight size={14}/><span>Human review</span></div>
        {cancelPending&&running&&<p className="muted small">In-flight operations can finish before the workflow pauses at its next checkpoint.</p>}
        {state.data?.status==='failed'&&<p className="notice error">The workflow stopped. Completed traces are preserved and the case can be resumed.</p>}
        {state.data?.status==='paused'&&<p className="notice">Paused at a workflow boundary. Resume to continue from the checkpoint.</p>}
      </Panel>
      <div className="fraud-live"><section className="agent-cards" aria-label="Agent execution cards">
        {agents.map(agent=><AgentCard key={agent.key} agent={agent} events={executionEvents(agent.key)} terminal={!running}/>)}
      </section><Panel title="Live execution timeline" className="fraud-timeline">
        <p className="small muted"><ListTree size={14}/> {last?date(last.created_at,true):'Waiting for workflow events'}</p>
        <AuditEvents items={events.slice(-35)}/>
      </Panel></div>
      <Panel title="Financial graph"><button className="button secondary" onClick={()=>setGraph(!graph)}>{graph?'Hide graph':'Explore graph'}</button>
        {graph&&<GraphExplorer alert={alertId} caseId={caseId}/>}</Panel>
      {state.data?.evidence.some(item=>item.fact.verification_arguments.claim_type==='regulatory_citation')&&
        <EvidenceList caseId={caseId} facts={state.data.evidence.map(item=>item.fact).filter(item=>item.verification_arguments.claim_type==='regulatory_citation')}/>}
      {state.data?.report&&<ReportWorkspace key={caseId} caseId={caseId} embedded onChange={reload}/>}
    </>}
  </>
}
