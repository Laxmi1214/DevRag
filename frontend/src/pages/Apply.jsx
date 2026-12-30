import { useEffect, useState } from 'react';
import { useParams } from 'react-router-dom';
import { fetchPublicJob, submitPublicApplication } from '../api.js';

export default function Apply() {
  const { jobId } = useParams();
  const [job, setJob] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  const [name, setName] = useState('');
  const [email, setEmail] = useState('');
  const [file, setFile] = useState(null);
  const [submitting, setSubmitting] = useState(false);
  const [submitError, setSubmitError] = useState('');
  const [submitted, setSubmitted] = useState(null);

  useEffect(() => {
    let active = true;
    fetchPublicJob(jobId)
      .then((data) => {
        if (active) setJob(data.job);
      })
      .catch((loadError) => {
        if (active) setError(loadError.message);
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [jobId]);

  const handleSubmit = async (event) => {
    event.preventDefault();
    if (name.trim().length < 2) {
      setSubmitError('Please enter your full name.');
      return;
    }
    if (!email.includes('@') || !email.includes('.')) {
      setSubmitError('Please enter a valid email address.');
      return;
    }
    if (!file) {
      setSubmitError('Please upload your resume (PDF, PNG, or JPG).');
      return;
    }

    try {
      setSubmitting(true);
      setSubmitError('');
      const result = await submitPublicApplication(jobId, {
        name: name.trim(),
        email: email.trim(),
        file,
      });
      setSubmitted(result);
    } catch (err) {
      setSubmitError(err.message);
    } finally {
      setSubmitting(false);
    }
  };

  if (loading) {
    return (
      <div className="flex min-h-screen items-center justify-center text-sm text-slate-500">
        Loading job details...
      </div>
    );
  }

  if (error || !job) {
    return (
      <div className="flex min-h-screen items-center justify-center px-4">
        <div className="hl-card w-full max-w-md p-8 text-center">
          <h1 className="text-lg font-bold text-slate-900">Job not found</h1>
          <p className="mt-2 text-sm text-slate-500">
            {error || 'This application link may have been removed or closed.'}
          </p>
        </div>
      </div>
    );
  }

  return (
    <div className="min-h-screen px-4 py-12">
      <div className="mx-auto max-w-2xl space-y-5">
        <div className="hl-card p-6 sm:p-8">
          <div className="flex items-center gap-2 text-sm font-extrabold tracking-tight text-slate-950">
            <span className="flex h-7 w-7 items-center justify-center rounded-lg bg-blue-600 text-xs font-extrabold text-white shadow-md shadow-blue-600/30">
              H
            </span>
            <span>
              HireLens <span className="text-blue-600">AI</span>
            </span>
          </div>

          <h1 className="mt-5 text-3xl font-extrabold tracking-tight text-slate-950">{job.title}</h1>
          <p className="mt-1.5 text-sm text-slate-500">
            {[job.company, job.location].filter(Boolean).join(' · ') || 'Open Position'}
            {job.min_years_experience > 0 ? ` · ${job.min_years_experience}+ years experience` : ''}
          </p>

          {job.must_have_skills?.length > 0 && (
            <div className="mt-4 flex flex-wrap gap-1.5">
              {job.must_have_skills.map((skill) => (
                <span
                  key={skill}
                  className="rounded-full border border-blue-200 bg-blue-50 px-3 py-1 text-xs font-semibold text-blue-700"
                >
                  {skill}
                </span>
              ))}
            </div>
          )}

          <div className="mt-6 border-t border-slate-100 pt-5">
            <h2 className="text-sm font-bold text-slate-900">About the Role</h2>
            <p className="mt-2 whitespace-pre-wrap text-sm leading-6 text-slate-600">
              {job.jd_text}
            </p>
          </div>
        </div>

        {job.job_status === 'closed' ? (
          <div className="hl-card p-6 text-center text-sm font-medium text-slate-600">
            This position is no longer accepting applications.
          </div>
        ) : submitted ? (
          <div className="rounded-2xl border border-emerald-200 bg-emerald-50 p-8 text-center shadow-sm">
            <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-full bg-emerald-600 text-xl font-bold text-white">
              ✓
            </div>
            <h2 className="mt-4 text-xl font-bold text-emerald-950">Application received!</h2>
            <p className="mt-2 text-sm text-emerald-800">
              Thanks for applying to <strong>{submitted.job_title}</strong>. The hiring team will review your profile shortly.
            </p>
            <p className="mt-3 font-mono text-[11px] text-emerald-700">
              Reference ID: {submitted.application_id}
            </p>
          </div>
        ) : (
          <form onSubmit={handleSubmit} className="hl-card space-y-5 p-6 sm:p-8">
            <div>
              <h2 className="text-lg font-bold text-slate-900">Apply for this role</h2>
              <p className="mt-1 text-xs text-slate-500">
                Upload your PDF or image resume — personal info is anonymized during skill evaluation.
              </p>
            </div>

            <div className="grid gap-3 sm:grid-cols-2">
              <label className="text-xs font-semibold text-slate-700">
                Full Name *
                <input
                  type="text"
                  value={name}
                  onChange={(event) => {
                    setName(event.target.value);
                    setSubmitError('');
                  }}
                  placeholder="Your full name"
                  className="hl-input mt-1.5"
                />
              </label>
              <label className="text-xs font-semibold text-slate-700">
                Email Address *
                <input
                  type="email"
                  value={email}
                  onChange={(event) => {
                    setEmail(event.target.value);
                    setSubmitError('');
                  }}
                  placeholder="you@example.com"
                  className="hl-input mt-1.5"
                />
              </label>
            </div>

            <div>
              <p className="text-xs font-semibold text-slate-700">Resume (PDF, PNG, or JPG) *</p>
              <label className="mt-1.5 flex cursor-pointer flex-col items-center justify-center rounded-2xl border border-dashed border-slate-300 bg-slate-50/70 px-4 py-7 text-center transition hover:border-blue-400 hover:bg-blue-50/40">
                <span className="text-sm font-semibold text-slate-800">
                  {file ? file.name : 'Click to choose your resume'}
                </span>
                <span className="mt-1 text-[11px] text-slate-500">
                  PDF up to 10 MB · Image up to 5 MB
                </span>
                <input
                  type="file"
                  accept=".pdf,.png,.jpg,.jpeg,application/pdf,image/png,image/jpeg"
                  className="sr-only"
                  onChange={(event) => {
                    setFile(event.target.files?.[0] || null);
                    setSubmitError('');
                  }}
                />
              </label>
            </div>

            {submitError && (
              <div className="rounded-xl border border-rose-200 bg-rose-50 px-3 py-2.5 text-xs font-medium text-rose-700">
                {submitError}
              </div>
            )}

            <button type="submit" disabled={submitting} className="hl-btn-primary w-full py-3">
              {submitting ? 'Submitting...' : 'Submit Application'}
            </button>
          </form>
        )}
      </div>
    </div>
  );
}
