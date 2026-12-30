import { useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { createJob, deleteJob, fetchJobs, previewJobRubric, updateJob } from '../api.js';

const CATEGORY_STYLES = {
  must_have: 'border border-rose-200 bg-rose-50 text-rose-700',
  nice_to_have: 'border border-blue-200 bg-blue-50 text-blue-700',
  experience: 'border border-emerald-200 bg-emerald-50 text-emerald-700',
  education: 'border border-amber-200 bg-amber-50 text-amber-700',
  domain: 'border border-slate-200 bg-slate-100 text-slate-700',
};

export default function Jobs() {
  const [jobs, setJobs] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [showForm, setShowForm] = useState(false);
  const [copiedId, setCopiedId] = useState('');

  const [title, setTitle] = useState('');
  const [company, setCompany] = useState('');
  const [location, setLocation] = useState('');
  const [jdText, setJdText] = useState('');
  const [rubric, setRubric] = useState(null);
  const [isGenerating, setIsGenerating] = useState(false);
  const [isSaving, setIsSaving] = useState(false);

  const loadJobs = useCallback(async () => {
    try {
      setError('');
      const data = await fetchJobs();
      setJobs(data.jobs || []);
    } catch (loadError) {
      setError(loadError.message);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadJobs();
  }, [loadJobs]);

  const resetForm = () => {
    setTitle('');
    setCompany('');
    setLocation('');
    setJdText('');
    setRubric(null);
    setError('');
  };

  const handleGenerateRubric = async () => {
    if (title.trim().length < 2 || jdText.trim().length < 30) {
      setError('Enter a job title and paste at least 30 characters of the job description.');
      return;
    }

    try {
      setIsGenerating(true);
      setError('');
      const data = await previewJobRubric({ title: title.trim(), jd_text: jdText.trim() });
      setRubric(data.rubric);
    } catch (genError) {
      setError(genError.message);
    } finally {
      setIsGenerating(false);
    }
  };

  const handleWeightChange = (index, value) => {
    const numeric = Math.max(0, Number(value) || 0);
    setRubric((current) => {
      if (!current) return current;
      const nextCriteria = current.criteria.map((item, idx) =>
        idx === index ? { ...item, weight: numeric } : item
      );
      return { ...current, criteria: nextCriteria };
    });
  };

  const handleCreateJob = async (event) => {
    event.preventDefault();
    if (title.trim().length < 2 || jdText.trim().length < 30) {
      setError('Enter a job title and paste the job description.');
      return;
    }

    try {
      setIsSaving(true);
      setError('');
      await createJob({
        title: title.trim(),
        company: company.trim() || null,
        location: location.trim() || null,
        jd_text: jdText.trim(),
        rubric,
      });
      resetForm();
      setShowForm(false);
      await loadJobs();
    } catch (saveError) {
      setError(saveError.message);
    } finally {
      setIsSaving(false);
    }
  };

  const handleCopyApplyLink = async (jobId) => {
    const url = `${window.location.origin}/apply/${jobId}`;
    try {
      await navigator.clipboard.writeText(url);
      setCopiedId(jobId);
      window.setTimeout(() => setCopiedId(''), 2000);
    } catch {
      window.prompt('Copy this apply link:', url);
    }
  };

  const handleToggleStatus = async (job) => {
    const nextStatus = job.status === 'open' ? 'closed' : 'open';
    try {
      setError('');
      await updateJob(job.job_id, { status: nextStatus });
      await loadJobs();
    } catch (toggleError) {
      setError(toggleError.message);
    }
  };

  const handleDeleteJob = async (job) => {
    const confirmed = window.confirm(`Delete job "${job.title}" and all its candidates?`);
    if (!confirmed) return;

    try {
      setError('');
      await deleteJob(job.job_id);
      await loadJobs();
    } catch (delError) {
      setError(delError.message);
    }
  };

  const totalWeight = rubric
    ? Math.round(rubric.criteria.reduce((sum, item) => sum + Number(item.weight || 0), 0) * 10) / 10
    : 0;

  return (
    <section className="space-y-5">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="text-2xl font-extrabold tracking-tight text-slate-950">Jobs</h1>
          <p className="mt-0.5 text-sm text-slate-500">
            Create roles, review AI rubrics, bulk-screen resumes, and share Apply Links.
          </p>
        </div>
        <button
          type="button"
          onClick={() => {
            setShowForm((current) => !current);
            setError('');
          }}
          className={showForm ? 'hl-btn-secondary shrink-0' : 'hl-btn-primary shrink-0'}
        >
          {showForm ? 'Cancel' : '+ New Job'}
        </button>
      </div>

      {error && (
        <div className="rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm font-medium text-rose-700">
          {error}
        </div>
      )}

      {showForm && (
        <form onSubmit={handleCreateJob} className="hl-card space-y-5 border-blue-200 p-6">
          <div className="grid gap-3 sm:grid-cols-3">
            <label className="text-xs font-semibold text-slate-700">
              Job Title *
              <input
                type="text"
                value={title}
                onChange={(event) => setTitle(event.target.value)}
                placeholder="e.g., Python Backend Developer"
                className="hl-input mt-1.5"
              />
            </label>
            <label className="text-xs font-semibold text-slate-700">
              Company
              <input
                type="text"
                value={company}
                onChange={(event) => setCompany(event.target.value)}
                placeholder="Optional"
                className="hl-input mt-1.5"
              />
            </label>
            <label className="text-xs font-semibold text-slate-700">
              Location
              <input
                type="text"
                value={location}
                onChange={(event) => setLocation(event.target.value)}
                placeholder="e.g., Remote / Chennai"
                className="hl-input mt-1.5"
              />
            </label>
          </div>

          <label className="block text-xs font-semibold text-slate-700">
            Job Description *
            <textarea
              value={jdText}
              onChange={(event) => {
                setJdText(event.target.value);
                setRubric(null);
              }}
              rows={6}
              placeholder="Paste the full job description (skills, experience, responsibilities)..."
              className="hl-input mt-1.5 resize-y leading-6"
            />
          </label>

          <div className="flex flex-wrap items-center gap-2.5">
            <button
              type="button"
              onClick={handleGenerateRubric}
              disabled={isGenerating || isSaving}
              className="hl-btn-secondary"
            >
              {isGenerating ? 'Generating rubric...' : rubric ? 'Regenerate Rubric' : 'Preview AI Rubric'}
            </button>

            <button
              type="submit"
              disabled={isSaving || isGenerating}
              className="hl-btn-primary"
            >
              {isSaving ? 'Creating job...' : rubric ? 'Save Job' : 'Create Job (Auto Rubric)'}
            </button>
          </div>

          {rubric && (
            <div className="space-y-4 rounded-2xl border border-blue-100 bg-blue-50/50 p-5">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <p className="text-sm font-bold text-slate-900">AI Hiring Rubric Preview</p>
                  <p className="mt-0.5 text-xs text-slate-600">{rubric.summary}</p>
                </div>
                <span className="rounded-full bg-white px-3 py-1 font-mono text-xs font-semibold text-blue-700 ring-1 ring-blue-200">
                  Total: {totalWeight}%
                </span>
              </div>

              <div className="flex flex-wrap gap-1.5 text-[11px]">
                {rubric.min_years_experience > 0 && (
                  <span className="rounded-full border border-emerald-200 bg-emerald-50 px-2.5 py-0.5 font-semibold text-emerald-700">
                    Min {rubric.min_years_experience}+ yrs exp
                  </span>
                )}
                {rubric.must_have_skills?.map((skill) => (
                  <span
                    key={skill}
                    className="rounded-full border border-rose-200 bg-rose-50 px-2.5 py-0.5 font-semibold text-rose-700"
                  >
                    {skill}
                  </span>
                ))}
                {rubric.nice_to_have_skills?.map((skill) => (
                  <span
                    key={skill}
                    className="rounded-full border border-slate-200 bg-white px-2.5 py-0.5 font-medium text-slate-600"
                  >
                    + {skill}
                  </span>
                ))}
              </div>

              <div className="space-y-2">
                {rubric.criteria?.map((item, index) => (
                  <div
                    key={`${item.name}-${index}`}
                    className="flex flex-col gap-2 rounded-xl border border-slate-200 bg-white p-3.5 sm:flex-row sm:items-center sm:justify-between"
                  >
                    <div className="min-w-0 flex-1">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="text-sm font-semibold text-slate-900">{item.name}</span>
                        <span
                          className={`rounded-md px-1.5 py-0.5 text-[10px] font-bold uppercase ${
                            CATEGORY_STYLES[item.category] || 'bg-slate-100 text-slate-600'
                          }`}
                        >
                          {item.category.replace('_', ' ')}
                        </span>
                      </div>
                      <p className="mt-1 text-xs text-slate-500">{item.description}</p>
                    </div>
                    <label className="flex shrink-0 items-center gap-1.5 text-xs text-slate-500">
                      Weight
                      <input
                        type="number"
                        min="0"
                        max="100"
                        step="5"
                        value={item.weight}
                        onChange={(event) => handleWeightChange(index, event.target.value)}
                        className="w-16 rounded-lg border border-slate-200 bg-slate-50 px-2 py-1 text-right font-mono text-xs text-slate-900 outline-none focus:border-blue-500"
                      />
                      %
                    </label>
                  </div>
                ))}
              </div>
            </div>
          )}
        </form>
      )}

      {loading ? (
        <div className="hl-card p-10 text-center text-sm text-slate-500">Loading jobs...</div>
      ) : jobs.length === 0 ? (
        <div className="hl-card border-dashed border-slate-300 p-12 text-center">
          <p className="text-base font-bold text-slate-900">No jobs yet</p>
          <p className="mt-1.5 text-xs text-slate-500">
            Click <strong className="text-blue-600">+ New Job</strong> to paste a JD, generate a rubric, and get your Apply Link.
          </p>
        </div>
      ) : (
        <div className="space-y-4">
          {jobs.map((job) => {
            const mustHaves = job.rubric?.must_have_skills || [];
            return (
              <article key={job.job_id} className="hl-card-hover p-6">
                <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
                  <div className="min-w-0">
                    <div className="flex flex-wrap items-center gap-2.5">
                      <Link
                        to={`/jobs/${job.job_id}`}
                        className="text-lg font-bold text-slate-950 transition hover:text-blue-600"
                      >
                        {job.title}
                      </Link>
                      <span
                        className={[
                          'rounded-full px-2.5 py-0.5 text-[11px] font-semibold capitalize',
                          job.status === 'open'
                            ? 'border border-emerald-200 bg-emerald-50 text-emerald-700'
                            : 'border border-slate-200 bg-slate-100 text-slate-600',
                        ].join(' ')}
                      >
                        {job.status}
                      </span>
                    </div>
                    <p className="mt-1 text-xs text-slate-500">
                      {[job.company, job.location].filter(Boolean).join(' · ') || 'HireLens AI Job'}
                      {job.rubric?.min_years_experience > 0
                        ? ` · ${job.rubric.min_years_experience}+ yrs exp`
                        : ''}
                    </p>
                  </div>

                  <div className="flex shrink-0 flex-wrap items-center gap-2">
                    <Link to={`/jobs/${job.job_id}`} className="hl-btn-primary px-3.5 py-1.5 text-xs">
                      View Candidates
                    </Link>
                    <button
                      type="button"
                      onClick={() => handleCopyApplyLink(job.job_id)}
                      className="hl-btn-secondary px-3 py-1.5 text-xs"
                    >
                      {copiedId === job.job_id ? 'Copied!' : 'Copy Apply Link'}
                    </button>
                    <Link
                      to={`/apply/${job.job_id}`}
                      target="_blank"
                      rel="noreferrer"
                      className="rounded-xl border border-slate-200 px-2.5 py-1.5 text-xs font-medium text-slate-600 hover:bg-slate-50"
                    >
                      Preview
                    </Link>
                    <button
                      type="button"
                      onClick={() => handleToggleStatus(job)}
                      className="rounded-xl px-2.5 py-1.5 text-xs font-medium text-slate-500 hover:bg-slate-100 hover:text-slate-900"
                    >
                      {job.status === 'open' ? 'Close' : 'Reopen'}
                    </button>
                    <button
                      type="button"
                      onClick={() => handleDeleteJob(job)}
                      className="rounded-xl px-2.5 py-1.5 text-xs font-medium text-slate-400 hover:bg-rose-50 hover:text-rose-700"
                    >
                      Delete
                    </button>
                  </div>
                </div>

                {mustHaves.length > 0 && (
                  <div className="mt-3.5 flex flex-wrap gap-1.5">
                    {mustHaves.map((skill) => (
                      <span
                        key={skill}
                        className="rounded-full bg-slate-100 px-2.5 py-0.5 text-[11px] font-medium text-slate-700"
                      >
                        {skill}
                      </span>
                    ))}
                  </div>
                )}

                <div className="mt-4 grid grid-cols-2 gap-2.5 border-t border-slate-100 pt-4 text-center sm:grid-cols-4">
                  <FunnelStat label="Applied" value={job.candidate_count || 0} accent="text-blue-600" />
                  <FunnelStat label="Shortlist" value={job.shortlisted_count || 0} accent="text-emerald-600" />
                  <FunnelStat label="Review" value={job.review_count || 0} accent="text-amber-600" />
                  <FunnelStat label="Rejected" value={job.rejected_count || 0} accent="text-slate-500" />
                </div>
              </article>
            );
          })}
        </div>
      )}
    </section>
  );
}

function FunnelStat({ label, value, accent }) {
  return (
    <div className="rounded-xl border border-slate-100 bg-slate-50/80 py-2.5">
      <p className={`font-mono text-base font-bold ${accent}`}>{value}</p>
      <p className="text-[10px] font-semibold uppercase tracking-wide text-slate-500">{label}</p>
    </div>
  );
}
