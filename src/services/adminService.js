import apiClient from './api';

export async function getAdminStatistics() {
  const { data } = await apiClient.get('/admin/statistics');
  return data;
}

export async function getCollectionStatus() {
  const { data } = await apiClient.get('/admin/collection-status');
  return data;
}

export async function getCollectionLogs(limit = 20) {
  const { data } = await apiClient.get('/admin/collection-logs', {
    params: { limit },
  });
  return data;
}

export async function getAdminSubscribers(limit = 50) {
  const { data } = await apiClient.get('/admin/subscribers', {
    params: { limit },
  });
  return data;
}

export async function getAdminEmailLogs(limit = 30) {
  const { data } = await apiClient.get('/admin/email-logs', {
    params: { limit },
  });
  return data;
}

export async function getAdminNewsletterLogs(limit = 30) {
  const { data } = await apiClient.get('/admin/newsletter-logs', {
    params: { limit },
  });
  return data;
}

export async function triggerManualCollection() {
  const { data } = await apiClient.post('/admin/collect', {}, { timeout: 90000 });
  return data;
}

export async function sendTestNewsletter(payload = { frequency: 'daily' }) {
  const { data } = await apiClient.post('/admin/newsletter/test', payload, {
    timeout: 60000,
  });
  return data;
}

export async function sendSmtpTestEmail() {
  const { data } = await apiClient.post('/admin/smtp/test', {}, { timeout: 60000 });
  return data;
}

export async function verifyFullPipeline(payload = { frequency: 'daily' }) {
  const { data } = await apiClient.post('/admin/verify-pipeline', payload, {
    timeout: 120000,
  });
  return data;
}

export async function getDatabaseOverview() {
  const { data } = await apiClient.get('/admin/db/overview');
  return data;
}

export async function getDatabaseTableRows(tableName, limit = 30, offset = 0) {
  const { data } = await apiClient.get(
    `/admin/db/table/${encodeURIComponent(tableName)}`,
    { params: { limit, offset } }
  );
  return data;
}

export async function reauthenticateAdmin(adminPassword) {
  const { data } = await apiClient.post('/admin/reauth', {
    admin_password: adminPassword,
  });
  return data;
}

export async function getNewsletterRecipientPreview(frequency = 'daily') {
  const { data } = await apiClient.get('/admin/newsletter/preview-recipients', {
    params: { frequency },
  });
  return data;
}

export async function deleteDatabaseRow(tableName, rowId, adminPassword = '') {
  const config = adminPassword
    ? { headers: { 'X-Admin-Password': adminPassword } }
    : {};
  const { data } = await apiClient.delete(
    `/admin/db/rows/${encodeURIComponent(tableName)}/${rowId}`,
    config
  );
  return data;
}

export async function clearDatabaseScope({
  scope,
  confirmationPhrase,
  adminPassword,
}) {
  const { data } = await apiClient.post('/admin/db/clear', {
    scope,
    confirm: true,
    confirmation_phrase: confirmationPhrase,
    admin_password: adminPassword,
  });
  return data;
}

export async function dispatchNewslettersToSubscribers({
  frequency = 'daily',
  adminPassword,
}) {
  const { data } = await apiClient.post(
    '/admin/newsletter/dispatch',
    { frequency, admin_password: adminPassword },
    { timeout: 120000 }
  );
  return data;
}

export async function getInspectableArticles(limit = 25, importanceLevel = '') {
  const params = { limit };
  if (importanceLevel) params.importance_level = importanceLevel;
  const { data } = await apiClient.get('/admin/articles/inspect', { params });
  return data;
}

export async function getFeedCollectionLogs(limit = 40) {
  const { data } = await apiClient.get('/admin/feed-logs', {
    params: { limit },
  });
  return data;
}

export async function getSelectionLogs(limit = 50, decision = '') {
  const params = { limit };
  if (decision) params.decision = decision;
  const { data } = await apiClient.get('/admin/selection-logs', { params });
  return data;
}
