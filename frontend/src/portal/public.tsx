import { ArrowDown, ArrowDownRight, ArrowLeft, ArrowRight, ArrowUpRight, BookOpen, Check, FileCheck2, Fingerprint, GitBranch, Landmark, LockKeyhole, ScanLine, ShieldCheck, Sparkles } from 'lucide-react'
import { useState, type FormEvent } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { Button } from '@/components/ui/button'
import { api, type Session } from './api'
import { Architecture, Brand, PreferencesToggles } from './layout'
import { usePreferences } from './preferences'
import { Load } from './ui'

export function Landing({ user }: { user?: Session }) {
  const { t } = usePreferences()
  return <div className="public-site">
    <header className="public-nav wrap"><Brand/><nav><a href="#features">{t('Platform')}</a><a href="#workflow">{t('Workflow')}</a><Link to="/about">{t('About Us')}</Link></nav>
      <div><PreferencesToggles/><Link className="button primary" to={user ? '/dashboard' : '/login'}>{user ? t('Open workspace') : t('Sign in')}<ArrowUpRight size={16}/></Link></div></header>
    <main>
      <section className="hero wrap">
        <div className="hero-copy"><div className="eyebrow"><span/> FINANCIAL INTELLIGENCE · ALGERIA</div>
          <h1>{t('From financial alerts to explainable investigations.')}</h1>
          <p>{t('Investigate banking activity with a traceable record of transactions, customer context and Algerian regulations. Every draft stays with an analyst for the final review.')}</p>
          <div className="hero-actions"><Link className="button primary" to={user ? '/dashboard' : '/login'}>{t('Open workspace')}<ArrowRight size={17}/></Link><a className="button secondary" href="#workflow">{t('See how it works')}<ArrowDown size={17}/></a></div>
          <div className="hero-trust"><ShieldCheck size={17}/> {t('Human validation')} <span/> <Fingerprint size={17}/> {t('Evidence traceability')}</div>
        </div>
        <div className="hero-preview" aria-label="Investigation workspace preview">
          <div className="preview-window"><span></span><span></span><span></span><small>INVESTIGATION WORKSPACE</small></div>
          <div className="preview-content">
            <div className="preview-rail"><ScanLine size={23}/><Landmark size={17}/><Fingerprint size={17}/><GitBranch size={17}/></div>
            <div className="preview-body"><div className="preview-title"><div><small>INVESTIGATION DESK</small><h2>Case workspace</h2></div><span><i/> Human review</span></div>
              <div className="preview-grid">
                <div className="preview-graph"><GitBranch size={15}/><strong>Financial relationships</strong>
                  <svg viewBox="0 0 236 108" role="img" aria-label="Example of directional account relationships">
                    <defs><marker id="arrow" markerWidth="7" markerHeight="7" refX="6" refY="3" orient="auto"><path d="M0 0L6 3L0 6Z" fill="#a85772"/></marker></defs>
                    <g stroke="#a85772" strokeWidth="1.4" markerEnd="url(#arrow)"><path d="M56 26L105 48"/><path d="M130 48L181 23"/><path d="M131 62L183 84"/><path d="M105 65L55 84"/></g>
                    <g fill="#fff" stroke="#ad8998" strokeWidth="1.5"><circle cx="43" cy="21" r="13"/><circle cx="193" cy="18" r="13"/><circle cx="197" cy="88" r="13"/><circle cx="42" cy="88" r="13"/></g>
                    <circle cx="118" cy="55" r="17" fill="#8B1538"/><circle cx="118" cy="55" r="6" fill="#fff"/>
                  </svg>
                </div>
                <div className="preview-evidence"><Fingerprint size={15}/><strong>Evidence</strong><div><Check size={12}/> Source records</div><div><Check size={12}/> Calculations</div><div><BookOpen size={12}/> Citations</div></div>
              </div>
              <div className="preview-review"><div className="preview-check"><FileCheck2 size={17}/></div><div><strong>Report draft</strong><small>Ready for analyst review</small></div><ArrowDownRight size={15}/></div>
            </div>
          </div>
        </div>
      </section>
      <section id="features" className="public-features"><div className="wrap"><div className="eyebrow"><span/> THE PLATFORM</div><h2>{t('Follow the evidence across every surface.')}</h2>
        <div className="feature-grid">
          <article><Fingerprint/><h3>{t('Evidence-first AI')}</h3><p>{t('Inspect source transactions, deterministic calculations and uncertainty alongside each verified observation.')}</p></article>
          <article><BookOpen/><h3>{t('Algerian regulatory intelligence')}</h3><p>{t('Search official French and Arabic sources with original passages, article numbers and historical eligibility.')}</p></article>
          <article><ShieldCheck/><h3>{t('Human control')}</h3><p>{t('Review a draft at a persisted checkpoint, record analyst observations and export the reviewed version.')}</p></article>
        </div></div></section>
      <section id="workflow" className="public-workflow wrap"><div className="eyebrow"><span/> INVESTIGATION WORKFLOW</div><h2>{t('From monitoring signal to a reviewable draft.')}</h2><Architecture/>
        <Link className="button primary" to={user ? '/dashboard' : '/login'}>{t('Open workspace')}<ArrowRight size={17}/></Link>
      </section>
    </main>
    <footer className="public-footer"><div className="wrap"><Brand/><span>Financial investigation workspace for Algerian banking · Synthetic data</span><Link to="/about">{t('About Us')}<ArrowUpRight size={15}/></Link></div></footer>
  </div>
}

