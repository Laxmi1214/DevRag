export const API_BASE_URL = import.meta.env.VITE_API_BASE_URL ?? 'http://localhost:8000/api';

const SOURCES_CHANGED_EVENT = 'devrag:sources-changed';

export function notifySourcesChanged() {
  window.dispatchEvent(new Event(SOURCES_CHANGED_EVENT));
}

export function onSourcesChanged(handler) {
  window.addEventListener(SOURCES_CHANGED_EVENT, handler);
  return () => window.removeEventListener(SOURCES_CHANGED_EVENT, handler);
}

export async function fetchSources() {
  const response = await fetch(`${API_BASE_URL}/sources`);
  const data = await response.json();

  if (!response.ok) {
    throw new Error(data.detail || 'Failed to load sources.');
  }

  return data;
}

export async function activateSource(uploadId) {
  const response = await fetch(`${API_BASE_URL}/sources/active`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
    },
    body: JSON.stringify({ upload_id: uploadId }),
  });
  const data = await response.json();

  if (!response.ok) {
    throw new Error(data.detail || 'Failed to switch active source.');
  }

  notifySourcesChanged();
  return data;
}

export async function deleteSource(uploadId) {
  const response = await fetch(`${API_BASE_URL}/sources/${encodeURIComponent(uploadId)}`, {
    method: 'DELETE',
  });
  const data = await response.json();

  if (!response.ok) {
    throw new Error(data.detail || 'Failed to delete source.');
  }

  notifySourcesChanged();
  return data;
}

export async function fetchOverviewAnalytics() {
  const response = await fetch(`${API_BASE_URL}/analytics/overview`);
  const data = await response.json();

  if (!response.ok) {
    throw new Error(data.detail || 'Failed to load overview analytics.');
  }

  return data;
}

export async function clearAnalyticsHistory() {
  const response = await fetch(`${API_BASE_URL}/analytics/history`, {
    method: 'DELETE',
  });
  const data = await response.json();

  if (!response.ok) {
    throw new Error(data.detail || 'Failed to clear history.');
  }

  return data;
}
