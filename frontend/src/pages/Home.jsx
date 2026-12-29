import { useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { clearAnalyticsHistory, fetchOverviewAnalytics, onSourcesChanged } from '../api.js';

const TYPE_META = {
  pdf: { label: 'PDF Docs', color: '#e11d48', bar: 'bg-rose-500', dot: 'bg-rose-500' },
  url: { label: 'Websites', color: '#2563eb', bar: 'bg-blue-600', dot: 'bg-blue-600' },
  image: { label: 'Images (OCR)', color: '#d97706', bar: 'bg-amber-500', dot: 'bg-amber-500' },
};

const MODE_LABELS = {
  hybrid: { label: 'Smart Mix (Hybrid)', bar: 'bg-emerald-500', pill: 'bg-emerald-50 text-emerald-700' },
  vector: { label: 'Meaning (Vector)', bar: 'bg-blue-500', pill: 'bg-blue-50 text-blue-700' },
  bm25: { label: 'Exact Words (BM25)', bar: 'bg-purple-500', pill: 'bg-purple-50 text-purple-700' },
};

function formatDuration(ms) {
  if (typeof ms !== 'number') return '—';
  if (ms >= 1000) return `${(ms / 1000).toFixed(1)}s`;
  return `${Math.round(ms)} ms`;
}

function formatPercent(val) {
  if (typeof val !== 'number') return '—';
  return `${Math.round(val * 100)}%`;
}

function formatRelativeTime(iso) {
  if (!iso) return '';
  const diffSec = Math.max(0, Math.round((Date.now() - new Date(iso).getTime()) / 1000));
  if (diffSec < 60) return 'Just now';
  if (diffSec < 3600) return `${Math.floor(diffSec / 60)}m ago`;
  if (diffSec < 86400) return `${Math.floor(diffSec / 3600)}h ago`;
  return `${Math.floor(diffSec / 86400)}d ago`;
}

export default function Home() {
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  const loadOverview = useCallback(async () => {
    try {
      setError('');
      const overview = await fetchOverviewAnalytics();
      setData(overview);
    } catch (loadError) {
      setError(loadError.message);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadOverview();
    return onSourcesChanged(loadOverview);
  }, [loadOverview]);

  const handleClearHistory = async () => {
    const confirmed = window.confirm('Clear your saved chat analytics history?');
    if (!confirmed) return;

    try {
      await clearAnalyticsHistory();
      loadOverview();
    } catch (clearError) {
      setError(clearError.message);
    }
  };

  if (loading) {
    return (
      <section className="rounded-xl border border-slate-200 bg-white p-8 text-sm text-slate-500">
        Loading your workspace insights...
      </section>
    );
  }

  const library = data?.library || {};
  const usage = data?.usage || {};
  const byType = library.by_type || {};
  const recentActivity = data?.recent_activity || [];
  const latencyTrend = data?.latency_trend || [];
  const mostQueried = data?.most_queried_sources || [];
  const modeCounts = usage.mode_counts || { hybrid: 0, vector: 0, bm25: 0 };
  const totalModeUses = Math.max(modeCounts.hybrid + modeCounts.vector + modeCounts.bm25, 1);
  const maxSourceUses = Math.max(...mostQueried.map((s) => s.count), 1);

  return (
    <section className="space-y-5">
      {/* Compact Hero */}
      <div className="flex flex-col gap-4 rounded-xl border border-slate-200 bg-white p-6 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-ink">Welcome to DevRag</h1>
          <p className="mt-1 text-sm text-slate-600">
            Upload your docs, ask questions, and see how answers are found in real time.
          </p>
        </div>
        <div className="flex shrink-0 flex-wrap gap-2">
          <Link
            to="/upload"
            className="rounded-lg border border-slate-300 px-4 py-2 text-sm font-medium text-slate-700 transition hover:bg-slate-50"
          >
            Upload Docs
          </Link>
          <Link
            to="/chat"
            className="rounded-lg bg-brand px-4 py-2 text-sm font-medium text-white transition hover:bg-blue-700"
          >
            Ask Assistant
          </Link>
        </div>
      </div>

      {error && (
        <div className="rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">
          {error}
        </div>
      )}

      {/* 4 Clean KPI Cards */}
      <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
        <KpiCard
          label="Ready Docs"
          value={library.indexed_sources ?? 0}
          sub={`${library.indexed_chunks ?? 0} searchable parts`}
        />
        <KpiCard
          label="Questions Asked"
          value={usage.total_questions ?? 0}
          sub={
            usage.answer_rate != null
              ? `${formatPercent(usage.answer_rate)} found answers`
              : 'Ask in Chat to start'
          }
        />
        <KpiCard
          label="Avg Match Quality"
          value={formatPercent(usage.avg_similarity)}
          sub={
            usage.hybrid_agreement_rate != null
              ? `${formatPercent(usage.hybrid_agreement_rate)} double-verified`
              : 'Meaning + keyword match'
          }
        />
        <KpiCard
          label="Avg Speed"
          value={formatDuration(usage.avg_latency_ms)}
          sub={
            usage.avg_retrieval_ms != null
              ? `${Math.round(usage.avg_retrieval_ms)} ms search time`
              : 'Search + AI reply'
          }
        />
      </div>

      {/* How Retrieval Works Flow (Real Data) */}
      <div className="rounded-xl border border-slate-200 bg-white p-5">
        <div className="flex items-center justify-between gap-2">
          <div>
            <h2 className="text-sm font-semibold text-slate-900">How Your Assistant Finds Answers</h2>
            <p className="mt-0.5 text-xs text-slate-500">
              Every question goes through 3 simple steps using your uploaded docs.
            </p>
          </div>
          {library.active_source && (
            <span className="hidden rounded-full bg-blue-50 px-3 py-1 text-xs font-medium text-blue-700 sm:inline-block">
              Active: {library.active_source.source_name}
            </span>
          )}
        </div>

        <div className="mt-4 grid gap-3 md:grid-cols-3">
          <PipelineStep
            step="1"
            title="Read Your Docs"
            metric={`${library.indexed_chunks ?? 0} parts`}
            description={`From ${library.indexed_sources ?? 0} ready PDFs, websites, and images.`}
          />
          <PipelineStep
            step="2"
            title="Smart Search"
            metric={usage.avg_retrieval_ms != null ? `${Math.round(usage.avg_retrieval_ms)} ms` : 'Ready'}
            description="Combines meaning search + exact keyword matching."
          />
          <PipelineStep
            step="3"
            title="Verified Answer"
            metric={usage.avg_similarity != null ? `${formatPercent(usage.avg_similarity)} match` : 'Grounded'}
            description="Replies using only matching lines with clickable sources."
          />
        </div>
      </div>

      {/* Visual Row 1: Knowledge Mix + Latency/Modes */}
      <div className="grid gap-4 lg:grid-cols-2">
        <div className="rounded-xl border border-slate-200 bg-white p-5">
          <h2 className="text-sm font-semibold text-slate-900">Knowledge Library</h2>
          <p className="mt-0.5 text-xs text-slate-500">What types of docs are ready to search.</p>

          <div className="mt-5 flex flex-col items-center gap-6 sm:flex-row">
            <DonutChart byType={byType} total={library.indexed_chunks || 0} />

            <div className="w-full flex-1 space-y-3">
              {Object.entries(TYPE_META).map(([key, meta]) => {
                const stats = byType[key] || { sources: 0, chunks: 0 };
                const total = Math.max(library.indexed_chunks || 0, 1);
                const pct = library.indexed_chunks ? Math.round((stats.chunks / total) * 100) : 0;
                return (
                  <div key={key} className="space-y-1">
                    <div className="flex items-center justify-between text-xs">
                      <span className="flex items-center gap-2 font-medium text-slate-700">
                        <span className={`h-2.5 w-2.5 rounded-full ${meta.dot}`} />
                        {meta.label}
                      </span>
                      <span className="text-slate-500">
                        {stats.sources} doc{stats.sources === 1 ? '' : 's'} · {stats.chunks} parts ({pct}%)
                      </span>
                    </div>
                    <div className="h-1.5 overflow-hidden rounded-full bg-slate-100">
                      <div
                        className={`h-full rounded-full ${meta.bar} transition-all`}
                        style={{ width: `${pct}%` }}
                      />
                    </div>
                  </div>
                );
              })}
            </div>
          </div>
        </div>

        <div className="rounded-xl border border-slate-200 bg-white p-5">
          <h2 className="text-sm font-semibold text-slate-900">Search Activity & Speed</h2>
          <p className="mt-0.5 text-xs text-slate-500">
            Search time vs AI reply time across your recent chats.
          </p>

          {latencyTrend.length === 0 ? (
            <EmptyMiniState
              text="No chats recorded yet. Ask a question in Chat to see live speed & search charts."
              ctaTo="/chat"
              ctaLabel="Ask your first question"
            />
          ) : (
            <div className="mt-4 space-y-5">
              <LatencyBars items={latencyTrend} />

              <div className="border-t border-slate-100 pt-4">
                <p className="mb-2 text-[11px] font-semibold uppercase tracking-wide text-slate-500">
                  Search Styles Used
                </p>
                <div className="flex h-2.5 overflow-hidden rounded-full bg-slate-100">
                  {Object.entries(MODE_LABELS).map(([mode, meta]) => {
                    const count = modeCounts[mode] || 0;
                    if (!count) return null;
                    return (
                      <div
                        key={mode}
                        className={`${meta.bar} h-full transition-all`}
                        style={{ width: `${(count / totalModeUses) * 100}%` }}
                        title={`${meta.label}: ${count}`}
                      />
                    );
                  })}
                </div>
                <div className="mt-2 flex flex-wrap gap-3 text-[11px] text-slate-600">
                  {Object.entries(MODE_LABELS).map(([mode, meta]) => (
                    <span key={mode} className="flex items-center gap-1.5">
                      <span className={`h-2 w-2 rounded-full ${meta.bar}`} />
                      {meta.label}: <strong>{modeCounts[mode] || 0}</strong>
                    </span>
                  ))}
                </div>
              </div>
            </div>
          )}
        </div>
      </div>

      {/* Visual Row 2: Recent Chats + Most Referenced Docs */}
      <div className="grid gap-4 lg:grid-cols-3">
        <div className="rounded-xl border border-slate-200 bg-white p-5 lg:col-span-2">
          <div className="flex items-center justify-between gap-2">
            <div>
              <h2 className="text-sm font-semibold text-slate-900">Recent Questions</h2>
              <p className="mt-0.5 text-xs text-slate-500">
                Real history learned automatically from your chats.
              </p>
            </div>
            {recentActivity.length > 0 && (
              <button
                type="button"
                onClick={handleClearHistory}
                className="rounded-md px-2 py-1 text-xs font-medium text-slate-500 hover:bg-slate-100 hover:text-slate-700"
              >
                Clear
              </button>
            )}
          </div>

          {recentActivity.length === 0 ? (
            <EmptyMiniState
              text="Once you chat with your docs, every question, match quality, and source used will show up here."
              ctaTo="/chat"
              ctaLabel="Open Chat"
            />
          ) : (
            <div className="mt-3 divide-y divide-slate-100">
              {recentActivity.map((item) => {
                const modeMeta = MODE_LABELS[item.search_mode] || MODE_LABELS.hybrid;
                return (
                  <div key={item.id} className="flex flex-col gap-1.5 py-3 sm:flex-row sm:items-center sm:justify-between">
                    <div className="min-w-0">
                      <p className="truncate text-sm font-medium text-slate-800">{item.question}</p>
                      <p className="mt-0.5 truncate text-xs text-slate-500">
                        {item.sources_used?.length
                          ? `From: ${item.sources_used.join(', ')}`
                          : 'No matching source found'}
                      </p>
                    </div>
                    <div className="flex shrink-0 flex-wrap items-center gap-1.5 text-[11px]">
                      <span className={`rounded-full px-2 py-0.5 font-medium ${modeMeta.pill}`}>
                        {modeMeta.label.split(' ')[0]}
                      </span>
                      {item.top_similarity != null && (
                        <span className="rounded-full bg-slate-100 px-2 py-0.5 font-medium text-slate-700">
                          {formatPercent(item.top_similarity)} match
                        </span>
                      )}
                      <span className="text-slate-400">
                        {formatDuration(item.total_latency_ms)} · {formatRelativeTime(item.timestamp)}
                      </span>
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </div>

        <div className="rounded-xl border border-slate-200 bg-white p-5">
          <h2 className="text-sm font-semibold text-slate-900">Most Used Docs</h2>
          <p className="mt-0.5 text-xs text-slate-500">Sources referenced most in your answers.</p>

          {mostQueried.length === 0 ? (
            <p className="mt-6 text-xs leading-5 text-slate-400">
              Ask questions in Chat to see which docs help you the most.
            </p>
          ) : (
            <div className="mt-4 space-y-3">
              {mostQueried.map((source) => (
                <div key={source.name} className="space-y-1">
                  <div className="flex items-center justify-between gap-2 text-xs">
                    <span className="truncate font-medium text-slate-700">{source.name}</span>
                    <span className="shrink-0 font-mono text-slate-500">{source.count}</span>
                  </div>
                  <div className="h-2 overflow-hidden rounded-full bg-slate-100">
                    <div
                      className="h-full rounded-full bg-slate-800 transition-all"
                      style={{ width: `${Math.max(10, (source.count / maxSourceUses) * 100)}%` }}
                    />
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
    </section>
  );
}

function KpiCard({ label, value, sub }) {
  return (
    <div className="rounded-xl border border-slate-200 bg-white p-4">
      <p className="text-xs font-medium text-slate-500">{label}</p>
      <p className="mt-1.5 text-2xl font-semibold tracking-tight text-slate-900">{value}</p>
      <p className="mt-1 text-[11px] text-slate-500">{sub}</p>
    </div>
  );
}

function PipelineStep({ step, title, metric, description }) {
  return (
    <div className="rounded-lg border border-slate-100 bg-slate-50/70 p-4">
      <div className="flex items-center justify-between gap-2">
        <span className="flex h-6 w-6 items-center justify-center rounded-full bg-slate-900 text-xs font-semibold text-white">
          {step}
        </span>
        <span className="rounded-full bg-white px-2.5 py-0.5 text-xs font-semibold text-slate-800 shadow-sm ring-1 ring-slate-200">
          {metric}
        </span>
      </div>
      <p className="mt-3 text-sm font-semibold text-slate-900">{title}</p>
      <p className="mt-1 text-xs leading-5 text-slate-600">{description}</p>
    </div>
  );
}

function DonutChart({ byType, total }) {
  const radius = 40;
  const circumference = 2 * Math.PI * radius;
  const safeTotal = Math.max(total, 1);

  let offset = 0;
  const segments = Object.entries(TYPE_META).map(([key, meta]) => {
    const value = byType[key]?.chunks || 0;
    const length = total ? (value / safeTotal) * circumference : 0;
    const segment = { key, color: meta.color, length, offset };
    offset += length;
    return segment;
  });

  return (
    <div className="relative flex h-28 w-28 shrink-0 items-center justify-center">
      <svg viewBox="0 0 100 100" className="h-full w-full -rotate-90">
        <circle cx="50" cy="50" r={radius} fill="none" stroke="#f1f5f9" strokeWidth="14" />
        {total > 0 &&
          segments.map((seg) =>
            seg.length > 0 ? (
              <circle
                key={seg.key}
                cx="50"
                cy="50"
                r={radius}
                fill="none"
                stroke={seg.color}
                strokeWidth="14"
                strokeDasharray={`${seg.length} ${circumference}`}
                strokeDashoffset={-seg.offset}
              />
            ) : null
          )}
      </svg>
      <div className="absolute text-center">
        <p className="text-lg font-semibold leading-none text-slate-900">{total}</p>
        <p className="mt-0.5 text-[10px] text-slate-500">parts</p>
      </div>
    </div>
  );
}

function LatencyBars({ items }) {
  const maxTotal = Math.max(...items.map((item) => item.total_ms || 0), 1);

  return (
    <div>
      <div className="flex h-28 items-end gap-2">
        {items.map((item) => {
          const retrievalPct = ((item.retrieval_ms || 0) / maxTotal) * 100;
          const aiPct = ((item.ai_ms || 0) / maxTotal) * 100;
          return (
            <div
              key={item.id}
              title={`${item.label}... — Search: ${Math.round(item.retrieval_ms)} ms | AI: ${Math.round(item.ai_ms)} ms`}
              className="flex h-full flex-1 flex-col justify-end gap-0.5"
            >
              <div
                className="w-full rounded-t bg-blue-500 transition-all"
                style={{ height: `${Math.max(item.ai_ms ? 6 : 0, aiPct)}%` }}
              />
              <div
                className="w-full rounded-b bg-emerald-500 transition-all"
                style={{ height: `${Math.max(item.retrieval_ms ? 4 : 0, retrievalPct)}%` }}
              />
            </div>
          );
        })}
      </div>
      <div className="mt-2 flex items-center justify-between text-[11px] text-slate-500">
        <div className="flex items-center gap-3">
          <span className="flex items-center gap-1.5">
            <span className="h-2 w-2 rounded-sm bg-emerald-500" /> Search
          </span>
          <span className="flex items-center gap-1.5">
            <span className="h-2 w-2 rounded-sm bg-blue-500" /> AI Reply
          </span>
        </div>
        <span>Last {items.length} chats</span>
      </div>
    </div>
  );
}

function EmptyMiniState({ text, ctaTo, ctaLabel }) {
  return (
    <div className="mt-4 rounded-lg border border-dashed border-slate-200 bg-slate-50/60 px-4 py-6 text-center">
      <p className="text-xs leading-5 text-slate-500">{text}</p>
      {ctaTo && (
        <Link
          to={ctaTo}
          className="mt-3 inline-flex rounded-lg bg-slate-900 px-3 py-1.5 text-xs font-medium text-white hover:bg-slate-800"
        >
          {ctaLabel}
        </Link>
      )}
    </div>
  );
}
