import { useCallback, useEffect, useRef, useState } from 'react';
import { CATEGORY_MAP } from '../data/categories';
import { DEFAULT_FREQUENCY, FREQUENCY_MAP } from '../data/frequencies';
import { registerSubscriber } from '../services/subscriptionService';
import {
  trimValue,
  validateCategories,
  validateConsent,
  validateEmail,
  validateFrequency,
  validateFullName,
  validatePasswordComplexity,
  validatePasswordConfirmation,
  validateSubscriptionForm,
} from '../utils/validation';

const STORAGE_KEY = 'smartnews_registration_draft_v1';

const INITIAL_VALUES = {
  fullName: '',
  email: '',
  password: '',
  passwordConfirmation: '',
  categories: [],
  frequency: DEFAULT_FREQUENCY,
  consent: false,
};

function loadDraftValues() {
  if (typeof window === 'undefined') {
    return INITIAL_VALUES;
  }
  try {
    const raw = window.sessionStorage.getItem(STORAGE_KEY);
    if (!raw) return INITIAL_VALUES;
    const parsed = JSON.parse(raw);
    if (!parsed || typeof parsed !== 'object') return INITIAL_VALUES;

    const validCategories = Array.isArray(parsed.categories)
      ? parsed.categories.filter((id) => Boolean(CATEGORY_MAP[id]))
      : [];

    // Passwords are never persisted to sessionStorage.
    return {
      fullName: typeof parsed.fullName === 'string' ? parsed.fullName : '',
      email: typeof parsed.email === 'string' ? parsed.email : '',
      password: '',
      passwordConfirmation: '',
      categories: [...new Set(validCategories)],
      frequency:
        typeof parsed.frequency === 'string' && FREQUENCY_MAP[parsed.frequency]
          ? parsed.frequency
          : DEFAULT_FREQUENCY,
      consent: Boolean(parsed.consent),
    };
  } catch {
    return INITIAL_VALUES;
  }
}

function saveDraftValues(values) {
  if (typeof window === 'undefined') return;
  try {
    const safeDraft = {
      fullName: values.fullName,
      email: values.email,
      categories: values.categories,
      frequency: values.frequency,
      consent: values.consent,
    };
    window.sessionStorage.setItem(STORAGE_KEY, JSON.stringify(safeDraft));
  } catch {
    // Ignore storage quota or private browsing errors gracefully
  }
}

function clearDraftValues() {
  if (typeof window === 'undefined') return;
  try {
    window.sessionStorage.removeItem(STORAGE_KEY);
  } catch {
    // Ignore storage access errors gracefully
  }
}

