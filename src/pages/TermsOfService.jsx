import { FileText } from 'lucide-react';
import { Link } from 'react-router-dom';
import PageHeader from '../components/PageHeader';
import { formatOperatorLine, SITE_META } from '../config/siteMeta';

export default function TermsOfService() {
  return (
    <div>
      <PageHeader
        eyebrow="Terms & Conditions"
        title="Auvyrix Terms of Service"
        description={`Effective ${SITE_META.lastUpdated}. Please read these terms before subscribing to or using Auvyrix briefings.`}
      />

      <div className="mx-auto max-w-3xl px-4 py-12 sm:px-6 lg:px-8">
        <div className="space-y-8 rounded-2xl border border-stone-200 bg-white p-6 shadow-xs sm:p-8">
          <div className="flex items-start gap-3 rounded-xl border border-stone-200 bg-stone-50 p-4 text-sm text-slate-700">
            <FileText className="mt-0.5 h-5 w-5 shrink-0 text-blue-700" aria-hidden="true" />
            <p>{formatOperatorLine()}</p>
          </div>

          <section aria-labelledby="terms-service">
            <h2 id="terms-service" className="font-serif text-xl font-semibold text-slate-900">
              1. The Service
            </h2>
            <p className="mt-3 text-sm leading-relaxed text-slate-700">
              Auvyrix aggregates publicly syndicated RSS feeds, extracts article metadata and
              editorial summaries, ranks stories by editorial importance, and delivers personalized
              newsletters on the daily, weekly, or monthly schedule you select. Every article links
              directly back to its original publisher.
            </p>
          </section>

          <section aria-labelledby="terms-accounts">
            <h2 id="terms-accounts" className="font-serif text-xl font-semibold text-slate-900">
              2. Accounts, Email Verification &amp; Credentials
            </h2>
            <ul className="mt-3 list-disc space-y-2 pl-5 text-sm leading-relaxed text-slate-700">
              <li>You must provide an accurate email address that you are authorized to use and verify it before newsletters or preference controls activate.</li>
              <li>You are responsible for maintaining the confidentiality of your password and may reset it at any time via <Link to="/forgot-password" className="font-medium text-blue-700 hover:underline">/forgot-password</Link>.</li>
              <li>You may unsubscribe from emails or permanently delete your account at any time in <Link to="/preferences" className="font-medium text-blue-700 hover:underline">/preferences</Link>.</li>
            </ul>
          </section>

          <section aria-labelledby="terms-content">
            <h2 id="terms-content" className="font-serif text-xl font-semibold text-slate-900">
              3. Third-Party Publishers &amp; Availability
            </h2>
            <p className="mt-3 text-sm leading-relaxed text-slate-700">
              Headlines, summaries, and linked articles remain the intellectual property of their
              respective publishers. Auvyrix does not warrant uninterrupted delivery or endorse
              third-party reporting, and automated delivery schedules depend on source feed
              availability and email transport acceptance.
            </p>
          </section>

          <section aria-labelledby="terms-contact">
            <h2 id="terms-contact" className="font-serif text-xl font-semibold text-slate-900">
              4. Questions &amp; Governing Details
            </h2>
            <p className="mt-3 text-sm leading-relaxed text-slate-700">
              Use of Auvyrix is also governed by our{' '}
              <Link to="/privacy" className="font-semibold text-blue-700 hover:underline">
                Privacy Policy
              </Link>
              . Questions may be directed through our{' '}
              <Link to="/contact" className="font-semibold text-blue-700 hover:underline">
                Contact page
              </Link>
              {SITE_META.country ? ` (jurisdiction: ${SITE_META.country})` : ''}.
            </p>
          </section>
        </div>
      </div>
    </div>
  );
}
