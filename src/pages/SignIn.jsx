import { useRef, useState } from 'react';
import { Eye, EyeOff, Lock } from 'lucide-react';
import { Link, useNavigate } from 'react-router-dom';
import ErrorMessage from '../components/ErrorMessage';
import FormInput from '../components/FormInput';
import LoadingIndicator from '../components/LoadingIndicator';
import PageHeader from '../components/PageHeader';
import SuccessNotification from '../components/SuccessNotification';
import { useAuth } from '../context/AuthContext';
import { resendVerification } from '../services/subscriptionService';
import {
  trimValue,
  validateEmail,
  validatePassword,
  validateSignInForm,
} from '../utils/validation';

export default function SignIn() {
  const navigate = useNavigate();
  const { login } = useAuth();

  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [rememberMe, setRememberMe] = useState(false);
  const [showPassword, setShowPassword] = useState(false);
  const [errors, setErrors] = useState({});
  const [isLoading, setIsLoading] = useState(false);
  const [authError, setAuthError] = useState('');
  const [unverifiedEmail, setUnverifiedEmail] = useState('');
  const [resending, setResending] = useState(false);
  const [resendMessage, setResendMessage] = useState('');
  const [forgotPasswordNotice, setForgotPasswordNotice] = useState(false);

  const isSubmittingRef = useRef(false);
  const emailRef = useRef(null);
  const passwordRef = useRef(null);

  const handleEmailChange = (e) => {
    const val = e.target.value;
    setEmail(val);
    setAuthError('');
    if (errors.email) {
      const err = validateEmail(val);
      setErrors((prev) => ({ ...prev, email: err || undefined }));
    }
  };

  const handleEmailBlur = () => {
    const cleaned = trimValue(email);
    setEmail(cleaned);
    if (cleaned || errors.email) {
      const err = validateEmail(cleaned);
      setErrors((prev) => ({ ...prev, email: err || undefined }));
    }
  };

  const handlePasswordChange = (e) => {
    const val = e.target.value;
    setPassword(val);
    setAuthError('');
    if (errors.password) {
      const err = validatePassword(val);
      setErrors((prev) => ({ ...prev, password: err || undefined }));
    }
  };

  const handleSubmit = async (event) => {
    event.preventDefault();
    if (isSubmittingRef.current) return;

    const cleanedEmail = trimValue(email);
    setEmail(cleanedEmail);
    setAuthError('');

    const validationErrors = validateSignInForm({
      email: cleanedEmail,
      password,
    });
    setErrors(validationErrors);

    if (Object.keys(validationErrors).length > 0) {
      if (validationErrors.email) {
        emailRef.current?.focus();
      } else if (validationErrors.password) {
        passwordRef.current?.focus();
      }
      return;
    }

    isSubmittingRef.current = true;
    setIsLoading(true);
    setUnverifiedEmail('');
    setResendMessage('');

    try {
      const loggedInUser = await login({
        email: cleanedEmail,
        password,
        rememberMe,
      });
      navigate(loggedInUser?.is_admin ? '/admin' : '/preferences');
    } catch (err) {
      const msg =
        err?.message || 'Unable to sign in right now. Please check your credentials.';
      setAuthError(msg);
      if (err?.status === 403 && msg.toLowerCase().includes('verify')) {
        setUnverifiedEmail(cleanedEmail);
      }
    } finally {
      isSubmittingRef.current = false;
      setIsLoading(false);
    }
  };

  const handleResendVerification = async () => {
    if (!unverifiedEmail || resending) return;
    setResending(true);
    setResendMessage('');
    try {
      const res = await resendVerification(unverifiedEmail);
      setResendMessage(res?.message || 'Verification email requested.');
    } catch (err) {
      setAuthError(err?.message || 'Unable to resend verification email.');
    } finally {
      setResending(false);
    }
  };

  return (
    <div>
      <PageHeader
        eyebrow="Subscriber Access"
        title="Sign In to SmartNews"
        description="Sign in with your verified SmartNews account to manage your categories and newsletter schedule."
      />

      <div className="mx-auto max-w-md px-4 py-12 sm:px-6">
        <div className="rounded-2xl border border-stone-200 bg-white p-6 shadow-xs sm:p-8">
          {authError && (
            <div className="mb-5 space-y-3">
              <ErrorMessage title="Sign-In Failed" message={authError} />
              {unverifiedEmail && (
                <button
                  type="button"
                  onClick={handleResendVerification}
                  disabled={resending}
                  className="w-full rounded-lg border border-blue-200 bg-blue-50 px-3.5 py-2 text-xs font-semibold text-blue-800 transition-colors hover:bg-blue-100 disabled:opacity-60"
                >
                  {resending
                    ? 'Sending verification email...'
                    : `Resend verification link to ${unverifiedEmail}`}
                </button>
              )}
            </div>
          )}

          {resendMessage && (
            <SuccessNotification
              title="Verification Requested"
              message={resendMessage}
              className="mb-5"
            />
          )}

          <form onSubmit={handleSubmit} noValidate className="space-y-5">
            <FormInput
              ref={emailRef}
              id="signin-email"
              name="email"
              label="Email Address"
              type="email"
              value={email}
              onChange={handleEmailChange}
              onBlur={handleEmailBlur}
              placeholder="you@example.com"
              autoComplete="email"
              required
              disabled={isLoading}
              error={errors.email}
            />

            <FormInput
              ref={passwordRef}
              id="signin-password"
              name="password"
              label="Password"
              type={showPassword ? 'text' : 'password'}
              value={password}
              onChange={handlePasswordChange}
              placeholder="Enter your password"
              autoComplete="current-password"
              required
              disabled={isLoading}
              error={errors.password}
              rightElement={
                <button
                  type="button"
                  onClick={() => setShowPassword((prev) => !prev)}
                  disabled={isLoading}
                  aria-label={showPassword ? 'Hide password' : 'Show password'}
                  aria-pressed={showPassword}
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

            <div className="flex items-center justify-between gap-2 text-sm">
              <label
                htmlFor="remember-me"
                className="flex cursor-pointer items-center gap-2 text-slate-700"
              >
                <input
                  id="remember-me"
                  type="checkbox"
                  checked={rememberMe}
                  disabled={isLoading}
                  onChange={(e) => setRememberMe(e.target.checked)}
                  className="h-4 w-4 rounded border-stone-300 text-blue-700 focus:ring-blue-600"
                />
                <span>Remember me</span>
              </label>

              <button
                type="button"
                onClick={() => setForgotPasswordNotice((prev) => !prev)}
                className="font-medium text-blue-700 hover:text-blue-900 hover:underline"
              >
                Forgot password?
              </button>
            </div>

            {forgotPasswordNotice && (
              <div
                role="status"
                className="rounded-lg border border-stone-200 bg-stone-50 p-3 text-xs leading-relaxed text-slate-600"
              >
                If you cannot access your password, please contact your SmartNews
                administrator or re-register if your account is not yet verified.
              </div>
            )}

            <button
              type="submit"
              disabled={isLoading}
              className="flex w-full items-center justify-center gap-2 rounded-lg bg-blue-700 px-5 py-2.5 text-sm font-semibold text-white shadow-xs transition-colors hover:bg-blue-800 disabled:cursor-not-allowed disabled:bg-blue-400"
            >
              {isLoading ? (
                <LoadingIndicator inline size="sm" label="Signing In..." />
              ) : (
                <>
                  <Lock className="h-4 w-4" aria-hidden="true" />
                  <span>Sign In</span>
                </>
              )}
            </button>
          </form>

          <p className="mt-6 border-t border-stone-200 pt-5 text-center text-sm text-slate-600">
            New to SmartNews?{' '}
            <Link
              to="/subscribe"
              className="font-semibold text-blue-700 hover:text-blue-900 hover:underline"
            >
              Create a subscription
            </Link>
          </p>
        </div>
      </div>
    </div>
  );
}
