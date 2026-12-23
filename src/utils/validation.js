import { CATEGORY_MAP } from '../data/categories';
import { FREQUENCY_MAP } from '../data/frequencies';

const EMAIL_REGEX = /^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/;

export function trimValue(value) {
  return typeof value === 'string' ? value.trim() : '';
}

export function validateFullName(name) {
  const cleaned = trimValue(name);
  if (!cleaned) {
    return 'Full name is required.';
  }
  if (cleaned.length < 2) {
    return 'Full name must be at least 2 characters.';
  }
  if (cleaned.length > 120) {
    return 'Full name must be 120 characters or fewer.';
  }
  return '';
}

export function validateEmail(email) {
  const cleaned = trimValue(email);
  if (!cleaned) {
    return 'Email address is required.';
  }
  if (cleaned.length > 254 || !EMAIL_REGEX.test(cleaned)) {
    return 'Please enter a valid email address.';
  }
  return '';
}

export function validatePasswordComplexity(password) {
  if (typeof password !== 'string' || password.length === 0) {
    return 'Password is required.';
  }
  if (password.length < 8) {
    return 'Password must be at least 8 characters long.';
  }
  if (password.length > 128) {
    return 'Password must be 128 characters or fewer.';
  }
  if (!/[A-Z]/.test(password)) {
    return 'Password must contain at least one uppercase letter.';
  }
  if (!/[a-z]/.test(password)) {
    return 'Password must contain at least one lowercase letter.';
  }
  if (!/\d/.test(password)) {
    return 'Password must contain at least one number.';
  }
  return '';
}

export function validatePasswordConfirmation(password, confirmation) {
  if (typeof confirmation !== 'string' || confirmation.length === 0) {
    return 'Please confirm your password.';
  }
  if (password !== confirmation) {
    return 'Password confirmation does not match.';
  }
  return '';
}

export function validateCategories(categories) {
  if (!Array.isArray(categories) || categories.length === 0) {
    return 'Please select at least one news category.';
  }
  const hasInvalid = categories.some((id) => !CATEGORY_MAP[id]);
  if (hasInvalid) {
    return 'One or more selected categories are invalid.';
  }
  return '';
}

export function validateFrequency(frequency) {
  if (!frequency || !FREQUENCY_MAP[frequency]) {
    return 'Please choose a delivery frequency.';
  }
  return '';
}

export function validateConsent(consent) {
  if (consent !== true) {
    return 'You must agree to receive personalized news updates to continue.';
  }
  return '';
}

export function validatePassword(password) {
  if (typeof password !== 'string' || password.trim().length === 0) {
    return 'Password is required.';
  }
  return '';
}

export function validateSubscriptionForm(values) {
  const errors = {};
  const fullNameError = validateFullName(values.fullName);
  const emailError = validateEmail(values.email);
  const passwordError = validatePasswordComplexity(values.password);
  const confirmError = validatePasswordConfirmation(
    values.password,
    values.passwordConfirmation
  );
  const categoriesError = validateCategories(values.categories);
  const frequencyError = validateFrequency(values.frequency);
  const consentError = validateConsent(values.consent);

  if (fullNameError) errors.fullName = fullNameError;
  if (emailError) errors.email = emailError;
  if (passwordError) errors.password = passwordError;
  if (confirmError) errors.passwordConfirmation = confirmError;
  if (categoriesError) errors.categories = categoriesError;
  if (frequencyError) errors.frequency = frequencyError;
  if (consentError) errors.consent = consentError;

  return errors;
}

export function validatePreferencesForm(values) {
  const errors = {};
  if (values.fullName !== undefined) {
    const nameError = validateFullName(values.fullName);
    if (nameError) errors.fullName = nameError;
  }
  const categoriesError = validateCategories(values.categories);
  const frequencyError = validateFrequency(values.frequency);

  if (categoriesError) errors.categories = categoriesError;
  if (frequencyError) errors.frequency = frequencyError;

  return errors;
}

export function validateSignInForm(values) {
  const errors = {};
  const emailError = validateEmail(values.email);
  const passwordError = validatePassword(values.password);

  if (emailError) errors.email = emailError;
  if (passwordError) errors.password = passwordError;

  return errors;
}
