import { Activity, Bot, Check, Database, Fingerprint, Shield } from 'lucide-react'
import { useState } from 'react'
import { useOutletContext } from 'react-router-dom'
import { api, record, str, type Row, type Session } from './api'
import { DashChart, Metric, type DashboardData } from './dashboard'
import { useData } from './hooks'
import { usePreferences } from './preferences'
import { Badge, Detail, Empty, Heading, Load, Panel, Table } from './ui'

export function Analytics() {
  const state = useData<{tools:Row[]; counts:Row; verification:{name:string;value:number}[];regulatory:Row;validation:Row}>('/analytics')
  const operations = useData<DashboardData>('/dashboard')
  const {number} = usePreferences()
  return <><Heading title="Analytics" description="Operational measurements from monitoring, tools and human review."/>
    <Load {...state} retry={state.reload}/>
    {state.data&&<>
      <div className="metrics"><Metric title="Investigations" value={number(Number(state.data.counts.investigations))} icon={Activity}/>
        <Metric title="Reviewed investigations" value={number(Number(state.data.counts.reviewed))} icon={Shield}/>
        <Metric title="Groq prompt tokens" value={number(Number(state.data.counts.prompt_tokens))} icon={Bot}/>
        <Metric title="Groq completion tokens" value={number(Number(state.data.counts.completion_tokens))} icon={Bot}/></div>
      <div className="dashboard-top"><Panel title="Monitoring by category">{operations.data&&<DashChart mode="bars" data={operations.data.rules}/>}</Panel>
        <Panel title="Evidence verification"><DashChart mode="pie" data={state.data.verification}/></Panel></div>
      <Panel title="Tool execution measurements" className="flush"><Table items={state.data.tools} columns={[
        {key:'name',title:'Tool'},{key:'value',title:'Calls'},{key:'avg_ms',title:'Mean duration (ms)'}]}/></Panel>
      <div className="dashboard-top"><Panel title="Regulatory retrieval"><Detail data={state.data.regulatory}/></Panel>
        <Panel title="Validation reports">{Object.keys(state.data.validation).length ? Object.entries(state.data.validation).map(([title,data])=><div key={title}><h3>{title}</h3><Detail data={record(data)}/></div>) : <Empty text="Validation artifacts unavailable"/>}</Panel></div>
    </>}
  </>
}

export function SettingsPage() {
  const {t,locale,setLocale,dark,setDark} = usePreferences()
  const user = useOutletContext<Session>()
  const state = useData<Row>('/settings')
  const [result,setResult] = useState('')
  const [error,setError] = useState('')
  const [busy,setBusy] = useState(false)
  async function test() {setBusy(true);setResult('');setError('');try{await api('/settings/groq',{});setResult('operational')}catch(err){setError((err as Error).message)}finally{setBusy(false)}}
  return <><Heading title="Settings" description="Manage your workspace preferences and inspect service availability."/>
    <div className="settings-grid">
      <Panel title="Profile"><div className="settings-card-intro"><Shield size={22}/><h3>{user.name}</h3></div><Detail data={{ username:user.username, role:user.role }}/></Panel>
      <Panel title="Appearance"><div className="toggle-row"><span>{t('Appearance')}</span><div><button aria-pressed={!dark} className="button secondary" onClick={()=>setDark(false)}>{t('Light')}</button><button aria-pressed={dark} className="button secondary" onClick={()=>setDark(true)}>{t('Dark')}</button></div></div>
        <div className="toggle-row"><span>{t('Language')}</span><div><button aria-pressed={locale==='en'} className="button secondary" onClick={()=>setLocale('en')}>English</button><button aria-pressed={locale==='fr'} className="button secondary" onClick={()=>setLocale('fr')}>Français</button></div></div></Panel>
    </div><Load {...state} retry={state.reload}/>
    {state.data&&<div className="settings-grid">
      <Panel title="Groq and model configuration" action={<Bot size={20}/>}><Detail data={record(state.data.llm)}/>
        {user.role==='admin'&&<button className="button secondary" disabled={busy||!record(state.data.llm).configured} onClick={test}>{busy?'Testing…':'Test Groq connectivity'}</button>}
        {result&&<div className="notice"><Check size={16}/><Badge value={result}/></div>}<Load error={error}/>
      </Panel>
      <Panel title="Investigation execution limits" action={<Fingerprint size={20}/>}><Detail data={record(state.data.limits)}/></Panel>
      <Panel title="Database and regulatory corpus" action={<Database size={20}/>}><Badge value={state.data.database}/><Detail data={record(state.data.corpus)}/><Detail data={{ retrieval:str(state.data.retrieval), embedding_model:str(state.data.embedding_model), version:str(state.data.version) }}/></Panel>
    </div>}
  </>
}
