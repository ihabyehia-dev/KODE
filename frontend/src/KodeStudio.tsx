import { useCallback, useEffect, useRef, useState } from 'react'
import { Check, CircleX, FileCode2, FolderOpen, ShieldCheck, Sparkles } from 'lucide-react'
import './KodeStudio.css'

type Project = { project_id: string; name: string }
type FileInfo = { path: string; size_bytes: number }
type OpenFile = { path: string; content: string; sha256: string }
type Preview = { preview_id: string; path: string; diff: string; truncated: boolean }
type VerifyJob = { job_id: string; status: string; attempt: number; verification: { status: string; counts?: Record<string, number>; total?: number; failures?: string[]; reason?: string } | null; content: string | null; error: string | null }
type QueueTask = { id: string; status: string; result: string | null; error: string | null }

async function api<T>(url: string, options?: RequestInit): Promise<T> {
  let response: Response
  try {
    response = await fetch(url, { cache: 'no-store', ...options, headers: { ...(options?.body ? { 'Content-Type': 'application/json' } : {}), ...options?.headers } })
  } catch { throw new Error('KODE is unreachable. Check that the backend is running.') }
  const data: unknown = await response.json().catch(() => ({}))
  if (!response.ok) {
    const detail = data && typeof data === 'object' && 'detail' in data ? String(data.detail) : `Request failed (${response.status})`
    throw new Error(detail)
  }
  return data as T
}

const fileUrl = (project: string, path: string) => `/api/workspace/projects/${encodeURIComponent(project)}/files/${path.split('/').map(encodeURIComponent).join('/')}`
const projectUrl = (project: string) => `/api/workspace/projects/${encodeURIComponent(project)}`

