export const API_BASE_URL = import.meta.env.VITE_API_BASE_URL ?? 'http://localhost:8000/api';

const JOBS_CHANGED_EVENT = 'hirelens:jobs-changed';
const UNAUTHORIZED_EVENT = 'devrag:unauthorized';
const TOKEN_STORAGE_KEY = 'devrag_auth_token';

export function getStoredToken() {
  try {
    return window.localStorage.getItem(TOKEN_STORAGE_KEY) || '';
  } catch {
    return '';
  }
}

export function setStoredToken(token) {
  try {
    if (token) {
      window.localStorage.setItem(TOKEN_STORAGE_KEY, token);
    } else {
      window.localStorage.removeItem(TOKEN_STORAGE_KEY);
    }
  } catch {
    // Ignore storage quota or privacy-mode errors.
  }
}

export function notifySourcesChanged() {
  window.dispatchEvent(new Event(JOBS_CHANGED_EVENT));
}

export function onJobsChanged(handler) {
  window.addEventListener(JOBS_CHANGED_EVENT, handler);
  return () => window.removeEventListener(JOBS_CHANGED_EVENT, handler);
}

export function onUnauthorized(handler) {
  window.addEventListener(UNAUTHORIZED_EVENT, handler);
  return () => window.removeEventListener(UNAUTHORIZED_EVENT, handler);
}

export async function authFetch(url, options = {}) {
  const token = getStoredToken();
  const headers = new Headers(options.headers || {});
  if (token) {
    headers.set('Authorization', `Bearer ${token}`);
  }

  const response = await fetch(url, {
    ...options,
    headers,
  });

  if (response.status === 401 && token) {
    setStoredToken('');
    window.dispatchEvent(new Event(UNAUTHORIZED_EVENT));
  }

  return response;
}

export async function fetchAuthConfig() {
  const response = await fetch(`${API_BASE_URL}/auth/config`);
  const data = await response.json();

  if (!response.ok) {
    throw new Error(data.detail || 'Failed to load authentication settings.');
  }

  return data;
}

export async function signInWithGoogleCredential(credential) {
  const response = await fetch(`${API_BASE_URL}/auth/google`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ credential }),
  });
  const data = await response.json();

  if (!response.ok) {
    throw new Error(data.detail || 'Google sign-in failed.');
  }

  setStoredToken(data.access_token);
  return data;
}

export async function fetchCurrentUser() {
  const response = await authFetch(`${API_BASE_URL}/auth/me`);
  if (!response.ok) {
    throw new Error('Not authenticated.');
  }
  return response.json();
}

export async function fetchHiringDashboard() {
  const response = await authFetch(`${API_BASE_URL}/jobs/dashboard`);
  const data = await response.json();

  if (!response.ok) {
    throw new Error(data.detail || 'Failed to load dashboard.');
  }

  return data;
}

export async function fetchJobs() {
  const response = await authFetch(`${API_BASE_URL}/jobs`);
  const data = await response.json();

  if (!response.ok) {
    throw new Error(data.detail || 'Failed to load jobs.');
  }

  return data;
}

export async function previewJobRubric(payload) {
  const response = await authFetch(`${API_BASE_URL}/jobs/rubric-preview`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
  const data = await response.json();

  if (!response.ok) {
    throw new Error(data.detail || 'Failed to generate rubric.');
  }

  return data;
}

export async function createJob(payload) {
  const response = await authFetch(`${API_BASE_URL}/jobs`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
  const data = await response.json();

  if (!response.ok) {
    throw new Error(data.detail || 'Failed to create job.');
  }

  notifySourcesChanged();
  return data;
}

export async function updateJob(jobId, payload) {
  const response = await authFetch(`${API_BASE_URL}/jobs/${encodeURIComponent(jobId)}`, {
    method: 'PATCH',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
  const data = await response.json();

  if (!response.ok) {
    throw new Error(data.detail || 'Failed to update job.');
  }

  notifySourcesChanged();
  return data;
}

export async function deleteJob(jobId) {
  const response = await authFetch(`${API_BASE_URL}/jobs/${encodeURIComponent(jobId)}`, {
    method: 'DELETE',
  });
  const data = await response.json();

  if (!response.ok) {
    throw new Error(data.detail || 'Failed to delete job.');
  }

  notifySourcesChanged();
  return data;
}

export async function fetchPublicJob(jobId) {
  const response = await fetch(`${API_BASE_URL}/public/jobs/${encodeURIComponent(jobId)}`);
  const data = await response.json();

  if (!response.ok) {
    throw new Error(data.detail || 'Job not found.');
  }

  return data;
}

export async function fetchJobCandidates(jobId) {
  const response = await authFetch(`${API_BASE_URL}/jobs/${encodeURIComponent(jobId)}/candidates`);
  const data = await response.json();

  if (!response.ok) {
    throw new Error(data.detail || 'Failed to load candidates.');
  }

  return data;
}

export async function uploadBulkResumes(jobId, fileList) {
  const formData = new FormData();
  Array.from(fileList).forEach((file) => {
    formData.append('files', file);
  });

  const response = await authFetch(`${API_BASE_URL}/jobs/${encodeURIComponent(jobId)}/candidates/bulk`, {
    method: 'POST',
    body: formData,
  });
  const data = await response.json();

  if (!response.ok) {
    throw new Error(data.detail || 'Bulk upload failed.');
  }

  notifySourcesChanged();
  return data;
}

export async function submitPublicApplication(jobId, { name, email, file }) {
  const formData = new FormData();
  formData.append('name', name);
  formData.append('email', email);
  formData.append('file', file);

  const response = await fetch(`${API_BASE_URL}/public/jobs/${encodeURIComponent(jobId)}/apply`, {
    method: 'POST',
    body: formData,
  });
  const data = await response.json();

  if (!response.ok) {
    throw new Error(data.detail || 'Could not submit application.');
  }

  return data;
}

export async function saveCandidateReview(candidateId, { decision, notes }) {
  const response = await authFetch(`${API_BASE_URL}/candidates/${encodeURIComponent(candidateId)}/review`, {
    method: 'PATCH',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ decision, notes }),
  });
  const data = await response.json();

  if (!response.ok) {
    throw new Error(data.detail || 'Failed to save review decision.');
  }

  notifySourcesChanged();
  return data;
}

export async function deleteCandidate(candidateId) {
  const response = await authFetch(`${API_BASE_URL}/candidates/${encodeURIComponent(candidateId)}`, {
    method: 'DELETE',
  });
  const data = await response.json();

  if (!response.ok) {
    throw new Error(data.detail || 'Failed to delete candidate.');
  }

  notifySourcesChanged();
  return data;
}
