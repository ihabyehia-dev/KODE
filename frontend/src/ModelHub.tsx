
import { useCallback, useEffect, useRef, useState } from 'react'
import {
  AlertTriangle,
  CheckCircle2,
  Cpu,
  Download,
  Info,
  LoaderCircle,
  Play,
  RefreshCw,
  ScanSearch,
  Square,
} from 'lucide-react'
import './ModelHub.css'

type GPU = {
  name: string
  memory_gb: number | null
}

type Hardware = {
  operating_system: string
  cpu_threads: number | null
  ram_gb: number | null
  gpus: GPU[]
}

type Recommendation = {
  tier: string
  model: string
  description: string
  estimated_memory_gb: number
  fits_gpu: boolean | null
  fits_ram: boolean | null
  warning: string | null
  rank: number
  installed: boolean
  reason: string
}

type ModelHubResponse = {
  hardware: Hardware
  recommendations: Recommendation[]
  installed_models?: string[]
}

type DownloadState = {
  model: string
  status: 'idle' | 'downloading' | 'cancelling' | 'completed' | 'cancelled' | 'failed'
  message: string
  completed: number
  total: number
  percentage: number
  error: string
}

type ModelHubProps = {
  activeModel?: string
  chatBusy?: boolean
  onActivate?: (model: string) => void
  onInstalled?: () => Promise<void>
}

const ACTIVE_STATES = ['downloading', 'cancelling']

async function apiRequest<T>(path: string, options?: RequestInit): Promise<T> {
  const response = await fetch(path, { cache: 'no-store', ...options })
  const data: unknown = await response.json()

  if (!response.ok) {
    const detail =
      data !== null &&
      typeof data === 'object' &&
      'detail' in data &&
      typeof data.detail === 'string'
        ? data.detail
        : `Request failed (HTTP ${response.status}).`

    throw new Error(detail)
  }

  return data as T
}

