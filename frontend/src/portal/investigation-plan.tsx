import { useEffect, useState } from 'react'
import { api, label, type EventEntry } from './api'
import { useData } from './hooks'
import { Badge, Empty, Load, Panel } from './ui'

interface Check {
  check_id: string
  description: string
  status: string
  result_reference: number | null
  completion_reason: string | null
  source_references: { source_type: string; record_id: string }[]
}

interface PlanState {
  investigation_type: string
  investigation_status: string
  percentage: number | null
  completed: number
  total: number
  branches: string[]
  checks: Check[]
  plan_history: EventEntry[]
  stop_reason: string | null
  missing_information: string[]
  human_review_completed: boolean
}

const manualChecks = new Set(['get_alert', 'get_customer_profile', 'get_kyc_documents',
  'get_customer_complaints', 'get_transactions', 'calculate_statistics'])

export function InvestigationPlan({ id, eventSequence, onChange }: {
  id: string; eventSequence?: number; onChange: () => void
}) {
  const path = `/investigations/${id}`
  const state = useData<PlanState>(path + '/plan')
  const { reload } = state
  const [pending, setPending] = useState('')
  const [error, setError] = useState('')
  useEffect(() => {
    if (eventSequence !== undefined) reload()
  }, [eventSequence, reload])
  const plan = state.data
  const active = ['queued', 'running'].includes(plan?.investigation_status || '')

  async function action(endpoint: string) {
    setPending(endpoint)
    setError('')
    try {
      await api(path + endpoint, {})
      reload()
      onChange()
    } catch (failure) {
      setError((failure as Error).message)
    } finally {
      setPending('')
    }
  }

  return <Panel title="Adaptive investigation">
    <Load {...state} error={state.error || error} retry={reload}/>
    {plan && <>
      <p><strong>{plan.investigation_type}</strong> · {plan.branches.map(label).join(', ')}</p>
      <p>{plan.percentage === null ? 'No applicable checks' :
        `Completeness ${plan.percentage}% · ${plan.completed} of ${plan.total} required checks`}</p>
      {plan.total > 0 && <progress aria-label="Required check completeness" max={plan.total} value={plan.completed}/>}
      <p>Human review · {plan.human_review_completed ? 'Completed' : 'Pending'}</p>
      {plan.stop_reason && <p>Stop reason · {label(plan.stop_reason)}</p>}
      {active && <button className="button secondary" disabled={!!pending} onClick={() => void action('/cancel')}>Cancel investigation</button>}
      <h3>Required checks</h3>
      {plan.checks.map(check => <details key={check.check_id} className="fact">
        <summary>{check.description} <Badge value={check.status.toLowerCase()}/></summary>
        {check.result_reference && <p>Audit event #{check.result_reference} · {label(check.completion_reason || check.status)}</p>}
        {check.source_references.map((ref, index) => <div key={`${ref.record_id}-${index}`}>
          {label(ref.source_type)} · {ref.record_id}</div>)}
        {!active && plan.investigation_status !== 'reviewed' && check.status !== 'COMPLETED' && manualChecks.has(check.check_id) &&
          <button className="button secondary" disabled={!!pending}
            onClick={() => void action(`/checks/${check.check_id}/execute`)}>Run missing check</button>}
      </details>)}
      <h3>Plan updates</h3>
      {plan.plan_history.length ? <ul>{plan.plan_history.map(entry => <li key={entry.seq}>
        {String(entry.payload.reason)} · {Array.isArray(entry.payload.branches) && entry.payload.branches.map(String).map(label).join(', ')}
      </li>)}</ul> : <Empty text="Execution plan history is empty"/>}
      {plan.missing_information.length > 0 && <><h3>Missing information</h3>
        <ul>{plan.missing_information.map(gap => <li key={gap}>{label(gap)}</li>)}</ul></>}
    </>}
  </Panel>
}
