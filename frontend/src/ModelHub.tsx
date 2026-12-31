import { useState } from 'react'
import { AlertTriangle, CheckCircle2, Cpu, LoaderCircle, ScanSearch } from 'lucide-react'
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
  warning: string | null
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
  const [selectedTier, setSelectedTier] = useState('Balanced')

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
          <h2 id="kode-model-hub-heading"><Cpu size={21} /> Model Hub</h2>
          <p>Find coding models suited to your computer. Hardware details stay local.</p>
        </div>

        <button
          type="button"
          className="kode-model-scan"
          disabled={scanning}
          onClick={() => void scanHardware()}
        >
          {scanning ? <LoaderCircle size={17} className="spin" /> : <ScanSearch size={17} />}
          {scanning ? 'Scanning...' : result ? 'Scan Again' : 'Scan My Hardware'}
        </button>
      </div>

      {error && <p className="kode-model-error" role="alert">{error}</p>}

      {!result && !scanning && (
        <p className="kode-model-empty">
          No hardware scan has been performed. Click the button above to get started.
        </p>
      )}

      {result && (
        <>
          <div className="kode-hardware-summary">
            <div><span>Operating system</span><strong>{result.hardware.operating_system}</strong></div>
            <div><span>CPU threads</span><strong>{result.hardware.cpu_threads ?? 'Unknown'}</strong></div>
            <div><span>System RAM</span><strong>{result.hardware.ram_gb === null ? 'Unknown' : `${result.hardware.ram_gb} GB`}</strong></div>
            <div>
              <span>Graphics hardware</span>
              <strong>
                {result.hardware.gpus.length
                  ? result.hardware.gpus.map(gpu => `${gpu.name}${gpu.memory_gb === null ? '' : ` (${gpu.memory_gb} GB)`}`).join(', ')
                  : 'Not detected'}
              </strong>
            </div>
          </div>

          <h3 className="kode-model-section-title">Recommended coding models</h3>
          <p className="kode-model-subtitle">
            Select a performance tier. Model installation and activation will be available in a future update.
          </p>

          <div className="kode-model-grid">
            {result.recommendations.map(item => (
              <button
                key={item.tier}
                type="button"
                className={`kode-model-card ${selectedTier === item.tier ? 'is-selected' : ''}`}
                onClick={() => setSelectedTier(item.tier)}
                aria-pressed={selectedTier === item.tier}
              >
                <div className="kode-model-card-top">
                  <strong>{item.tier}</strong>
                  {selectedTier === item.tier && <CheckCircle2 size={19} />}
                </div>

                <span className="kode-model-name">{item.model}</span>
                <span className={result.installed_models?.includes(item.model) ? "kode-model-compatible" : "kode-model-memory"}>{result.installed_models?.includes(item.model) ? "Installed in Ollama" : "Not installed"}</span>
                <span className="kode-model-description">{item.description}</span>
                <span className="kode-model-memory">Estimated memory: {item.estimated_memory_gb} GB</span>

                {item.warning && (
                  <span className="kode-model-warning">
                    <AlertTriangle size={15} />
                    {item.warning}
                  </span>
                )}

                {!item.warning && item.fits_gpu === true && (
                  <span className="kode-model-compatible">
                    <CheckCircle2 size={15} /> Estimated to fit GPU memory
                  </span>
                )}
              </button>
            ))}
          </div>

          <p className="kode-model-footnote">
            Memory estimates are approximate. Actual requirements depend on model quantization,
            context length, and available system resources.
          </p>
        </>
      )}
    </section>
  )
}