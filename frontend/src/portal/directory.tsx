import { ArrowRight, Download, Play, Search, X } from 'lucide-react'
import { useState } from 'react'
import { Link, useNavigate, useOutletContext, useSearchParams } from 'react-router-dom'
import { api, params, record, rows, str, url, type Page, type Row, type Session } from './api'
import { useData, useDebounced } from './hooks'
import { usePreferences } from './preferences'
import { Badge, Detail, Drawer, Heading, Load, Pager, Panel, RecordList, Table, type Column } from './ui'

type Kind = 'alerts' | 'customers' | 'transactions' | 'documents'
const titles = { alerts: 'Alerts', customers: 'Customers', transactions: 'Transactions', documents: 'Document Center' }
const statusOptions = {
  alerts: ['OPEN', 'UNDER_REVIEW', 'CLOSED'], transactions: ['completed', 'rejected', 'failed'],
  documents: ['available', 'missing', 'expired', 'pending_verification', 'verified', 'inconsistent'],
}
const baseFilters: Record<string, string> = { status: '', priority: '', category: '', start: '', end: '', sender: '', receiver: '', minimum: '', maximum: '', customer: '' }
function idField(kind: Kind) { return ({ alerts: 'alert_id', customers: 'customer_id', transactions: 'transaction_id', documents: 'document_id' })[kind] }

export function LaunchButton({ id }: { id: string }) {
  const navigate = useNavigate()
  const { t } = usePreferences()
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  async function launch() {
    setBusy(true); setError('')
    try { const result = await api<{ id: string }>('/investigations', { alert_id: id }); navigate(`/investigations/${result.id}`) }
    catch (err) { setError((err as Error).message) } finally { setBusy(false) }
  }
  return <><button className="button primary" onClick={launch} disabled={busy}><Play size={16}/>{busy ? 'Opening…' : t('Start investigation')}</button><Load error={error}/></>
}

export function Directory({ kind }: { kind: Kind }) {
  const { t, money, date } = usePreferences()
  const user = useOutletContext<Session>()
  const [search, setSearch] = useSearchParams()
  const [filters, setFilters] = useState(baseFilters)
  const [page, setPage] = useState(1)
  const [transaction, setTransaction] = useState<Row>()
  const q = useDebounced(search.get('q') ?? '')
  const selected = search.get('selected')
  const criteria = { ...filters, q, page, minimum: filters.minimum ? Math.round(Number(filters.minimum)*100) : undefined,
    maximum: filters.maximum ? Math.round(Number(filters.maximum)*100) : undefined }
  const input = params(criteria)
  const listing = useData<Page>(`/directory/${kind}${input}`)
  const [advanced, setAdvanced] = useState(false)
  function change(key: string, value: string) { setPage(1); setFilters(old => ({ ...old, [key]: value })) }
  function select(row?: Row) {
    if (kind === 'transactions') { setTransaction(row); return }
    const next = new URLSearchParams(search)
    if (row) next.set('selected', str(row[idField(kind)])); else next.delete('selected')
    setSearch(next)
  }
  const badge = (key: string, title: string) => ({ key, title, render: (row: Row) => <Badge value={row[key]}/> })
  const timestamp = (key: string, title: string) => ({ key, title, render: (row: Row) => date(str(row[key]), key === 'timestamp') })
  const columns: Record<Kind, Column[]> = {
    alerts: [{key:'alert_id',title:'Alert',render:row => <strong className="mono">{str(row.alert_id)}</strong>},
      {key:'alert_type',title:'Category'}, badge('priority','Priority'), badge('status','Status'), {key:'customer_id',title:'Customer'}, timestamp('created_at','Created')],
    customers: [{key:'customer_id',title:'Customer ID'}, {key:'first_name',title:'Name',render:r => <strong>{str(r.first_name)} {str(r.last_name)}</strong>},
      {key:'wilaya',title:'Wilaya'}, {key:'occupation',title:'Occupation'}, {key:'monthly_income_centimes',title:'Declared income',render:r => money(Number(r.monthly_income_centimes))}],
    transactions: [{key:'transaction_id',title:'Transaction ID'}, timestamp('timestamp','Date'), {key:'sender_account_id',title:'Sender'},
      {key:'receiver_account_id',title:'Receiver'}, {key:'payment_channel',title:'Channel'}, {key:'amount_centimes',title:'Amount',render:r => <strong>{money(Number(r.amount_centimes))}</strong>},
      badge('transaction_status','Status')],
    documents: [{key:'document_id',title:'Document ID'}, {key:'document_title',title:'Title'}, {key:'document_type',title:'Category'}, {key:'customer_id',title:'Customer'},
      badge('document_status','Status'), badge('verification_status','KYC verification'), timestamp('expiration_date','Expiration')],
  }
  function setQuery(value: string) { const next = new URLSearchParams(search); if (value) next.set('q', value); else next.delete('q'); setSearch(next, { replace: true }); setPage(1) }
  return <>
    <Heading title={titles[kind]} description={kind === 'alerts' ? 'Review monitoring signals and launch scoped investigations.' : 'Operational records from the Algerian synthetic banking release.'}
      action={kind === 'transactions' && user.role === 'admin' && <a href={url('/transactions/export' + input)} className="button secondary"><Download size={16}/> Export CSV</a>}/>
    <Panel className="flush">
      <div className="filters"><label className="search-field"><Search size={17}/><input placeholder={t('Search') + '…'} aria-label={t('Search')} value={search.get('q') ?? ''} onChange={e => setQuery(e.target.value)}/></label>
        {kind !== 'customers' && <select aria-label={t('Status')} value={filters.status} onChange={e => change('status',e.target.value)}><option value="">{t('Status')}</option>{statusOptions[kind].map(v => <option key={v}>{v}</option>)}</select>}
        {kind === 'alerts' && <><select aria-label={t('Priority')} value={filters.priority} onChange={e=>change('priority',e.target.value)}><option value="">{t('Priority')}</option>{['HIGH','MEDIUM','LOW','CRITICAL'].map(v=><option key={v}>{v}</option>)}</select>
          <select aria-label={t('Category')} value={filters.category} onChange={e=>change('category',e.target.value)}><option value="">{t('Category')}</option>{Array.from({length:10},(_,i)=>`R${String(i+1).padStart(2,'0')}`).map(v => <option key={v}>{v}</option>)}</select></>}
        <button className="button secondary" onClick={() => setAdvanced(!advanced)} aria-expanded={advanced}>Filters</button>
        <button className="icon-button" aria-label={t('Clear filters')} onClick={() => { setFilters(baseFilters); setQuery('') }}><X size={17}/></button></div>
      {advanced && <div className="filters advanced">
        {(kind === 'alerts' || kind === 'transactions') && <>{(['start','end'] as const).map((key,i) => <label key={key}>{t(i ? 'Through' : 'From')}<input type="date" value={filters[key]} onChange={e=>change(key,e.target.value)}/></label>)}</>}
        {kind === 'transactions' && <>{[['category','Payment channel'],['sender','Sender account'],['receiver','Receiver account'],['minimum','Minimum DZD'],['maximum','Maximum DZD']].map(([key,name]) => <label key={key}>{name}<input type={key === 'minimum'||key === 'maximum' ? 'number' : 'text'} min="0" step="0.01" value={filters[key]} onChange={e=>change(key,e.target.value)}/></label>)}</>}
        {kind === 'documents' && <>{[['category','Document type'],['customer','Customer ID']].map(([key,name])=><label key={key}>{name}<input value={filters[key]} onChange={e=>change(key,e.target.value)}/></label>)}</>}
        {kind === 'customers' && <label>Customer type<input value={filters.category} onChange={e=>change('category',e.target.value)}/></label>}
      </div>}
      <Load {...listing} retry={listing.reload}/>
      {listing.data && <><Table items={listing.data.items} columns={columns[kind]} onSelect={select}/><Pager data={listing.data} change={setPage}/></>}
    </Panel>
    {selected && kind !== 'transactions' && <Drawer title={kind === 'alerts' ? 'Alert details' : kind === 'customers' ? 'Customer profile' : 'Document details'} close={() => select()}>
      <DirectoryDetail kind={kind} identifier={selected}/>
    </Drawer>}
    {transaction && <Drawer title="Transaction details" close={() => setTransaction(undefined)}><Detail data={transaction}/></Drawer>}
  </>
}

