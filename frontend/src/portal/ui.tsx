import { AlertCircle, ArrowLeft, ArrowRight, ChevronRight, FolderOpen, X } from 'lucide-react'
import type { ReactNode } from 'react'
import { Link } from 'react-router-dom'
import { label, str, type Data, type Page, type Row } from './api'
import { usePreferences } from './preferences'

export function Heading({ title, description, action, parent }: { title: string; description?: string; action?: ReactNode; parent?: string }) {
  const { t } = usePreferences()
  return <div className="page-heading"><div>
    <div className="breadcrumb"><Link to="/dashboard">{t('Overview')}</Link><ChevronRight size={13}/>{parent && <>{t(parent)}<ChevronRight size={13}/></>}{t(title)}</div>
    <h1>{t(title)}</h1>{description && <p>{t(description)}</p>}
  </div>{action}</div>
}
export function Panel({ title, children, action, className = '' }: { title?: string; children: ReactNode; action?: ReactNode; className?: string }) {
  const { t } = usePreferences()
  return <section className={`panel ${className}`}>{title && <div className="panel-head"><h2>{t(title)}</h2>{action}</div>}{children}</section>
}
export function Badge({ value }: { value: unknown }) {
  const text = str(value)
  const tone = /^(high|critical|failed|contradicted|rejected)$/i.test(text) ? 'red' :
    /^(medium|running|awaiting_review|partial|pending_verification|changes_requested)$/i.test(text) ? 'amber' :
    /^(verified|reviewed|success|completed|operational)$/i.test(text) ? 'green' : 'neutral'
  return <span className={`badge ${tone}`}><i/>{label(text) || '—'}</span>
}
export function Load({ error, loading, retry }: { error?: string; loading?: boolean; retry?: () => void }) {
  const { t } = usePreferences()
  if (error) return <div className="notice error" role="alert"><AlertCircle size={18}/><span>{error}</span>{retry && <button className="button secondary" onClick={retry}>{t('Retry')}</button>}</div>
  return loading ? <div className="skeletons" aria-label={t('Loading')} aria-busy="true"><i/><i/><i/></div> : null
}
export function Empty({ text = 'No records found' }: { text?: string }) {
  const { t } = usePreferences()
  return <div className="empty"><FolderOpen size={24}/><p>{t(text)}</p></div>
}
export function Pager({ data, change }: { data?: Page; change: (page: number) => void }) {
  const { t, number } = usePreferences()
  if (!data || !data.total) return null
  const first = (data.page-1)*data.limit+1
  return <div className="pager"><span>{number(first)}–{number(Math.min(data.total, first+data.limit-1))} / {number(data.total)}</span><div>
    <button className="button secondary" disabled={data.page === 1} onClick={() => change(data.page - 1)}><ArrowLeft size={15}/>{t('Previous')}</button>
    <button className="button secondary" disabled={first + data.limit > data.total} onClick={() => change(data.page + 1)}>{t('Next')}<ArrowRight size={15}/></button>
  </div></div>
}
export interface Column { key: string; title: string; render?: (row: Row) => ReactNode }
export function Table({ items, columns, onSelect }: { items: Row[]; columns: Column[]; onSelect?: (row: Row) => void }) {
  const { t } = usePreferences()
  if (!items.length) return <Empty/>
  return <div className="table-scroll"><table><thead><tr>{columns.map(c => <th key={c.key}>{t(c.title)}</th>)}{onSelect && <th aria-label="Details"/>}</tr></thead>
    <tbody>{items.map((row, index) => <tr key={str(row[columns[0].key]) + ':' + index} onClick={() => onSelect?.(row)} className={onSelect ? 'interactive' : ''}>
      {columns.map(c => <td key={c.key}>{c.render?.(row) ?? (str(row[c.key]) || '—')}</td>)}
      {onSelect && <td><button className="icon-button" aria-label={`Open ${str(row[columns[0].key])}`} onClick={event => { event.stopPropagation(); onSelect(row) }}><ChevronRight size={17}/></button></td>}
    </tr>)}</tbody>
  </table></div>
}
export function Detail({ data, fields }: { data: Row; fields?: string[] }) {
  const { money, t, date } = usePreferences()
  return <dl className="details">{(fields ?? Object.keys(data)).filter(key => data[key] != null).map(key => <div key={key}>
    <dt>{t(label(key))}</dt><dd>{key.endsWith('_centimes') && typeof data[key] === 'number' ? money(data[key]) :
      typeof data[key] === 'string' && /^\d{4}-\d{2}-\d{2}(?:T\d{2}:\d{2}.*)?$/.test(str(data[key])) ? date(str(data[key]), str(data[key]).includes('T')) :
      typeof data[key] === 'object' ? <details><summary>View details</summary><pre>{JSON.stringify(data[key], null, 2)}</pre></details> : str(data[key])}</dd>
  </div>)}</dl>
}
export function RecordList({ items }: { items: Row[] }) {
  if (!items.length) return <Empty/>
  return <div className="record-list">{items.map((item, index) => <details key={index}><summary>
    {str(item.document_title || item.rule_id || item.transaction_id || item.financial_profile_id ||
      item.account_id || item.kyc_id || item.complaint_id || item.alert_id) || `Record ${index+1}`}
  </summary><Detail data={item}/></details>)}</div>
}
export function Drawer({ title, close, children }: { title: string; close: () => void; children: ReactNode }) {
  const { t } = usePreferences()
  return <div className="scrim" onClick={close}><section className="drawer" role="dialog" aria-modal="true" aria-label={title}
    onClick={event => event.stopPropagation()} onKeyDown={event => { if (event.key === 'Escape') close() }}>
    <header><h2>{t(title)}</h2><button autoFocus className="icon-button" aria-label={t('Close')} onClick={close}><X size={20}/></button></header>
    <div className="drawer-content">{children}</div></section></div>
}
export function TextValues({ values }: { values: Data[] }) {
  return values.length ? <ul className="text-values">{values.map((value, i) => <li key={i}>{label(str(value))}</li>)}</ul> : <Empty/>
}
