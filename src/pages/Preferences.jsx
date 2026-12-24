import { useEffect, useMemo, useRef, useState } from 'react';
import {
  AlertCircle,
  Lock,
  RotateCcw,
  Save,
  Trash2,
  User,
} from 'lucide-react';
import { Link, useNavigate } from 'react-router-dom';
import CategorySelector from '../components/CategorySelector';
import ErrorMessage from '../components/ErrorMessage';
import FormInput from '../components/FormInput';
import FrequencySelector from '../components/FrequencySelector';
import LoadingIndicator from '../components/LoadingIndicator';
import PageHeader from '../components/PageHeader';
import SuccessNotification from '../components/SuccessNotification';
import { useAuth } from '../context/AuthContext';
import { useUnsavedChanges } from '../context/UnsavedChangesContext';
import {
  deleteSubscriberAccount,
  getSubscriberPreferences,
  updateSubscriberPreferences,
} from '../services/subscriptionService';
import { trimValue, validatePreferencesForm } from '../utils/validation';

function areArraysEqual(a, b) {
  if (a.length !== b.length) return false;
  const sortedA = [...a].sort();
  const sortedB = [...b].sort();
  return sortedA.every((val, idx) => val === sortedB[idx]);
}

const TIMEZONE_OPTIONS = [
  'Asia/Kolkata',
  'UTC',
  'America/New_York',
  'America/Los_Angeles',
  'Europe/London',
  'Asia/Singapore',
];

