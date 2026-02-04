import { useEffect, useMemo, useState } from 'react'
import {
  AlertTriangle,
  Clock,
  Users,
  Activity,
  FileText,
  Play,
  CheckCircle,
  XCircle,
  ChevronDown,
  ChevronRight,
  Zap,
  User,
  MessageSquare
} from 'lucide-react'
import { BarChart, Bar, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer } from 'recharts'

type AlertItem = {
  thread_id: string
  topic: string
  target_user: string
  stagnation_minutes: number
  zscore: number
  mu: number
  sigma: number
}

type BatchRunResult = {
  log_file: string
  ingested_threads: number
  ingested_messages: number
  new_topics: number
  edges_added: number
  pagerank_topics_updated: number
  holding_events_added: number
  user_stats_updated: number
  rag_chunks_added: number
  timestamp: string
}

type NextBatchInfo = {
  next_log_file: string | null
  processed_count: number
  total_logs: number
}

type AgentTrace = {
  step: number
  action: string
  agent: string
  tool: string | null
  duration_ms: number | null
  timestamp: string
}

type SBAR = {
  situation: string
  background: string
  assessment: string
  recommendation: string
}

type InterveneResult = {
  thread_id: string
  action: 'ai_answer' | 'expert_escalation'
  self_heal_confidence: number
  answer?: string
  expert?: any
  sbar?: SBAR
  traces?: AgentTrace[]
  total_duration_ms?: number
  topic?: string
}

type Member = {
  id: string
  name: string
  display_name: string
  email: string
  pagerank_score: number
  total_helps: number
}

const API_BASE = ''

