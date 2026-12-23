import { ArrowLeft, CheckCircle2, Home, MailCheck } from 'lucide-react';
import { Link } from 'react-router-dom';
import { CATEGORY_MAP } from '../data/categories';
import { FREQUENCY_MAP } from '../data/frequencies';

export default function ConfirmationScreen({
  confirmation,
  onReviewDetails,
}) {
  const { subscription, verificationNote } = confirmation;
  const frequencyDetails = FREQUENCY_MAP[subscription.frequency];

  return (
    <section
      aria-labelledby="confirmation-heading"
      className="mx-auto max-w-2xl rounded-2xl border border-stone-200 bg-white p-6 shadow-xs sm:p-10"
    >
      <div className="flex flex-col items-start">
        <span className="inline-flex h-12 w-12 items-center justify-center rounded-full bg-emerald-100 text-emerald-700">
          <CheckCircle2 className="h-7 w-7" aria-hidden="true" />
        </span>

        <h2
          id="confirmation-heading"
          className="mt-5 font-serif text-3xl font-semibold tracking-tight text-slate-900"
        >
          Verify Your Email to Activate Subscription
        </h2>

        <p className="mt-2 text-base text-slate-600">
          Thank you, <span className="font-semibold text-slate-900">{subscription.fullName}</span>.
          Your SmartNews account has been registered.
        </p>
      </div>

      <div
        role="note"
        className="mt-6 flex items-start gap-3 rounded-xl border border-blue-200 bg-blue-50 p-4 text-sm text-blue-950"
      >
        <MailCheck className="mt-0.5 h-4 w-4 shrink-0 text-blue-700" aria-hidden="true" />
        <p>
          <strong>Next Step — Email Verification:</strong>{' '}
          {verificationNote ||
            `We have sent a verification link to ${subscription.email}. Please open the link in your inbox before signing in.`}
        </p>
      </div>

      <dl className="mt-6 divide-y divide-stone-200 rounded-xl border border-stone-200 bg-stone-50/50">
        <div className="px-4 py-4 sm:grid sm:grid-cols-3 sm:gap-4 sm:px-5">
          <dt className="text-xs font-semibold uppercase tracking-wider text-slate-500">
            Subscriber Name
          </dt>
          <dd className="mt-1 break-words text-sm font-medium text-slate-900 sm:col-span-2 sm:mt-0">
            {subscription.fullName}
          </dd>
        </div>

        <div className="px-4 py-4 sm:grid sm:grid-cols-3 sm:gap-4 sm:px-5">
          <dt className="text-xs font-semibold uppercase tracking-wider text-slate-500">
            Email Address
          </dt>
          <dd className="mt-1 break-all text-sm font-medium text-slate-900 sm:col-span-2 sm:mt-0">
            {subscription.email}
          </dd>
        </div>

        <div className="px-4 py-4 sm:grid sm:grid-cols-3 sm:gap-4 sm:px-5">
          <dt className="text-xs font-semibold uppercase tracking-wider text-slate-500">
            Delivery Frequency
          </dt>
          <dd className="mt-1 text-sm font-medium text-slate-900 sm:col-span-2 sm:mt-0">
            {frequencyDetails?.name || subscription.frequency}
            {frequencyDetails?.cadence ? ` (${frequencyDetails.cadence})` : ''}
          </dd>
        </div>

        <div className="px-4 py-4 sm:grid sm:grid-cols-3 sm:gap-4 sm:px-5">
          <dt className="text-xs font-semibold uppercase tracking-wider text-slate-500">
            Selected Categories ({subscription.categories.length})
          </dt>
          <dd className="mt-2 sm:col-span-2 sm:mt-0">
            <ul className="flex flex-wrap gap-2">
              {subscription.categories.map((categoryId) => {
                const cat = CATEGORY_MAP[categoryId];
                return (
                  <li
                    key={categoryId}
                    className="inline-flex items-center rounded-full border border-blue-200 bg-blue-50 px-3 py-1 text-xs font-semibold text-blue-800"
                  >
                    {cat ? cat.title : categoryId}
                  </li>
                );
              })}
            </ul>
          </dd>
        </div>
      </dl>

      <div className="mt-8 flex flex-col gap-3 sm:flex-row">
        <Link
          to="/sign-in"
          className="inline-flex items-center justify-center gap-2 rounded-lg bg-blue-700 px-5 py-2.5 text-sm font-semibold text-white transition-colors hover:bg-blue-800"
        >
          <span>Go to Sign In</span>
        </Link>
        <Link
          to="/"
          className="inline-flex items-center justify-center gap-2 rounded-lg border border-stone-300 bg-white px-5 py-2.5 text-sm font-semibold text-slate-700 transition-colors hover:bg-stone-50"
        >
          <Home className="h-4 w-4" aria-hidden="true" />
          <span>Return to Home</span>
        </Link>
        {onReviewDetails && (
          <button
            type="button"
            onClick={onReviewDetails}
            className="inline-flex items-center justify-center gap-2 rounded-lg border border-stone-300 bg-white px-5 py-2.5 text-sm font-semibold text-slate-700 transition-colors hover:bg-stone-50"
          >
            <ArrowLeft className="h-4 w-4" aria-hidden="true" />
            <span>Review Details</span>
          </button>
        )}
      </div>
    </section>
  );
}
