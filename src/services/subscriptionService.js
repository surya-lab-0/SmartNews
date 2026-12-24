import { CATEGORY_MAP, NEWS_CATEGORIES } from '../data/categories';
import apiClient from './api';

const TITLE_TO_CATEGORY_ID = Object.fromEntries(
  NEWS_CATEGORIES.map((cat) => [cat.title, cat.id])
);

export function toBackendCategoryNames(categoryIds) {
  return categoryIds
    .map((id) => CATEGORY_MAP[id]?.title || id)
    .filter(Boolean);
}

export function toFrontendCategoryIds(categoryNames) {
  return categoryNames
    .map((name) => TITLE_TO_CATEGORY_ID[name] || name)
    .filter((id) => Boolean(CATEGORY_MAP[id]));
}

export async function registerSubscriber(formValues) {
  const payload = {
    full_name: formValues.fullName.trim(),
    email: formValues.email.trim().toLowerCase(),
    password: formValues.password,
    password_confirmation: formValues.passwordConfirmation,
    categories: toBackendCategoryNames(formValues.categories),
    delivery_frequency: formValues.frequency,
    consent: Boolean(formValues.consent),
  };
  const { data } = await apiClient.post('/subscribers/register', payload);
  return {
    ...data,
    categoryIds: toFrontendCategoryIds(data.categories || []),
  };
}

export async function verifyEmail(token) {
  const { data } = await apiClient.post('/subscribers/verify', { token });
  return data;
}

export async function resendVerification(email) {
  const { data } = await apiClient.post('/subscribers/resend-verification', {
    email: email.trim().toLowerCase(),
  });
  return data;
}

export async function loginUser({ email, password, rememberMe = false }) {
  const { data } = await apiClient.post('/auth/login', {
    email: email.trim().toLowerCase(),
    password,
    remember_me: Boolean(rememberMe),
  });
  return data;
}

export async function logoutUser() {
  const { data } = await apiClient.post('/auth/logout');
  return data;
}

export async function getCurrentUser() {
  const { data } = await apiClient.get('/auth/me');
  return data;
}

export async function getSubscriberProfile() {
  const { data } = await apiClient.get('/subscribers/profile');
  return data;
}

export async function getSubscriberPreferences() {
  const { data } = await apiClient.get('/subscribers/preferences');
  return {
    ...data,
    categoryIds: toFrontendCategoryIds(data.categories || []),
  };
}

export async function updateSubscriberPreferences(preferences) {
  const payload = {
    full_name: preferences.fullName?.trim() || undefined,
    categories: toBackendCategoryNames(preferences.categories),
    delivery_frequency: preferences.frequency,
    preferred_delivery_time: preferences.preferredDeliveryTime || '06:30',
    timezone: preferences.timezone || 'Asia/Kolkata',
  };
  const { data } = await apiClient.put('/subscribers/preferences', payload);
  return {
    ...data,
    categoryIds: toFrontendCategoryIds(data.categories || []),
  };
}

export async function getUnsubscribeInfo(token) {
  const { data } = await apiClient.get('/subscribers/unsubscribe', {
    params: { token },
  });
  return data;
}

export async function confirmUnsubscribe(token) {
  const { data } = await apiClient.post('/subscribers/unsubscribe', { token });
  return data;
}

export async function requestPasswordReset(email) {
  const { data } = await apiClient.post('/auth/forgot-password', {
    email: email.trim().toLowerCase(),
  });
  return data;
}

export async function confirmPasswordReset({ token, password, passwordConfirmation }) {
  const { data } = await apiClient.post('/auth/reset-password', {
    token,
    password,
    password_confirmation: passwordConfirmation,
  });
  return data;
}

export async function deleteSubscriberAccount({ password, confirmPermanentDeletion }) {
  const { data } = await apiClient.post('/subscribers/delete-account', {
    password,
    confirm_permanent_deletion: Boolean(confirmPermanentDeletion),
  });
  return data;
}
