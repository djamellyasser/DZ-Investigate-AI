import { Activity, ArrowDownRight, Bell, BookOpen, ChartNoAxesCombined, ChevronDown, CircleHelp, ClipboardList, Database, FileCheck2, FileText, Fingerprint, FolderOpen, GitFork, LayoutDashboard, LogOut, Menu, Moon, PanelLeftClose, ScanLine, Search, Settings2, ShieldCheck, Sun, Users, Waypoints } from 'lucide-react'
import { useState, type FormEvent } from 'react'
import { Link, NavLink, Outlet, useLocation, useNavigate } from 'react-router-dom'
import { api, label, type EventEntry, type Page, type Session } from './api'
import { useData } from './hooks'
import { usePreferences } from './preferences'
import { Empty, Load } from './ui'

export function Brand({ mini = false }: { mini?: boolean }) {
  return <Link className="brand" to="/" aria-label="DZ-Investigate AI"><span className="brand-icon"><ScanLine size={21}/></span>{!mini && <span>DZ<span className="brand-dash">–</span>Investigate <small>AI</small></span>}</Link>
}

const groups = [
  { label: 'Operations', items: [
    ['Dashboard', '/dashboard', LayoutDashboard], ['Alerts', '/alerts', Bell], ['Investigations', '/investigations', FolderOpen],
    ['Fraud Investigation', '/fraud-investigation', Waypoints],
    ['Customers', '/customers', Users], ['Transactions', '/transactions', Activity],
  ] },
  { label: 'Intelligence', items: [
    ['Financial Graph', '/financial-graph', GitFork], ['Regulatory Intelligence', '/regulations', BookOpen],
    ['Evidence Center', '/evidence', Fingerprint], ['Document Center', '/documents', FileText], ['Reports', '/reports', FileCheck2],
  ] },
  { label: 'System', items: [
    ['Audit Trail', '/audit', ClipboardList], ['Analytics', '/analytics', ChartNoAxesCombined],
    ['Settings', '/settings', Settings2], ['About Us', '/about', CircleHelp],
  ] },
] as const

export function PreferencesToggles() {
  const { dark, setDark, locale, setLocale } = usePreferences()
  return <><button className="icon-button language" aria-label="Change language" onClick={() => setLocale(locale === 'en' ? 'fr' : 'en')}>{locale.toUpperCase()}</button>
    <button className="icon-button" aria-label={dark ? 'Light mode' : 'Dark mode'} onClick={() => setDark(!dark)}>{dark ? <Sun size={18}/> : <Moon size={18}/>}</button></>
}

export function Shell({ user, signedOut }: { user: Session; signedOut: () => void }) {
  const { t, date } = usePreferences()
  const [collapsed, setCollapsed] = useState(false)
  const [mobile, setMobile] = useState(false)
  const [notifications, setNotifications] = useState(false)
  const [account, setAccount] = useState(false)
  const [search, setSearch] = useState('')
  const [searchKind, setSearchKind] = useState('alerts')
  const [failure, setFailure] = useState('')
  const location = useLocation()
  const navigate = useNavigate()
  const feed = useData<Page<EventEntry>>(notifications ? '/audit' : null)
  function submit(event: FormEvent) {
    event.preventDefault()
    if (!search.trim()) return
    navigate(`/${searchKind}?q=${encodeURIComponent(search.trim())}`)
    setSearch('')
  }
  async function logout() {
    try { await api('/logout', {}); signedOut() } catch (err) { setFailure((err as Error).message) }
  }

  return <div className={`shell ${collapsed ? 'collapsed' : ''} ${mobile ? 'nav-open' : ''}`}>
    {mobile && <button className="mobile-scrim" onClick={() => setMobile(false)} aria-label="Close navigation"/>}
    <aside className="sidebar">
      <div className="side-brand"><Brand mini={collapsed}/><button className="icon-button desktop-collapse" aria-label="Toggle compact sidebar" onClick={() => setCollapsed(!collapsed)}><PanelLeftClose size={17}/></button></div>
      <div className="workspace-label"><span className="workspace-icon"><ShieldCheck size={18}/></span><div><strong>Investigation Desk</strong><small>Algeria · DZD</small></div></div>
      <nav>{groups.map(group => <div className="nav-group" key={group.label}><h2>{t(group.label)}</h2>
        {group.items.map(([name, target, Icon]) => <NavLink key={target} to={target} title={t(name)} onClick={() => setMobile(false)}>
          <Icon size={18}/><span>{t(name)}</span>
        </NavLink>)}</div>)}</nav>
      <div className="sidebar-foot"><span className="live-dot"/> <span>Synthetic banking workspace</span></div>
    </aside>
    <div className="shell-main">
      <header className="topbar">
        <button className="icon-button mobile-menu" aria-label="Open navigation" onClick={() => setMobile(!mobile)}><Menu size={22}/></button>
        <form className="global-search" onSubmit={submit}>
          <Search size={17}/><input aria-label={t('Search workspace')} placeholder={t('Search workspace')} value={search} onChange={event => setSearch(event.target.value)}/>
          <select aria-label="Search in" value={searchKind} onChange={e => setSearchKind(e.target.value)}>
            <option value="alerts">{t('Alerts')}</option><option value="customers">{t('Customers')}</option><option value="transactions">{t('Transactions')}</option><option value="documents">{t('Documents')}</option>
          </select>
          <button className="icon-button" aria-label={t('Search')}><ArrowDownRight size={16}/></button>
        </form>
        <div className="top-actions"><PreferencesToggles/>
          <button className="icon-button" aria-label={t('Notifications')} aria-expanded={notifications} onClick={() => { setNotifications(!notifications); setAccount(false) }}><Bell size={19}/></button>
          <button className="profile-button" aria-label="Profile menu" aria-expanded={account} onClick={() => { setAccount(!account); setNotifications(false) }}><span>{user.name.slice(0, 2).toUpperCase()}</span><b>{user.name}</b><ChevronDown size={14}/></button>
          {notifications && <div className="popover notifications"><h3>{t('Notifications')}</h3><Load {...feed} retry={feed.reload}/>
            {feed.data && (feed.data.items.length ? feed.data.items.slice(0, 6).map(item => <Link key={item.seq} to={item.case_id ? `/investigations/${item.case_id}` : '/audit'} onClick={() => setNotifications(false)}>
              <Activity size={15}/><span>{label(item.kind.replaceAll('.', ' · '))}<small>{date(item.created_at, true)}</small></span>
            </Link>) : <Empty text="No recent activity"/>)}</div>}
          {account && <div className="popover profile-menu"><Link to="/settings" onClick={() => setAccount(false)}><Settings2 size={16}/>{t('Settings')}</Link>
            <button onClick={logout}><LogOut size={16}/>{t('Sign out')}</button><Load error={failure}/></div>}
        </div>
      </header>
      <main className="content" key={location.pathname}><Outlet context={user}/></main>
    </div>
  </div>
}

export function Architecture() {
  return <div className="architecture">
    {[['Signal', 'Monitoring alert', Bell], ['Scope', 'Supervisor', Waypoints], ['Investigate', 'Customer · Transactions · Compliance', Database],
      ['Verify', 'Evidence and counter-hypotheses', ShieldCheck], ['Review', 'Draft and human approval', FileCheck2]].map(([title, caption, Icon]) => {
        const Glyph = Icon as typeof Bell
        return <div key={String(title)}><Glyph size={22}/><strong>{String(title)}</strong><span>{String(caption)}</span></div>
      })}
  </div>
}
