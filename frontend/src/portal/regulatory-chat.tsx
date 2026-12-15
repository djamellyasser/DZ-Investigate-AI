import { BookOpen, Check, ChevronDown, Copy, FileText, MessageSquare, Pencil, Plus, RotateCcw, Send, Square, Trash2 } from 'lucide-react'
import { useEffect, useRef, useState, type FormEvent } from 'react'
import Markdown from 'react-markdown'
import remarkGfm from 'remark-gfm'
import { api, url } from './api'
import { useData } from './hooks'
import { Drawer, Heading, Load } from './ui'

interface Chat { id: string; title: string; mode: 'historical' | 'contemporary'; as_of: string; language: string }
interface Source {
  chunk_id: string; document_title: string; article_number: string | null; pdf_pages: number[]
  source_url: string; text: string; applicability_status: string; applicability_scope: string; as_of: string
  effective_from?: string; effective_until?: string; retrieval_method: string
}
interface Block { text: string; citations: string[]; quote: string }
interface Turn { id: string; question: string; status: string; answer: Block[]; sources: Source[]; limitations: string[]; error?: string }
interface Conversation extends Chat { turns: Turn[] }
const starters = [
  'What do the retrieved texts say about customer due diligence?',
  'Quelles dispositions concernent la conservation des documents ?',
  'ماذا تقول النصوص عن تدابير اليقظة تجاه العملاء؟',
]

async function readEvents(response: Response, handle: (kind: string, data: string) => void) {
  if (!response.ok) {
    if (response.status === 401) window.dispatchEvent(new Event('dz:session-expired'))
    const error = await response.json().catch(() => ({}))
    throw Error(typeof error.detail === 'string' ? error.detail : 'Could not start the response.')
  }
  if (!response.body) throw Error('Streaming is unavailable in this browser.')
  const reader = response.body.pipeThrough(new TextDecoderStream()).getReader()
  let buffer = ''
  try {
    while (true) {
      const row = await reader.read()
      if (row.done) break
      buffer += row.value
      let edge: number
      while ((edge = buffer.indexOf('\n\n')) >= 0) {
        const frame = buffer.slice(0, edge).split('\n')
        buffer = buffer.slice(edge + 2)
        const event = frame.find(line => line.startsWith('event: '))?.slice(7) ?? 'message'
        const data = frame.find(line => line.startsWith('data: '))?.slice(6)
        if (data) handle(event, data)
      }
    }
  } finally {
    await reader.cancel().catch(() => {})
    reader.releaseLock()
  }
}

function Sources({sources, cited, turn}: {sources: Source[]; cited: string[]; turn: string}) {
  return sources.length ? <div className="legal-sources">
    {sources.map((source, index) => <details key={source.chunk_id} id={`source-${turn}-${index+1}`}>
      <summary><span className="cite-number">{index+1}</span><span>{source.document_title}<small>
        {source.article_number ? `Article ${source.article_number} · ` : ''}PDF {source.pdf_pages?.join('–')} · {cited.includes(source.chunk_id) ? 'Cited' : 'Retrieved'}</small></span><ChevronDown size={16}/></summary>
      <div><p className="muted small">{source.applicability_status} · {source.applicability_scope} · {source.as_of}
        {source.effective_from && ` · Effective from ${source.effective_from}`}{source.effective_until && ` until ${source.effective_until}`}</p>
      <a className="text-link" href={source.source_url} target="_blank" rel="noreferrer"><FileText size={14}/> Official PDF</a>
      <blockquote dir="auto" className="passage">{source.text}</blockquote></div>
    </details>)}
  </div> : null
}