async function apiGet<T>(path: string): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`)
  if (!res.ok) throw new Error(`HTTP ${res.status}: ${await res.text()}`)
  return res.json()
}

async function apiPost<T>(path: string, body: any): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body)
  })
  if (!res.ok) throw new Error(`HTTP ${res.status}: ${await res.text()}`)
  return res.json()
}

function Card({
  title,
  icon,
  right,
  children
}: {
  title: string
  icon?: React.ReactNode
  right?: React.ReactNode
  children: React.ReactNode
}) {
  return (
    <div className="rounded-2xl border bg-white shadow-sm">
      <div className="flex items-center justify-between border-b px-5 py-4">
        <div className="flex items-center gap-2">
          {icon}
          <h2 className="text-base font-semibold">{title}</h2>
        </div>
        {right}
      </div>
      <div className="px-5 py-4">{children}</div>
    </div>
  )
}

function AgentTraceView({ traces, totalDuration }: { traces: AgentTrace[]; totalDuration: number }) {
  const [expanded, setExpanded] = useState<Set<number>>(new Set())

  const toggle = (step: number) => {
    const n = new Set(expanded)
    if (n.has(step)) n.delete(step)
    else n.add(step)
    setExpanded(n)
  }

  const color = (agent: string) => {
    const map: Record<string, string> = {
      TaskRescueCoordinator: 'bg-purple-100 text-purple-800',
      SelfHealingAgent: 'bg-emerald-100 text-emerald-800',
      ExpertAssignerAgent: 'bg-amber-100 text-amber-900',
      SBARGeneratorAgent: 'bg-rose-100 text-rose-800'
    }
    return map[agent] || 'bg-slate-100 text-slate-800'
  }

  return (
    <Card
      title="Agent Traces"
      icon={<Activity className="h-5 w-5 text-purple-600" />}
      right={<div className="text-xs text-slate-500">Total: {totalDuration}ms</div>}
    >
      <div className="space-y-2">
        {traces.map((t, i) => (
          <div key={i} className="rounded-xl border">
            <button
              className="flex w-full items-center gap-2 px-4 py-3 text-left hover:bg-slate-50"
              onClick={() => toggle(t.step)}
            >
              {expanded.has(t.step) ? (
                <ChevronDown className="h-4 w-4 text-slate-400" />
              ) : (
                <ChevronRight className="h-4 w-4 text-slate-400" />
              )}
              <span className="w-10 text-xs text-slate-500">#{t.step}</span>
              <span className={`rounded-full px-2 py-1 text-xs font-medium ${color(t.agent)}`}>
                {t.agent}
              </span>
              <span className="flex-1 text-sm">{t.action}</span>
              {t.duration_ms != null && <span className="text-xs text-slate-500">{t.duration_ms}ms</span>}
            </button>

            {expanded.has(t.step) && (
              <div className="px-14 pb-3 text-sm text-slate-600">
                {t.tool && <div className="text-xs">Tool: {t.tool}</div>}
                <div className="mt-1 text-xs text-slate-400">{t.timestamp}</div>
              </div>
            )}
          </div>
        ))}
      </div>
    </Card>
  )
}

export default function App() {
  const [logFiles, setLogFiles] = useState<string[]>([])
  const [selectedLog, setSelectedLog] = useState<string>('')

  const [nextInfo, setNextInfo] = useState<NextBatchInfo | null>(null)
  const [batchResult, setBatchResult] = useState<BatchRunResult | null>(null)

  const [alerts, setAlerts] = useState<AlertItem[]>([])
  const [selectedAlert, setSelectedAlert] = useState<AlertItem | null>(null)

  const [tab, setTab] = useState<'alerts' | 'batch' | 'traces'>('alerts')
  const [loading, setLoading] = useState(false)
  const [running, setRunning] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const [interveneResult, setInterveneResult] = useState<InterveneResult | null>(null)

  useEffect(() => {
    ;(async () => {
      try {
        const data = await apiGet<{ files: string[] }>('/api/logs')
        setLogFiles(data.files)
        if (data.files.length > 0) setSelectedLog(data.files[0])
        const ni = await apiGet<NextBatchInfo>('/api/batch/next')
        setNextInfo(ni)
        const al = await apiGet<{ asof: string; alerts: AlertItem[] }>('/api/execution/alerts?limit=30')
        setAlerts(al.alerts || [])
        if (al.alerts?.length) setSelectedAlert(al.alerts[0])
      } catch (e: any) {
        setError(e.message || String(e))
      }
    })()
  }, [])

  const refreshAlerts = async () => {
    const al = await apiGet<{ asof: string; alerts: AlertItem[] }>('/api/execution/alerts?limit=30')
    setAlerts(al.alerts || [])
    if (al.alerts?.length && !selectedAlert) setSelectedAlert(al.alerts[0])
  }

  const onBatchRun = async () => {
    setRunning(true)
    setError(null)
    setBatchResult(null)
    setInterveneResult(null)
    try {
      // If you want "next" strictly: omit log_file
      const r = await apiPost<any>('/api/batch/run', { log_file: selectedLog || null })
      setBatchResult(r)
      const ni = await apiGet<NextBatchInfo>('/api/batch/next')
      setNextInfo(ni)
      await refreshAlerts()
      setTab('batch')
    } catch (e: any) {
      setError(e.message || String(e))
    } finally {
      setRunning(false)
    }
  }

  const onIntervene = async () => {
    if (!selectedAlert) return
    setLoading(true)
    setError(null)
    setInterveneResult(null)
    try {
      const r = await apiPost<InterveneResult>('/api/execution/intervene', { thread_id: selectedAlert.thread_id })
      setInterveneResult(r)
      setTab('traces')
    } catch (e: any) {
      setError(e.message || String(e))
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="min-h-screen bg-slate-100">
      <header className="border-b bg-white">
        <div className="mx-auto flex max-w-7xl items-center justify-between px-4 py-4">
          <div className="flex items-center gap-3">
            <div className="flex h-10 w-10 items-center justify-center rounded-2xl bg-blue-600 text-white shadow-sm">
              <Zap className="h-6 w-6" />
            </div>
            <div>
              <div className="text-lg font-bold">Task Rescue System</div>
              <div className="text-xs text-slate-500">Learning(Batch) → Execution(Self-Heal/Expert SBAR)</div>
            </div>
          </div>

          <div className="flex items-center gap-2">
            <select
              className="rounded-xl border bg-white px-3 py-2 text-sm"
              value={selectedLog}
              onChange={(e) => setSelectedLog(e.target.value)}
            >
              {logFiles.map((f) => (
                <option key={f} value={f}>
                  {f}
                </option>
              ))}
            </select>

            <button
              onClick={onBatchRun}
              disabled={running || !selectedLog}
              className="rounded-xl bg-blue-600 px-4 py-2 text-sm font-medium text-white hover:bg-blue-700 disabled:opacity-50"
            >
              {running ? 'Batch...' : 'Batch Run'}
            </button>
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-7xl px-4 py-6">
        {error && (
          <div className="mb-4 flex items-center gap-2 rounded-2xl border border-red-200 bg-red-50 p-4 text-sm text-red-700">
            <XCircle className="h-5 w-5" />
            {error}
          </div>
        )}

        <div className="mb-5 flex flex-wrap gap-2">
          <button
            onClick={() => setTab('alerts')}
            className={`rounded-xl px-4 py-2 text-sm font-medium ${
              tab === 'alerts' ? 'bg-blue-600 text-white' : 'bg-white text-slate-700'
            }`}
          >
            Alerts
          </button>
          <button
            onClick={() => setTab('batch')}
            className={`rounded-xl px-4 py-2 text-sm font-medium ${
              tab === 'batch' ? 'bg-blue-600 text-white' : 'bg-white text-slate-700'
            }`}
          >
            Batch
          </button>
          <button
            onClick={() => setTab('traces')}
            className={`rounded-xl px-4 py-2 text-sm font-medium ${
              tab === 'traces' ? 'bg-blue-600 text-white' : 'bg-white text-slate-700'
            }`}
          >
            Result
          </button>
        </div>

        <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
          <div className="space-y-6">
            {tab === 'alerts' && (
              <>
                <Card
                  title="Next Batch"
                  icon={<Clock className="h-5 w-5 text-slate-700" />}
                  right={
                    nextInfo ? (
                      <div className="text-xs text-slate-500">
                        processed={nextInfo.processed_count}/{nextInfo.total_logs}
                      </div>
                    ) : null
                  }
                >
                  <div className="text-sm text-slate-700">
                    next: <span className="font-semibold">{nextInfo?.next_log_file ?? '(none)'}</span>
                  </div>
                </Card>

                <Card title="Detected Alerts (Z > threshold)" icon={<AlertTriangle className="h-5 w-5 text-orange-500" />}>
                  {alerts.length === 0 ? (
                    <div className="rounded-xl border bg-slate-50 p-6 text-center text-slate-500">なし</div>
                  ) : (
                    <div className="space-y-2">
                      {alerts.map((a) => (
                        <button
                          key={a.thread_id}
                          onClick={() => {
                            setSelectedAlert(a)
                            setInterveneResult(null)
                          }}
                          className={`w-full rounded-xl border p-3 text-left hover:bg-slate-50 ${
                            selectedAlert?.thread_id === a.thread_id
                              ? 'border-blue-300 bg-blue-50'
                              : 'border-slate-200 bg-white'
                          }`}
                        >
                          <div className="font-semibold">{a.topic}</div>
                          <div className="text-xs text-slate-600">
                            thread={a.thread_id} • user={a.target_user} • {a.stagnation_minutes}min • z={a.zscore}
                          </div>
                        </button>
                      ))}
                    </div>
                  )}
                </Card>
              </>
            )}

            {tab === 'batch' && (
              <Card title="Batch Result" icon={<Activity className="h-5 w-5 text-blue-600" />}>
                {!batchResult ? (
                  <div className="rounded-xl border bg-slate-50 p-6 text-center text-slate-500">未実行</div>
                ) : (
                  <div className="space-y-2 text-sm">
                    <div>log_file: <span className="font-semibold">{batchResult.log_file}</span></div>
                    <div>threads: {batchResult.ingested_threads} / messages: {batchResult.ingested_messages}</div>
                    <div>edges_added: {batchResult.edges_added} / pagerank_topics_updated: {batchResult.pagerank_topics_updated}</div>
                    <div>holding_events_added: {batchResult.holding_events_added} / user_stats_updated: {batchResult.user_stats_updated}</div>
                    <div>rag_chunks_added: {batchResult.rag_chunks_added}</div>
                    <div className="text-xs text-slate-500">{batchResult.timestamp}</div>
                  </div>
                )}
              </Card>
            )}

            {tab === 'traces' && interveneResult?.traces?.length && (
              <AgentTraceView traces={interveneResult.traces} totalDuration={interveneResult.total_duration_ms || 0} />
            )}

            {tab === 'traces' && !interveneResult && (
              <div className="rounded-2xl border bg-white p-6 text-slate-500 shadow-sm">
                Intervene を実行すると結果が表示されます
              </div>
            )}
          </div>

          <div className="space-y-6">
            <Card
              title="Intervention"
              icon={<MessageSquare className="h-5 w-5 text-slate-700" />}
              right={
                <button
                  onClick={onIntervene}
                  disabled={loading || !selectedAlert}
                  className="inline-flex items-center gap-2 rounded-xl bg-blue-600 px-4 py-2 text-sm font-medium text-white hover:bg-blue-700 disabled:opacity-50"
                >
                  {loading ? (
                    <>
                      <span className="h-4 w-4 animate-spin rounded-full border-2 border-white border-t-transparent" />
                      処理中...
                    </>
                  ) : (
                    <>
                      <Play className="h-4 w-4" />
                      Intervene
                    </>
                  )}
                </button>
              }
            >
              {!selectedAlert ? (
                <div className="text-slate-500">アラートを選択してください</div>
              ) : (
                <div className="grid grid-cols-2 gap-3">
                  <div className="rounded-xl bg-slate-50 p-3">
                    <div className="text-xs text-slate-500">Topic</div>
                    <div className="mt-1 font-semibold">{selectedAlert.topic}</div>
                    <div className="text-xs text-slate-500">{selectedAlert.thread_id}</div>
                  </div>
                  <div className="rounded-xl bg-orange-50 p-3">
                    <div className="text-xs text-slate-500">Stagnation</div>
                    <div className="mt-1 text-lg font-bold text-orange-700">{selectedAlert.stagnation_minutes}分</div>
                    <div className="text-xs text-slate-600">z={selectedAlert.zscore}</div>
                  </div>
                  <div className="rounded-xl bg-slate-50 p-3">
                    <div className="text-xs text-slate-500">Target</div>
                    <div className="mt-1 font-medium">{selectedAlert.target_user}</div>
                  </div>
                  <div className="rounded-xl bg-slate-50 p-3">
                    <div className="text-xs text-slate-500">Baseline</div>
                    <div className="mt-1 text-sm">mu={selectedAlert.mu} / sigma={selectedAlert.sigma}</div>
                  </div>
                </div>
              )}
            </Card>

            {interveneResult && (
              <Card title="Result" icon={<CheckCircle className="h-5 w-5 text-emerald-600" />}>
                <div className="text-sm text-slate-700">
                  action: <span className="font-semibold">{interveneResult.action}</span> / self_heal_confidence:{' '}
                  <span className="font-semibold">{interveneResult.self_heal_confidence?.toFixed?.(2) ?? interveneResult.self_heal_confidence}</span>
                </div>

                {interveneResult.action === 'ai_answer' && (
                  <div className="mt-3 rounded-xl border border-emerald-200 bg-emerald-50 p-4">
                    <div className="font-semibold text-emerald-800">AI回答</div>
                    <div className="mt-2 whitespace-pre-wrap text-sm text-slate-800">{interveneResult.answer}</div>
                  </div>
                )}

                {interveneResult.action === 'expert_escalation' && (
                  <div className="mt-3 rounded-xl border border-orange-200 bg-orange-50 p-4">
                    <div className="font-semibold text-orange-800">専門家エスカレーション</div>
                    {interveneResult.expert?.user_id && (
                      <div className="mt-2 text-sm">
                        expert: <span className="font-semibold">{interveneResult.expert.user_id}</span> (helper_score=
                        {interveneResult.expert.helper_score})
                      </div>
                    )}
                    {interveneResult.sbar && (
                      <div className="mt-3 space-y-3 text-sm">
                        <div>
                          <div className="text-xs font-semibold text-slate-600">S</div>
                          <div className="whitespace-pre-wrap">{interveneResult.sbar.situation}</div>
                        </div>
                        <div>
                          <div className="text-xs font-semibold text-slate-600">B</div>
                          <div className="whitespace-pre-wrap">{interveneResult.sbar.background}</div>
                        </div>
                        <div>
                          <div className="text-xs font-semibold text-slate-600">A</div>
                          <div className="whitespace-pre-wrap">{interveneResult.sbar.assessment}</div>
                        </div>
                        <div>
                          <div className="text-xs font-semibold text-slate-600">R</div>
                          <div className="whitespace-pre-wrap">{interveneResult.sbar.recommendation}</div>
                        </div>
                      </div>
                    )}
                  </div>
                )}
              </Card>
            )}
          </div>
        </div>
      </main>
    </div>
  )
}
