import { useMemo, useRef, useState } from 'react';
import { CheckCircle2, Eye, EyeOff, Lock } from 'lucide-react';
import { Link, useLocation, useSearchParams } from 'react-router-dom';
import ErrorMessage from '../components/ErrorMessage';
import FormInput from '../components/FormInput';
import LoadingIndicator from '../components/LoadingIndicator';
import PageHeader from '../components/PageHeader';
import { confirmPasswordReset } from '../services/subscriptionService';
import { validatePassword, validatePasswordConfirmation } from '../utils/validation';

export default function ResetPassword() {
  const [searchParams] = useSearchParams();
  const location = useLocation();
  const token = useMemo(() => {
    const queryToken = searchParams.get('token');
    if (queryToken) return queryToken;
    const prefix = '/reset-password/';
    if (location.pathname.startsWith(prefix)) {
      return decodeURIComponent(location.pathname.slice(prefix.length)).trim();
    }
    return '';
  }, [searchParams, location.pathname]);

  const [password, setPassword] = useState('');
  const [passwordConfirmation, setPasswordConfirmation] = useState('');
  const [showPassword, setShowPassword] = useState(false);
  const [errors, setErrors] = useState({});
  const [submitError, setSubmitError] = useState('');
  const [doneMessage, setDoneMessage] = useState('');
  const [isSubmitting, setIsSubmitting] = useState(false);

  const submittingRef = useRef(false);

  const handleSubmit = async (event) => {
    event.preventDefault();
    if (submittingRef.current) return;

    setSubmitError('');
    if (!token) {
      setSubmitError('Missing password reset token. Please open the full link from your email.');
      return;
    }

    const pwErr = validatePassword(password);
    const confirmErr = validatePasswordConfirmation(password, passwordConfirmation);
    const nextErrors = {};
    if (pwErr) nextErrors.password = pwErr;
    if (confirmErr) nextErrors.passwordConfirmation = confirmErr;
    setErrors(nextErrors);
    if (Object.keys(nextErrors).length > 0) return;

    submittingRef.current = true;
    setIsSubmitting(true);
    try {
      const res = await confirmPasswordReset({
        token,
        password,
        passwordConfirmation,
      });
      setDoneMessage(
        res?.message ||
          'Your password has been reset and existing sessions have been signed out.'
      );
    } catch (err) {
      setSubmitError(err?.message || 'Unable to reset password. The link may be expired or used.');
    } finally {
      submittingRef.current = false;
      setIsSubmitting(false);
    }
  };

  return (
    <div>
      <PageHeader
        eyebrow="Account Recovery"
        title="Choose a New Password"
        description="Set a strong new password for your Auvyrix account. All active sessions will be signed out."
      />

      <div className="mx-auto max-w-md px-4 py-12 sm:px-6">
        <div className="rounded-2xl border border-stone-200 bg-white p-6 shadow-xs sm:p-8">
          {doneMessage ? (
            <div className="text-center">
              <span className="mx-auto inline-flex h-12 w-12 items-center justify-center rounded-full bg-emerald-100 text-emerald-700">
                <CheckCircle2 className="h-7 w-7" aria-hidden="true" />
              </span>
              <h2 className="mt-4 font-serif text-2xl font-semibold text-slate-900">
                Password Updated
              </h2>
              <p className="mt-2 text-sm leading-relaxed text-slate-600">{doneMessage}</p>
              <Link
                to="/sign-in"
                className="mt-6 inline-flex w-full items-center justify-center rounded-lg bg-blue-700 px-5 py-2.5 text-sm font-semibold text-white transition-colors hover:bg-blue-800"
              >
                Sign In with New Password
              </Link>
            </div>
          ) : (
            <form onSubmit={handleSubmit} noValidate className="space-y-5">
              {submitError && (
                <ErrorMessage title="Reset Failed" message={submitError} />
              )}

              <FormInput
                id="reset-password"
                name="password"
                label="New Password"
                type={showPassword ? 'text' : 'password'}
                value={password}
                onChange={(e) => {
                  setPassword(e.target.value);
                  if (errors.password) {
                    setErrors((prev) => ({
                      ...prev,
                      password: validatePassword(e.target.value) || undefined,
                    }));
                  }
                }}
                placeholder="At least 8 characters with uppercase, lowercase, and a number"
                autoComplete="new-password"
                required
                disabled={isSubmitting}
                error={errors.password}
                rightElement={
                  <button
                    type="button"
                    onClick={() => setShowPassword((prev) => !prev)}
                    aria-label={showPassword ? 'Hide password' : 'Show password'}
                    className="rounded-md p-1.5 text-slate-500 transition-colors hover:bg-stone-100 hover:text-slate-800"
                  >
                    {showPassword ? (
                      <EyeOff className="h-4 w-4" aria-hidden="true" />
                    ) : (
                      <Eye className="h-4 w-4" aria-hidden="true" />
                    )}
                  </button>
                }
              />

              <FormInput
                id="reset-password-confirm"
                name="passwordConfirmation"
                label="Confirm New Password"
                type={showPassword ? 'text' : 'password'}
                value={passwordConfirmation}
                onChange={(e) => {
                  setPasswordConfirmation(e.target.value);
                  if (errors.passwordConfirmation) {
                    setErrors((prev) => ({
                      ...prev,
                      passwordConfirmation:
                        validatePasswordConfirmation(password, e.target.value) || undefined,
                    }));
                  }
                }}
                placeholder="Re-enter your new password"
                autoComplete="new-password"
                required
                disabled={isSubmitting}
                error={errors.passwordConfirmation}
              />

              <button
                type="submit"
                disabled={isSubmitting}
                className="flex w-full items-center justify-center gap-2 rounded-lg bg-blue-700 px-5 py-2.5 text-sm font-semibold text-white shadow-xs transition-colors hover:bg-blue-800 disabled:cursor-not-allowed disabled:bg-blue-400"
              >
                {isSubmitting ? (
                  <LoadingIndicator inline size="sm" label="Updating Password..." />
                ) : (
                  <>
                    <Lock className="h-4 w-4" aria-hidden="true" />
                    <span>Reset Password</span>
                  </>
                )}
              </button>

              <div className="border-t border-stone-200 pt-4 text-center">
                <Link
                  to="/forgot-password"
                  className="text-sm font-medium text-blue-700 hover:text-blue-900 hover:underline"
                >
                  Request a new reset link
                </Link>
              </div>
            </form>
          )}
        </div>
      </div>
    </div>
  );
}