function Reply({turn, last, regenerate, busy}: {turn: Turn; last: boolean; regenerate: () => void; busy: boolean}) {
  const [copied,setCopied] = useState(false)
  const [copyError,setCopyError] = useState(false)
  const cited = turn.answer.flatMap(item=>item.citations)
  async function copy() {
    try {
      await navigator.clipboard.writeText(turn.answer.map(item => {
        const sources = item.citations.map(id => {
          const source = turn.sources.find(candidate => candidate.chunk_id === id)
          return source ? `${source.document_title} · Article ${source.article_number ?? '—'} · ${source.source_url}` : ''
        })
        return [item.text, ...sources].filter(Boolean).join('\n')
      }).join('\n\n'))
      setCopied(true);setCopyError(false)
    } catch { setCopyError(true) }
  }
  return <article className="legal-turn">
    <div className="legal-question" dir="auto">{turn.question}</div>
    <section className="legal-reply"><span className="metric-icon"><BookOpen size={17}/></span>
      <div className="legal-reply-body">
        {turn.answer.map((block,index)=><div key={index} className="legal-block" dir="auto">
          <div className="markdown"><Markdown remarkPlugins={[remarkGfm]} allowedElements={['p','br','strong','em','ul','ol','li','blockquote','table','thead','tbody','tr','th','td','code','pre','h2','h3','h4','a']} components={{a:({href,children})=>href?.startsWith(`#source-${turn.id}-`)?<a className="cite-number" href={href} onClick={()=>{const card=document.getElementById(href.slice(1));if(card instanceof HTMLDetailsElement)card.open=true}}>{children}</a>:<span>{children}</span>}} unwrapDisallowed>{block.text.replace(/\[(\d+)\]/g,(_,n)=>turn.sources[Number(n)-1]?`[${n}](#source-${turn.id}-${n})`:`[${n}]`)}</Markdown></div>
          {block.citations.map(id=>{const n=turn.sources.findIndex(s=>s.chunk_id===id)+1
            return n > 0 && <a key={id} className="cite-number" href={`#source-${turn.id}-${n}`} aria-label={`Open source ${n}`}
              onClick={()=>{const card=document.getElementById(`source-${turn.id}-${n}`); if(card instanceof HTMLDetailsElement) card.open=true}}>{n}</a>})}
        </div>)}
        {turn.status==='generating' && <p className="legal-status" role="status"><i className="pulse"/>{!turn.sources.length?'Retrieving and checking sources…':'Generating from verified passages…'}</p>}
        {turn.status==='stopped' && <p className="muted small">Response stopped.</p>}
        {turn.status==='completed' && turn.answer.length===0 && <p className="muted">{turn.error==='no_relevant_documents'?'No relevant regulatory documents were found at this research date.':turn.error==='rate_limited'?'The language model is rate limited. Retrieved sources remain available below.':turn.error==='network_timeout'?'Answer generation timed out. Retrieved sources remain available below.':turn.error==='citation_validation_failed'?'The generated response did not cite verified sources, so it was withheld.':turn.error==='legal_applicability_uncertain'?'Relevant material was found, but its applicability is uncertain. Review the sources below.':'Relevant sources may be available below, but they did not support a safe generated answer.'}</p>}
        <Load error={turn.error}/>
        <Sources sources={turn.sources} turn={turn.id} cited={cited}/>
        {!!turn.limitations.length && <details className="legal-limitations"><summary>Retrieval and applicability notes</summary><ul>{turn.limitations.map(note=><li key={note}>{note}</li>)}</ul></details>}
        <div className="legal-actions">{turn.answer.length>0 && <button className="button secondary" onClick={copy}>{copied?<Check size={14}/>:<Copy size={14}/>} {copied?'Copied':'Copy'}</button>}
          {last && turn.status!=='generating' && <button className="button secondary" disabled={busy} onClick={regenerate}><RotateCcw size={14}/> Regenerate</button>}</div>
        {copyError && <p className="muted small">Clipboard access is unavailable.</p>}
      </div>
    </section>
  </article>
}

