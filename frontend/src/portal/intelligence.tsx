import cytoscape, { type ElementsDefinition } from 'cytoscape'
import { ArrowUpRight, BookOpen, GitFork, Search, ZoomIn, ZoomOut } from 'lucide-react'
import { useEffect, useRef, useState, type FormEvent } from 'react'
import { useSearchParams } from 'react-router-dom'
import { api, params, record, rows, str, url, type Row, type ToolResult } from './api'
import type { DashboardData } from './dashboard'
import { useData } from './hooks'
import { usePreferences } from './preferences'
import { Badge, Detail, Drawer, Empty, Heading, Load, Panel } from './ui'

interface GraphData { cytoscape: ElementsDefinition; analytics: Row; metadata: Row }

export function GraphExplorer({ alert, caseId }: { alert: string; caseId?: string }) {
  const container = useRef<HTMLDivElement>(null)
  const instance = useRef<cytoscape.Core | null>(null)
  const [depth, setDepth] = useState(1)
  const [layout, setLayout] = useState('breadthfirst')
  const [dates, setDates] = useState({ start: '', end: '' })
  const [draftDates, setDraftDates] = useState(dates)
  const [selection, setSelection] = useState<Row>()
  const { money, t, dark } = usePreferences()
  const state = useData<ToolResult<GraphData>>(alert ? `/graph/${encodeURIComponent(alert)}${params({case_id: caseId, depth, ...dates})}` : null)
  const elements = state.data?.data?.cytoscape
  useEffect(() => {
    if (!container.current || !elements) return
    const cy = cytoscape({
      container: container.current, elements, wheelSensitivity: 0.25, minZoom: 0.2, maxZoom: 3,
      layout: { name: layout, padding: 35, animate: false, ...(layout === 'breadthfirst' ? {directed: true, spacingFactor: 1.2} : {}) } as cytoscape.LayoutOptions,
      style: [
        { selector: 'node', style: { 'background-color': '#957681', label: 'data(account_id)', width: 22, height: 22,
          color: dark ? '#f2e8ed' : '#384152', 'font-size': 9, 'text-margin-y': 6, 'text-valign': 'bottom', 'overlay-opacity': 0 } },
        { selector: 'node[?authorized]', style: { 'background-color': '#8B1538', width: 33, height: 33, 'border-color': '#D48BA4', 'border-width': 3 } },
        { selector: 'edge', style: { width: 1.6, 'line-color': '#aa8795', 'target-arrow-color': '#aa8795', 'target-arrow-shape': 'triangle',
          'curve-style': 'bezier', opacity: 0.8, 'overlay-opacity': 0 }},
        { selector: ':selected', style: {'background-color': '#C41E3A', 'line-color': '#C41E3A', 'target-arrow-color': '#C41E3A', opacity: 1 }},
      ],
    })
    instance.current = cy
    cy.on('tap', 'node, edge', event => setSelection(event.target.data() as Row))
    cy.on('tap', event => { if (event.target === cy) setSelection(undefined) })
    const observer = new ResizeObserver(() => cy.resize())
    observer.observe(container.current)
    return () => { observer.disconnect(); cy.destroy(); instance.current = null }
  }, [elements, layout, dark])
  const zoom = (scale: number) => { const cy = instance.current; if (cy) cy.zoom({level:cy.zoom()*scale,renderedPosition:{x:cy.width()/2,y:cy.height()/2}}) }
  return <Panel className="graph-panel" title="Financial relationships">
    <form className="filters compact" onSubmit={e => {e.preventDefault(); setSelection(undefined); setDates(draftDates)}}>
      <label>Depth<select value={depth} onChange={e=>{setSelection(undefined);setDepth(Number(e.target.value))}}><option value={1}>1 hop</option><option value={2}>2 hops</option></select></label>
      <label>Layout<select value={layout} onChange={e=>setLayout(e.target.value)}><option value="breadthfirst">Directed</option><option value="cose">Force-directed</option><option value="circle">Circle</option><option value="grid">Grid</option></select></label>
      <label>{t('From')}<input type="date" value={draftDates.start} onChange={e=>setDraftDates({...draftDates,start:e.target.value})}/></label>
      <label>End (exclusive)<input type="date" value={draftDates.end} onChange={e=>setDraftDates({...draftDates,end:e.target.value})}/></label>
      <button className="button secondary">{t('Apply')}</button>
    </form>
    <Load error={state.error || state.data?.error?.message} loading={state.loading} retry={state.reload}/>
    {elements && <div className="graph-area"><div className="graph-canvas" ref={container} aria-label="Interactive directed financial graph"/>
      <div className="graph-controls"><button className="icon-button" onClick={()=>zoom(1.3)} aria-label="Zoom in"><ZoomIn size={18}/></button><button className="icon-button" onClick={()=>zoom(0.77)} aria-label="Zoom out"><ZoomOut size={18}/></button><button className="button secondary" onClick={()=>instance.current?.fit(undefined,32)}>Fit</button></div>
      <div className="graph-legend"><span><i/> Authorized account</span><span><i/> Boundary reference</span></div>
    </div>}
    {state.data?.data && <div className="graph-caption"><span>{str(state.data.data.analytics.completed_transactions)} completed movements</span><span>{str(state.data.data.analytics.repeated_directed_relationships)} repeated relationships</span>
      {state.data.status === 'partial' && <Badge value="partial"/>}</div>}
    {selection && <div className="graph-selection"><h3>{str(selection.transaction_id || selection.account_id || 'Untracked movement')}</h3>
      {typeof selection.amount_centimes === 'number' && <strong>{money(selection.amount_centimes)}</strong>}
      <Detail data={selection} fields={['source','target','timestamp','sender_account_id','receiver_account_id','authorized','external_side']}/>
      {selection.account_id && <Detail data={record(record(state.data?.data?.analytics.node_metrics)[str(selection.id)])}/>}
    </div>}
    {state.data?.limitations.map(text => <p className="muted small" key={text}>{text}</p>)}
    {elements && !elements.edges?.length && <Empty text="No completed transactions for this graph window"/>}
  </Panel>
}

