import { Activity, ArrowRight, Bell, Check, CircleDollarSign, FolderOpen, Radar } from 'lucide-react'
import { Area, AreaChart, Bar, BarChart, CartesianGrid, Cell, Pie, PieChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { Link } from 'react-router-dom'
import { label, str, type EventEntry, type Row } from './api'
import { useData } from './hooks'
import { usePreferences } from './preferences'
import { Badge, Empty, Heading, Load, Panel, Table } from './ui'

type Point = { name: string; value: number }
export interface DashboardData {
  priorities: Point[]; rules: Point[]; channels: Point[]; months: Point[]; status: Point[]
  volume: { attempts: number; completed: number; cents: number }
  recent_alerts: Row[]; recent_cases: Row[]; demo: Row[]; activity: EventEntry[]
}
const chartColors = ['#8B1538', '#B84769', '#D07D98', '#E4ACC0', '#64748B', '#94A3B8']
export function Metric({ title, value, icon: Icon, detail }: { title: string; value: string; icon: typeof Bell; detail?: string }) {
  const { t } = usePreferences()
  return <div className="metric"><div><span>{t(title)}</span><span className="metric-icon"><Icon size={18}/></span></div><strong>{value}</strong>{detail && <small>{detail}</small>}</div>
}
export function ActivityEvents({ events }: { events: EventEntry[] }) {
  const { date } = usePreferences()
  return events.length ? <ol className="activity-list">{events.map(item => <li key={item.seq}>
    <div className="activity-icon"><Activity size={15}/></div><div><strong>{label(item.kind.replaceAll('.', ' · '))}</strong>
    <small>{date(item.created_at, true)} {item.payload.agent || item.payload.tool ? ' · ' + str(item.payload.agent ?? item.payload.tool) : ''}</small></div>
    {item.payload.status && <Badge value={item.payload.status}/>}</li>)}</ol> : <Empty text="No investigation activity yet"/>
}
export function DashChart({ data, mode }: { data: Point[]; mode: 'trend'|'bars'|'pie' }) {
  if (!data.length) return <Empty/>
  return <div className={`chart chart-${mode}`}><ResponsiveContainer width="100%" height={230}>
    {mode === 'trend' ? <AreaChart data={data} margin={{ top: 8, left: 0, right: 12, bottom: 0 }}>
      <CartesianGrid vertical={false} stroke="var(--border)"/><XAxis dataKey="name" tick={{ fill: 'var(--muted)', fontSize: 11 }} tickLine={false} axisLine={false}/>
      <YAxis tick={{ fill: 'var(--muted)', fontSize: 11 }} width={46} tickLine={false} axisLine={false}/><Tooltip/>
      <Area isAnimationActive={false} type="monotone" dataKey="value" name="Transactions" stroke="#8B1538" strokeWidth={2.5} fill="#8B1538" fillOpacity={0.1}/>
    </AreaChart> : mode === 'bars' ? <BarChart data={data}>
      <CartesianGrid vertical={false} stroke="var(--border)"/><XAxis dataKey="name" tick={{ fill: 'var(--muted)', fontSize: 11 }} tickLine={false} axisLine={false}/>
      <YAxis tick={{ fill: 'var(--muted)', fontSize: 11 }} width={34} tickLine={false}/><Tooltip/>
      <Bar isAnimationActive={false} dataKey="value" name="Count" fill="#8B1538" radius={[5,5,0,0]}/>
    </BarChart> : <PieChart><Tooltip/><Pie isAnimationActive={false} data={data} dataKey="value" nameKey="name" innerRadius={59} outerRadius={88} paddingAngle={2}>
      {data.map((point, i) => <Cell key={point.name} fill={chartColors[i % chartColors.length]}/>)}</Pie></PieChart>}
    </ResponsiveContainer>{mode === 'pie' && <div className="chart-legend">{data.map((point,i) => <div key={point.name}><i style={{background: chartColors[i % chartColors.length]}}/>{point.name}<b>{point.value.toLocaleString()}</b></div>)}</div>}</div>
}
export function Dashboard() {
  const state = useData<DashboardData>('/dashboard')
  const { t, number, money, date, locale } = usePreferences()
  const data = state.data
  const reviewed = data?.status.find(s => s.name === 'reviewed')?.value ?? 0
  return <><Heading title="Dashboard" description="Monitoring operations" action={<Link to="/alerts" className="button primary"><Radar size={17}/> {t('Alerts')}<ArrowRight size={16}/></Link>}/>
    <Load {...state} retry={state.reload}/>
    {data && <>
      <div className="metrics">
        <Metric title="Total alerts" value={number(data.priorities.reduce((n, p) => n+p.value, 0))} icon={Bell} detail="Operational monitoring alerts"/>
        <Metric title="Open investigations" value={number(data.status.reduce((n, p) => n+p.value, 0)-reviewed)} icon={FolderOpen} detail="Cases in your workspace"/>
        <Metric title="Reviewed investigations" value={number(reviewed)} icon={Check} detail="Human-reviewed reports"/>
        <Metric title="Completed volume" value={new Intl.NumberFormat(locale === 'fr' ? 'fr-DZ' : 'en-DZ', {style:'currency',currency:'DZD',notation:'compact',maximumFractionDigits:2}).format(data.volume.cents/100)} icon={CircleDollarSign} detail={`${money(data.volume.cents)} · ${number(data.volume.attempts)} attempts`}/>
      </div>
      <div className="dashboard-top">
        <Panel title="Transaction activity"><DashChart mode="trend" data={data.months}/></Panel>
        <Panel title="Payment channels"><DashChart mode="pie" data={data.channels}/></Panel>
      </div>
      <Panel title="Demonstration alerts"><div className="demo-links">{data.demo.map(alert => <Link key={str(alert.alert_id)} to={`/alerts?selected=${alert.alert_id}`}><span><Radar size={17}/>{str(alert.alert_type)}</span><ArrowRight size={17}/></Link>)}</div></Panel>
      <div className="dashboard-top">
        <Panel title="Recent alerts" action={<Link className="text-link" to="/alerts">{t('Alerts')} <ArrowRight size={14}/></Link>} className="flush">
          <Table items={data.recent_alerts} columns={[
            {key:'alert_id',title:'Alert',render:row => <Link className="text-link mono" to={`/alerts?selected=${row.alert_id}`}>{str(row.alert_id)}</Link>},
            {key:'alert_type',title:'Category'}, {key:'priority',title:'Priority',render:row => <Badge value={row.priority}/>},
            {key:'created_at',title:'Created',render:row => date(str(row.created_at))},
          ]}/>
        </Panel>
        <Panel title="Investigation activity"><ActivityEvents events={data.activity}/></Panel>
      </div>
      <div className="dashboard-top"><Panel title="Alert categories"><DashChart mode="bars" data={data.rules}/></Panel><Panel title="Alert priorities"><DashChart mode="pie" data={data.priorities}/></Panel></div>
      <Panel title="Recent investigations" className="flush"><Table items={data.recent_cases} columns={[
        {key:'alert_id',title:'Alert',render:row => <Link className="text-link mono" to={`/investigations/${row.id}`}>{str(row.alert_id)}</Link>},
        {key:'analyst',title:'Assigned analyst'}, {key:'status',title:'Status',render:row => <Badge value={row.status}/>},
      ]}/></Panel>
    </>}
  </>
}
