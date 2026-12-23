import { useRef, useState } from 'react';
import { AlertCircle, ArrowRight, Eye, EyeOff } from 'lucide-react';
import { Link } from 'react-router-dom';
import CategorySelector from './CategorySelector';
import ErrorMessage from './ErrorMessage';
import FormInput from './FormInput';
import FrequencySelector from './FrequencySelector';
import LoadingIndicator from './LoadingIndicator';

export default function SubscriptionForm({
  values,
  errors,
  isSubmitting,
  submitError,
  onFieldChange,
  onFieldBlur,
  onToggleCategory,
  onSelectFrequency,
  onSubmit,
  onReset,
}) {
  const [showPassword, setShowPassword] = useState(false);
  const [showConfirmPassword, setShowConfirmPassword] = useState(false);

  const fullNameRef = useRef(null);
  const emailRef = useRef(null);
  const passwordRef = useRef(null);
  const confirmPasswordRef = useRef(null);
  const categoriesRef = useRef(null);
  const consentRef = useRef(null);

  const focusFirstError = (validationErrors) => {
    if (validationErrors.fullName) {
      fullNameRef.current?.focus();
    } else if (validationErrors.email) {
      emailRef.current?.focus();
    } else if (validationErrors.password) {
      passwordRef.current?.focus();
    } else if (validationErrors.passwordConfirmation) {
      confirmPasswordRef.current?.focus();
    } else if (validationErrors.categories) {
      const firstCatBtn = categoriesRef.current?.querySelector('button');
      firstCatBtn?.focus();
    } else if (validationErrors.consent) {
      consentRef.current?.focus();
    }
  };

  const handleFormSubmit = async (event) => {
    event.preventDefault();
    await onSubmit({
      onValidationError: focusFirstError,
    });
  };

  return (
    <form
      onSubmit={handleFormSubmit}
      noValidate
      className="space-y-8 rounded-2xl border border-stone-200 bg-white p-6 shadow-xs sm:p-10"
    >
      {submitError && (
        <ErrorMessage
          title="Please check your subscription details"
          message={submitError}
        />
      )}

      {/* Section A: Personal Information & Account Security */}
      <section aria-labelledby="personal-info-heading">
        <div className="border-b border-stone-200 pb-3">
          <p className="text-xs font-semibold uppercase tracking-widest text-blue-700">
            Section 1
          </p>
          <h2
            id="personal-info-heading"
            className="mt-1 font-serif text-xl font-semibold text-slate-900"
          >
            Personal Information
          </h2>
        </div>

        <div className="mt-5 grid grid-cols-1 gap-5 sm:grid-cols-2">
          <FormInput
            ref={fullNameRef}
            id="fullName"
            name="fullName"
            label="Full Name"
            type="text"
            value={values.fullName}
            onChange={(e) => onFieldChange('fullName', e.target.value)}
            onBlur={() => onFieldBlur('fullName')}
            placeholder="e.g., Priya Nair"
            autoComplete="name"
            required
            disabled={isSubmitting}
            error={errors.fullName}
            maxLength={120}
          />

          <FormInput
            ref={emailRef}
            id="email"
            name="email"
            label="Email Address"
            type="email"
            value={values.email}
            onChange={(e) => onFieldChange('email', e.target.value)}
            onBlur={() => onFieldBlur('email')}
            placeholder="you@example.com"
            autoComplete="email"
            required
            disabled={isSubmitting}
            error={errors.email}
            maxLength={254}
          />

          <FormInput
            ref={passwordRef}
            id="password"
            name="password"
            label="Password"
            type={showPassword ? 'text' : 'password'}
            value={values.password}
            onChange={(e) => onFieldChange('password', e.target.value)}
            onBlur={() => onFieldBlur('password')}
            placeholder="Minimum 8 characters"
            autoComplete="new-password"
            required
            disabled={isSubmitting}
            error={errors.password}
            helperText="Use at least 8 characters with uppercase, lowercase, and a number."
            maxLength={128}
            rightElement={
              <button
                type="button"
                onClick={() => setShowPassword((prev) => !prev)}
                disabled={isSubmitting}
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

          <FormInput
            ref={confirmPasswordRef}
            id="passwordConfirmation"
            name="passwordConfirmation"
            label="Confirm Password"
            type={showConfirmPassword ? 'text' : 'password'}
            value={values.passwordConfirmation}
            onChange={(e) => onFieldChange('passwordConfirmation', e.target.value)}
            onBlur={() => onFieldBlur('passwordConfirmation')}
            placeholder="Re-enter your password"
            autoComplete="new-password"
            required
            disabled={isSubmitting}
            error={errors.passwordConfirmation}
            maxLength={128}
            rightElement={
              <button
                type="button"
                onClick={() => setShowConfirmPassword((prev) => !prev)}
                disabled={isSubmitting}
                aria-label={
                  showConfirmPassword
                    ? 'Hide password confirmation'
                    : 'Show password confirmation'
                }
                aria-pressed={showConfirmPassword}
                className="rounded-md p-1.5 text-slate-500 transition-colors hover:bg-stone-100 hover:text-slate-800"
              >
                {showConfirmPassword ? (
                  <EyeOff className="h-4 w-4" aria-hidden="true" />
                ) : (
                  <Eye className="h-4 w-4" aria-hidden="true" />
                )}
              </button>
            }
          />
        </div>
      </section>

      {/* Section B: News Preferences */}
      <section ref={categoriesRef} aria-labelledby="news-categories-heading">
        <div className="border-b border-stone-200 pb-3">
          <p className="text-xs font-semibold uppercase tracking-widest text-blue-700">
            Section 2
          </p>
          <h2
            id="news-categories-heading"
            className="mt-1 font-serif text-xl font-semibold text-slate-900"
          >
            News Preferences
          </h2>
        </div>

        <div className="mt-4">
          <CategorySelector
            selectedCategories={values.categories}
            onToggle={onToggleCategory}
            error={errors.categories}
            disabled={isSubmitting}
            headingId="news-categories-heading"
          />
        </div>
      </section>

      {/* Section C: Delivery Frequency */}
      <section aria-labelledby="delivery-frequency-heading">
        <div className="border-b border-stone-200 pb-3">
          <p className="text-xs font-semibold uppercase tracking-widest text-blue-700">
            Section 3
          </p>
          <h2
            id="delivery-frequency-heading"
            className="mt-1 font-serif text-xl font-semibold text-slate-900"
          >
            Delivery Frequency
          </h2>
        </div>

        <div className="mt-4">
          <FrequencySelector
            selectedFrequency={values.frequency}
            onSelect={onSelectFrequency}
            error={errors.frequency}
            disabled={isSubmitting}
            headingId="delivery-frequency-heading"
          />
        </div>
      </section>

      {/* Section D: Consent */}
      <section aria-labelledby="consent-heading">
        <div className="border-b border-stone-200 pb-3">
          <p className="text-xs font-semibold uppercase tracking-widest text-blue-700">
            Section 4
          </p>
          <h2
            id="consent-heading"
            className="mt-1 font-serif text-xl font-semibold text-slate-900"
          >
            Email Consent
          </h2>
        </div>

        <div className="mt-4 rounded-xl border border-stone-200 bg-stone-50/70 p-4">
          <label
            htmlFor="consent-checkbox"
            className="flex cursor-pointer items-start gap-3"
          >
            <input
              ref={consentRef}
              id="consent-checkbox"
              name="consent"
              type="checkbox"
              checked={values.consent}
              disabled={isSubmitting}
              onChange={(e) => onFieldChange('consent', e.target.checked)}
              aria-invalid={Boolean(errors.consent)}
              aria-describedby={errors.consent ? 'consent-error' : undefined}
              className="mt-1 h-4 w-4 rounded border-stone-300 text-blue-700 focus:ring-blue-600"
            />
            <span className="text-sm leading-relaxed text-slate-700">
              I agree to receive personalized news updates through email.{' '}
              <span className="text-slate-500">
                (Review our{' '}
                <Link
                  to="/privacy"
                  className="font-medium text-blue-700 underline underline-offset-2 hover:text-blue-900"
                >
                  Privacy Policy
                </Link>{' '}
                and{' '}
                <Link
                  to="/terms"
                  className="font-medium text-blue-700 underline underline-offset-2 hover:text-blue-900"
                >
                  Terms and Conditions
                </Link>{' '}
                policies.)
              </span>
            </span>
          </label>

          {errors.consent && (
            <p
              id="consent-error"
              role="alert"
              className="mt-2.5 flex items-center gap-1.5 text-xs font-medium text-red-700"
            >
              <AlertCircle className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
              <span>{errors.consent}</span>
            </p>
          )}
        </div>
      </section>

      {/* Section E: Submission */}
      <div className="flex flex-col-reverse items-stretch justify-between gap-3 border-t border-stone-200 pt-6 sm:flex-row sm:items-center">
        <button
          type="button"
          onClick={onReset}
          disabled={isSubmitting}
          className="rounded-lg border border-stone-300 bg-white px-4 py-2.5 text-sm font-semibold text-slate-700 transition-colors hover:bg-stone-50 disabled:cursor-not-allowed disabled:opacity-50"
        >
          Reset Form
        </button>

        <button
          type="submit"
          disabled={isSubmitting}
          className="inline-flex items-center justify-center gap-2 rounded-lg bg-blue-700 px-6 py-3 text-sm font-semibold text-white shadow-xs transition-colors hover:bg-blue-800 disabled:cursor-not-allowed disabled:bg-blue-400"
        >
          {isSubmitting ? (
            <LoadingIndicator
              inline
              size="sm"
              label="Creating Subscription..."
            />
          ) : (
            <>
              <span>Submit Subscription</span>
              <ArrowRight className="h-4 w-4" aria-hidden="true" />
            </>
          )}
        </button>
      </div>
    </form>
  );
}
