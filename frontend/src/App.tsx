import { lazy, Suspense, useEffect, useState } from 'react'
import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom'
import { api, type Session } from './portal/api'
import { Shell } from './portal/layout'
import { Preferences, type Locale } from './portal/preferences'
import { About, Landing, Login } from './portal/public'
import { SystemStatusPage } from '@/pages/system-status-page'

const Dashboard = lazy(() => import('./portal/dashboard').then(module => ({ default: module.Dashboard })))
const Directory = lazy(() => import('./portal/directory').then(module => ({ default: module.Directory })))
const FinancialGraph = lazy(() => import('./portal/intelligence').then(module => ({ default: module.FinancialGraph })))
const RegulatoryChat = lazy(() => import('./portal/regulatory-chat').then(module => ({ default: module.RegulatoryChat })))
const FraudInvestigation = lazy(() => import('./portal/fraud').then(module => ({ default: module.FraudInvestigation })))
const Analytics = lazy(() => import('./portal/system').then(module => ({ default: module.Analytics })))
const SettingsPage = lazy(() => import('./portal/system').then(module => ({ default: module.SettingsPage })))
const Audit = lazy(() => import('./portal/workspace').then(module => ({ default: module.Audit })))
const EvidenceCenter = lazy(() => import('./portal/workspace').then(module => ({ default: module.EvidenceCenter })))
const Investigations = lazy(() => import('./portal/workspace').then(module => ({ default: module.Investigations })))
const ReportWorkspace = lazy(() => import('./portal/workspace').then(module => ({ default: module.ReportWorkspace })))
const Workspace = lazy(() => import('./portal/workspace').then(module => ({ default: module.Workspace })))

export default function App() {
  const [user, setUser] = useState<Session | null>()
  const [locale, setLocale] = useState<Locale>(()=>{
    if (!localStorage.getItem('dz:locale-migrated-fr')) {
      localStorage.setItem('dz:locale-migrated-fr', '1')
      localStorage.setItem('dz:locale', 'fr')
      return 'fr'
    }
    return localStorage.getItem('dz:locale') === 'en' ? 'en' : 'fr'
  })
  const [dark, setDark] = useState(()=>localStorage.getItem('dz:theme') === 'dark')
  useEffect(() => {
    const abort = new AbortController()
    const expired = () => setUser(null)
    window.addEventListener('dz:session-expired', expired)
    api<Session>('/session', undefined, abort.signal).then(setUser).catch(() => {if (!abort.signal.aborted) setUser(null)})
    return () => {abort.abort();window.removeEventListener('dz:session-expired', expired)}
  }, [])
  useEffect(() => {
    document.documentElement.lang = locale
    document.documentElement.dataset.theme = dark ? 'dark' : 'light'
    localStorage.setItem('dz:locale',locale); localStorage.setItem('dz:theme',dark ? 'dark' : 'light')
  }, [locale,dark])
  const protectedShell = user === undefined ? <div className="auth-loading" aria-busy="true">DZ-Investigate AI</div> :
    user ? <Shell user={user} signedOut={()=>setUser(null)}/> : <Navigate to="/login" replace/>
  return <Preferences.Provider value={{locale,dark,setLocale,setDark}}><BrowserRouter><Suspense fallback={<div className="auth-loading" aria-busy="true">DZ-Investigate AI</div>}><Routes>
    <Route path="/" element={<Landing user={user ?? undefined}/>}/>
    <Route path="/about" element={<About/>}/>
    <Route path="/login" element={user ? <Navigate to="/dashboard" replace/> : <Login onLogin={setUser}/>}/>
    <Route path="/system-status" element={<SystemStatusPage/>}/>
    <Route element={protectedShell}>
      <Route path="/dashboard" element={<Dashboard/>}/>
      <Route path="/alerts" element={<Directory key="alerts" kind="alerts"/>}/>
      <Route path="/customers" element={<Directory key="customers" kind="customers"/>}/>
      <Route path="/transactions" element={<Directory key="transactions" kind="transactions"/>}/>
      <Route path="/documents" element={<Directory key="documents" kind="documents"/>}/>
      <Route path="/investigations" element={<Investigations/>}/>
      <Route path="/investigations/:id" element={<Workspace/>}/>
      <Route path="/financial-graph" element={<FinancialGraph/>}/>
      <Route path="/regulations" element={<RegulatoryChat/>}/>
      <Route path="/fraud-investigation" element={<FraudInvestigation/>}/>
      <Route path="/evidence" element={<EvidenceCenter/>}/>
      <Route path="/reports" element={<Investigations key="reports" reports/>}/>
      <Route path="/reports/:id" element={<ReportWorkspace/>}/>
      <Route path="/audit" element={<Audit/>}/>
      <Route path="/analytics" element={<Analytics/>}/>
      <Route path="/settings" element={<SettingsPage/>}/>
    </Route>
    <Route path="*" element={<Navigate to="/" replace/>}/>
  </Routes></Suspense></BrowserRouter></Preferences.Provider>
}
