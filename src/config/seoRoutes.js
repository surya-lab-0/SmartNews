export const SITE_ORIGIN = 'https://auvyrix.vercel.app';
export const DEFAULT_OG_IMAGE = `${SITE_ORIGIN}/og-image.png`;
export const DEFAULT_OG_IMAGE_ALT = 'Auvyrix — Personalized Editorial News Subscriptions';

const ROUTE_SEO = {
  '/': {
    title: 'Auvyrix — Personalized Editorial News Subscriptions',
    description:
      'Subscribe to Auvyrix for calm, structured daily, weekly, or monthly news briefings across 9 curated beats with direct publisher links.',
    canonicalPath: '/',
    ogType: 'website',
    noindex: false,
  },
  '/news': {
    title: 'Latest Collected Stories — Auvyrix News Feed',
    description:
      'Browse and filter recently collected news across Technology, AI, Science, Business, Sports, Politics, Education, Indian News, and World News.',
    canonicalPath: '/news',
    ogType: 'website',
    noindex: false,
  },
  '/subscribe': {
    title: 'Subscribe — Auvyrix Personalized News Briefings',
    description:
      'Choose your favorite topics and set a daily, weekly, or monthly newsletter delivery schedule with Auvyrix.',
    canonicalPath: '/subscribe',
    ogType: 'website',
    noindex: false,
  },
  '/about': {
    title: 'About Auvyrix — Editorial News Curation',
    description:
      'Learn how Auvyrix organizes trusted RSS reporting into calm, focused email briefings delivered on your schedule.',
    canonicalPath: '/about',
    ogType: 'website',
    noindex: false,
  },
  '/privacy': {
    title: 'Privacy Policy — Auvyrix',
    description:
      'Read how Auvyrix collects, stores, protects, and deletes subscriber account and newsletter preference data.',
    canonicalPath: '/privacy',
    ogType: 'article',
    noindex: false,
  },
  '/terms': {
    title: 'Terms of Service — Auvyrix',
    description:
      'Review the terms governing Auvyrix newsletter subscriptions, acceptable use, content attribution, and account management.',
    canonicalPath: '/terms',
    ogType: 'article',
    noindex: false,
  },
  '/contact': {
    title: 'Contact Auvyrix — Support & Privacy Requests',
    description:
      'Contact Surya Boganadhula, operator of Auvyrix, for subscription support, feedback, or privacy inquiries.',
    canonicalPath: '/contact',
    ogType: 'website',
    noindex: false,
  },
  '/sign-in': {
    title: 'Sign In — Auvyrix',
    description:
      'Sign in to your Auvyrix account to manage topic categories and newsletter delivery preferences.',
    canonicalPath: '/sign-in',
    ogType: 'website',
    noindex: false,
  },
  '/forgot-password': {
    title: 'Forgot Password — Auvyrix',
    description:
      'Request a secure single-use password reset link for your Auvyrix subscriber account.',
    canonicalPath: '/forgot-password',
    ogType: 'website',
    noindex: true,
  },
  '/reset-password': {
    title: 'Reset Password — Auvyrix',
    description: 'Set a new password for your Auvyrix subscriber account.',
    canonicalPath: '/reset-password',
    ogType: 'website',
    noindex: true,
  },
  '/verify-email': {
    title: 'Verify Email Address — Auvyrix',
    description: 'Confirm your email address to activate Auvyrix newsletter delivery.',
    canonicalPath: '/verify-email',
    ogType: 'website',
    noindex: true,
  },
  '/unsubscribe': {
    title: 'Unsubscribe — Auvyrix',
    description: 'Unsubscribe from Auvyrix email newsletter deliveries.',
    canonicalPath: '/unsubscribe',
    ogType: 'website',
    noindex: true,
  },
  '/preferences': {
    title: 'Manage Preferences — Auvyrix',
    description: 'Update your subscribed news categories and delivery cadence on Auvyrix.',
    canonicalPath: '/preferences',
    ogType: 'website',
    noindex: true,
  },
  '/admin': {
    title: 'Admin Dashboard — Auvyrix',
    description: 'Auvyrix administrator monitoring and operations dashboard.',
    canonicalPath: '/admin',
    ogType: 'website',
    noindex: true,
  },
  '/404': {
    title: 'Page Not Found (404) — Auvyrix',
    description: 'The requested page could not be found on Auvyrix.',
    canonicalPath: '/404',
    ogType: 'website',
    noindex: true,
  },
};

export const PRERENDER_ROUTES = Object.keys(ROUTE_SEO);

export function getSeoForPath(pathname = '/') {
  const cleanPath = (pathname || '/').replace(/\/+$/, '') || '/';
  if (ROUTE_SEO[cleanPath]) {
    return ROUTE_SEO[cleanPath];
  }
  if (cleanPath.startsWith('/verify-email')) {
    return ROUTE_SEO['/verify-email'];
  }
  if (cleanPath.startsWith('/unsubscribe')) {
    return ROUTE_SEO['/unsubscribe'];
  }
  if (cleanPath.startsWith('/reset-password')) {
    return ROUTE_SEO['/reset-password'];
  }
  return ROUTE_SEO['/404'];
}
