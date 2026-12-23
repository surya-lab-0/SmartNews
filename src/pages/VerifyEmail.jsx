import { useEffect, useState } from 'react';
import { CheckCircle2, MailCheck } from 'lucide-react';
import { Link, useSearchParams } from 'react-router-dom';
import ErrorMessage from '../components/ErrorMessage';
import LoadingIndicator from '../components/LoadingIndicator';
import PageHeader from '../components/PageHeader';
import { verifyEmail } from '../services/subscriptionService';

// Deduplicate token verification calls across React StrictMode dev double-mounts.
const verificationRequests = new Map();

function verifyOnce(token) {
  if (!verificationRequests.has(token)) {
    const promise = verifyEmail(token);
    verificationRequests.set(token, promise);
  }
  return verificationRequests.get(token);
}

export default function VerifyEmail() {
  const [searchParams] = useSearchParams();
  const token = (searchParams.get('token') || '').trim();

  const [status, setStatus] = useState(token ? 'verifying' : 'missing');
  const [message, setMessage] = useState('');

  useEffect(() => {
    if (!token) {
      setStatus('missing');
      setMessage('No verification token was provided in the link.');
      return;
    }

    let active = true;
    setStatus('verifying');

    verifyOnce(token)
      .then((res) => {
        if (!active) return;
        setStatus('success');
        setMessage(
          res?.message ||
            'Your email address has been verified. You can now sign in.'
        );
      })
      .catch((err) => {
        if (!active) return;
        setStatus('error');
        setMessage(
          err?.message ||
            'Verification failed. The link may be invalid or expired.'
        );
      });

    return () => {
      active = false;
    };
  }, [token]);

  return (
    <div>
      <PageHeader
        eyebrow="Account Verification"
        title="Verify Your Email Address"
        description="Confirming your SmartNews email activation token."
      />

      <div className="mx-auto max-w-lg px-4 py-12 sm:px-6">
        <div className="rounded-2xl border border-stone-200 bg-white p-8 shadow-xs">
          {status === 'verifying' && (
            <div className="py-6">
              <LoadingIndicator label="Verifying your email address..." />
            </div>
          )}

          {status === 'success' && (
            <div className="text-center">
              <span className="mx-auto inline-flex h-12 w-12 items-center justify-center rounded-full bg-emerald-100 text-emerald-700">
                <CheckCircle2 className="h-7 w-7" aria-hidden="true" />
              </span>
              <h2 className="mt-4 font-serif text-2xl font-semibold text-slate-900">
                Email Verified
              </h2>
              <p className="mt-2 text-sm leading-relaxed text-slate-600">
                {message}
              </p>
              <div className="mt-6 flex flex-col justify-center gap-3 sm:flex-row">
                <Link
                  to="/sign-in"
                  className="rounded-lg bg-blue-700 px-5 py-2.5 text-sm font-semibold text-white transition-colors hover:bg-blue-800"
                >
                  Sign In to SmartNews
                </Link>
                <Link
                  to="/"
                  className="rounded-lg border border-stone-300 bg-white px-5 py-2.5 text-sm font-semibold text-slate-700 transition-colors hover:bg-stone-50"
                >
                  Return to Home
                </Link>
              </div>
            </div>
          )}

          {(status === 'error' || status === 'missing') && (
            <div>
              <div className="mb-4 inline-flex h-10 w-10 items-center justify-center rounded-full bg-red-50 text-red-700">
                <MailCheck className="h-5 w-5" aria-hidden="true" />
              </div>
              <ErrorMessage title="Verification Could Not Be Completed" message={message} />
              <div className="mt-6 flex flex-wrap gap-3">
                <Link
                  to="/subscribe"
                  className="rounded-lg bg-blue-700 px-4 py-2 text-sm font-semibold text-white hover:bg-blue-800"
                >
                  Register Again
                </Link>
                <Link
                  to="/"
                  className="rounded-lg border border-stone-300 bg-white px-4 py-2 text-sm font-semibold text-slate-700 hover:bg-stone-50"
                >
                  Return to Home
                </Link>
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
