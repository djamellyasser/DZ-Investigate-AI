import { useEffect, useState, type FormEvent } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { api, label, params, type EventEntry, type Fact, type Revision } from './api'
import { useData } from './hooks'
import { Detail, Empty, Load, Panel } from './ui'

interface RelatedCase {
  id: string
  alert_id: string
  cutoff: string
  status: string
  shared: string[]
  customer_id?: string
  account_id?: string
  transaction_id?: string
}

export function RelatedCases({ id }: { id: string }) {
  const state = useData<RelatedCase[]>(`/investigations/${id}/related-cases`)
  return <Panel title="Related investigations">
    <Load {...state} retry={state.reload}/>
    {state.data && <p className="muted">Matches use alert data at the investigation cutoff. Case status reflects the current record.</p>}
    {state.data?.length === 0 && <Empty text="No accessible cases share an alert entity at this cutoff."/>}
    {state.data?.map(item => <article className="fact" key={item.id}>
      <h3><Link to={`/investigations/${item.id}`}>{item.alert_id}</Link></h3>
      <p>{label(item.status)} · {new Date(item.cutoff).toLocaleString()}</p>
      <ul>{item.shared.map(entity => <li key={entity}>Shared {entity} · {
        entity === 'customer' ? item.customer_id : entity === 'account' ? item.account_id : item.transaction_id
      }</li>)}</ul>
    </article>)}
  </Panel>
}

interface Assessment {
  seq: number
  created_at: string
  checks: {hypothesis: string; rationale: string; support: string[]; contradiction: string[]; missing: string}[]
}

export function HypothesisAssessments({ id, facts, inspect, assessmentSequence }: {
  id: string; facts: Fact[]; assessmentSequence?: number; inspect: (fact: Fact) => void
}) {
  const state = useData<Assessment[]>(`/investigations/${id}/hypotheses`)
  const { reload } = state
  useEffect(() => {
    if (assessmentSequence !== undefined) reload()
  }, [assessmentSequence, reload])
  return <Panel title="Hypothesis assessments">
    <Load {...state} retry={state.reload}/>
    {state.data?.length === 0 && <Empty text="No hypothesis assessments have been recorded."/>}
    {state.data?.map((assessment, index) => <details className="fact" key={assessment.seq} open={index === 0}>
      <summary>{new Date(assessment.created_at).toLocaleString()} · Assessment #{assessment.seq}</summary>
      {assessment.checks.map((check, position) => <article key={position}>
        <h3>{label(check.hypothesis)}</h3>
        <p>{check.rationale}</p>
        <p>Missing information · {check.missing}</p>
        {(['support', 'contradiction'] as const).map(kind => <div key={kind}>
          <strong>{kind === 'support' ? 'Supporting evidence' : 'Contradicting evidence'}</strong>
          {check[kind].length ? <ul>{check[kind].map(reference => {
            const fact = facts.find(item => item.id === reference)
            return <li key={reference}>{fact ? <button className="button secondary" onClick={() => inspect(fact)}>
              {fact.description}</button> : reference}</li>
          })}</ul> : <p>No references recorded.</p>}
        </div>)}
      </article>)}
    </details>)}
  </Panel>
}

interface Snapshot {
  cutoff: string
  events: EventEntry[]
  report_versions: Pick<Revision, 'version' | 'title' | 'created_at'>[]
  evidence: { fact: Fact }[]
}

export function ReplayControls({ id, cutoff }: { id: string; cutoff: string }) {
  const [selection, setSelection] = useState('')
  const [snapshotAt, setSnapshotAt] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const navigate = useNavigate()
  const snapshot = useData<Snapshot>(snapshotAt ? `/investigations/${id}/snapshot${params({cutoff: snapshotAt})}` : null)

  async function replay(event: FormEvent) {
    event.preventDefault()
    setError('')
    setBusy(true)
    try {
      const result = await api<{id: string}>(`/investigations/${id}/replay`, {
        cutoff: selection ? new Date(selection).toISOString() : cutoff,
      })
      navigate(`/investigations/${result.id}`)
    } catch (failure) {
      setError((failure as Error).message)
    } finally {
      setBusy(false)
    }
  }

  return <Panel title="Recorded history and replay">
    <form className="filters" onSubmit={replay}>
      <label>Cutoff in local time <input type="datetime-local" value={selection} onChange={event => setSelection(event.target.value)}/></label>
      <button type="button" className="button secondary" disabled={!selection}
        onClick={() => setSnapshotAt(new Date(selection).toISOString())}>View recorded snapshot</button>
      <button className="button secondary" disabled={busy}>{busy ? 'Queuing…' : 'Replay investigation'}</button>
    </form>
    <p className="muted">Replay creates a separate investigation. An empty cutoff uses the original investigation cutoff.</p>
    <Load {...snapshot} error={error || snapshot.error} retry={snapshot.reload}/>
    {snapshot.data && <><h3>Recorded through {new Date(snapshot.data.cutoff).toLocaleString()}</h3>
      <p>{snapshot.data.evidence.length} evidence records · {snapshot.data.report_versions.length} report versions</p>
      {snapshot.data.events.length ? snapshot.data.events.map(entry => <details key={entry.seq}>
        <summary>{new Date(entry.created_at).toLocaleString()} · {entry.kind}</summary><Detail data={entry.payload}/>
      </details>) : <Empty text="No recorded investigation events at the selected time."/>}
    </>}
  </Panel>
}
