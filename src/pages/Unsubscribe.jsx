import { useEffect, useState } from 'react';
import { MailMinus } from 'lucide-react';
import { Link, useSearchParams } from 'react-router-dom';
import ErrorMessage from '../components/ErrorMessage';
import LoadingIndicator from '../components/LoadingIndicator';
import PageHeader from '../components/PageHeader';
import SuccessNotification from '../components/SuccessNotification';
import {
  confirmUnsubscribe,
  getUnsubscribeInfo,
} from '../services/subscriptionService';

export default function Unsubscribe() {
  const [searchParams] = useSearchParams();
  const token = searchParams.get('token') || '';

  const [loading, setLoading] = useState(Boolean(token));
  const [info, setInfo] = useState(null);
  const [submitting, setSubmitting] = useState(false);
  const [doneMessage, setDoneMessage] = useState('');
  const [error, setError] = useState(
    token ? '' : 'Missing unsubscribe token in URL.'
  );

  useEffect(() => {
    if (!token) return;
    let cancelled = false;
    setLoading(true);
    setError('');

    getUnsubscribeInfo(token)
      .then((data) => {
        if (!cancelled) setInfo(data);
      })
      .catch((err) => {
        if (!cancelled) {
          setError(err?.message || 'Unable to validate unsubscribe link.');
        }
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });

    return () => {
      cancelled = true;
    };
  }, [token]);

  const handleConfirm = async () => {
    if (!token || submitting) return;
    setSubmitting(true);
    setError('');

    try {
      const res = await confirmUnsubscribe(token);
      setDoneMessage(res?.message || 'You have been unsubscribed.');
    } catch (err) {
      setError(err?.message || 'Unable to complete unsubscribe request.');
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div>
      <PageHeader
        eyebrow="Email Preferences"
        title="Unsubscribe from SmartNews"
        description="Confirm whether you would like to stop receiving SmartNews newsletter editions."
      />

      <div className="mx-auto max-w-lg px-4 py-12 sm:px-6">
        <div className="rounded-2xl border border-stone-200 bg-white p-8 shadow-xs">
          {loading ? (
            <LoadingIndicator label="Checking your unsubscribe link..." />
          ) : doneMessage ? (
            <div className="space-y-5">
              <SuccessNotification title="Unsubscribed" message={doneMessage} />
              <div className="flex flex-wrap gap-3">
                <Link
                  to="/"
                  className="rounded-lg bg-blue-700 px-4 py-2 text-sm font-semibold text-white hover:bg-blue-800"
                >
                  Return to Home
                </Link>
              </div>
            </div>
          ) : error ? (
            <div className="space-y-5">
              <ErrorMessage title="Invalid Link" message={error} />
              <Link
                to="/"
                className="inline-block rounded-lg border border-stone-300 bg-white px-4 py-2 text-sm font-semibold text-slate-700 hover:bg-stone-50"
              >
                Return to Home
              </Link>
            </div>
          ) : info && !info.valid ? (
            <div className="space-y-5">
              <ErrorMessage title="Invalid Unsubscribe Token" message={info.message} />
              <Link
                to="/"
                className="inline-block rounded-lg border border-stone-300 bg-white px-4 py-2 text-sm font-semibold text-slate-700 hover:bg-stone-50"
              >
                Return to Home
              </Link>
            </div>
          ) : info && info.already_unsubscribed ? (
            <div className="space-y-5">
              <SuccessNotification
                title="Already Unsubscribed"
                message={`${info.message}${info.masked_email ? ` (${info.masked_email})` : ''}`}
              />
              <Link
                to="/"
                className="inline-block rounded-lg bg-blue-700 px-4 py-2 text-sm font-semibold text-white hover:bg-blue-800"
              >
                Return to Home
              </Link>
            </div>
          ) : info ? (
            <div className="space-y-5">
              <div className="inline-flex h-11 w-11 items-center justify-center rounded-full bg-amber-50 text-amber-800">
                <MailMinus className="h-5 w-5" aria-hidden="true" />
              </div>
              <h2 className="font-serif text-2xl font-semibold text-slate-900">
                Confirm Unsubscribe
              </h2>
              <p className="text-sm leading-relaxed text-slate-600">
                {info.message}
                {info.masked_email && (
                  <>
                    {' '}
                    Account: <strong className="text-slate-900">{info.masked_email}</strong>
                  </>
                )}
              </p>
              <div className="flex flex-wrap gap-3 pt-2">
                <button
                  type="button"
                  onClick={handleConfirm}
                  disabled={submitting}
                  className="inline-flex items-center justify-center rounded-lg bg-red-700 px-5 py-2.5 text-sm font-semibold text-white transition-colors hover:bg-red-800 disabled:bg-red-400"
                >
                  {submitting ? (
                    <LoadingIndicator inline size="sm" label="Unsubscribing..." />
                  ) : (
                    'Confirm Unsubscribe'
                  )}
                </button>
                <Link
                  to="/"
                  className="rounded-lg border border-stone-300 bg-white px-5 py-2.5 text-sm font-semibold text-slate-700 transition-colors hover:bg-stone-50"
                >
                  Keep Subscription
                </Link>
              </div>
            </div>
          ) : null}
        </div>
      </div>
    </div>
  );
}
