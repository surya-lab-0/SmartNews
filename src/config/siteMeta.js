/**
 * Shared legal & operator configuration for Auvyrix.
 * Update these values directly (or supply VITE_SUPPORT_EMAIL, VITE_OPERATOR_NAME,
 * and VITE_OPERATOR_COUNTRY at build time) without editing page components.
 */
export const SITE_META = {
  brandName: 'Auvyrix',
  supportEmail: (import.meta.env.VITE_SUPPORT_EMAIL || 'selibomlayor@gmail.com').trim(),
  operatorName: (import.meta.env.VITE_OPERATOR_NAME || 'Surya Boganadhula').trim(),
  operatorType: 'individual', // 'individual' | 'organization'
  country: (import.meta.env.VITE_OPERATOR_COUNTRY || 'India').trim(),
  lastUpdated: 'December 24, 2026',
  articleRetentionSummary:
    'Collected news articles are retained for 7 days (168 hours), or longer while needed by an open or failed newsletter delivery.',
  infrastructureProviders: [
    'Vercel (application and serverless API hosting)',
    'Neon PostgreSQL (managed database storage)',
    'Gmail SMTP (verification, password reset, and newsletter email delivery)',
    'Google Fonts (editorial and UI font delivery via fonts.googleapis.com and fonts.gstatic.com)',
  ],
};

export function formatOperatorLine(meta = SITE_META) {
  if (!meta.operatorName) {
    return meta.country
      ? `${meta.brandName} operates from ${meta.country}.`
      : `${meta.brandName} operator details can be configured in siteMeta.`;
  }
  const locationPart = meta.country ? ` in ${meta.country}` : '';
  return `${meta.brandName} is operated by ${meta.operatorName}${locationPart}.`;
}