export default function KodeStudio({ projects, selectedId, model, aiReady, onImport, importing = false }: { projects: Project[]; selectedId: string; model: string; aiReady: boolean; onImport?: (files: File[]) => Promise<void>; importing?: boolean }) {
  const [projectId, setProjectId] = useState(selectedId || projects[0]?.project_id || '')
  const [files, setFiles] = useState<FileInfo[]>([])
  const [openFile, setOpenFile] = useState<OpenFile | null>(null)
  const [draft, setDraft] = useState('')
  const [preview, setPreview] = useState<Preview | null>(null)
  const [newPath, setNewPath] = useState('')
  const [instruction, setInstruction] = useState('')
  const [suggestion, setSuggestion] = useState('')
  const [generating, setGenerating] = useState(false)
  const [verifyJob, setVerifyJob] = useState<VerifyJob | null>(null)
  const [verifying, setVerifying] = useState(false)
  const verifyTaskId = useRef<string | null>(null)
  const verifyGeneration = useRef(0)
  const [working, setWorking] = useState(false)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const codeTaskId = useRef<string | null>(null)
  const codeGeneration = useRef(0)

  useEffect(() => {
    setProjectId(selectedId || projects[0]?.project_id || '')
  }, [selectedId, projects])

  const refreshFiles = useCallback(async (id: string) => {
    if (!id) { setFiles([]); return }
    const result = await api<{ files: FileInfo[] }>(`/api/projects/${encodeURIComponent(id)}/files`)
    setFiles(result.files)
  }, [])

  useEffect(() => {
    verifyGeneration.current += 1
    verifyTaskId.current = null
    setVerifyJob(null); setVerifying(false)
    codeGeneration.current += 1
    codeTaskId.current = null
    setSuggestion(''); setGenerating(false)
    setOpenFile(null); setPreview(null); setError(''); setNotice('')
    void refreshFiles(projectId).catch(cause => setError(String(cause)))
  }, [projectId, refreshFiles])

  useEffect(() => () => { codeGeneration.current += 1; verifyGeneration.current += 1 }, [])

  async function openSource(path: string) {
    setError(''); setNotice(''); setPreview(null); setSuggestion(''); setWorking(true)
    try {
      const file = await api<OpenFile>(fileUrl(projectId, path))
      setOpenFile(file); setDraft(file.content); setNewPath('')
    } catch (cause) { setError(String(cause)) }
    finally { setWorking(false) }
  }

  function prepareNewFile() {
    const path = newPath.trim()
    if (!path) return
    setError(''); setNotice(''); setPreview(null); setSuggestion('')
    setOpenFile({ path, content: '', sha256: '' }); setDraft('')
  }

  async function createPreview() {
    if (!openFile) return
    setWorking(true); setPreview(null); setError(''); setNotice('')
    try {
      const result = await api<Preview>(`${projectUrl(projectId)}/changes/preview`, {
        method: 'POST', body: JSON.stringify({ path: openFile.path, content: draft, expected_sha256: openFile.sha256 || null }),
      })
      setPreview(result)
    } catch (cause) { setError(String(cause)) }
    finally { setWorking(false) }
  }

  async function applyPreview() {
    if (!preview || preview.truncated) return
    setWorking(true); setError(''); setNotice('')
    try {
      await api(`${projectUrl(projectId)}/changes/${encodeURIComponent(preview.preview_id)}/apply`, {
        method: 'POST', body: JSON.stringify({ approve: true }),
      })
      const updated = await api<OpenFile>(fileUrl(projectId, preview.path))
      setOpenFile(updated); setDraft(updated.content); setPreview(null)
      await refreshFiles(projectId)
      setNotice('Approved change applied to this KODE project snapshot. Testing results were invalidated where necessary.')
    } catch (cause) { setPreview(null); setError(String(cause)) }
    finally { setWorking(false) }
  }

  async function suggestEdit() {
    if (!openFile || !aiReady || instruction.trim().length < 5) return
    const session = ++codeGeneration.current
    setGenerating(true); setSuggestion(''); setVerifyJob(null); setError(''); setNotice('')
    try {
      const response = await api<{ task: QueueTask; source_sha256: string }>(`${projectUrl(projectId)}/suggest`, {
        method: 'POST', body: JSON.stringify({ path: openFile.path, instruction: instruction.trim(), model }),
      })
      if (session !== codeGeneration.current) return
      codeTaskId.current = response.task.id
      for (let attempt = 0; attempt < 180; attempt++) {
        if (session !== codeGeneration.current) return
        await new Promise(resolve => window.setTimeout(resolve, 1500))
        const task = await api<QueueTask>(`/api/ai/queue/tasks/${encodeURIComponent(response.task.id)}`)
        if (session !== codeGeneration.current) return
        if (task.status === 'completed') {
          const newContent = task.result || ''
          if (!newContent.trim() || new TextEncoder().encode(newContent).length > 524288) throw new Error('AI suggestion was empty or too large to review.')
          setSuggestion(newContent)
          setNotice('AI suggestion received. Read it, then explicitly select it as a draft to preview and approve.')
          break
        }
        if (task.status === 'cancelled' || task.status === 'failed') throw new Error(task.error || `AI task ${task.status}.`)
        if (attempt === 179) throw new Error('AI edit timed out. Cancel the task before retrying.')
      }
    } catch (cause) { if (session === codeGeneration.current) setError(String(cause)) }
    finally { if (session === codeGeneration.current) { setGenerating(false); codeTaskId.current = null } }
  }

  async function verifySuggestion() {
    if (!openFile || !suggestion || verifying) return
    const session = ++verifyGeneration.current
    setVerifying(true); setVerifyJob(null); setError(''); setNotice('')
    try {
      const job = await api<VerifyJob>(`/api/auto-verify/projects/${encodeURIComponent(projectId)}/jobs`, {
        method: 'POST', body: JSON.stringify({ path: openFile.path, content: suggestion, expected_sha256: openFile.sha256, model, instruction: instruction.trim() || "Repair the proposed code", max_repairs: 3 }),
      })
      if (session !== verifyGeneration.current) return
      verifyTaskId.current = job.job_id
      for (let i = 0; i < 180; i++) {
        if (session !== verifyGeneration.current) return
        await new Promise(resolve => window.setTimeout(resolve, 1500))
        const current = await api<VerifyJob>(`/api/auto-verify/jobs/${encodeURIComponent(job.job_id)}`)
        if (session !== verifyGeneration.current) return
        setVerifyJob(current)
        if (['passed', 'failed', 'unavailable', 'error', 'cancelled'].includes(current.status)) {
          if (current.content && current.status !== 'cancelled') setSuggestion(current.content)
          setNotice(current.status === 'passed' ? 'Docker pytest verification passed. Review the replacement and preview its diff before applying.' : `Verification ${current.status}. No changes were applied; review the report below.`)
          return
        }
      }
      throw new Error('Verification polling timed out. Cancel the job before retrying.')
    } catch (cause) { if (session === verifyGeneration.current) setError(String(cause)) }
    finally { if (session === verifyGeneration.current) { setVerifying(false); verifyTaskId.current = null } }
  }

  async function cancelVerification() {
    const id = verifyTaskId.current
    if (!id) return
    verifyGeneration.current += 1
    verifyTaskId.current = null
    setVerifying(false)
    try { await api(`/api/auto-verify/jobs/${encodeURIComponent(id)}/cancel`, { method: 'POST' }); setNotice('Verification cancellation requested; an active Docker check may finish first.') }
    catch (cause) { setError(String(cause)) }
  }

  async function cancelSuggestion() {
    const id = codeTaskId.current
    if (!id) return
    codeGeneration.current += 1
    codeTaskId.current = null
    setGenerating(false)
    try { await api(`/api/ai/queue/tasks/${encodeURIComponent(id)}/cancel`, { method: 'POST' }); setNotice('AI edit task cancellation requested.') }
    catch (cause) { setError(String(cause)) }
  }

  return <main className="kode-studio" aria-label="KODE coding workspace">
    <header className="kode-studio-header"><div><span className="kode-studio-eyebrow">LOCAL-FIRST · REVIEW BEFORE APPLY</span><h1>Project files</h1><p>Browse, edit, verify, and approve changes. Ask questions in the AI chat above.</p></div><ShieldCheck size={30}/></header>
    <div className="kode-studio-project"><label htmlFor="kode-studio-project">Project</label><select id="kode-studio-project" value={projectId} onChange={event => setProjectId(event.target.value)}><option value="">Choose a project</option>{projects.map(project => <option key={project.project_id} value={project.project_id}>{project.name}</option>)}</select>{onImport && <label className="kode-studio-import">{importing ? 'Importing…' : '+ Import ZIP / Python files'}<input type="file" accept=".zip,.py" multiple disabled={importing} onChange={event => { const chosen = Array.from(event.target.files || []); event.target.value = ''; if (chosen.length) void onImport(chosen) }}/></label>}</div>
    {!projects.length && <p className="kode-studio-empty"><FolderOpen size={19}/> Import a ZIP or Python files above to begin.</p>}
    {error && <p className="kode-studio-error" role="alert"><CircleX size={17}/>{error}</p>}
    {notice && <p className="kode-studio-notice" role="status"><Check size={17}/>{notice}</p>}
    {projectId && <div className="kode-studio-columns">
      <section className="kode-studio-card" aria-labelledby="kode-editor-heading"><h2 id="kode-editor-heading"><FileCode2 size={20}/> File editor</h2><p className="kode-studio-help">Changes affect only the uploaded project snapshot. Preview and approve every edit.</p>
        <div className="kode-studio-new-file"><input aria-label="New relative file path" placeholder="src/example.py" value={newPath} onChange={event => setNewPath(event.target.value)}/><button type="button" disabled={working || !newPath.trim()} onClick={prepareNewFile}>New file</button></div>
        <div className="kode-studio-files" aria-label="Project files">{files.map(file => <button key={file.path} type="button" className={openFile?.path === file.path ? 'selected' : ''} disabled={working} onClick={() => void openSource(file.path)}>{file.path}</button>)}{!files.length && <p>No files in this project.</p>}</div>
        {openFile && <div className="kode-studio-editor"><strong>{openFile.path}</strong><textarea spellCheck={false} aria-label="Source code editor" value={draft} onChange={event => { setDraft(event.target.value); setPreview(null) }} rows={15} maxLength={524288} disabled={working}/><div className="kode-studio-actions"><button type="button" disabled={working || (openFile.content === draft)} onClick={() => void createPreview()}>{working ? 'Checking…' : 'Preview changes'}</button><button type="button" className="kode-secondary" disabled={working || openFile.content === draft} onClick={() => { setDraft(openFile.content); setPreview(null) }}>Discard draft</button></div></div>}
        {openFile?.sha256 && <div className="kode-studio-ai-edit"><h3><Sparkles size={16}/> Suggest a change with local AI</h3><textarea rows={3} aria-label="Instructions for AI code edit" placeholder="Explain the change you want..." value={instruction} maxLength={2000} onChange={event => setInstruction(event.target.value)} disabled={generating}/><div className="kode-studio-actions"><button type="button" disabled={!aiReady || working || generating || instruction.trim().length < 5} onClick={() => void suggestEdit()}>{generating ? 'Generating…' : 'Suggest full-file edit'}</button>{generating && <button type="button" className="kode-secondary" onClick={() => void cancelSuggestion()}>Cancel</button>}</div>{!aiReady && <p>Connect Ollama to enable suggestions. Manual editing works offline.</p>}{suggestion && <div className="kode-studio-suggestion"><h3>AI suggestion — not yet applied</h3><pre tabIndex={0}>{suggestion}</pre><div className="kode-studio-actions"><button type="button" disabled={verifying} onClick={() => void verifySuggestion()}>{verifying ? "Verifying in Docker…" : "Auto-Verify & Repair (up to 3 retries)"}</button>{verifying && <button type="button" className="kode-secondary" onClick={() => void cancelVerification()}>Cancel verification</button>}</div>{verifyJob && <div className="kode-studio-verification" role="status"><strong>Verification: {verifyJob.status} · attempt {verifyJob.attempt}</strong><p>{verifyJob.verification?.total ?? 0} tests reported. {verifyJob.verification?.reason || ""}</p>{verifyJob.verification?.failures?.map((failure, i) => <pre key={i}>{failure}</pre>)}{verifyJob.error && <p>{verifyJob.error}</p>}</div>}<div className="kode-studio-actions"><button type="button" onClick={() => { if (draft !== openFile.content && !window.confirm('Replace your unsaved draft with the AI suggestion?')) return; setDraft(suggestion); setPreview(null); setSuggestion('') }}>Use as editable draft</button><button type="button" className="kode-secondary" onClick={() => setSuggestion('')}>Reject suggestion</button></div></div>}</div>}
        {preview && <div className="kode-studio-diff"><h3>Review proposed diff</h3><pre tabIndex={0}>{preview.diff}</pre>{preview.truncated && <p role="alert">Diff is truncated. You cannot apply this preview.</p>}<div className="kode-studio-actions"><button type="button" disabled={working || preview.truncated} onClick={() => void applyPreview()}><Check size={15}/> Approve &amp; apply</button><button type="button" className="kode-secondary" onClick={() => setPreview(null)}>Reject</button></div></div>}
      </section>

    </div>}
  </main>
}
