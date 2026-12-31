
import { useState } from 'react'
import {
  AlertTriangle,
  CheckCircle2,
  Cpu,
  Info,
  LoaderCircle,
  ScanSearch,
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

export default function ModelHub() {
  const [result, setResult] = useState<ModelHubResponse | null>(null)
  const [scanning, setScanning] = useState(false)
  const [error, setError] = useState('')

  const scanHardware = async () => {
    if (scanning) return

    setScanning(true)
    setError('')

    try {
      const response = await fetch('/api/ai/hardware/recommendations', {
        method: 'POST',
        cache: 'no-store',
      })

      if (!response.ok) {
        throw new Error(`Hardware scan failed (HTTP ${response.status}).`)
      }

      const data: ModelHubResponse = await response.json()

      if (
        !data ||
        !data.hardware ||
        !Array.isArray(data.recommendations)
      ) {
        throw new Error('Invalid hardware scan response.')
      }

      setResult(data)
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Hardware scan failed.')
    } finally {
      setScanning(false)
    }
  }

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

      {error && (
        <p className="kode-model-error" role="alert">{error}</p>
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

          <h3 className="kode-model-section-title">
            Ranked coding models
          </h3>

          <p className="kode-model-subtitle">
            Ranked by estimated coding suitability, GPU performance,
            available system RAM, and installation status.
            Higher rank means a better estimated overall fit.
          </p>

          <div className="kode-model-grid kode-model-ranked-grid">
            {result.recommendations.map(item => (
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
                  item.installed
                    ? 'kode-model-compatible'
                    : 'kode-model-memory'
                }>
                  {item.installed ? 'Installed in Ollama' : 'Not installed'}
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
              </article>
            ))}
          </div>

          <p className="kode-model-footnote">
            Rankings are heuristic estimates, not measured benchmarks.
            Memory requirements vary with quantization, context length,
            and runtime configuration. Installation and activation
            controls will be added in a future update.
          </p>
        </>
      )}
    </section>
  )
}
