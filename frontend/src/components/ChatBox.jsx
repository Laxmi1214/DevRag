import { useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { API_BASE_URL, fetchSources, notifySourcesChanged, onSourcesChanged } from '../api.js';

const sourceTypeStyles = {
  pdf: 'bg-rose-50 text-rose-700',
  url: 'bg-blue-50 text-blue-700',
  image: 'bg-amber-50 text-amber-700',
};

const searchModes = [
  { value: 'hybrid', label: 'Smart Mix', hint: 'Best balance: meaning + exact words (Hybrid RRF)' },
  { value: 'vector', label: 'Meaning', hint: 'Finds related ideas even with different words (Vector)' },
  { value: 'bm25', label: 'Exact Words', hint: 'Best for flags, IDs, and error codes (BM25)' },
];

const modeDisplay = {
  hybrid: 'Smart Mix (Hybrid RRF)',
  vector: 'Meaning (Vector)',
  bm25: 'Exact Words (BM25)',
};

function isSafeHttpUrl(value) {
  if (!value) return false;
  try {
    const parsed = new URL(value);
    return parsed.protocol === 'http:' || parsed.protocol === 'https:';
  } catch {
    return false;
  }
}

function formatDuration(ms) {
  if (typeof ms !== 'number') return null;
  if (ms >= 1000) return `${(ms / 1000).toFixed(1)}s`;
  return `${Math.round(ms)} ms`;
}

export default function ChatBox() {
  const [question, setQuestion] = useState('');
  const [limit, setLimit] = useState(5);
  const [searchMode, setSearchMode] = useState('hybrid');
  const [scopeMode, setScopeMode] = useState('active');
  const [selectedIds, setSelectedIds] = useState([]);
  const [showOptions, setShowOptions] = useState(false);
  const [isGenerating, setIsGenerating] = useState(false);
  const [error, setError] = useState('');
  const [messages, setMessages] = useState([]);
  const [sources, setSources] = useState([]);
  const [activeSource, setActiveSource] = useState(null);

  const loadSources = useCallback(async () => {
    try {
      const data = await fetchSources();
      const loadedSources = data.sources || [];
      setSources(loadedSources);
      setActiveSource(data.active_source || null);

      const validIds = new Set(loadedSources.map((source) => source.upload_id));
      setSelectedIds((current) => current.filter((id) => validIds.has(id)));
    } catch {
      // Sidebar handles source load errors.
    }
  }, []);

  useEffect(() => {
    loadSources();
    return onSourcesChanged(loadSources);
  }, [loadSources]);

  const indexedSources = sources.filter((source) => source.is_indexed !== false);

  const toggleSelectedSource = (uploadId) => {
    setSelectedIds((current) =>
      current.includes(uploadId)
        ? current.filter((id) => id !== uploadId)
        : [...current, uploadId]
    );
    setError('');
  };

  const handleScopeChange = (nextScope) => {
    setScopeMode(nextScope);
    setError('');

    if (nextScope === 'multi' && selectedIds.length === 0) {
      setSelectedIds(indexedSources.slice(0, 2).map((source) => source.upload_id));
    }
  };

  const handleSubmit = async (event) => {
    event.preventDefault();
    const trimmedQuestion = question.trim();

    if (!trimmedQuestion) {
      setError('Type a question first.');
      return;
    }

    if (scopeMode === 'multi' && selectedIds.length === 0) {
      setError('Pick at least one doc to search.');
      return;
    }

    const uploadIdsPayload =
      scopeMode === 'active' ? null : scopeMode === 'all' ? [] : selectedIds;

    setIsGenerating(true);
    setError('');

    try {
      const response = await fetch(`${API_BASE_URL}/rag/answer`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
        },
        body: JSON.stringify({
          question: trimmedQuestion,
          limit,
          search_mode: searchMode,
          upload_ids: uploadIdsPayload,
        }),
      });
      const data = await response.json();

      if (!response.ok) {
        throw new Error(data.detail || 'Could not generate an answer.');
      }

      setMessages((current) => [
        {
          id: `${Date.now()}-${Math.random().toString(36).slice(2, 8)}`,
          ...data,
        },
        ...current,
      ]);
      setQuestion('');
      // Keep Overview analytics automatically fresh if the user navigates back.
      notifySourcesChanged();
    } catch (retrievalError) {
      setError(retrievalError.message);
    } finally {
      setIsGenerating(false);
    }
  };

  const scopeSummary =
    scopeMode === 'all'
      ? `All ready docs (${indexedSources.length})`
      : scopeMode === 'multi'
      ? `${selectedIds.length} selected`
      : activeSource?.source_name || 'No active doc';

  return (
    <section className="space-y-5">
      <form onSubmit={handleSubmit} className="rounded-xl border border-slate-200 bg-white p-5">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h1 className="text-xl font-semibold text-ink">Chat with Your Docs</h1>
            <p className="mt-0.5 text-sm text-slate-500">
              Searching: <span className="font-medium text-slate-800">{scopeSummary}</span>
            </p>
          </div>
          {indexedSources.length === 0 && (
            <Link
              to="/upload"
              className="rounded-lg bg-blue-50 px-3 py-1.5 text-xs font-semibold text-blue-700 hover:bg-blue-100"
            >
              Upload a doc first
            </Link>
          )}
        </div>

        <textarea
          value={question}
          onChange={(event) => {
            setQuestion(event.target.value);
            setError('');
          }}
          placeholder="Ask anything about your uploaded docs..."
          rows={3}
          className="mt-4 w-full resize-y rounded-lg border border-slate-300 px-3.5 py-2.5 text-sm leading-6 outline-none transition focus:border-brand focus:ring-2 focus:ring-blue-100"
        />

        <div className="mt-3 flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-3">
            <button
              type="submit"
              disabled={isGenerating}
              className="rounded-lg bg-brand px-5 py-2 text-sm font-semibold text-white transition hover:bg-blue-700 disabled:cursor-not-allowed disabled:bg-slate-400"
            >
              {isGenerating ? 'Thinking...' : 'Ask'}
            </button>

            <button
              type="button"
              onClick={() => setShowOptions((current) => !current)}
              className="rounded-lg px-2.5 py-1.5 text-xs font-medium text-slate-500 transition hover:bg-slate-100 hover:text-slate-800"
            >
              {showOptions ? 'Hide options' : 'Search options'}
            </button>
          </div>

          {messages.length > 0 && (
            <button
              type="button"
              onClick={() => setMessages([])}
              className="text-xs font-medium text-slate-400 hover:text-slate-700"
            >
              Clear chat
            </button>
          )}
        </div>

        {showOptions && (
          <div className="mt-4 space-y-4 rounded-lg border border-slate-200 bg-slate-50/70 p-4">
            <div className="grid gap-4 sm:grid-cols-2">
              <div>
                <p className="text-xs font-semibold text-slate-700">Which docs to search</p>
                <div className="mt-2 flex flex-wrap gap-1.5">
                  {[
                    { value: 'active', label: 'Active doc' },
                    { value: 'all', label: 'All ready docs' },
                    { value: 'multi', label: 'Pick multiple' },
                  ].map((option) => (
                    <button
                      key={option.value}
                      type="button"
                      onClick={() => handleScopeChange(option.value)}
                      className={[
                        'rounded-md border px-2.5 py-1 text-xs font-medium transition',
                        scopeMode === option.value
                          ? 'border-brand bg-brand text-white'
                          : 'border-slate-300 bg-white text-slate-700 hover:bg-slate-100',
                      ].join(' ')}
                    >
                      {option.label}
                    </button>
                  ))}
                </div>
              </div>

              <div>
                <p className="text-xs font-semibold text-slate-700">Search style</p>
                <div className="mt-2 flex flex-wrap gap-1.5">
                  {searchModes.map((mode) => (
                    <button
                      key={mode.value}
                      type="button"
                      title={mode.hint}
                      onClick={() => setSearchMode(mode.value)}
                      className={[
                        'rounded-md border px-2.5 py-1 text-xs font-medium transition',
                        searchMode === mode.value
                          ? 'border-slate-900 bg-slate-900 text-white'
                          : 'border-slate-300 bg-white text-slate-700 hover:bg-slate-100',
                      ].join(' ')}
                    >
                      {mode.label}
                    </button>
                  ))}
                </div>
              </div>
            </div>

            {scopeMode === 'multi' && indexedSources.length > 0 && (
              <div className="grid max-h-36 gap-1.5 overflow-y-auto sm:grid-cols-2">
                {indexedSources.map((source) => {
                  const checked = selectedIds.includes(source.upload_id);
                  return (
                    <label
                      key={source.upload_id}
                      className={[
                        'flex cursor-pointer items-center gap-2 rounded-md border px-2.5 py-1.5 text-xs',
                        checked
                          ? 'border-blue-300 bg-white text-slate-900'
                          : 'border-slate-200 bg-white/70 text-slate-600',
                      ].join(' ')}
                    >
                      <input
                        type="checkbox"
                        checked={checked}
                        onChange={() => toggleSelectedSource(source.upload_id)}
                        className="rounded border-slate-300 text-brand"
                      />
                      <span className="truncate font-medium">{source.source_name}</span>
                    </label>
                  );
                })}
              </div>
            )}

            <label className="flex items-center gap-2 text-xs text-slate-600">
              Max excerpts used per answer:
              <select
                value={limit}
                onChange={(event) => setLimit(Number(event.target.value))}
                className="rounded border border-slate-300 bg-white px-2 py-1 text-xs font-medium text-slate-800 outline-none"
              >
                {[3, 5, 8, 10].map((value) => (
                  <option key={value} value={value}>
                    {value}
                  </option>
                ))}
              </select>
            </label>
          </div>
        )}
      </form>

      {error && (
        <div className="rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm font-medium text-red-700">
          {error}
        </div>
      )}

      {messages.length === 0 ? (
        <div className="rounded-xl border border-dashed border-slate-200 bg-white/60 px-6 py-10 text-center">
          <p className="text-sm font-medium text-slate-700">Ready when you are</p>
          <p className="mt-1 text-xs text-slate-500">
            Every answer shows the exact doc snippet it came from, and updates your{' '}
            <Link to="/" className="font-medium text-brand hover:underline">
              Overview insights
            </Link>
            .
          </p>
        </div>
      ) : (
        <div className="space-y-4">
          {messages.map((item) => (
            <AnswerCard key={item.id} result={item} />
          ))}
        </div>
      )}
    </section>
  );
}

