import { useEffect, useRef, useState } from 'react';
import { useAuth } from '../context/AuthContext.jsx';

export default function Login() {
  const { authConfig, authError, setAuthError, signInWithGoogle } = useAuth();
  const buttonContainerRef = useRef(null);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [scriptError, setScriptError] = useState('');

  const clientId = authConfig?.google_client_id;

  useEffect(() => {
    if (!clientId || !buttonContainerRef.current) return undefined;

    let cancelled = false;
    let pollTimer = null;

    const renderGoogleButton = () => {
      if (cancelled || !buttonContainerRef.current || !window.google?.accounts?.id) {
        return false;
      }

      buttonContainerRef.current.innerHTML = '';
      window.google.accounts.id.initialize({
        client_id: clientId,
        callback: async (response) => {
          if (!response?.credential) {
            setAuthError('Google did not return a sign-in token.');
            return;
          }

          try {
            setIsSubmitting(true);
            setAuthError('');
            await signInWithGoogle(response.credential);
          } catch (error) {
            setAuthError(error.message || 'Sign-in failed.');
          } finally {
            setIsSubmitting(false);
          }
        },
      });

      window.google.accounts.id.renderButton(buttonContainerRef.current, {
        theme: 'outline',
        size: 'large',
        text: 'continue_with',
        shape: 'pill',
        width: 300,
        logo_alignment: 'left',
      });
      return true;
    };

    if (!renderGoogleButton()) {
      let attempts = 0;
      pollTimer = window.setInterval(() => {
        attempts += 1;
        if (renderGoogleButton()) {
          window.clearInterval(pollTimer);
        } else if (attempts >= 30) {
          window.clearInterval(pollTimer);
          if (!cancelled) {
            setScriptError('Could not load Google Sign-In. Check your internet connection or ad blocker.');
          }
        }
      }, 250);
    }

    return () => {
      cancelled = true;
      if (pollTimer) {
        window.clearInterval(pollTimer);
      }
    };
  }, [clientId, setAuthError, signInWithGoogle]);

  return (
    <div className="flex min-h-screen items-center justify-center px-4 py-12">
      <div className="w-full max-w-md overflow-hidden rounded-3xl border border-slate-200 bg-white p-9 shadow-sm">
        <div className="text-center">
          <div className="mx-auto flex h-14 w-14 items-center justify-center rounded-2xl bg-blue-600 text-2xl font-extrabold text-white shadow-lg shadow-blue-600/30">
            H
          </div>
          <h1 className="mt-5 text-3xl font-extrabold tracking-tight text-slate-950">
            HireLens <span className="text-blue-600">AI</span>
          </h1>
          <p className="mt-2 text-sm leading-6 text-slate-500">
            Evidence-backed resume screening with unbiased anonymization and human-in-the-loop review.
          </p>
        </div>

        <div className="mt-8 flex flex-col items-center">
          {clientId ? (
            <>
              <div
                ref={buttonContainerRef}
                className={isSubmitting ? 'pointer-events-none opacity-60' : 'transition hover:scale-[1.01]'}
              />
              {isSubmitting && (
                <p className="mt-3 text-xs font-medium text-blue-600">Signing you in...</p>
              )}
            </>
          ) : (
            <div className="w-full rounded-xl border border-amber-200 bg-amber-50 p-4 text-left text-xs leading-5 text-amber-900">
              <p className="font-semibold">Google Sign-In is not configured yet</p>
              <p className="mt-1">
                Add <code className="rounded bg-amber-100 px-1">GOOGLE_CLIENT_ID</code> and{' '}
                <code className="rounded bg-amber-100 px-1">JWT_SECRET</code> to backend{' '}
                <code className="rounded bg-amber-100 px-1">.env</code>, then restart.
              </p>
            </div>
          )}

          {(authError || scriptError) && (
            <div className="mt-4 w-full rounded-xl border border-rose-200 bg-rose-50 px-3 py-2.5 text-center text-xs font-medium text-rose-700">
              {authError || scriptError}
            </div>
          )}
        </div>

        <div className="mt-8 space-y-2.5 border-t border-slate-100 pt-5 text-xs text-slate-600">
          <p className="flex items-center gap-2.5">
            <span className="h-2 w-2 shrink-0 rounded-full bg-blue-600" />
            Isolated private workspace per recruiter
          </p>
          <p className="flex items-center gap-2.5">
            <span className="h-2 w-2 shrink-0 rounded-full bg-emerald-500" />
            Cited resume quotes for every score
          </p>
          <p className="flex items-center gap-2.5">
            <span className="h-2 w-2 shrink-0 rounded-full bg-amber-500" />
            Bulk upload + public Apply Links
          </p>
        </div>
      </div>
    </div>
  );
}
