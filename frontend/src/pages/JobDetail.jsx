import { useCallback, useEffect, useRef, useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import {
  deleteCandidate,
  fetchJobCandidates,
  saveCandidateReview,
  uploadBulkResumes,
} from '../api.js';

const DECISION_META = {
  shortlist: {
    label: 'Shortlisted',
    pill: 'border border-emerald-200 bg-emerald-50 text-emerald-700',
  },
  human_review: {
    label: 'Human Review',
    pill: 'border border-amber-200 bg-amber-50 text-amber-700',
  },
  reject: {
    label: 'Rejected',
    pill: 'border border-slate-200 bg-slate-100 text-slate-600',
  },
};

const FILTER_TABS = [
  { key: 'all', label: 'All' },
  { key: 'shortlist', label: 'Shortlisted' },
  { key: 'human_review', label: 'Review' },
  { key: 'reject', label: 'Rejected' },
];

export default function JobDetail() {
  const { jobId } = useParams();
  const [job, setJob] = useState(null);
  const [funnel, setFunnel] = useState({
    total: 0,
    queued: 0,
    shortlisted: 0,
    human_review: 0,
    rejected: 0,
    avg_score: null,
  });
  const [candidates, setCandidates] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [filter, setFilter] = useState('all');
  const [selectedId, setSelectedId] = useState('');
  const [isDragging, setIsDragging] = useState(false);
  const [isUploading, setIsUploading] = useState(false);
  const [copied, setCopied] = useState(false);
  const pollRef = useRef(null);

  const loadData = useCallback(
    async (silent = false) => {
      try {
        if (!silent) setError('');
        const data = await fetchJobCandidates(jobId);
        setJob(data.job);
        setFunnel(data.funnel);
        setCandidates(data.candidates || []);
      } catch (loadError) {
        if (!silent) setError(loadError.message);
      } finally {
        if (!silent) setLoading(false);
      }
    },
    [jobId]
  );

  useEffect(() => {
    loadData(false);
  }, [loadData]);

  useEffect(() => {
    const hasPending = candidates.some(
      (cand) => cand.status === 'queued' || cand.status === 'screening'
    );
    if (hasPending) {
      pollRef.current = window.setInterval(() => loadData(true), 2500);
    }
    return () => {
      if (pollRef.current) {
        window.clearInterval(pollRef.current);
        pollRef.current = null;
      }
    };
  }, [candidates, loadData]);

  const handleFiles = async (fileList) => {
    if (!fileList || fileList.length === 0) return;

    try {
      setIsUploading(true);
      setError('');
      setNotice('');
      const result = await uploadBulkResumes(jobId, fileList);
      setNotice(
        result.skipped?.length
          ? `${result.message} (${result.skipped.length} skipped)`
          : result.message
      );
      await loadData(true);
    } catch (uploadError) {
      setError(uploadError.message);
    } finally {
      setIsUploading(false);
    }
  };

  const handleCopyApplyLink = async () => {
    const url = `${window.location.origin}/apply/${jobId}`;
    try {
      await navigator.clipboard.writeText(url);
      setCopied(true);
      window.setTimeout(() => setCopied(false), 2000);
    } catch {
      window.prompt('Copy this apply link:', url);
    }
  };

  const handleDeleteCandidate = async (candidate) => {
    const confirmed = window.confirm(`Remove candidate "${candidate.name}"?`);
    if (!confirmed) return;

    try {
      await deleteCandidate(candidate.candidate_id);
      if (selectedId === candidate.candidate_id) setSelectedId('');
      await loadData(true);
    } catch (delError) {
      setError(delError.message);
    }
  };

  if (loading) {
    return (
      <section className="hl-card p-10 text-center text-sm text-slate-500">
        Loading job candidates...
      </section>
    );
  }

  if (!job) {
    return (
      <section className="rounded-2xl border border-rose-200 bg-rose-50 p-6 text-sm text-rose-700">
        {error || 'Job not found.'}
      </section>
    );
  }

  const filteredCandidates = candidates.filter((cand) => {
    if (filter === 'all') return true;
    const effective = cand.hr_decision || cand.routing_decision;
    return effective === filter;
  });

  const selectedCandidate =
    candidates.find((cand) => cand.candidate_id === selectedId) || null;

  return (
    <section className="space-y-5">
      <div className="hl-card p-6">
        <div className="flex flex-col gap-4 sm:flex-row sm:items-start sm:justify-between">
          <div>
            <Link to="/jobs" className="text-xs font-semibold text-blue-600 hover:text-blue-700">
              ← Back to Jobs
            </Link>
            <h1 className="mt-1.5 text-2xl font-extrabold tracking-tight text-slate-950">
              {job.title}
            </h1>
            <p className="mt-0.5 text-xs text-slate-500">
              {[job.company, job.location].filter(Boolean).join(' · ') || 'HireLens AI Job'}
              {job.rubric?.min_years_experience > 0
                ? ` · ${job.rubric.min_years_experience}+ yrs exp`
                : ''}
            </p>
          </div>
          <div className="flex flex-wrap gap-2">
            <button type="button" onClick={handleCopyApplyLink} className="hl-btn-primary text-xs">
              {copied ? 'Copied!' : 'Copy Apply Link'}
            </button>
            <Link
              to={`/apply/${jobId}`}
              target="_blank"
              rel="noreferrer"
              className="hl-btn-secondary text-xs"
            >
              Preview Apply Page
            </Link>
          </div>
        </div>

        <div className="mt-5 grid grid-cols-2 gap-3 sm:grid-cols-5">
          <FunnelCard label="Total" value={funnel.total} color="text-slate-950" />
          <FunnelCard label="Shortlist" value={funnel.shortlisted} color="text-emerald-600" />
          <FunnelCard label="Review" value={funnel.human_review} color="text-amber-600" />
          <FunnelCard label="Rejected" value={funnel.rejected} color="text-slate-500" />
          <FunnelCard
            label="Avg Score"
            value={funnel.avg_score != null ? `${Math.round(funnel.avg_score)}%` : '—'}
            color="text-blue-600"
          />
        </div>
      </div>

      {/* Crisp Bulk Upload Dropzone */}
      <div
        onDragOver={(event) => {
          event.preventDefault();
          setIsDragging(true);
        }}
        onDragLeave={() => setIsDragging(false)}
        onDrop={(event) => {
          event.preventDefault();
          setIsDragging(false);
          handleFiles(event.dataTransfer.files);
        }}
        className={[
          'rounded-2xl border border-dashed bg-white p-7 text-center shadow-sm transition-all',
          isDragging ? 'border-blue-500 bg-blue-50/70' : 'border-slate-300 hover:border-blue-400',
        ].join(' ')}
      >
        <p className="text-base font-bold text-slate-900">Bulk upload resumes</p>
        <p className="mt-1 text-xs text-slate-500">
          Drop up to 20 PDF or image resumes — each one is anonymized, cited, and routed automatically.
        </p>
        <label className="hl-btn-primary mt-4 cursor-pointer px-5 py-2 text-xs">
          {isUploading ? 'Queueing...' : 'Select Resumes'}
          <input
            type="file"
            multiple
            accept=".pdf,.png,.jpg,.jpeg,application/pdf,image/png,image/jpeg"
            className="sr-only"
            disabled={isUploading}
            onChange={(event) => {
              handleFiles(event.target.files);
              event.target.value = '';
            }}
          />
        </label>
        {funnel.queued > 0 && (
          <p className="mt-3 animate-pulse text-xs font-semibold text-blue-600">
            Screening {funnel.queued} resume(s) in the background... auto-updating live.
          </p>
        )}
      </div>

      {error && (
        <div className="rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm font-medium text-rose-700">
          {error}
        </div>
      )}
      {notice && (
        <div className="rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-xs font-semibold text-emerald-700">
          {notice}
        </div>
      )}

      {/* Ranked Candidates Table */}
      <div className="hl-card p-6">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <h2 className="text-base font-bold text-slate-900">
            Ranked Candidates ({filteredCandidates.length})
          </h2>
          <div className="flex flex-wrap gap-1.5">
            {FILTER_TABS.map((tab) => (
              <button
                key={tab.key}
                type="button"
                onClick={() => setFilter(tab.key)}
                className={[
                  'rounded-full px-3 py-1 text-xs font-semibold transition',
                  filter === tab.key
                    ? 'bg-slate-950 text-white'
                    : 'bg-slate-100 text-slate-600 hover:bg-slate-200',
                ].join(' ')}
              >
                {tab.label}
              </button>
            ))}
          </div>
        </div>

        {filteredCandidates.length === 0 ? (
          <p className="py-12 text-center text-xs text-slate-400">
            No candidates yet. Drop resumes above or share your public Apply Link.
          </p>
        ) : (
          <div className="mt-4 overflow-x-auto">
            <table className="w-full min-w-[640px] text-left text-xs">
              <thead className="border-b border-slate-200 text-[10px] font-bold uppercase tracking-wider text-slate-400">
                <tr>
                  <th className="py-2.5 pr-3">Candidate</th>
                  <th className="px-3 py-2.5">Source</th>
                  <th className="px-3 py-2.5">Score</th>
                  <th className="px-3 py-2.5">Confidence</th>
                  <th className="px-3 py-2.5">Decision</th>
                  <th className="px-3 py-2.5 text-right">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {filteredCandidates.map((cand) => {
                  const effective = cand.hr_decision || cand.routing_decision;
                  const meta = DECISION_META[effective];
                  const isPending = cand.status === 'queued' || cand.status === 'screening';
                  const isSelected = cand.candidate_id === selectedId;

                  return (
                    <tr
                      key={cand.candidate_id}
                      onClick={() => setSelectedId(isSelected ? '' : cand.candidate_id)}
                      className={[
                        'cursor-pointer transition',
                        isSelected ? 'bg-blue-50/70' : 'hover:bg-slate-50',
                      ].join(' ')}
                    >
                      <td className="py-3.5 pr-3">
                        <p className="font-semibold text-slate-900">{cand.name}</p>
                        <p className="text-[11px] text-slate-500">
                          {cand.email || cand.filename || 'Resume'}
                        </p>
                      </td>
                      <td className="px-3 py-3.5 text-slate-600">
                        {cand.source === 'apply_link' ? 'Apply Link' : 'Bulk Upload'}
                      </td>
                      <td className="px-3 py-3.5 font-mono text-sm font-bold text-slate-900">
                        {typeof cand.overall_score === 'number'
                          ? `${Math.round(cand.overall_score)}%`
                          : '—'}
                      </td>
                      <td className="px-3 py-3.5 capitalize text-slate-600">
                        {cand.confidence || '—'}
                      </td>
                      <td className="px-3 py-3.5">
                        {isPending ? (
                          <span className="animate-pulse rounded-full border border-blue-200 bg-blue-50 px-2.5 py-0.5 text-[11px] font-semibold text-blue-700">
                            {cand.status === 'screening' ? 'Screening...' : 'Queued'}
                          </span>
                        ) : cand.status === 'failed' ? (
                          <span className="rounded-full border border-rose-200 bg-rose-50 px-2.5 py-0.5 text-[11px] font-semibold text-rose-700">
                            Failed
                          </span>
                        ) : meta ? (
                          <span className={`rounded-full px-2.5 py-0.5 text-[11px] font-semibold ${meta.pill}`}>
                            {meta.label}
                            {cand.hr_decision ? ' · HR' : ''}
                          </span>
                        ) : (
                          '—'
                        )}
                      </td>
                      <td className="px-3 py-3.5 text-right">
                        <button
                          type="button"
                          onClick={(event) => {
                            event.stopPropagation();
                            handleDeleteCandidate(cand);
                          }}
                          className="rounded-lg px-2 py-1 text-[11px] text-slate-400 hover:bg-rose-50 hover:text-rose-700"
                        >
                          Remove
                        </button>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {selectedCandidate && (
        <CandidateReviewPanel
          candidate={selectedCandidate}
          onClose={() => setSelectedId('')}
          onSaved={() => loadData(true)}
        />
      )}
    </section>
  );
}

function CandidateReviewPanel({ candidate, onClose, onSaved }) {
  const [notes, setNotes] = useState(candidate.hr_notes || '');
  const [saving, setSaving] = useState(false);
  const [err, setErr] = useState('');

  useEffect(() => {
    setNotes(candidate.hr_notes || '');
    setErr('');
  }, [candidate.candidate_id, candidate.hr_notes]);

  const handleDecision = async (decision) => {
    try {
      setSaving(true);
      setErr('');
      await saveCandidateReview(candidate.candidate_id, { decision, notes });
      await onSaved();
    } catch (saveError) {
      setErr(saveError.message);
    } finally {
      setSaving(false);
    }
  };

  return (
    <article className="hl-card space-y-5 border-blue-200 p-6">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div>
          <h3 className="text-xl font-bold text-slate-950">{candidate.name}</h3>
          <p className="mt-0.5 text-xs text-slate-500">
            {candidate.email || candidate.filename} · Match Score:{' '}
            <strong className="font-mono text-blue-600">
              {typeof candidate.overall_score === 'number'
                ? `${Math.round(candidate.overall_score)}%`
                : 'Pending'}
            </strong>
          </p>
        </div>
        <button type="button" onClick={onClose} className="hl-btn-secondary px-3 py-1.5 text-xs">
          Close
        </button>
      </div>

      {candidate.status === 'failed' && (
        <div className="rounded-xl border border-rose-200 bg-rose-50 px-3.5 py-2.5 text-xs text-rose-700">
          {candidate.error_message || 'Resume screening failed.'}
        </div>
      )}

      {candidate.review_reason && (
        <div className="rounded-xl border border-amber-200 bg-amber-50 px-3.5 py-2.5 text-xs text-amber-900">
          <strong>Why flagged for Human Review:</strong> {candidate.review_reason}
        </div>
      )}

      {candidate.gap_summary && (
        <div className="rounded-xl border border-slate-200 bg-slate-50 px-3.5 py-2.5 text-xs text-slate-700">
          <strong className="text-slate-900">Gap Summary:</strong> {candidate.gap_summary}
        </div>
      )}

      {candidate.scorecard?.length > 0 && (
        <div className="space-y-2.5">
          <h4 className="text-[11px] font-bold uppercase tracking-wider text-slate-400">
            Evidence Scorecard
          </h4>
          {candidate.scorecard.map((item, idx) => (
            <div
              key={`${item.criterion}-${idx}`}
              className="rounded-xl border border-slate-200 bg-slate-50/50 p-4"
            >
              <div className="flex items-center justify-between gap-2 text-xs">
                <span className="font-semibold text-slate-900">
                  {item.criterion}{' '}
                  <span className="font-normal text-slate-500">({item.weight}% weight)</span>
                </span>
                <span className="font-mono font-bold text-slate-900">
                  {Math.round(item.score)}/100
                </span>
              </div>
              <div className="mt-2 h-2 overflow-hidden rounded-full bg-slate-200">
                <div
                  className={[
                    'h-full rounded-full transition-all duration-500',
                    item.score >= 75
                      ? 'bg-emerald-500'
                      : item.score >= 50
                      ? 'bg-amber-500'
                      : 'bg-rose-400',
                  ].join(' ')}
                  style={{ width: `${Math.max(0, Math.min(100, item.score))}%` }}
                />
              </div>
              {item.evidence_quote ? (
                <blockquote className="mt-2.5 rounded-lg border-l-2 border-blue-600 bg-white px-3 py-2 text-[11px] italic text-slate-700 ring-1 ring-slate-200/70">
                  &ldquo;{item.evidence_quote}&rdquo;
                </blockquote>
              ) : (
                <p className="mt-2 text-[11px] text-slate-400">No direct quote found.</p>
              )}
              {item.reasoning && (
                <p className="mt-1.5 text-[11px] text-slate-500">{item.reasoning}</p>
              )}
            </div>
          ))}
        </div>
      )}

      {candidate.missing_skills?.length > 0 && (
        <div>
          <h4 className="text-[11px] font-bold uppercase tracking-wider text-slate-400">
            Missing / Unproven Skills
          </h4>
          <div className="mt-2 flex flex-wrap gap-1.5">
            {candidate.missing_skills.map((skill) => (
              <span
                key={skill}
                className="rounded-full border border-rose-200 bg-rose-50 px-2.5 py-0.5 text-[11px] font-semibold text-rose-700"
              >
                {skill}
              </span>
            ))}
          </div>
        </div>
      )}

      {candidate.interview_questions?.length > 0 && (
        <div className="rounded-2xl border border-emerald-200 bg-emerald-50/70 p-5">
          <h4 className="text-[11px] font-bold uppercase tracking-wider text-emerald-800">
            Suggested Interview Questions
          </h4>
          <ol className="mt-2.5 list-decimal space-y-2 pl-5 text-xs leading-5 text-emerald-950">
            {candidate.interview_questions.map((question, idx) => (
              <li key={idx}>{question}</li>
            ))}
          </ol>
        </div>
      )}

      <div className="space-y-3 border-t border-slate-100 pt-4">
        <h4 className="text-[11px] font-bold uppercase tracking-wider text-slate-400">
          Recruiter Decision (Human Override)
        </h4>
        <textarea
          value={notes}
          onChange={(event) => setNotes(event.target.value)}
          rows={2}
          placeholder="Optional recruiter notes..."
          className="hl-input text-xs"
        />
        {err && <p className="text-xs font-medium text-rose-700">{err}</p>}
        <div className="flex flex-wrap gap-2">
          <button
            type="button"
            disabled={saving}
            onClick={() => handleDecision('shortlist')}
            className="rounded-xl bg-emerald-600 px-4 py-2 text-xs font-bold text-white transition hover:bg-emerald-700 disabled:opacity-50"
          >
            Shortlist
          </button>
          <button
            type="button"
            disabled={saving}
            onClick={() => handleDecision('human_review')}
            className="rounded-xl bg-amber-500 px-4 py-2 text-xs font-bold text-white transition hover:bg-amber-600 disabled:opacity-50"
          >
            Keep in Review
          </button>
          <button
            type="button"
            disabled={saving}
            onClick={() => handleDecision('reject')}
            className="hl-btn-secondary px-4 py-2 text-xs"
          >
            Reject
          </button>
        </div>
      </div>
    </article>
  );
}

function FunnelCard({ label, value, color }) {
  return (
    <div className="rounded-xl border border-slate-100 bg-slate-50/80 p-3 text-center">
      <p className={`font-mono text-xl font-bold ${color}`}>{value}</p>
      <p className="text-[10px] font-semibold uppercase tracking-wide text-slate-500">{label}</p>
    </div>
  );
}