export function FinancialGraph() {
  const [search, setSearch] = useSearchParams()
  const [manual, setManual] = useState(search.get('alert') ?? '')
  const choices = useData<DashboardData>('/dashboard')
  const selected = search.get('alert') || str(choices.data?.demo[0]?.alert_id)
  return <><Heading title="Financial Graph" description="Explore directed transactions in the historical scope of a monitoring alert."/>
    <Load error={choices.error} loading={choices.loading}/>
    <Panel title="Alert scope"><form className="filters compact" onSubmit={e=>{e.preventDefault();setSearch({alert:manual})}}>
      <label>Demonstration<select aria-label="Demonstration alert" value={choices.data?.demo.some(row => row.alert_id === selected) ? selected : ''} onChange={e=>{setSearch({alert:e.target.value});setManual(e.target.value)}}>
        <option value="">Choose an alert</option>{choices.data?.demo.map(row=><option value={str(row.alert_id)} key={str(row.alert_id)}>{str(row.alert_type)}</option>)}</select></label>
      <label>Alert ID<input value={manual} onChange={e=>setManual(e.target.value)} placeholder={selected}/></label>
      <button className="button secondary" disabled={!manual.trim()}><GitFork size={16}/> Load graph</button>
    </form></Panel>
    {selected && <GraphExplorer key={selected} alert={selected}/>}</>
}

export function Regulations({ caseId, cutoff }: { caseId?: string; cutoff?: string }) {
  const { t } = usePreferences()
  const [q, setQuery] = useState('')
  const [lang, setLang] = useState('')
  const [day, setDay] = useState('')
  const [results, setResults] = useState<{ items: Row[]; notes: string[]; day?: string }>()
  const [viewer, setViewer] = useState<{ identifier: string; day?: string }>()
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  async function submit(event: FormEvent) {
    event.preventDefault()
    setError('');setBusy(true);setResults(undefined)
    try {
      if (caseId) {
        const result = await api<ToolResult>(`/investigations/${caseId}/regulations`, {query:q, language:lang || null, top_k:8})
        if (result.error) throw Error(result.error.message)
        const items: Row[] = rows(result.data?.passages).map(item => ({...record(item.retrieval_metadata), ...item, text:item.passage}))
        setResults({items, notes:result.limitations, day:str(items[0]?.as_of) || cutoff?.slice(0,10)})
      } else {
        const result = await api<{items:Row[];limitations:string[];as_of:string}>(`/regulations${params({q,language:lang,as_of:day})}`)
        setResults({items:result.items, notes:result.limitations, day:result.as_of})
      }
    } catch (err) { setError((err as Error).message) } finally {setBusy(false)}
  }
  return <>{!caseId && <Heading title="Regulatory Intelligence" description="Search official regulatory passages in French and Arabic."/>}
    <Panel title={caseId ? 'Regulations' : 'Search regulations'}><form className="filters compact" onSubmit={submit}>
      <label className="grow">Passage or article<input dir="auto" value={q} required minLength={2} maxLength={500} onChange={e=>setQuery(e.target.value)} placeholder="Vigilance clientèle · المادة …"/></label>
      <label>{t('Language')}<select value={lang} onChange={e=>setLang(e.target.value)}><option value="">All</option><option value="fr">Français</option><option value="ar">العربية</option><option value="en">English</option></select></label>
      {!caseId && <label>Historical date<input type="date" value={day} onChange={e=>setDay(e.target.value)}/></label>}
      <button className="button primary" disabled={busy}><Search size={17}/>{t('Search')}</button>
    </form><Load error={error} loading={busy}/>{results?.notes.map(note => <p className="muted small" key={note}>{note}</p>)}</Panel>
    {results && (!results.items.length ? <Panel><Empty text="No eligible regulatory passages matched this query"/></Panel> :
      results.items.map(row => <Panel key={str(row.chunk_id)} className="citation">
        <div className="citation-head"><BookOpen size={22}/><div><h2>{str(row.document_title)}</h2><small>Article {str(row.article_number) || '—'} · PDF {str(row.page_reference || row.pdf_pages)} · {str(row.publication_date)}</small></div><Badge value={row.applicability_status}/></div>
        <p dir="auto" className="passage">{str(row.text)}</p>
        <div className="citation-links"><a href={str(row.source_url)} target="_blank" rel="noreferrer" className="button secondary">{t('Official source')}<ArrowUpRight size={15}/></a>
          <button className="button secondary" onClick={()=>setViewer({identifier:str(row.chunk_id),day:results.day})}>{t('View PDF')}</button>
          <span className="muted small">{str(row.retrieval_method)} · {str(row.applicability_scope)}</span></div>
      </Panel>))}
    {viewer && <Drawer title="Official regulatory document" close={()=>setViewer(undefined)}><iframe className="pdf-frame" title="Official regulatory PDF" src={url(`/regulations/${viewer.identifier}/pdf`+params({as_of:viewer.day}))}/></Drawer>}
  </>
}
