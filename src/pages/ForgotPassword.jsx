import { useRef, useState } from 'react';
import { ArrowLeft, Mail } from 'lucide-react';
import { Link } from 'react-router-dom';
import ErrorMessage from '../components/ErrorMessage';
import FormInput from '../components/FormInput';
import LoadingIndicator from '../components/LoadingIndicator';
import PageHeader from '../components/PageHeader';
import SuccessNotification from '../components/SuccessNotification';
import { requestPasswordReset } from '../services/subscriptionService';
import { trimValue, validateEmail } from '../utils/validation';

export default function ForgotPassword() {
  const [email, setEmail] = useState('');
  const [emailError, setEmailError] = useState('');
  const [submitError, setSubmitError] = useState('');
  const [successMessage, setSuccessMessage] = useState('');
  const [isSubmitting, setIsSubmitting] = useState(false);

  const emailRef = useRef(null);
  const submittingRef = useRef(false);

  const handleSubmit = async (event) => {
    event.preventDefault();
    if (submittingRef.current) return;

    const cleaned = trimValue(email);
    setEmail(cleaned);
    setSubmitError('');

    const err = validateEmail(cleaned);
    setEmailError(err || '');
    if (err) {
      emailRef.current?.focus();
      return;
    }

    submittingRef.current = true;
    setIsSubmitting(true);
    try {
      const res = await requestPasswordReset(cleaned);
      setSuccessMessage(
        res?.message ||
          'If an active verified account exists for that email address, a password reset link has been sent.'
      );
    } catch (errResponse) {
      setSubmitError(
        errResponse?.message || 'Unable to process your password reset request right now.'
      );
    } finally {
      submittingRef.current = false;
      setIsSubmitting(false);
    }
  };

  return (
    <div>
      <PageHeader
        eyebrow="Account Recovery"
        title="Forgot Your Password?"
        description="Enter your verified account email and we will send a single-use link to reset your password."
      />

      <div className="mx-auto max-w-md px-4 py-12 sm:px-6">
        <div className="rounded-2xl border border-stone-200 bg-white p-6 shadow-xs sm:p-8">
          {submitError && (
            <ErrorMessage title="Request Failed" message={submitError} className="mb-5" />
          )}

          {successMessage ? (
            <div className="space-y-5">
              <SuccessNotification title="Check Your Inbox" message={successMessage} />
              <p className="text-xs leading-relaxed text-slate-600">
                Reset links expire in 45 minutes and can only be used once. Remember to check your
                spam folder if the message does not arrive promptly.
              </p>
              <Link
                to="/sign-in"
                className="inline-flex w-full items-center justify-center gap-2 rounded-lg bg-blue-700 px-5 py-2.5 text-sm font-semibold text-white transition-colors hover:bg-blue-800"
              >
                <ArrowLeft className="h-4 w-4" aria-hidden="true" />
                <span>Return to Sign In</span>
              </Link>
            </div>
          ) : (
            <form onSubmit={handleSubmit} noValidate className="space-y-5">
              <FormInput
                ref={emailRef}
                id="forgot-email"
                name="email"
                label="Email Address"
                type="email"
                value={email}
                onChange={(e) => {
                  setEmail(e.target.value);
                  if (emailError) setEmailError(validateEmail(e.target.value) || '');
                }}
                placeholder="you@example.com"
                autoComplete="email"
                required
                disabled={isSubmitting}
                error={emailError}
              />

              <button
                type="submit"
                disabled={isSubmitting}
                className="flex w-full items-center justify-center gap-2 rounded-lg bg-blue-700 px-5 py-2.5 text-sm font-semibold text-white shadow-xs transition-colors hover:bg-blue-800 disabled:cursor-not-allowed disabled:bg-blue-400"
              >
                {isSubmitting ? (
                  <LoadingIndicator inline size="sm" label="Sending Reset Link..." />
                ) : (
                  <>
                    <Mail className="h-4 w-4" aria-hidden="true" />
                    <span>Send Reset Link</span>
                  </>
                )}
              </button>

              <div className="border-t border-stone-200 pt-4 text-center">
                <Link
                  to="/sign-in"
                  className="text-sm font-medium text-blue-700 hover:text-blue-900 hover:underline"
                >
                  Back to Sign In
                </Link>
              </div>
            </form>
          )}
        </div>
      </div>
    </div>
  );
}