export function useSubscriptionForm() {
  const [values, setValues] = useState(loadDraftValues);
  const [errors, setErrors] = useState({});
  const [touched, setTouched] = useState({});
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [submitError, setSubmitError] = useState('');
  const [confirmedSubscription, setConfirmedSubscription] = useState(null);

  const isSubmittingRef = useRef(false);

  useEffect(() => {
    if (!confirmedSubscription) {
      saveDraftValues(values);
    }
  }, [values, confirmedSubscription]);

  const hasUnsavedInput =
    !confirmedSubscription &&
    (trimValue(values.fullName) !== '' ||
      trimValue(values.email) !== '' ||
      values.categories.length > 0 ||
      values.frequency !== DEFAULT_FREQUENCY ||
      values.consent);

  const validateSingleField = useCallback((fieldName, fieldValue, allValues) => {
    switch (fieldName) {
      case 'fullName':
        return validateFullName(fieldValue);
      case 'email':
        return validateEmail(fieldValue);
      case 'password':
        return validatePasswordComplexity(fieldValue);
      case 'passwordConfirmation':
        return validatePasswordConfirmation(allValues.password, fieldValue);
      case 'categories':
        return validateCategories(fieldValue);
      case 'frequency':
        return validateFrequency(fieldValue);
      case 'consent':
        return validateConsent(fieldValue);
      default:
        return '';
    }
  }, []);

  const setFieldValue = useCallback(
    (fieldName, fieldValue) => {
      setValues((prev) => {
        const nextValues = { ...prev, [fieldName]: fieldValue };
        setErrors((errPrev) => {
          const next = { ...errPrev };
          if (errPrev[fieldName] || touched[fieldName]) {
            const nextError = validateSingleField(fieldName, fieldValue, nextValues);
            if (nextError) {
              next[fieldName] = nextError;
            } else {
              delete next[fieldName];
            }
          }
          if (
            fieldName === 'password' &&
            (errPrev.passwordConfirmation || touched.passwordConfirmation)
          ) {
            const confirmErr = validatePasswordConfirmation(
              fieldValue,
              nextValues.passwordConfirmation
            );
            if (confirmErr) {
              next.passwordConfirmation = confirmErr;
            } else {
              delete next.passwordConfirmation;
            }
          }
          return next;
        });
        return nextValues;
      });
      setSubmitError('');
    },
    [touched, validateSingleField]
  );

  const handleFieldBlur = useCallback(
    (fieldName) => {
      setTouched((prev) => ({ ...prev, [fieldName]: true }));
      setValues((prev) => {
        const currentVal = prev[fieldName];
        const trimmedVal =
          fieldName === 'fullName' || fieldName === 'email'
            ? trimValue(currentVal)
            : currentVal;
        const nextValues =
          trimmedVal !== currentVal ? { ...prev, [fieldName]: trimmedVal } : prev;
        const fieldError = validateSingleField(fieldName, trimmedVal, nextValues);
        setErrors((errPrev) => {
          const next = { ...errPrev };
          if (fieldError) {
            next[fieldName] = fieldError;
          } else {
            delete next[fieldName];
          }
          return next;
        });
        return nextValues;
      });
    },
    [validateSingleField]
  );

  const toggleCategory = useCallback((categoryId) => {
    if (!CATEGORY_MAP[categoryId]) return;
    setSubmitError('');
    setTouched((prev) => ({ ...prev, categories: true }));
    setValues((prev) => {
      const exists = prev.categories.includes(categoryId);
      const nextCategories = exists
        ? prev.categories.filter((id) => id !== categoryId)
        : [...prev.categories, categoryId];

      const catError = validateCategories(nextCategories);
      setErrors((errPrev) => {
        const next = { ...errPrev };
        if (catError) {
          next.categories = catError;
        } else {
          delete next.categories;
        }
        return next;
      });

      return { ...prev, categories: nextCategories };
    });
  }, []);

  const selectFrequency = useCallback((frequencyId) => {
    if (!FREQUENCY_MAP[frequencyId]) return;
    setSubmitError('');
    setTouched((prev) => ({ ...prev, frequency: true }));
    setValues((prev) => ({ ...prev, frequency: frequencyId }));
    setErrors((errPrev) => {
      if (!errPrev.frequency) return errPrev;
      const next = { ...errPrev };
      delete next.frequency;
      return next;
    });
  }, []);

  const submitForm = useCallback(
    async ({ onValidationError } = {}) => {
      if (isSubmittingRef.current) {
        return { ok: false, reason: 'already-submitting' };
      }

      const normalizedValues = {
        ...values,
        fullName: trimValue(values.fullName),
        email: trimValue(values.email),
      };

      setValues(normalizedValues);
      setTouched({
        fullName: true,
        email: true,
        password: true,
        passwordConfirmation: true,
        categories: true,
        frequency: true,
        consent: true,
      });

      const validationErrors = validateSubscriptionForm(normalizedValues);
      setErrors(validationErrors);

      if (Object.keys(validationErrors).length > 0) {
        setSubmitError('Please review the highlighted fields before continuing.');
        onValidationError?.(validationErrors);
        return { ok: false, reason: 'validation', errors: validationErrors };
      }

      isSubmittingRef.current = true;
      setIsSubmitting(true);
      setSubmitError('');

      try {
        const response = await registerSubscriber(normalizedValues);
        setConfirmedSubscription({
          subscription: {
            fullName: response.full_name,
            email: response.email,
            categories: response.categoryIds || normalizedValues.categories,
            frequency: response.delivery_frequency,
          },
          verificationEmailSent: response.verification_email_sent,
          verificationNote: response.verification_note,
          message: response.message,
        });
        clearDraftValues();
        return { ok: true, result: response };
      } catch (err) {
        setSubmitError(
          err?.message || 'Unable to complete your registration right now. Please try again.'
        );
        return { ok: false, reason: 'error', error: err };
      } finally {
        isSubmittingRef.current = false;
        setIsSubmitting(false);
      }
    },
    [values]
  );

  const reviewDetails = useCallback(() => {
    setConfirmedSubscription(null);
  }, []);

  const resetForm = useCallback(() => {
    setValues(INITIAL_VALUES);
    setErrors({});
    setTouched({});
    setSubmitError('');
    setConfirmedSubscription(null);
    clearDraftValues();
  }, []);

  return {
    values,
    errors,
    touched,
    isSubmitting,
    submitError,
    confirmedSubscription,
    hasUnsavedInput,
    setFieldValue,
    handleFieldBlur,
    toggleCategory,
    selectFrequency,
    submitForm,
    reviewDetails,
    resetForm,
  };
}