export function Login({ onLogin }: { onLogin: (session: Session) => void }) {
  const { t } = usePreferences()
  const [username, setUsername] = useState('analyst')
  const [password, setPassword] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const navigate = useNavigate()
  async function submit(event: FormEvent) {
    event.preventDefault()
    setError(''); setBusy(true)
    try {
      onLogin(await api<Session>('/login', { username, password }))
      navigate('/dashboard', { replace: true })
    } catch (err) { setError((err as Error).message) } finally { setBusy(false) }
  }
  return <div className="login-page"><aside><Brand/><div><div className="eyebrow"><span/> ALGERIAN BANKING INTELLIGENCE</div>
    <h1>{t('Every investigation has a source.')}</h1><p>{t('Connect the alert, the evidence and the analyst’s review in one secure workspace.')}</p>
    <div className="login-assurance"><ShieldCheck size={22}/> Scoped access and accountable review</div></div><span className="login-foot">DZ-Investigate AI · Synthetic demonstration</span></aside>
    <main><div className="login-nav"><Link to="/"><ArrowLeft size={16}/> {t('Back to platform')}</Link><div><PreferencesToggles/></div></div>
      <form className="login-form" onSubmit={submit}><div className="login-lock"><LockKeyhole size={22}/></div><h2>{t('Sign in')}</h2>
        <p>{t('Use your assigned demo credentials to open the investigation desk.')}</p><Load error={error}/>
        <label>{t('Username')}<input required autoComplete="username" value={username} onChange={e => setUsername(e.target.value)}/></label>
        <label>{t('Password')}<input required type="password" autoComplete="current-password" value={password} onChange={e => setPassword(e.target.value)}/></label>
        <Button className="button primary" disabled={busy}>{busy ? 'Signing in…' : t('Sign in')}<ArrowRight size={17}/></Button>
      </form>
      <div className="login-bottom"><LockKeyhole size={15}/> Server-managed session</div>
    </main>
  </div>
}

const team = (() => {
  try { const value = JSON.parse(import.meta.env.VITE_DZ_TEAM || '[]'); return Array.isArray(value) ?
    value.filter(item => item && typeof item.name === 'string' && typeof item.role === 'string') as { name: string; role: string }[] : [] }
  catch { return [] }
})()

export function About() {
  const { t } = usePreferences()
  return <div className="public-site about"><header className="public-nav wrap"><Brand/><div><PreferencesToggles/><Link className="button primary" to="/dashboard">Open workspace<ArrowRight size={17}/></Link></div></header>
    <main className="wrap"><div className="about-intro"><div className="eyebrow"><span/> ABOUT DZ-INVESTIGATE AI</div><h1>Financial intelligence built around analyst judgment.</h1>
      <p>DZ-Investigate AI brings Algerian banking alerts, transaction relationships and official regulatory sources into one investigation workspace.</p></div>
      <div className="feature-grid">
        <article><Landmark/><h3>Algerian context</h3><p>DZD flows, local wilayas, synthetic banking data and Algerian regulatory sources support a locally relevant demonstration.</p></article>
        <article><Sparkles/><h3>Agentic architecture</h3><p>Six role-specific agents use scoped tools and a checkpointed workflow to prepare a reviewable draft.</p></article>
        <article><ShieldCheck/><h3>Evidence and accountability</h3><p>Analysts can replay evidence checks and review drafts, with a trace of the underlying steps.</p></article>
      </div><h2>Investigation architecture</h2><Architecture/>
      {team.length > 0 && <><h2>Team</h2><div className="feature-grid">{team.map(member => <article key={member.name}><h3>{member.name}</h3><p>{member.role}</p></article>)}</div></>}
    </main><footer className="public-footer"><div className="wrap"><Brand/><Link to="/">{t('Back to platform')}</Link></div></footer>
  </div>
}