function AnswerCard({ result }) {
  const [expandedSource, setExpandedSource] = useState(null);
  const [showDetails, setShowDetails] = useState(false);

  const citations = result.source_citations || [];
  const retrievedSources = result.retrieved_sources || [];

  const getChunkByCitation = (citation) =>
    retrievedSources.find((chunk) => chunk.id === citation.chunk_id) ||
    retrievedSources[citation.source_number - 1];

  const renderAnswerWithBadges = (text) => {
    const parts = String(text || '').split(/(\[Source \d+\])/g);
    return parts.map((part, index) => {
      const match = part.match(/^\[Source (\d+)\]$/);
      if (!match) {
        return <span key={index}>{part}</span>;
      }

      const sourceNumber = Number(match[1]);
      return (
        <button
          key={index}
          type="button"
          onClick={() =>
            setExpandedSource((current) => (current === sourceNumber ? null : sourceNumber))
          }
          className="mx-0.5 inline-flex items-center rounded bg-blue-500/20 px-1.5 py-0.5 text-xs font-semibold text-blue-300 transition hover:bg-blue-500/35"
        >
          [{sourceNumber}]
        </button>
      );
    });
  };

  return (
    <article className="rounded-xl border border-slate-200 bg-white p-5">
      <p className="text-base font-semibold text-slate-900">{result.question}</p>

      <div className="mt-3 rounded-lg bg-slate-950 p-4 text-sm leading-6 text-slate-100">
        <div className="whitespace-pre-wrap font-sans">{renderAnswerWithBadges(result.answer)}</div>
      </div>

      {citations.length > 0 && (
        <div className="mt-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <p className="text-xs font-semibold text-slate-500">
              Sources ({citations.length})
            </p>
            <button
              type="button"
              onClick={() => setShowDetails((current) => !current)}
              className="text-xs font-medium text-slate-400 hover:text-slate-700"
            >
              {showDetails ? 'Hide details' : 'How it found this'}
            </button>
          </div>

          <div className="mt-2 space-y-1.5">
            {citations.map((citation) => {
              const isExpanded = expandedSource === citation.source_number;
              const chunk = getChunkByCitation(citation);
              const badge = sourceTypeStyles[citation.source_type] || 'bg-slate-100 text-slate-600';
              const matchedBy = citation.matched_by || [];
              const isHybridBoth = matchedBy.includes('vector') && matchedBy.includes('bm25');

              return (
                <div
                  key={citation.chunk_id || citation.source_number}
                  className={[
                    'rounded-lg border transition',
                    isExpanded ? 'border-blue-200 bg-blue-50/30' : 'border-slate-200 bg-slate-50/60',
                  ].join(' ')}
                >
                  <button
                    type="button"
                    onClick={() => setExpandedSource(isExpanded ? null : citation.source_number)}
                    className="flex w-full items-center justify-between gap-2 px-3 py-2 text-left"
                  >
                    <div className="flex min-w-0 items-center gap-2">
                      <span className="flex h-5 w-5 shrink-0 items-center justify-center rounded bg-slate-900 text-[10px] font-semibold text-white">
                        {citation.source_number}
                      </span>
                      <span className={`shrink-0 rounded px-1.5 py-0.5 text-[10px] font-semibold uppercase ${badge}`}>
                        {citation.source_type || 'doc'}
                      </span>
                      <span className="truncate text-xs font-medium text-slate-800">
                        {citation.source_name || citation.filename || citation.url || citation.label}
                        {citation.page_number ? ` · p.${citation.page_number}` : ''}
                      </span>
                    </div>

                    <div className="flex shrink-0 items-center gap-2 text-[11px]">
                      {typeof citation.similarity_score === 'number' && (
                        <span className="font-medium text-slate-600">
                          {Math.round(citation.similarity_score * 100)}%
                        </span>
                      )}
                      <span className="text-slate-400">{isExpanded ? '▲' : '▼'}</span>
                    </div>
                  </button>

                  {showDetails && (
                    <div className="flex flex-wrap gap-1.5 border-t border-slate-100 px-3 py-1.5 text-[10px]">
                      {isHybridBoth && (
                        <span className="rounded bg-emerald-50 px-1.5 py-0.5 font-semibold text-emerald-700">
                          Matched by both
                        </span>
                      )}
                      {typeof citation.rrf_score === 'number' && (
                        <span className="rounded bg-indigo-50 px-1.5 py-0.5 font-mono text-indigo-700">
                          RRF {citation.rrf_score.toFixed(4)}
                        </span>
                      )}
                      {typeof citation.similarity_score === 'number' && (
                        <span className="rounded bg-blue-50 px-1.5 py-0.5 text-blue-700">
                          Vector #{citation.vector_rank || '-'} ({Math.round(citation.similarity_score * 100)}%)
                        </span>
                      )}
                      {typeof citation.bm25_score === 'number' && (
                        <span className="rounded bg-purple-50 px-1.5 py-0.5 text-purple-700">
                          BM25 #{citation.bm25_rank || '-'} ({citation.bm25_score.toFixed(2)})
                        </span>
                      )}
                    </div>
                  )}

                  {isExpanded && (
                    <div className="border-t border-slate-200 bg-white px-3 py-3">
                      {isSafeHttpUrl(citation.url) && (
                        <a
                          href={citation.url}
                          target="_blank"
                          rel="noreferrer"
                          className="mb-2 inline-block text-xs font-medium text-brand hover:underline"
                        >
                          {citation.url}
                        </a>
                      )}
                      <pre className="max-h-52 overflow-auto whitespace-pre-wrap rounded-md bg-slate-950 p-3 font-mono text-xs leading-5 text-slate-100">
                        {chunk?.text || 'Source excerpt unavailable.'}
                      </pre>
                    </div>
                  )}
                </div>
              );
            })}
          </div>
        </div>
      )}

      {showDetails && (
        <div className="mt-3 flex flex-wrap gap-x-4 gap-y-1 border-t border-slate-100 pt-2.5 text-[11px] text-slate-500">
          <span>Mode: {modeDisplay[result.search_mode] || result.search_mode}</span>
          {formatDuration(result.retrieval_latency_ms) && (
            <span>Search: {formatDuration(result.retrieval_latency_ms)}</span>
          )}
          {formatDuration(result.llm_latency_ms) && (
            <span>AI Reply: {formatDuration(result.llm_latency_ms)}</span>
          )}
          <span>Model: {result.generation_model || 'Groq'}</span>
        </div>
      )}
    </article>
  );
}
