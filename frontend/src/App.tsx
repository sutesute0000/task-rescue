import { useMemo, useState } from 'react'
import {
  AlertTriangle,
  Clock,
  RefreshCcw,
  Sparkles,
  Star,
  ChevronRight,
} from 'lucide-react'

type Severity = 'critical' | 'warn' | 'info'

type DashboardView = {
  selected_log: { slot: string; log_file: string; timestamp: string }
  log_slots: Array<{ slot: '09:00' | '12:00' | '15:00'; log_file: string; timestamp: string; available: boolean }>
  stagnation_panel: {
    summary: { stagnant_count: number; median_response_minutes: number; mad_minutes: number; sample_size: number }
    items: Array<{
      thread_id: string
      topic: string
      channel: string
      severity: Severity
      preview_text: string
      ball_holder_name: string
      holding_minutes: number
      robust_z: number
    }>
  }
  expertise_panel: {
    topics: string[]
    selected_topic: string
    ranking: Array<{
      rank: number
      user_id: string
      display_name: string
      pagerank: number
      total_helps: number
      top_topics: Array<{ topic: string; color: string; score: number; helps: number }>
    }>
  }
  agent_panel: { last_rescue: any | null }
}

const API_BASE = '/api'

async function fetchDashboard(slot: '09:00' | '12:00' | '15:00'): Promise<DashboardView> {
  const res = await fetch(`${API_BASE}/dashboard`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ slot }),
  })
  if (!res.ok) {
    const txt = await res.text()
    throw new Error(txt || 'Failed to load dashboard')
  }
  return res.json()
}

function cn(...xs: Array<string | false | null | undefined>) {
  return xs.filter(Boolean).join(' ')
}

function severityBadge(sev: Severity) {
  if (sev === 'critical') return { label: 'Critical', cls: 'bg-red-500/15 text-red-300 border-red-500/30' }
  if (sev === 'warn') return { label: 'Warn', cls: 'bg-orange-500/15 text-orange-300 border-orange-500/30' }
  return { label: 'Info', cls: 'bg-slate-500/15 text-slate-300 border-slate-500/30' }
}

function topicChipColor(topic: string) {
  const m: Record<string, string> = {
    Backend: 'bg-blue-500/20 text-blue-200 border-blue-500/30',
    Security: 'bg-red-500/20 text-red-200 border-red-500/30',
    Frontend: 'bg-green-500/20 text-green-200 border-green-500/30',
    Infrastructure: 'bg-purple-500/20 text-purple-200 border-purple-500/30',
    Database: 'bg-yellow-500/20 text-yellow-200 border-yellow-500/30',
    General: 'bg-slate-500/15 text-slate-200 border-slate-500/30',
  }
  return m[topic] || 'bg-slate-500/15 text-slate-200 border-slate-500/30'
}

function pillColor(color: string) {
  const m: Record<string, string> = {
    blue: 'bg-blue-500/20 border-blue-500/30 text-blue-200',
    red: 'bg-red-500/20 border-red-500/30 text-red-200',
    green: 'bg-green-500/20 border-green-500/30 text-green-200',
    purple: 'bg-purple-500/20 border-purple-500/30 text-purple-200',
    yellow: 'bg-yellow-500/20 border-yellow-500/30 text-yellow-200',
  }
  return m[color] || 'bg-slate-500/15 border-slate-500/30 text-slate-200'
}