export default function Preferences() {
  const { isAuthenticated, user, loading: authLoading, refreshUser } = useAuth();
  const navigate = useNavigate();

  const [savedState, setSavedState] = useState(null);
  const [fullName, setFullName] = useState('');
  const [email, setEmail] = useState('');
  const [draftCategories, setDraftCategories] = useState([]);
  const [draftFrequency, setDraftFrequency] = useState('daily');
  const [preferredTime, setPreferredTime] = useState('06:30');
  const [timezone, setTimezone] = useState('Asia/Kolkata');

  const [loadingPrefs, setLoadingPrefs] = useState(false);
  const [loadError, setLoadError] = useState('');
  const [errors, setErrors] = useState({});
  const [isSaving, setIsSaving] = useState(false);
  const [successMessage, setSuccessMessage] = useState('');
  const [errorMessage, setErrorMessage] = useState('');

  const [showDeletePanel, setShowDeletePanel] = useState(false);
  const [deletePassword, setDeletePassword] = useState('');
  const [confirmPermanentDelete, setConfirmPermanentDelete] = useState(false);
  const [deleteError, setDeleteError] = useState('');
  const [isDeleting, setIsDeleting] = useState(false);

  const isSavingRef = useRef(false);
  const { setUnsavedState } = useUnsavedChanges();

  useEffect(() => {
    if (authLoading) return;
    if (!isAuthenticated) {
      setSavedState(null);
      return;
    }

    let cancelled = false;
    setLoadingPrefs(true);
    setLoadError('');

    getSubscriberPreferences()
      .then((prefs) => {
        if (cancelled) return;
        const initial = {
          fullName: prefs.full_name,
          email: prefs.email,
          categories: prefs.categoryIds || [],
          frequency: prefs.delivery_frequency || 'daily',
          preferredDeliveryTime: prefs.preferred_delivery_time || '06:30',
          timezone: prefs.timezone || 'Asia/Kolkata',
        };
        setSavedState(initial);
        setFullName(initial.fullName);
        setEmail(initial.email);
        setDraftCategories(initial.categories);
        setDraftFrequency(initial.frequency);
        setPreferredTime(initial.preferredDeliveryTime);
        setTimezone(initial.timezone);
      })
      .catch((err) => {
        if (cancelled) return;
        setLoadError(
          err?.message || 'Unable to load your subscriber preferences right now.'
        );
      })
      .finally(() => {
        if (!cancelled) setLoadingPrefs(false);
      });

    return () => {
      cancelled = true;
    };
  }, [authLoading, isAuthenticated]);

  const hasUnsavedChanges = useMemo(() => {
    if (!savedState) return false;
    return (
      trimValue(fullName) !== savedState.fullName ||
      !areArraysEqual(draftCategories, savedState.categories) ||
      draftFrequency !== savedState.frequency ||
      preferredTime !== savedState.preferredDeliveryTime ||
      timezone !== savedState.timezone
    );
  }, [
    savedState,
    fullName,
    draftCategories,
    draftFrequency,
    preferredTime,
    timezone,
  ]);

  useEffect(() => {
    setUnsavedState(
      hasUnsavedChanges,
      'You have unsaved preference changes. Leave without saving?'
    );
    return () => setUnsavedState(false);
  }, [hasUnsavedChanges, setUnsavedState]);

  useEffect(() => {
    if (!hasUnsavedChanges) return undefined;
    const handleBeforeUnload = (event) => {
      event.preventDefault();
      event.returnValue = '';
    };
    window.addEventListener('beforeunload', handleBeforeUnload);
    return () => window.removeEventListener('beforeunload', handleBeforeUnload);
  }, [hasUnsavedChanges]);

  const handleToggleCategory = (categoryId) => {
    setSuccessMessage('');
    setErrorMessage('');
    setDraftCategories((prev) => {
      const exists = prev.includes(categoryId);
      const next = exists
        ? prev.filter((id) => id !== categoryId)
        : [...prev, categoryId];
      const nextErrors = validatePreferencesForm({
        fullName,
        categories: next,
        frequency: draftFrequency,
      });
      setErrors(nextErrors);
      return next;
    });
  };

  const handleSelectFrequency = (frequencyId) => {
    setSuccessMessage('');
    setErrorMessage('');
    setDraftFrequency(frequencyId);
    const nextErrors = validatePreferencesForm({
      fullName,
      categories: draftCategories,
      frequency: frequencyId,
    });
    setErrors(nextErrors);
  };

  const handleResetChanges = () => {
    if (!savedState || isSaving) return;
    setFullName(savedState.fullName);
    setDraftCategories([...savedState.categories]);
    setDraftFrequency(savedState.frequency);
    setPreferredTime(savedState.preferredDeliveryTime);
    setTimezone(savedState.timezone);
    setErrors({});
    setErrorMessage('');
    setSuccessMessage('');
  };

  const handleSave = async (event) => {
    event.preventDefault();
    if (!savedState || isSavingRef.current) return;

    setSuccessMessage('');
    setErrorMessage('');

    const cleanedName = trimValue(fullName);
    setFullName(cleanedName);

    const validationErrors = validatePreferencesForm({
      fullName: cleanedName,
      categories: draftCategories,
      frequency: draftFrequency,
    });
    setErrors(validationErrors);

    if (Object.keys(validationErrors).length > 0) {
      setErrorMessage(
        'Please resolve the preference validation errors before saving.'
      );
      return;
    }

    if (!hasUnsavedChanges) {
      setErrorMessage('No changes have been made to your preferences.');
      return;
    }

    isSavingRef.current = true;
    setIsSaving(true);

    try {
      const updated = await updateSubscriberPreferences({
        fullName: cleanedName,
        categories: draftCategories,
        delivery_frequency: draftFrequency,
        frequency: draftFrequency,
        preferredDeliveryTime: preferredTime,
        timezone,
      });
      const nextSaved = {
        fullName: updated.full_name,
        email: updated.email,
        categories: updated.categoryIds || draftCategories,
        frequency: updated.delivery_frequency,
        preferredDeliveryTime: updated.preferred_delivery_time,
        timezone: updated.timezone,
      };
      setSavedState(nextSaved);
      setFullName(nextSaved.fullName);
      setDraftCategories(nextSaved.categories);
      setDraftFrequency(nextSaved.frequency);
      setPreferredTime(nextSaved.preferredDeliveryTime);
      setTimezone(nextSaved.timezone);
      setSuccessMessage('Your Auvyrix preferences have been saved.');
      refreshUser();
    } catch (err) {
      setErrorMessage(
        err?.message || 'Unable to save preferences right now. Please try again.'
      );
    } finally {
      isSavingRef.current = false;
      setIsSaving(false);
    }
  };

  const handleDeleteAccount = async (event) => {
    event.preventDefault();
    if (isDeleting) return;
    setDeleteError('');
    if (!deletePassword) {
      setDeleteError('Please re-enter your current password to confirm account deletion.');
      return;
    }
    if (!confirmPermanentDelete) {
      setDeleteError('Please confirm that you understand account deletion is permanent.');
      return;
    }
    setIsDeleting(true);
    try {
      const res = await deleteSubscriberAccount({
        password: deletePassword,
        confirmPermanentDeletion: true,
      });
      setUnsavedState({ dirty: false });
      await refreshUser();
      navigate('/', { state: { accountDeletedMessage: res?.message } });
    } catch (err) {
      setDeleteError(err?.message || 'Unable to delete account. Please check your password.');
    } finally {
      setIsDeleting(false);
    }
  };

  return (
    <div>
      <PageHeader
        eyebrow="Subscriber Preferences"
        title="Manage Your Newsletter Preferences"
        description="Update your topics, delivery cadence, and schedule settings."
      />

      <div className="mx-auto max-w-4xl px-4 py-10 sm:px-6 sm:py-12 lg:px-8">
        {authLoading || loadingPrefs ? (
          <div className="rounded-2xl border border-stone-200 bg-white p-12 shadow-xs">
            <LoadingIndicator label="Loading your subscription preferences..." />
          </div>
        ) : !isAuthenticated ? (
          <section
            aria-labelledby="signin-required-heading"
            className="rounded-2xl border border-stone-200 bg-white p-8 text-center shadow-xs sm:p-12"
          >
            <span className="mx-auto inline-flex h-12 w-12 items-center justify-center rounded-full bg-blue-50 text-blue-700">
              <Lock className="h-6 w-6" aria-hidden="true" />
            </span>
            <h2
              id="signin-required-heading"
              className="mt-4 font-serif text-2xl font-semibold text-slate-900"
            >
              Sign In to Manage Preferences
            </h2>
            <p className="mx-auto mt-2 max-w-md text-sm leading-relaxed text-slate-600">
              Please sign in with your verified Auvyrix account to view and
              update your news categories and delivery schedule.
            </p>
            <div className="mt-6 flex flex-col justify-center gap-3 sm:flex-row">
              <Link
                to="/sign-in"
                className="rounded-lg bg-blue-700 px-5 py-2.5 text-sm font-semibold text-white transition-colors hover:bg-blue-800"
              >
                Sign In
              </Link>
              <Link
                to="/subscribe"
                className="rounded-lg border border-stone-300 bg-white px-5 py-2.5 text-sm font-semibold text-slate-700 transition-colors hover:bg-stone-50"
              >
                Start a Subscription
              </Link>
            </div>
          </section>
        ) : loadError ? (
          <div className="rounded-2xl border border-stone-200 bg-white p-8 shadow-xs">
            <ErrorMessage title="Unable to Load Preferences" message={loadError} />
            <div className="mt-5 flex gap-3">
              <Link
                to="/sign-in"
                className="rounded-lg bg-blue-700 px-4 py-2 text-sm font-semibold text-white hover:bg-blue-800"
              >
                Go to Sign In
              </Link>
            </div>
          </div>
        ) : savedState ? (
          <form
            onSubmit={handleSave}
            noValidate
            className="space-y-8 rounded-2xl border border-stone-200 bg-white p-6 shadow-xs sm:p-10"
          >
            {/* Subscriber Identity Summary */}
            <section
              aria-labelledby="subscriber-profile-heading"
              className="flex flex-col justify-between gap-4 rounded-xl border border-stone-200 bg-stone-50/70 p-5 sm:flex-row sm:items-center"
            >
              <div className="flex min-w-0 items-start gap-3.5">
                <span className="inline-flex h-11 w-11 shrink-0 items-center justify-center rounded-full bg-slate-900 text-white">
                  <User className="h-5 w-5" aria-hidden="true" />
                </span>
                <div className="min-w-0">
                  <h2
                    id="subscriber-profile-heading"
                    className="break-words font-serif text-xl font-semibold text-slate-900"
                  >
                    {savedState.fullName}
                  </h2>
                  <p className="mt-0.5 break-all text-sm text-slate-600">{email}</p>
                </div>
              </div>

              {hasUnsavedChanges && (
                <div
                  role="status"
                  aria-live="polite"
                  className="inline-flex shrink-0 items-center gap-1.5 self-start rounded-full border border-amber-300 bg-amber-50 px-3 py-1 text-xs font-semibold text-amber-900 sm:self-center"
                >
                  <AlertCircle className="h-3.5 w-3.5" aria-hidden="true" />
                  <span>Unsaved changes</span>
                </div>
              )}
            </section>

            {successMessage && (
              <SuccessNotification
                title="Preferences Updated"
                message={successMessage}
                onDismiss={() => setSuccessMessage('')}
              />
            )}

            {errorMessage && (
              <ErrorMessage
                title="Unable to Save Preferences"
                message={errorMessage}
              />
            )}

            {/* Profile & Delivery Schedule Settings */}
            <section aria-labelledby="pref-profile-settings-heading">
              <div className="border-b border-stone-200 pb-3">
                <h2
                  id="pref-profile-settings-heading"
                  className="font-serif text-xl font-semibold text-slate-900"
                >
                  Subscriber Details &amp; Schedule
                </h2>
              </div>
              <div className="mt-4 grid grid-cols-1 gap-5 sm:grid-cols-3">
                <FormInput
                  id="pref-full-name"
                  name="fullName"
                  label="Full Name"
                  value={fullName}
                  onChange={(e) => {
                    setFullName(e.target.value);
                    setSuccessMessage('');
                    setErrorMessage('');
                  }}
                  required
                  disabled={isSaving}
                  error={errors.fullName}
                />

                <div>
                  <label
                    htmlFor="pref-delivery-time"
                    className="block text-sm font-medium text-slate-800"
                  >
                    Preferred Time
                  </label>
                  <input
                    id="pref-delivery-time"
                    type="time"
                    value={preferredTime}
                    disabled={isSaving}
                    onChange={(e) => {
                      setPreferredTime(e.target.value);
                      setSuccessMessage('');
                    }}
                    className="mt-1.5 block w-full rounded-lg border border-stone-300 bg-white px-3.5 py-2.5 text-sm text-slate-900 shadow-xs focus:border-blue-700 focus:ring-2 focus:ring-blue-100 focus:outline-none"
                  />
                </div>

                <div>
                  <label
                    htmlFor="pref-timezone"
                    className="block text-sm font-medium text-slate-800"
                  >
                    Timezone
                  </label>
                  <select
                    id="pref-timezone"
                    value={timezone}
                    disabled={isSaving}
                    onChange={(e) => {
                      setTimezone(e.target.value);
                      setSuccessMessage('');
                    }}
                    className="mt-1.5 block w-full rounded-lg border border-stone-300 bg-white px-3.5 py-2.5 text-sm text-slate-900 shadow-xs focus:border-blue-700 focus:ring-2 focus:ring-blue-100 focus:outline-none"
                  >
                    {TIMEZONE_OPTIONS.map((tz) => (
                      <option key={tz} value={tz}>
                        {tz}
                      </option>
                    ))}
                  </select>
                </div>
              </div>
            </section>

            {/* Category Preferences */}
            <section aria-labelledby="pref-categories-heading">
              <div className="border-b border-stone-200 pb-3">
                <h2
                  id="pref-categories-heading"
                  className="font-serif text-xl font-semibold text-slate-900"
                >
                  Selected News Categories
                </h2>
              </div>
              <div className="mt-4">
                <CategorySelector
                  selectedCategories={draftCategories}
                  onToggle={handleToggleCategory}
                  error={errors.categories}
                  disabled={isSaving}
                  headingId="pref-categories-heading"
                />
              </div>
            </section>

            {/* Delivery Frequency */}
            <section aria-labelledby="pref-frequency-heading">
              <div className="border-b border-stone-200 pb-3">
                <h2
                  id="pref-frequency-heading"
                  className="font-serif text-xl font-semibold text-slate-900"
                >
                  Delivery Frequency
                </h2>
              </div>
              <div className="mt-4">
                <FrequencySelector
                  selectedFrequency={draftFrequency}
                  onSelect={handleSelectFrequency}
                  error={errors.frequency}
                  disabled={isSaving}
                  headingId="pref-frequency-heading"
                />
              </div>
            </section>

            {/* Actions */}
            <div className="flex flex-col-reverse items-stretch justify-between gap-3 border-t border-stone-200 pt-6 sm:flex-row sm:items-center">
              <button
                type="button"
                onClick={handleResetChanges}
                disabled={!hasUnsavedChanges || isSaving}
                className="inline-flex items-center justify-center gap-2 rounded-lg border border-stone-300 bg-white px-4 py-2.5 text-sm font-semibold text-slate-700 transition-colors hover:bg-stone-50 disabled:cursor-not-allowed disabled:opacity-50"
              >
                <RotateCcw className="h-4 w-4" aria-hidden="true" />
                <span>Reset Unsaved Changes</span>
              </button>

              <button
                type="submit"
                disabled={isSaving || !hasUnsavedChanges}
                className="inline-flex items-center justify-center gap-2 rounded-lg bg-blue-700 px-6 py-2.5 text-sm font-semibold text-white shadow-xs transition-colors hover:bg-blue-800 disabled:cursor-not-allowed disabled:bg-blue-400"
              >
                {isSaving ? (
                  <LoadingIndicator
                    inline
                    size="sm"
                    label="Saving Preferences..."
                  />
                ) : (
                  <>
                    <Save className="h-4 w-4" aria-hidden="true" />
                    <span>Save Updated Preferences</span>
                  </>
                )}
              </button>
            </div>
          </form>
        ) : null}

        {isAuthenticated && savedState && !loadingPrefs && !user?.is_admin && (
          <section
            aria-labelledby="delete-account-heading"
            className="mt-8 rounded-2xl border border-red-200 bg-white p-6 shadow-xs sm:p-8"
          >
            <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-center">
              <div>
                <h2
                  id="delete-account-heading"
                  className="font-serif text-xl font-semibold text-red-900"
                >
                  Delete My Account
                </h2>
                <p className="mt-1 text-sm text-slate-600">
                  Unsubscribing stops newsletter emails while keeping your deactivated record.
                  Deleting your account permanently removes your profile, preferences, tokens,
                  sessions, and subscriber email logs.
                </p>
              </div>
              {!showDeletePanel && (
                <button
                  type="button"
                  onClick={() => {
                    setShowDeletePanel(true);
                    setDeleteError('');
                  }}
                  className="inline-flex shrink-0 items-center justify-center gap-2 rounded-lg border border-red-300 bg-red-50 px-4 py-2 text-sm font-semibold text-red-800 transition-colors hover:bg-red-100"
                >
                  <Trash2 className="h-4 w-4" aria-hidden="true" />
                  <span>Delete my account</span>
                </button>
              )}
            </div>

            {showDeletePanel && (
              <form onSubmit={handleDeleteAccount} className="mt-6 space-y-4 border-t border-red-100 pt-5">
                {deleteError && (
                  <ErrorMessage title="Account Deletion Error" message={deleteError} />
                )}

                <FormInput
                  id="delete-account-password"
                  name="deletePassword"
                  label="Re-enter Your Password"
                  type="password"
                  value={deletePassword}
                  onChange={(e) => setDeletePassword(e.target.value)}
                  placeholder="Enter your current password"
                  autoComplete="current-password"
                  required
                  disabled={isDeleting}
                />

                <label className="flex cursor-pointer items-start gap-2.5 text-sm text-slate-700">
                  <input
                    type="checkbox"
                    checked={confirmPermanentDelete}
                    disabled={isDeleting}
                    onChange={(e) => setConfirmPermanentDelete(e.target.checked)}
                    className="mt-1 h-4 w-4 rounded border-red-300 text-red-700 focus:ring-red-600"
                  />
                  <span>
                    I understand this action is permanent, deletes my subscriber profile and
                    personal delivery history, signs out all sessions, and cannot be undone.
                  </span>
                </label>

                <div className="flex flex-wrap gap-3 pt-2">
                  <button
                    type="submit"
                    disabled={isDeleting}
                    className="inline-flex items-center justify-center gap-2 rounded-lg bg-red-700 px-5 py-2.5 text-sm font-semibold text-white transition-colors hover:bg-red-800 disabled:opacity-60"
                  >
                    <Trash2 className="h-4 w-4" aria-hidden="true" />
                    <span>{isDeleting ? 'Deleting Account...' : 'Permanently Delete Account'}</span>
                  </button>
                  <button
                    type="button"
                    disabled={isDeleting}
                    onClick={() => {
                      setShowDeletePanel(false);
                      setDeletePassword('');
                      setConfirmPermanentDelete(false);
                      setDeleteError('');
                    }}
                    className="rounded-lg border border-stone-300 bg-white px-4 py-2.5 text-sm font-semibold text-slate-700 hover:bg-stone-50"
                  >
                    Cancel
                  </button>
                </div>
              </form>
            )}
          </section>
        )}
      </div>
    </div>
  );
}
