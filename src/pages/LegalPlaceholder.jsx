import { Info } from 'lucide-react';
import { Link } from 'react-router-dom';
import PageHeader from '../components/PageHeader';

const PLACEHOLDER_CONTENT = {
  privacy: {
    eyebrow: 'Legal Placeholder',
    title: 'Privacy Policy (Placeholder)',
    description:
      'This placeholder outlines where SmartNews privacy practices will be published prior to production launch.',
    points: [
      'During this frontend-only phase, no personal information is transmitted to a server or stored in a database.',
      'This policy outlines how subscriber email addresses, category selections, and delivery schedules are protected.',
      'Unsubscribe controls and preference management links will accompany every future newsletter edition.',
    ],
  },
  terms: {
    eyebrow: 'Legal Placeholder',
    title: 'Terms and Conditions (Placeholder)',
    description:
      'This placeholder marks where SmartNews service terms will appear once the platform goes live.',
    points: [
      'SmartNews is currently presented as a frontend user interface demonstration.',
      'No real newsletter subscriptions, email deliveries, or user accounts are active in this phase.',
      'Full terms governing editorial curation, permitted usage, and service availability will be finalized alongside backend deployment.',
    ],
  },
  contact: {
    eyebrow: 'Support Placeholder',
    title: 'Contact SmartNews (Placeholder)',
    description:
      'Official contact channels will be published here once the SmartNews service launches.',
    points: [
      'No live support inbox, phone line, or physical mailing address is configured during frontend development.',
      'When Phase 2 backend services are deployed, subscribers will be able to reach support and editorial feedback channels directly from this page.',
    ],
  },
};

export default function LegalPlaceholder({ type = 'privacy' }) {
  const content = PLACEHOLDER_CONTENT[type] || PLACEHOLDER_CONTENT.privacy;

  return (
    <div>
      <PageHeader
        eyebrow={content.eyebrow}
        title={content.title}
        description={content.description}
      />

      <div className="mx-auto max-w-3xl px-4 py-12 sm:px-6 lg:px-8">
        <div className="rounded-2xl border border-stone-200 bg-white p-6 shadow-xs sm:p-8">
          <div className="flex items-start gap-3 rounded-xl border border-blue-200 bg-blue-50 p-4 text-sm text-blue-950">
            <Info className="mt-0.5 h-4 w-4 shrink-0 text-blue-700" aria-hidden="true" />
            <p>
              This page is an intentional placeholder for the SmartNews frontend
              phase.
            </p>
          </div>

          <ul className="mt-6 space-y-3 text-sm leading-relaxed text-slate-700">
            {content.points.map((point) => (
              <li key={point} className="flex items-start gap-2.5">
                <span
                  aria-hidden="true"
                  className="mt-2 h-1.5 w-1.5 shrink-0 rounded-full bg-blue-700"
                />
                <span>{point}</span>
              </li>
            ))}
          </ul>

          <div className="mt-8 flex flex-wrap gap-3 border-t border-stone-200 pt-6">
            <Link
              to="/"
              className="rounded-lg bg-blue-700 px-4 py-2 text-sm font-semibold text-white transition-colors hover:bg-blue-800"
            >
              Return to Home
            </Link>
            <Link
              to="/subscribe"
              className="rounded-lg border border-stone-300 bg-white px-4 py-2 text-sm font-semibold text-slate-700 transition-colors hover:bg-stone-50"
            >
              Go to Subscription
            </Link>
          </div>
        </div>
      </div>
    </div>
  );
}