export default function App() {
  const [activeTab, setActiveTab] = useState<'analysis' | 'expertise' | 'traces'>('expertise')
  const [slot, setSlot] = useState<'09:00' | '12:00' | '15:00'>('12:00')
  const [dash, setDash] = useState<DashboardView | null>(null)
  const [loading, setLoading] = useState(false)
  const [err, setErr] = useState<string | null>(null)

  const load = async (s: '09:00' | '12:00' | '15:00') => {
    setLoading(true)
    setErr(null)
    try {
      const d = await fetchDashboard(s)
      setDash(d)
    } catch (e: any) {
      setErr(e?.message ?? 'error')
    } finally {
      setLoading(false)
    }
  }

  const reset = () => {
    setDash(null)
    setErr(null)
    setActiveTab('expertise')
  }

  const selectedTs = useMemo(() => {
    if (!dash?.selected_log?.timestamp) return '未選択'
    try {
      return new Date(dash.selected_log.timestamp).toLocaleString('ja-JP')
    } catch {
      return dash.selected_log.timestamp
    }
  }, [dash])

  return (
    <div className="min-h-screen bg-gradient-to-b from-slate-950 via-slate-950 to-slate-900 text-slate-100">
      {/* TopBar */}
      <div className="border-b border-white/10">
        <div className="mx-auto max-w-7xl px-6 py-5 flex items-center justify-between">
          <div className="flex items-center gap-3">
            <div className="h-10 w-10 rounded-2xl bg-gradient-to-br from-violet-600 to-indigo-600 flex items-center justify-center shadow-lg shadow-violet-600/20">
              <Sparkles className="h-5 w-5" />
            </div>
            <div>
              <div className="text-xl font-semibold tracking-tight">Task Rescue Agent</div>
              <div className="text-sm text-slate-400">ADK Multi-Agent System for Stagnation Detection</div>
            </div>
          </div>

          <div className="flex items-center gap-3">
            <div className="px-3 py-1.5 rounded-xl bg-white/5 border border-white/10 text-sm text-slate-200">
              {selectedTs}
            </div>
            <button
              onClick={reset}
              className="px-3 py-1.5 rounded-xl bg-white/5 hover:bg-white/10 border border-white/10 text-sm flex items-center gap-2"
              title="リセット"
            >
              <RefreshCcw className="h-4 w-4" />
              リセット
            </button>
          </div>
        </div>
      </div>

      <div className="mx-auto max-w-7xl px-6 py-6 space-y-6">
        {err && (
          <div className="rounded-2xl border border-red-500/30 bg-red-500/10 px-4 py-3 text-red-200">
            {err}
          </div>
        )}

        {/* Log Selector */}
        <div className="rounded-2xl border border-white/10 bg-white/5 p-5">
          <div className="flex items-start justify-between gap-4">
            <div>
              <div className="text-base font-semibold flex items-center gap-2">
                <span className="inline-block h-2 w-2 rounded-full bg-slate-300/60" />
                ログファイル選択
              </div>
              <div className="text-sm text-slate-400 mt-1">3時間ごとのログデータを選択して読み込みます</div>
            </div>

            <div className="flex items-center gap-2">
              {(['09:00', '12:00', '15:00'] as const).map((s) => {
                const active = slot === s
                return (
                  <button
                    key={s}
                    onClick={() => {
                      setSlot(s)
                      load(s)
                    }}
                    disabled={loading}
                    className={cn(
                      'px-5 py-2 rounded-xl border text-sm font-semibold transition',
                      active
                        ? 'bg-blue-500/30 border-blue-500/40 text-blue-100'
                        : 'bg-white/5 border-white/10 text-slate-200 hover:bg-white/10'
                    )}
                  >
                    {s}
                  </button>
                )
              })}
            </div>
          </div>
        </div>

        {/* Tabs */}
        <div className="flex items-center gap-2">
          {[
            { k: 'analysis', label: 'Analysis Panel' },
            { k: 'expertise', label: 'Expertise Graph' },
            { k: 'traces', label: 'Agent Traces' },
          ].map((t) => {
            const active = activeTab === (t.k as any)
            return (
              <button
                key={t.k}
                onClick={() => setActiveTab(t.k as any)}
                className={cn(
                  'px-4 py-2 rounded-xl border text-sm transition',
                  active
                    ? 'bg-white/10 border-blue-500/40 text-white shadow-[0_0_0_2px_rgba(59,130,246,0.25)]'
                    : 'bg-white/5 border-white/10 text-slate-300 hover:bg-white/10'
                )}
              >
                {t.label}
              </button>
            )
          })}
        </div>

        {/* Main */}
        <div className="grid grid-cols-12 gap-6">
          {/* Left */}
          <div className="col-span-12 lg:col-span-4 space-y-4">
            <div className="rounded-2xl border border-white/10 bg-white/5 p-5">
              <div className="flex items-center gap-2">
                <AlertTriangle className="h-5 w-5 text-orange-300" />
                <div className="font-semibold">Stagnation Indicator</div>
              </div>

              <div className="text-sm text-slate-400 mt-1">
                滞留検知されたスレッド（{dash?.stagnation_panel?.summary?.stagnant_count ?? 0}件）
              </div>

              <div className="mt-4 rounded-xl border border-white/10 bg-white/5 p-3 text-sm">
                <div className="flex items-center justify-between">
                  <div className="text-slate-400">中央値応答時間</div>
                  <div className="font-semibold">
                    {dash ? `${dash.stagnation_panel.summary.median_response_minutes.toFixed(1)}分` : '-'}
                  </div>
                </div>
                <div className="flex items-center justify-between mt-2">
                  <div className="text-slate-400">MAD（中央値絶対偏差）</div>
                  <div className="font-semibold">
                    {dash ? `${dash.stagnation_panel.summary.mad_minutes.toFixed(2)}` : '-'}
                  </div>
                </div>
                <div className="flex items-center justify-between mt-2">
                  <div className="text-slate-400">サンプルサイズ</div>
                  <div className="font-semibold">{dash ? dash.stagnation_panel.summary.sample_size : '-'}</div>
                </div>
              </div>

              <div className="mt-4 space-y-3">
                {(dash?.stagnation_panel?.items ?? []).map((it) => {
                  const sev = severityBadge(it.severity)
                  return (
                    <div key={it.thread_id} className="rounded-2xl border border-white/10 bg-white/5 p-4">
                      <div className="flex items-center justify-between">
                        <div className="flex items-center gap-2">
                          <span className={cn('px-2 py-1 text-xs rounded-full border', topicChipColor(it.topic))}>
                            {it.topic}
                          </span>
                          <span className={cn('px-2 py-1 text-xs rounded-full border', sev.cls)}>{sev.label}</span>
                        </div>
                        <div className="text-sm text-slate-300 font-semibold">{it.thread_id}</div>
                      </div>

                      <div className="mt-3 text-sm text-slate-200">{it.preview_text}</div>

                      <div className="mt-3 flex items-center justify-between text-sm text-slate-400">
                        <div className="flex items-center gap-2">
                          <span className="text-slate-500">👤</span>
                          <span>{it.ball_holder_name}</span>
                        </div>
                        <div className="flex items-center gap-2">
                          <Clock className="h-4 w-4" />
                          <span className="text-slate-200 font-semibold">{Math.round(it.holding_minutes)}分滞留</span>
                        </div>
                      </div>

                      <div className="mt-3">
                        <div className="text-xs text-slate-500 mb-1">Robust Z-score</div>
                        <div className="h-2 rounded-full bg-white/10 overflow-hidden">
                          <div
                            className="h-2 bg-red-500/60"
                            style={{ width: `${Math.min(100, Math.max(0, it.robust_z * 8))}%` }}
                          />
                        </div>
                        <div className="mt-1 text-right text-xs text-red-300 font-semibold">{it.robust_z.toFixed(2)}</div>
                      </div>
                    </div>
                  )
                })}

                {!dash && <div className="text-sm text-slate-500 text-center py-10">上のボタンでログを選択してください</div>}
              </div>
            </div>
          </div>

          {/* Right */}
          <div className="col-span-12 lg:col-span-8">
            {activeTab === 'expertise' && (
              <div className="rounded-2xl border border-white/10 bg-white/5 p-5">
                <div className="font-semibold">専門性グラフ（PageRank）</div>
                <div className="text-sm text-slate-400 mt-1">メンバーのトピック別専門性スコア</div>

                <div className="mt-4 flex flex-wrap gap-2">
                  {(dash?.expertise_panel?.topics ?? []).map((t) => (
                    <span key={t} className={cn('px-3 py-1 text-xs rounded-full border', topicChipColor(t))}>
                      {t}
                    </span>
                  ))}
                </div>

                <div className="mt-5 space-y-4">
                  {(dash?.expertise_panel?.ranking ?? []).map((u) => (
                    <div key={u.user_id} className="rounded-2xl border border-white/10 bg-white/5 p-4">
                      <div className="flex items-center justify-between">
                        <div className="flex items-center gap-3">
                          <div className="h-9 w-9 rounded-full bg-white/10 flex items-center justify-center font-semibold">{u.rank}</div>
                          <div>
                            <div className="font-semibold">{u.display_name}</div>
                            <div className="text-xs text-slate-500">{u.user_id}</div>
                          </div>
                        </div>

                        <div className="text-right">
                          <div className="flex items-center justify-end gap-2 text-amber-200 font-semibold">
                            <Star className="h-4 w-4" />
                            {u.pagerank.toFixed(3)}
                          </div>
                          <div className="text-xs text-slate-500">{u.total_helps} helps</div>
                        </div>
                      </div>

                      <div className="mt-4 space-y-2">
                        {u.top_topics.map((tt) => (
                          <div key={tt.topic}>
                            <div className="flex items-center justify-between text-sm">
                              <div className="flex items-center gap-2">
                                <span className={cn('px-2 py-0.5 text-xs rounded-full border', pillColor(tt.color))}>
                                  {tt.topic}
                                </span>
                                <span className="text-xs text-slate-500">{tt.helps} helps</span>
                              </div>
                              <div className="text-sm text-slate-200 font-semibold">{tt.score.toFixed(4)}</div>
                            </div>
                            <div className="mt-1 h-2 rounded-full bg-white/10 overflow-hidden">
                              <div className="h-2 bg-blue-500/60" style={{ width: `${Math.min(100, Math.max(0, tt.score * 100))}%` }} />
                            </div>
                          </div>
                        ))}
                      </div>
                    </div>
                  ))}

                  {!dash && <div className="text-sm text-slate-500 text-center py-10">ログ読み込み後にランキングが表示されます</div>}
                </div>
              </div>
            )}

            {activeTab === 'analysis' && (
              <div className="rounded-2xl border border-white/10 bg-white/5 p-5">
                <div className="font-semibold">Analysis Panel</div>
                <div className="text-sm text-slate-400 mt-1">ここに詳細分析（全スレッド・指標など）を載せる</div>
                <div className="mt-6 text-sm text-slate-500 flex items-center gap-2">
                  <ChevronRight className="h-4 w-4" />
                  まずはスクショUI優先で最小表示
                </div>
              </div>
            )}

            {activeTab === 'traces' && (
              <div className="rounded-2xl border border-white/10 bg-white/5 p-5">
                <div className="font-semibold">Agent Traces</div>
                <div className="text-sm text-slate-400 mt-1">`/api/rescue` 実行結果をここに出す設計</div>
              </div>
            )}
          </div>
        </div>

        {loading && <div className="text-sm text-slate-400">読み込み中...</div>}
      </div>
    </div>
  )
}