export default function ModelHub({
  activeModel,
  chatBusy = false,
  onActivate,
  onInstalled,
}: ModelHubProps) {
  const [result, setResult] = useState<ModelHubResponse | null>(null)
  const [scanning, setScanning] = useState(false)
  const [error, setError] = useState('')
  const [busyAction, setBusyAction] = useState(false)
  const [download, setDownload] = useState<DownloadState | null>(null)
  const [installedModels, setInstalledModels] = useState<string[]>([])
  const completionHandled = useRef(false)

  const refreshInstalled = useCallback(async () => {
    const status = await apiRequest<{ models: string[] }>('/api/ai/status')
    const models = Array.isArray(status.models) ? status.models : []
    setInstalledModels(models)
    return models
  }, [])

  const refreshDownload = useCallback(async () => {
    const state = await apiRequest<DownloadState>('/api/ai/models/download')
    setDownload(state)
    return state
  }, [])

  useEffect(() => {
    let disposed = false

    const poll = async () => {
      try {
        const state = await apiRequest<DownloadState>('/api/ai/models/download')
        if (disposed) return

        setDownload(state)
        if (state.status === 'completed' && !completionHandled.current) {
          completionHandled.current = true
          void refreshInstalled().then(() => onInstalled?.()).catch(() => undefined)
        } else if (state.status !== 'completed') {
          completionHandled.current = false
        }
      } catch {
        // A temporarily unavailable backend should not erase the last progress.
      }
    }

    void poll()
    const interval = window.setInterval(() => void poll(), 1000)

    return () => {
      disposed = true
      window.clearInterval(interval)
    }
  }, [onInstalled, refreshInstalled])

  useEffect(() => {
    void refreshInstalled().catch(() => undefined)
  }, [refreshInstalled])

  const scanHardware = async () => {
    if (scanning) return

    setScanning(true)
    setError('')

    try {
      const data = await apiRequest<ModelHubResponse>(
        '/api/ai/hardware/recommendations',
        { method: 'POST' },
      )

      if (!data || !data.hardware || !Array.isArray(data.recommendations)) {
        throw new Error('Invalid hardware scan response.')
      }

      setResult(data)
      setInstalledModels(data.installed_models ?? [])
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Hardware scan failed.')
    } finally {
      setScanning(false)
    }
  }

  const installModel = async (model: string) => {
    if (busyAction) return

    setBusyAction(true)
    setError('')

    try {
      const state = await apiRequest<DownloadState>('/api/ai/models/install', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ model }),
      })
      setDownload(state)
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Installation failed.')
      await refreshDownload().catch(() => undefined)
    } finally {
      setBusyAction(false)
    }
  }

  const cancelDownload = async () => {
    if (busyAction) return

    setBusyAction(true)
    setError('')

    try {
      const state = await apiRequest<DownloadState>('/api/ai/models/cancel', {
        method: 'POST',
      })
      setDownload(state)
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Cancellation failed.')
    } finally {
      setBusyAction(false)
    }
  }

  const activateModel = async (model: string) => {
    if (chatBusy || busyAction) return

    setBusyAction(true)
    setError('')

    try {
      const models = await refreshInstalled()
      if (!models.includes(model)) {
        throw new Error('This model is not installed in Ollama.')
      }
      if (!onActivate) {
        throw new Error('Model activation is not connected to KODE AI yet.')
      }
      onActivate(model)
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Activation failed.')
    } finally {
      setBusyAction(false)
    }
  }

  const downloading = download !== null &&
    ACTIVE_STATES.includes(download.status)

  return (
    <section className="kode-model-hub" aria-labelledby="kode-model-hub-heading">
      <div className="kode-model-hub-header">
        <div>
          <span className="kode-model-hub-eyebrow">LOCAL AI SETUP</span>
          <h2 id="kode-model-hub-heading">
            <Cpu size={21} /> Model Hub
          </h2>
          <p>
            Discover coding models ranked for your computer.
            Hardware information stays local.
          </p>
        </div>

        <button
          type="button"
          className="kode-model-scan"
          disabled={scanning}
          onClick={() => void scanHardware()}
        >
          {scanning
            ? <LoaderCircle size={17} className="spin" />
            : <ScanSearch size={17} />}
          {scanning ? 'Scanning...' : result ? 'Scan Again' : 'Scan My Hardware'}
        </button>
      </div>

      {error && <p className="kode-model-error" role="alert">{error}</p>}

      {download && downloading && (
        <div className="kode-model-download-panel" role="status">
          <div className="kode-model-download-heading">
            <strong>
              <LoaderCircle size={17} className="spin" />
              {download.status === 'cancelling'
                ? 'Stopping download'
                : `Installing ${download.model}`}
            </strong>
            <span>{download.percentage.toFixed(1)}%</span>
          </div>

          <div
            className="kode-model-progress-track"
            role="progressbar"
            aria-label={`${download.model} download progress`}
            aria-valuemin={0}
            aria-valuemax={100}
            aria-valuenow={download.percentage}
          >
            <div
              className="kode-model-progress-fill"
              style={{ width: `${Math.max(0, Math.min(100, download.percentage))}%` }}
            />
          </div>

          <p>{download.message || 'Preparing download...'}</p>

          {download.status === 'downloading' && (
            <button
              type="button"
              className="kode-model-action kode-model-action-danger"
              disabled={busyAction}
              onClick={() => void cancelDownload()}
            >
              <Square size={15} /> Cancel download
            </button>
          )}
        </div>
      )}

      {download?.status === 'failed' && (
        <p className="kode-model-error" role="alert">
          {download.model}: {download.error || download.message}
        </p>
      )}

      {!result && !scanning && (
        <p className="kode-model-empty">
          No hardware scan has been performed.
          Click the button above to receive personalized recommendations.
        </p>
      )}

      {result && (
        <>
          <div className="kode-hardware-summary">
            <div>
              <span>Operating system</span>
              <strong>{result.hardware.operating_system}</strong>
            </div>
            <div>
              <span>CPU threads</span>
              <strong>{result.hardware.cpu_threads ?? 'Unknown'}</strong>
            </div>
            <div>
              <span>System RAM</span>
              <strong>
                {result.hardware.ram_gb === null
                  ? 'Unknown'
                  : `${result.hardware.ram_gb} GB`}
              </strong>
            </div>
            <div>
              <span>Graphics hardware</span>
              <strong>
                {result.hardware.gpus.length
                  ? result.hardware.gpus
                      .map(gpu =>
                        `${gpu.name}${
                          gpu.memory_gb === null
                            ? ''
                            : ` (${gpu.memory_gb} GB VRAM)`
                        }`,
                      )
                      .join(', ')
                  : 'Not detected'}
              </strong>
            </div>
          </div>

          <h3 className="kode-model-section-title">Ranked coding models</h3>

          <p className="kode-model-subtitle">
            Ranked by estimated coding suitability, GPU performance,
            available system RAM, and installation status.
            Higher rank means a better estimated overall fit.
          </p>

          <div className="kode-model-grid kode-model-ranked-grid">
            {result.recommendations.map(item => {
              const installed = installedModels.includes(item.model)
              const isCurrentDownload = download?.model === item.model
              const isActive = activeModel === item.model && installed
              const canRetry = isCurrentDownload &&
                (download.status === 'failed' || download.status === 'cancelled')

              return (
                <article
                  key={item.model}
                  className={`kode-model-card kode-model-ranked-card ${
                    item.rank === 1 ? 'is-selected' : ''
                  }`}
                >
                  <div className="kode-model-card-top">
                    <strong>
                      #{item.rank} {item.rank === 1 ? 'Best overall fit' : item.tier}
                    </strong>
                    {item.rank === 1 && <CheckCircle2 size={19} />}
                  </div>

                  <span className="kode-model-name">{item.model}</span>

                  <span className={
                    installed ? 'kode-model-compatible' : 'kode-model-memory'
                  }>
                    {installed ? 'Installed in Ollama' : 'Not installed'}
                  </span>

                  <span className="kode-model-description">
                    {item.description}
                  </span>

                  <span className="kode-model-memory">
                    Estimated memory: {item.estimated_memory_gb} GB
                  </span>

                  <div className="kode-model-compatibility">
                    <span className={
                      item.fits_ram === false
                        ? 'kode-model-warning'
                        : 'kode-model-compatible'
                    }>
                      {item.fits_ram === false
                        ? <AlertTriangle size={15} />
                        : item.fits_ram === true
                          ? <CheckCircle2 size={15} />
                          : <Info size={15} />}
                      {item.fits_ram === true
                        ? 'Estimated to fit system RAM'
                        : item.fits_ram === false
                          ? 'May exceed system RAM budget'
                          : 'System RAM compatibility unknown'}
                    </span>

                    <span className={
                      item.fits_gpu === false
                        ? 'kode-model-warning'
                        : 'kode-model-compatible'
                    }>
                      {item.fits_gpu === false
                        ? <AlertTriangle size={15} />
                        : item.fits_gpu === true
                          ? <CheckCircle2 size={15} />
                          : <Info size={15} />}
                      {item.fits_gpu === true
                        ? 'Estimated to fit GPU VRAM'
                        : item.fits_gpu === false
                          ? 'May require CPU offloading'
                          : 'GPU compatibility unknown'}
                    </span>
                  </div>

                  <span className="kode-model-description">
                    {item.reason}
                  </span>

                  {item.warning && (
                    <span className="kode-model-warning">
                      <AlertTriangle size={15} />
                      {item.warning}
                    </span>
                  )}

                  <div className="kode-model-actions">
                    {installed ? (
                      <button
                        type="button"
                        className={`kode-model-action ${
                          isActive ? 'kode-model-action-active' : 'kode-model-action-primary'
                        }`}
                        disabled={isActive || chatBusy || busyAction || !onActivate}
                        onClick={() => void activateModel(item.model)}
                      >
                        {isActive
                          ? <CheckCircle2 size={15} />
                          : <Play size={15} />}
                        {isActive ? 'Active model' : 'Activate'}
                      </button>
                    ) : (
                      <button
                        type="button"
                        className="kode-model-action kode-model-action-primary"
                        disabled={downloading || busyAction}
                        onClick={() => void installModel(item.model)}
                      >
                        {canRetry
                          ? <RefreshCw size={15} />
                          : <Download size={15} />}
                        {canRetry ? 'Retry / Resume' : 'Install'}
                      </button>
                    )}
                  </div>
                </article>
              )
            })}
          </div>

          <p className="kode-model-footnote">
            Rankings are heuristic estimates, not measured benchmarks.
            Memory requirements vary with quantization, context length,
            and runtime configuration. Downloads are initiated only when
            you choose Install. Retry may reuse layers cached by Ollama.
          </p>
        </>
      )}
    </section>
  )
}
