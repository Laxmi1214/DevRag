import { useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { fetchHiringDashboard, onJobsChanged } from '../api.js';

const DECISION_META = {
  shortlist: {
    label: 'Shortlisted',
    pill: 'border border-emerald-200 bg-emerald-50 text-emerald-700',
  },
  human_review: {
    label: 'Review',
    pill: 'border border-amber-200 bg-amber-50 text-amber-700',
  },
  reject: {
    label: 'Rejected',
    pill: 'border border-slate-200 bg-slate-100 text-slate-600',
  },
};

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

  const loadDashboard = useCallback(async () => {
    try {
      setError('');
      const res = await fetchHiringDashboard();
      setData(res);
    } catch (loadError) {
      setError(loadError.message);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadDashboard();
    return onJobsChanged(loadDashboard);
  }, [loadDashboard]);

  if (loading) {
    return (
      <section className="hl-card p-10 text-center text-sm text-slate-500">
        Loading overview...
      </section>
    );
  }

  const summary = data?.summary || {
    total_jobs: 0,
    open_jobs: 0,
    total_candidates: 0,
    queued: 0,
    shortlisted: 0,
    human_review: 0,
    rejected: 0,
    avg_score: null,
    by_source: { apply_link: 0, bulk: 0 },
  };
  const jobs = data?.jobs || [];
  const recentCandidates = data?.recent_candidates || [];
  const totalDecisions = Math.max(
    summary.shortlisted + summary.human_review + summary.rejected + summary.queued,
    1
  );
  const bySource = summary.by_source || { apply_link: 0, bulk: 0 };

  return (
    <section className="space-y-5">
      {/* Crisp Executive Header */}
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="text-2xl font-extrabold tracking-tight text-slate-950">Overview</h1>
          <p className="mt-0.5 text-sm text-slate-500">
            Track open roles, screening progress, and recent candidates.
          </p>
        </div>
        <Link to="/jobs" className="hl-btn-primary shrink-0">
          + Manage Jobs
        </Link>
      </div>

      {error && (
        <div className="rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm font-medium text-rose-700">
          {error}
        </div>
      )}

      {/* 4 Clean KPI Cards */}
      <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
        <KpiCard
          label="Open Jobs"
          value={summary.open_jobs}
          sub={`${summary.total_jobs} total created`}
          bar="bg-blue-600"
        />
        <KpiCard
          label="Applicants"
          value={summary.total_candidates}
          sub={`${summary.shortlisted} shortlisted`}
          bar="bg-slate-900"
        />
        <KpiCard
          label="Needs Review"
          value={summary.human_review}
          sub={summary.queued > 0 ? `${summary.queued} screening now` : 'Flagged for HR'}
          bar="bg-amber-500"
          valueClass={summary.human_review > 0 ? 'text-amber-600' : 'text-slate-950'}
        />
        <KpiCard
          label="Avg Match Score"
          value={summary.avg_score != null ? `${Math.round(summary.avg_score)}%` : '—'}
          sub="Screened resumes"
          bar="bg-emerald-500"
          valueClass={summary.avg_score != null ? 'text-blue-600' : 'text-slate-950'}
        />
      </div>

      {/* Full-Width Clean Screening Funnel */}
      <div className="hl-card p-6">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h2 className="text-sm font-bold text-slate-900">Screening Funnel</h2>
            <p className="mt-0.5 text-xs text-slate-500">
              Distribution across all candidates.
            </p>
          </div>
          {summary.total_candidates > 0 && (
            <div className="flex flex-wrap items-center gap-4 text-xs text-slate-500">
              <span>
                Apply Links: <strong className="font-mono text-slate-900">{bySource.apply_link}</strong>
              </span>
              <span>
                Bulk Uploads: <strong className="font-mono text-slate-900">{bySource.bulk}</strong>
              </span>
            </div>
          )}
        </div>

        {summary.total_candidates === 0 ? (
          <div className="mt-4 rounded-xl border border-dashed border-slate-200 bg-slate-50/70 p-6 text-center">
            <p className="text-xs text-slate-500">
              Create a job and upload resumes (or share its Apply Link) to see your funnel.
            </p>
            <Link to="/jobs" className="hl-btn-primary mt-3 px-3.5 py-1.5 text-xs">
              Create your first job
            </Link>
          </div>
        ) : (
          <div className="mt-4 space-y-4">
            <div className="flex h-3 overflow-hidden rounded-full bg-slate-100">
              {summary.shortlisted > 0 && (
                <div
                  className="h-full bg-emerald-500 transition-all duration-500"
                  style={{ width: `${(summary.shortlisted / totalDecisions) * 100}%` }}
                />
              )}
              {summary.human_review > 0 && (
                <div
                  className="h-full bg-amber-500 transition-all duration-500"
                  style={{ width: `${(summary.human_review / totalDecisions) * 100}%` }}
                />
              )}
              {summary.rejected > 0 && (
                <div
                  className="h-full bg-slate-400 transition-all duration-500"
                  style={{ width: `${(summary.rejected / totalDecisions) * 100}%` }}
                />
              )}
              {summary.queued > 0 && (
                <div
                  className="h-full animate-pulse bg-blue-500 transition-all duration-500"
                  style={{ width: `${(summary.queued / totalDecisions) * 100}%` }}
                />
              )}
            </div>

            <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
              <LegendStat dot="bg-emerald-500" label="Shortlist" value={summary.shortlisted} />
              <LegendStat dot="bg-amber-500" label="Review" value={summary.human_review} />
              <LegendStat dot="bg-slate-400" label="Rejected" value={summary.rejected} />
              <LegendStat dot="bg-blue-500" label="Queued" value={summary.queued} />
            </div>
          </div>
        )}
      </div>

      {/* Jobs + Recent Candidates */}
      <div className="grid gap-5 lg:grid-cols-2">
        <div className="hl-card p-6">
          <div className="flex items-center justify-between gap-2">
            <h2 className="text-sm font-bold text-slate-900">Your Jobs</h2>
            <Link to="/jobs" className="text-xs font-semibold text-blue-600 hover:text-blue-700">
              View all →
            </Link>
          </div>

          {jobs.length === 0 ? (
            <p className="mt-6 text-xs text-slate-400">
              No jobs yet. Click <strong className="text-slate-700">+ Manage Jobs</strong> to add one.
            </p>
          ) : (
            <div className="mt-3 divide-y divide-slate-100">
              {jobs.map((job) => (
                <Link
                  key={job.job_id}
                  to={`/jobs/${job.job_id}`}
                  className="-mx-2 flex items-center justify-between gap-3 rounded-xl px-2 py-3 transition hover:bg-slate-50"
                >
                  <div className="min-w-0">
                    <p className="truncate text-sm font-semibold text-slate-900">{job.title}</p>
                    <p className="mt-0.5 text-[11px] text-slate-500">
                      {job.candidate_count || 0} applicant{job.candidate_count === 1 ? '' : 's'} ·{' '}
                      <span className="capitalize">{job.status}</span>
                    </p>
                  </div>
                  <div className="flex shrink-0 gap-1.5 font-mono text-[11px] font-semibold">
                    <span className="rounded-full bg-emerald-50 px-2 py-0.5 text-emerald-700 ring-1 ring-emerald-200/70">
                      {job.shortlisted_count || 0} ✓
                    </span>
                    <span className="rounded-full bg-amber-50 px-2 py-0.5 text-amber-700 ring-1 ring-amber-200/70">
                      {job.review_count || 0} ?
                    </span>
                  </div>
                </Link>
              ))}
            </div>
          )}
        </div>

        <div className="hl-card p-6">
          <h2 className="text-sm font-bold text-slate-900">Recent Candidates</h2>
          <p className="mt-0.5 text-xs text-slate-500">Latest submissions across all jobs.</p>

          {recentCandidates.length === 0 ? (
            <p className="mt-6 text-xs text-slate-400">
              No candidate submissions yet.
            </p>
          ) : (
            <div className="mt-3 divide-y divide-slate-100">
              {recentCandidates.map((cand) => {
                const effective = cand.hr_decision || cand.routing_decision;
                const meta = DECISION_META[effective];
                return (
                  <Link
                    key={cand.candidate_id}
                    to={`/jobs/${cand.job_id}`}
                    className="-mx-2 flex items-center justify-between gap-3 rounded-xl px-2 py-3 transition hover:bg-slate-50"
                  >
                    <div className="min-w-0">
                      <p className="truncate text-sm font-semibold text-slate-900">{cand.name}</p>
                      <p className="truncate text-[11px] text-slate-500">
                        {cand.job_title} · {cand.source === 'apply_link' ? 'Apply Link' : 'Bulk'} ·{' '}
                        {formatRelativeTime(cand.created_at)}
                      </p>
                    </div>
                    <div className="flex shrink-0 items-center gap-2 text-[11px]">
                      {typeof cand.overall_score === 'number' && (
                        <span className="font-mono font-bold text-slate-900">
                          {Math.round(cand.overall_score)}%
                        </span>
                      )}
                      {cand.status === 'failed' ? (
                        <span className="rounded-full border border-rose-200 bg-rose-50 px-2.5 py-0.5 font-semibold text-rose-700">
                          Failed
                        </span>
                      ) : meta ? (
                        <span className={`rounded-full px-2.5 py-0.5 font-semibold ${meta.pill}`}>
                          {meta.label}
                        </span>
                      ) : (
                        <span className="rounded-full border border-blue-200 bg-blue-50 px-2.5 py-0.5 font-semibold text-blue-700">
                          Screening
                        </span>
                      )}
                    </div>
                  </Link>
                );
              })}
            </div>
          )}
        </div>
      </div>
    </section>
  );
}

function KpiCard({ label, value, sub, bar, valueClass = 'text-slate-950' }) {
  return (
    <div className="hl-card-hover relative overflow-hidden p-5">
      <div className={`absolute inset-x-0 top-0 h-1 ${bar}`} />
      <p className="text-[11px] font-semibold uppercase tracking-wider text-slate-500">{label}</p>
      <p className={`mt-2 font-mono text-3xl font-bold tracking-tight ${valueClass}`}>{value}</p>
      <p className="mt-1 text-xs text-slate-500">{sub}</p>
    </div>
  );
}

function LegendStat({ dot, label, value }) {
  return (
    <div className="rounded-xl border border-slate-100 bg-slate-50/80 p-3">
      <div className="flex items-center gap-2 text-slate-500">
        <span className={`h-2.5 w-2.5 shrink-0 rounded-full ${dot}`} />
        <span className="truncate text-[11px] font-semibold">{label}</span>
      </div>
      <p className="mt-1 font-mono text-lg font-bold text-slate-900">{value}</p>
    </div>
  );
}
