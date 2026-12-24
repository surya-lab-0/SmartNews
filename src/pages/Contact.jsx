import { Mail, MapPin, ShieldCheck, UserCheck } from 'lucide-react';
import { Link } from 'react-router-dom';
import PageHeader from '../components/PageHeader';
import { formatOperatorLine, SITE_META } from '../config/siteMeta';

export default function Contact() {
  const hasEmail = Boolean(SITE_META.supportEmail);

  return (
    <div>
      <PageHeader
        eyebrow="Contact & Support"
        title="Contact Auvyrix"
        description="Reach the Auvyrix operator for subscription support, editorial feedback, or privacy and data deletion inquiries."
      />

      <div className="mx-auto max-w-3xl px-4 py-12 sm:px-6 lg:px-8">
        <div className="space-y-6 rounded-2xl border border-stone-200 bg-white p-6 shadow-xs sm:p-8">
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
            <div className="rounded-xl border border-stone-200 bg-stone-50/70 p-5">
              <div className="flex items-center gap-2 text-sm font-semibold text-slate-900">
                <Mail className="h-4 w-4 text-blue-700" aria-hidden="true" />
                <span>Support &amp; Privacy Email</span>
              </div>
              {hasEmail ? (
                <a
                  href={`mailto:${SITE_META.supportEmail}`}
                  className="mt-2 inline-block break-all text-sm font-semibold text-blue-700 hover:underline"
                >
                  {SITE_META.supportEmail}
                </a>
              ) : (
                <p className="mt-2 text-sm text-slate-600">
                  Set <code>supportEmail</code> in{' '}
                  <code>src/config/siteMeta.js</code> or <code>VITE_SUPPORT_EMAIL</code>{' '}
                  to publish your contact address here.
                </p>
              )}
            </div>

            <div className="rounded-xl border border-stone-200 bg-stone-50/70 p-5">
              <div className="flex items-center gap-2 text-sm font-semibold text-slate-900">
                <UserCheck className="h-4 w-4 text-blue-700" aria-hidden="true" />
                <span>Service Operator</span>
              </div>
              <p className="mt-2 text-sm text-slate-700">{formatOperatorLine()}</p>
              {SITE_META.country && (
                <p className="mt-1.5 inline-flex items-center gap-1.5 text-xs text-slate-500">
                  <MapPin className="h-3.5 w-3.5" aria-hidden="true" />
                  <span>{SITE_META.country}</span>
                </p>
              )}
            </div>
          </div>

          <div className="rounded-xl border border-blue-200 bg-blue-50/70 p-5 text-sm text-blue-950">
            <div className="flex items-center gap-2 font-semibold">
              <ShieldCheck className="h-4 w-4 text-blue-700" aria-hidden="true" />
              <span>Self-Service Account Controls</span>
            </div>
            <p className="mt-1.5 leading-relaxed">
              Need to change topics, reset your password, unsubscribe, or permanently delete your
              account? You can do that immediately without waiting for a reply:
            </p>
            <div className="mt-4 flex flex-wrap gap-3">
              <Link
                to="/preferences"
                className="rounded-lg bg-blue-700 px-4 py-2 text-xs font-semibold text-white transition-colors hover:bg-blue-800"
              >
                Manage Preferences / Delete Account
              </Link>
              <Link
                to="/forgot-password"
                className="rounded-lg border border-blue-300 bg-white px-4 py-2 text-xs font-semibold text-blue-900 transition-colors hover:bg-blue-50"
              >
                Reset Password
              </Link>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
