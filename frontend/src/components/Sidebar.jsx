import { useCallback, useEffect, useState } from 'react';
import { NavLink } from 'react-router-dom';
import { fetchJobs, onJobsChanged } from '../api.js';

const sections = [
  { label: 'Overview', to: '/' },
  { label: 'Jobs', to: '/jobs' },
];

export default function Sidebar() {
  const [jobs, setJobs] = useState([]);
  const [loading, setLoading] = useState(true);

  const loadJobs = useCallback(async () => {
    try {
      const data = await fetchJobs();
      setJobs(data.jobs || []);
    } catch {
      // Main views surface fetch errors.
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadJobs();
    return onJobsChanged(loadJobs);
  }, [loadJobs]);

  const openJobs = jobs.filter((job) => job.status === 'open');

  return (
    <aside className="hidden h-fit md:block">
      <div className="hl-card p-3">
        <p className="px-2.5 pb-2 text-[10px] font-bold uppercase tracking-[0.14em] text-slate-400">
          Workspace
        </p>
        <div className="space-y-0.5">
          {sections.map((section) => (
            <NavLink
              key={section.to}
              to={section.to}
              end={section.to === '/'}
              className={({ isActive }) =>
                [
                  'block rounded-xl px-3 py-2 text-sm font-semibold transition',
                  isActive
                    ? 'bg-blue-50 text-blue-700'
                    : 'text-slate-600 hover:bg-slate-50 hover:text-slate-900',
                ].join(' ')
              }
            >
              {section.label}
            </NavLink>
          ))}
        </div>

        <div className="mt-4 border-t border-slate-100 pt-4">
          <div className="flex items-center justify-between px-2.5 pb-2">
            <span className="text-[10px] font-bold uppercase tracking-[0.14em] text-slate-400">
              Open Jobs
            </span>
            <span className="rounded-full bg-slate-100 px-2 py-0.5 font-mono text-[11px] font-semibold text-slate-600">
              {openJobs.length}
            </span>
          </div>

          {loading ? (
            <p className="px-2.5 py-2 text-xs text-slate-400">Loading...</p>
          ) : openJobs.length === 0 ? (
            <p className="px-2.5 py-2 text-xs text-slate-400">
              No open jobs yet.
            </p>
          ) : (
            <div className="max-h-80 space-y-1 overflow-y-auto">
              {openJobs.map((job) => (
                <NavLink
                  key={job.job_id}
                  to={`/jobs/${job.job_id}`}
                  className={({ isActive }) =>
                    [
                      'block rounded-xl border px-2.5 py-2 transition',
                      isActive
                        ? 'border-blue-200 bg-blue-50/70'
                        : 'border-transparent hover:border-slate-200 hover:bg-slate-50',
                    ].join(' ')
                  }
                >
                  <p className="truncate text-xs font-semibold text-slate-800">{job.title}</p>
                  <div className="mt-1 flex items-center justify-between text-[11px] text-slate-500">
                    <span>
                      {job.candidate_count || 0} applicant{job.candidate_count === 1 ? '' : 's'}
                    </span>
                    <span className="font-mono font-semibold text-emerald-600">
                      {job.shortlisted_count || 0} ✓
                    </span>
                  </div>
                </NavLink>
              ))}
            </div>
          )}
        </div>
      </div>
    </aside>
  );
}