export function RegulatoryChat() {
  const list = useData<Chat[]>('/regulatory-chats')
  const [id,setId] = useState('')
  const current = useData<Conversation>(id ? `/regulatory-chats/${id}` : null)
  const [mode,setMode] = useState<Chat['mode']>('contemporary')
  const [day,setDay] = useState('')
  const [language,setLanguage] = useState('auto')
  const [input,setInput] = useState('')
  const [active,setActive] = useState<{chat:string;turn:Turn}>()
  const [dialog,setDialog] = useState<'rename'|'delete'>()
  const [title,setTitle] = useState('')
  const [busy,setBusy] = useState(false)
  const [error,setError] = useState('')
  const controller = useRef<AbortController | null>(null)
  const end = useRef<HTMLDivElement>(null)
  useEffect(()=>()=>controller.current?.abort(),[])
  useEffect(()=>{end.current?.scrollIntoView?.({block:'nearest'})},[active?.turn.answer.length, active?.turn.id])
  const historical = current.data?.mode==='historical'
  const turns = (current.data?.turns || []).filter(turn=>turn.id!==active?.turn.id)
  if (active?.chat===id) turns.push(active.turn)
  const generating = busy || turns.at(-1)?.status==='generating'
  const selected = list.data?.find(chat=>chat.id===id) ?? current.data
  const arabic = (selected?.language ?? language) === 'ar'

  async function generate(question: string, regenerate = false) {
    if (busy || !regenerate && !question.trim()) return
    setError('');setBusy(true)
    const abort = new AbortController()
    controller.current=abort
    let chat = id
    try {
      if (!chat) {
        const created = await api<Chat>('/regulatory-chats',{mode,as_of:mode==='historical'?day:null,language},abort.signal)
        chat=created.id;setId(chat)
      }
      const old = regenerate ? turns.at(-1) : undefined
      setActive({chat,turn:{id:old?.id || 'pending',question:old?.question || question,status:'generating',answer:[],sources:[],limitations:[]}})
      if (!regenerate) setInput('')
      const endpoint = `/regulatory-chats/${chat}/answer`
      const response = await fetch(url(endpoint),{method:'POST',credentials:'include',signal:abort.signal,
        headers:{'Content-Type':'application/json'},body:JSON.stringify(regenerate?{regenerate:true}:{question})})
      await readEvents(response,(kind, raw)=>{
        const data=JSON.parse(raw)
        setActive(previous=>{
          if (!previous) return previous
          const turn={...previous.turn}
          if(kind==='turn') Object.assign(turn,data)
          if(kind==='sources') Object.assign(turn,data)
          if(kind==='block') turn.answer=[...turn.answer,data as Block]
          if(kind==='done') Object.assign(turn,data,{status:'completed'})
          if(kind==='failure') Object.assign(turn,{status:'failed',error:data.message})
          return {...previous,turn}
        })
      })
    } catch (err) {
      if (!abort.signal.aborted) {
        setError((err as Error).message)
        setActive(previous=>previous?{...previous,turn:{...previous.turn,status:'failed'}}:previous)
      }
    } finally {setBusy(false);current.reload();list.reload();controller.current=null}
  }
  async function stop() {
    if(!id) {controller.current?.abort();return}
    try {
      await api(`/regulatory-chats/${id}/stop`,{})
      controller.current?.abort();current.reload()
      setActive(previous=>previous?{...previous,turn:{...previous.turn,status:'stopped'}}:previous)
    } catch(err) {setError((err as Error).message)}
  }
  function switchChat(next:string) {if(busy)return;setId(next);setActive(undefined);setInput('');setError('')}
  async function saveDialog(e:FormEvent) {
    e.preventDefault();if(!dialog || !id)return
    try{
      await api(`/regulatory-chats/${id}/${dialog}`,dialog==='rename'?{title}:{})
      if(dialog==='delete')switchChat('')
      setDialog(undefined);list.reload();current.reload()
    }catch(err){setError((err as Error).message);setDialog(undefined)}
  }
  return <><Heading title="Regulatory Intelligence" description="Ask questions and inspect the official passages that support each answer."/>
    <div className="legal-chat" dir={arabic ? 'rtl' : 'ltr'}>
      <aside className="legal-sidebar"><button className="button primary" disabled={busy} onClick={()=>switchChat('')}><Plus size={17}/> New chat</button>
        <h2>Chat history</h2><Load {...list} retry={list.reload}/>
        {list.data?.map(item=><button className="legal-history" aria-current={item.id===id?'page':undefined} disabled={busy} key={item.id} onClick={()=>switchChat(item.id)}>
          <MessageSquare size={15}/><span dir="auto">{item.title}<small>{item.mode} · {item.as_of}</small></span>
        </button>)}
        {selected && <div className="legal-actions"><button className="icon-button" aria-label="Rename chat" disabled={generating} onClick={()=>{setTitle(selected.title);setDialog('rename')}}><Pencil size={16}/></button>
          <button className="icon-button" aria-label="Delete chat" disabled={generating} onClick={()=>setDialog('delete')}><Trash2 size={16}/></button></div>}
      </aside>
      <section className="legal-main" aria-label="Regulatory conversation">
        <header>{id?<div><strong>{selected?.title || 'Regulatory chat'}</strong><p className="muted small">{historical?'Historical cutoff':'Contemporary research snapshot'} · {current.data?.as_of ?? selected?.as_of}</p></div>:
          <div className="legal-scope"><label>Research mode<select value={mode} disabled={busy} onChange={event=>setMode(event.target.value as Chat['mode'])}><option value="contemporary">Contemporary research</option><option value="historical">Historical cutoff</option></select></label>
            {mode==='historical'&&<label>As of<input required type="date" value={day} max={new Date().toISOString().slice(0,10)} onChange={e=>setDay(e.target.value)}/></label>}
            <label>Response language<select value={language} onChange={e=>setLanguage(e.target.value)}><option value="auto">Match question</option><option value="ar">العربية</option><option value="fr">Français</option><option value="en">English</option></select></label></div>}
        </header>
        <div className="legal-messages" role="log" aria-label="Chat messages" aria-live="polite">
          <Load error={error || current.error} loading={current.loading && !active} retry={current.reload}/>
          {!turns.length && !current.loading && <div className="legal-welcome"><span className="metric-icon"><BookOpen size={24}/></span><h2>What would you like to research?</h2>
            <p>Start with a question about the indexed Algerian regulatory corpus.</p>
            <div>{starters.map(question=><button disabled={busy} type="button" className="button secondary" dir="auto" key={question} onClick={()=>setInput(question)}>{question}</button>)}</div>
          </div>}
          {turns.map((turn,i)=><Reply key={turn.id} turn={turn} last={i===turns.length-1} regenerate={()=>void generate('',true)} busy={generating}/>)}
          <div ref={end}/>
        </div>
        <form className="legal-composer" onSubmit={e=>{e.preventDefault();void generate(input)}}>
          <textarea aria-label="Regulatory question" dir={arabic?'rtl':'auto'} maxLength={1200} value={input} disabled={generating} onChange={e=>setInput(e.target.value)}
            placeholder="Ask about an article, an obligation, or a previous answer…" onKeyDown={e=>{if(e.key==='Enter'&&(e.ctrlKey||e.metaKey)&&!generating){e.preventDefault();e.currentTarget.form?.requestSubmit()}}}/>
          {generating?<button className="button secondary" type="button" onClick={()=>void stop()}><Square size={15}/> Stop</button>:
            <button className="button primary" disabled={!input.trim() || !id&&mode==='historical'&&!day}><Send size={16}/> Send</button>}
        </form>
      </section>
    </div>
    {dialog && <Drawer title={dialog==='rename'?'Rename chat':'Delete chat'} close={()=>setDialog(undefined)}>
      <form className="review-form" onSubmit={saveDialog}>{dialog==='rename'?<label>Chat name<input maxLength={100} required value={title} onChange={e=>setTitle(e.target.value)}/></label>:
        <p>Delete this conversation and its saved responses?</p>}<button className="button primary">{dialog==='rename'?'Save name':'Delete conversation'}</button></form>
    </Drawer>}
  </>
}
