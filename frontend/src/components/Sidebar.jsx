import { useCallback, useEffect, useState } from 'react';
import { NavLink } from 'react-router-dom';
import { activateSource, deleteSource, fetchSources, onSourcesChanged } from '../api.js';

const sections = [
  { label: 'Overview', to: '/' },
  { label: 'Upload', to: '/upload' },
  { label: 'Chat', to: '/chat' },
];

const typeBadgeStyles = {
  pdf: 'bg-rose-50 text-rose-700',
  url: 'bg-blue-50 text-blue-700',
  image: 'bg-amber-50 text-amber-700',
};

export default function Sidebar() {
  const [sources, setSources] = useState([]);
  const [loading, setLoading] = useState(true);
  const [showUnindexed, setShowUnindexed] = useState(false);
  const [busyId, setBusyId] = useState('');
  const [error, setError] = useState('');

  const loadSources = useCallback(async () => {
    try {
      setError('');
      const data = await fetchSources();
      setSources(data.sources || []);
    } catch (loadError) {
      setError(loadError.message);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadSources();
    return onSourcesChanged(loadSources);
  }, [loadSources]);

  const readySources = sources.filter((source) => source.is_indexed !== false);
  const unindexedCount = sources.length - readySources.length;
  const visibleSources = showUnindexed ? sources : readySources;

  const handleActivate = async (uploadId) => {
    try {
      setBusyId(uploadId);
      setError('');
      await activateSource(uploadId);
    } catch (activateError) {
      setError(activateError.message);
    } finally {
      setBusyId('');
    }
  };

  const handleDelete = async (event, source) => {
    event.stopPropagation();
    const confirmed = window.confirm(`Remove "${source.source_name}"?`);
    if (!confirmed) return;

    try {
      setBusyId(source.upload_id);
      setError('');
      await deleteSource(source.upload_id);
    } catch (deleteError) {
      setError(deleteError.message);
    } finally {
      setBusyId('');
    }
  };

  return (
    <aside className="hidden h-fit rounded-xl border border-slate-200 bg-white p-3 md:block">
      <div className="space-y-1">
        {sections.map((section) => (
          <NavLink
            key={section.to}
            to={section.to}
            end={section.to === '/'}
            className={({ isActive }) =>
              [
                'block rounded-lg px-3 py-2 text-sm font-medium transition',
                isActive ? 'bg-slate-900 text-white' : 'text-slate-600 hover:bg-slate-100',
              ].join(' ')
            }
          >
            {section.label}
          </NavLink>
        ))}
      </div>

      <div className="mt-5 border-t border-slate-100 pt-4">
        <div className="flex items-center justify-between px-2 pb-2">
          <span className="text-xs font-semibold text-slate-500">Ready Docs</span>
          <span className="rounded-full bg-slate-100 px-2 py-0.5 text-[11px] font-medium text-slate-600">
            {readySources.length}
          </span>
        </div>

        {error && (
          <p className="mx-1 mb-2 rounded-md bg-red-50 px-2 py-1.5 text-[11px] text-red-700">
            {error}
          </p>
        )}

        {loading ? (
          <p className="px-2 py-2 text-xs text-slate-400">Loading...</p>
        ) : visibleSources.length === 0 ? (
          <p className="px-2 py-2 text-xs text-slate-400">
            Upload a doc to get started.
          </p>
        ) : (
          <div className="max-h-80 space-y-1.5 overflow-y-auto pr-0.5">
            {visibleSources.map((source) => {
              const badgeClass =
                typeBadgeStyles[source.source_type] || 'bg-slate-100 text-slate-600';
              const isBusy = busyId === source.upload_id;

              return (
                <div
                  key={source.upload_id}
                  role="button"
                  tabIndex={0}
                  onClick={() => !source.is_active && !isBusy && handleActivate(source.upload_id)}
                  onKeyDown={(event) => {
                    if (event.key === 'Enter' || event.key === ' ') {
                      event.preventDefault();
                      if (!source.is_active && !isBusy) {
                        handleActivate(source.upload_id);
                      }
                    }
                  }}
                  title={source.source_name}
                  className={[
                    'rounded-lg border px-2.5 py-2 transition',
                    source.is_active
                      ? 'border-blue-200 bg-blue-50/80'
                      : 'cursor-pointer border-transparent hover:border-slate-200 hover:bg-slate-50',
                    source.is_indexed === false ? 'opacity-65' : '',
                    isBusy ? 'opacity-50' : '',
                  ].join(' ')}
                >
                  <div className="flex items-center justify-between gap-2">
                    <p className="truncate text-xs font-medium text-slate-800">
                      {source.source_name}
                    </p>
                    <button
                      type="button"
                      disabled={isBusy}
                      onClick={(event) => handleDelete(event, source)}
                      aria-label={`Delete ${source.source_name}`}
                      className="shrink-0 rounded px-1 text-xs text-slate-400 hover:bg-red-100 hover:text-red-600"
                    >
                      ×
                    </button>
                  </div>
                  <div className="mt-1 flex items-center gap-1.5">
                    <span
                      className={[
                        'rounded px-1.5 py-0.5 text-[10px] font-semibold uppercase',
                        badgeClass,
                      ].join(' ')}
                    >
                      {source.source_type || 'doc'}
                    </span>
                    <span className="text-[10px] text-slate-500">
                      {source.is_active
                        ? 'Active'
                        : source.is_indexed === false
                        ? 'Not ready'
                        : `${source.chunk_count} parts`}
                    </span>
                  </div>
                </div>
              );
            })}
          </div>
        )}

        {unindexedCount > 0 && (
          <button
            type="button"
            onClick={() => setShowUnindexed((current) => !current)}
            className="mt-2 w-full rounded-md px-2 py-1.5 text-left text-[11px] font-medium text-slate-500 hover:bg-slate-50 hover:text-slate-700"
          >
            {showUnindexed
              ? 'Hide unindexed files'
              : `Show ${unindexedCount} older unindexed file${unindexedCount > 1 ? 's' : ''}`}
          </button>
        )}
      </div>
    </aside>
  );
}
