import { ShieldCheck } from 'lucide-react';
import { Link } from 'react-router-dom';
import PageHeader from '../components/PageHeader';
import { formatOperatorLine, SITE_META } from '../config/siteMeta';

export default function PrivacyPolicy() {
  const hasEmail = Boolean(SITE_META.supportEmail);

  return (
    <div>
      <PageHeader
        eyebrow="Privacy Policy"
        title="How Auvyrix Handles Your Data"
        description={`Effective ${SITE_META.lastUpdated}. A transparent summary of what subscriber data we collect, why we store it, and how you control it.`}
      />

      <div className="mx-auto max-w-3xl px-4 py-12 sm:px-6 lg:px-8">
        <div className="space-y-8 rounded-2xl border border-stone-200 bg-white p-6 shadow-xs sm:p-8">
          <div className="flex items-start gap-3 rounded-xl border border-blue-200 bg-blue-50 p-4 text-sm text-blue-950">
            <ShieldCheck className="mt-0.5 h-5 w-5 shrink-0 text-blue-700" aria-hidden="true" />
            <p>{formatOperatorLine()}</p>
          </div>

          <section aria-labelledby="privacy-collect">
            <h2 id="privacy-collect" className="font-serif text-xl font-semibold text-slate-900">
              1. Information We Collect
            </h2>
            <ul className="mt-3 list-disc space-y-2 pl-5 text-sm leading-relaxed text-slate-700">
              <li>
                <strong>Account &amp; Subscription Details:</strong> Your full name, email address,
                an Argon2id cryptographic hash of your password (plaintext passwords are never
                stored), chosen news categories, newsletter cadence (daily, weekly, or monthly),
                preferred delivery time, timezone, and explicit subscription consent.
              </li>
              <li>
                <strong>Security Cookies &amp; Tokens:</strong> Session authentication uses an{' '}
                <code>HttpOnly</code> session cookie (<code>smartnews_session</code>) and a CSRF
                protection cookie (<code>smartnews_csrf</code>). Email verification and password
                reset tokens are stored only as SHA-256 hashes.
              </li>
              <li>
                <strong>Delivery &amp; Selection History:</strong> Records of when newsletter
                editions were compiled and delivered to your account so we do not repeatedly send
                the same stories.
              </li>
            </ul>
          </section>

          <section aria-labelledby="privacy-purpose">
            <h2 id="privacy-purpose" className="font-serif text-xl font-semibold text-slate-900">
              2. How We Use and Share Data
            </h2>
            <p className="mt-3 text-sm leading-relaxed text-slate-700">
              We use your information solely to verify your email, authenticate your sessions,
              curate your chosen news briefings, deliver newsletters, and process password reset or
              account control requests. Auvyrix does not sell personal data or run third-party
              advertising trackers.
            </p>
            <p className="mt-3 text-sm leading-relaxed text-slate-700">
              To operate the service, data is processed by our core infrastructure providers:
            </p>
            <ul className="mt-2 list-disc space-y-1.5 pl-5 text-sm text-slate-700">
              {SITE_META.infrastructureProviders.map((provider) => (
                <li key={provider}>{provider}</li>
              ))}
            </ul>
          </section>

          <section aria-labelledby="privacy-retention">
            <h2 id="privacy-retention" className="font-serif text-xl font-semibold text-slate-900">
              3. Data Retention, Unsubscribing, and Account Deletion
            </h2>
            <ul className="mt-3 list-disc space-y-2 pl-5 text-sm leading-relaxed text-slate-700">
              <li>
                <strong>Unsubscribing:</strong> Clicking the unsubscribe link in any newsletter or
                visiting <Link to="/unsubscribe" className="font-medium text-blue-700 hover:underline">/unsubscribe</Link>{' '}
                stops future newsletter deliveries and revokes active sessions, while preserving your
                deactivated account state unless you delete it.
              </li>
              <li>
                <strong>Self-Service Account Deletion:</strong> Signed-in subscribers can
                permanently delete their account at any time from{' '}
                <Link to="/preferences" className="font-medium text-blue-700 hover:underline">Manage Preferences</Link>{' '}
                (requires password confirmation). Deletion removes your subscriber profile, category
                preferences, delivery settings, sessions, verification/reset tokens, and all
                subscriber-linked email and newsletter logs, and stops all future emails immediately.
              </li>
              <li>
                <strong>Retained System Records &amp; Backups:</strong> Non-personal system logs
                (RSS feed collection, article extraction telemetry, and administrator audit records)
                do not store subscriber profiles and are kept for operational reliability. Deleted
                subscriber data may also remain inside encrypted Neon PostgreSQL database backups
                until those backups automatically expire.
              </li>
              <li>
                <strong>Article Retention:</strong> {SITE_META.articleRetentionSummary}
              </li>
            </ul>
          </section>

          <section aria-labelledby="privacy-contact">
            <h2 id="privacy-contact" className="font-serif text-xl font-semibold text-slate-900">
              4. Privacy Requests &amp; Contact
            </h2>
            <p className="mt-3 text-sm leading-relaxed text-slate-700">
              {hasEmail ? (
                <>
                  For data deletion assistance, access inquiries, or privacy questions, email{' '}
                  <a
                    href={`mailto:${SITE_META.supportEmail}`}
                    className="font-semibold text-blue-700 hover:underline"
                  >
                    {SITE_META.supportEmail}
                  </a>
                  .
                </>
              ) : (
                <>
                  Signed-in subscribers can permanently delete their data immediately in{' '}
                  <Link to="/preferences" className="font-semibold text-blue-700 hover:underline">
                    Manage Preferences
                  </Link>
                  . Direct support contact details can also be viewed on the{' '}
                  <Link to="/contact" className="font-semibold text-blue-700 hover:underline">
                    Contact page
                  </Link>
                  .
                </>
              )}
            </p>
          </section>
        </div>
      </div>
    </div>
  );
}