function DirectoryDetail({ kind, identifier }: { kind: Exclude<Kind, 'transactions'>; identifier: string }) {
  const { t, money } = usePreferences()
  const state = useData<Row>(`/${kind}/${encodeURIComponent(identifier)}`)
  const [pdf, setPDF] = useState(false)
  return <><Load {...state} retry={state.reload}/>{state.data && (kind === 'alerts' ? <>
    <div className="detail-title"><h3 className="mono">{identifier}</h3><Badge value={record(state.data.alert).priority}/></div>
    <LaunchButton id={identifier}/><Detail data={record(state.data.alert)} fields={['alert_type','status','trigger_reason','customer_id','account_id','observation_start','observation_end','monitoring_timestamp']}/>
    <h3>Triggered monitoring rules</h3><RecordList items={rows(state.data.rule_hits)}/>
    <h3>{t('Customer')}</h3><Detail data={record(record(state.data.customer).customer)} fields={['first_name','last_name','occupation','wilaya','customer_type']}/>
    <h3>Account</h3><Detail data={record(record(state.data.account).account)}/>
    <h3>Supporting transactions</h3><RecordList items={rows(state.data.supporting_transactions)}/>
  </> : kind === 'customers' ? <>
    <Detail data={record(state.data.customer)}/>
    <h3>Monthly external flows</h3><Table items={rows(state.data.monthly_flows)} columns={[
      {key:'month',title:'Month'}, {key:'inflow_centimes',title:'Inflow',render:row=>money(Number(row.inflow_centimes))},
      {key:'outflow_centimes',title:'Outflow',render:row=>money(Number(row.outflow_centimes))},
    ]}/>
    {['accounts','kyc','profiles','documents','complaints','alerts'].map(key => <section key={key}><h3>{t(key === 'profiles' ? 'Financial profiles' : key === 'kyc' ? 'KYC history' : key.charAt(0).toUpperCase()+ key.slice(1))}</h3>
      {key === 'alerts' ? rows(state.data?.alerts).map(row => <Link className="text-link list-link" key={str(row.alert_id)} to={`/alerts?selected=${row.alert_id}`}>{str(row.alert_id)}<ArrowRight size={14}/></Link>) : <RecordList items={rows(state.data?.[key])}/>}</section>)}
  </> : <>
    <Detail data={state.data} fields={['document_id','document_title','document_type','customer_id','verification_status','document_status','issue_date','submission_date','expiration_date','verification_date','content_hash']}/>
    {state.data.document_reference && <button className="button secondary" onClick={() => setPDF(!pdf)}>{t('View PDF')}</button>}
    {pdf && <iframe title="Supporting synthetic document" className="pdf-frame" src={url(`/documents/${encodeURIComponent(identifier)}/pdf`)}/>}
    {state.data.extracted_text && <><h3>Extracted text</h3><pre className="passage">{str(state.data.extracted_text)}</pre></>}
  </>)}</>
}
