import { ArrowLeft, Compass, Home } from 'lucide-react';
import { Link } from 'react-router-dom';

export default function NotFound() {
  return (
    <section
      aria-labelledby="not-found-heading"
      className="mx-auto flex max-w-2xl flex-col items-center px-4 py-20 text-center sm:px-6 sm:py-28"
    >
      <span className="inline-flex h-14 w-14 items-center justify-center rounded-full border border-blue-200 bg-blue-50 text-blue-700">
        <Compass className="h-7 w-7" aria-hidden="true" />
      </span>

      <p className="mt-6 text-xs font-semibold uppercase tracking-widest text-blue-700">
        404 — Page Not Found
      </p>

      <h1
        id="not-found-heading"
        className="mt-2 font-serif text-3xl font-semibold tracking-tight text-slate-900 sm:text-4xl"
      >
        We couldn&rsquo;t find that edition
      </h1>

      <p className="mt-3 max-w-md text-base leading-relaxed text-slate-600">
        The page you requested does not exist or may have moved. Return to the
        homepage or start building your personalized SmartNews subscription.
      </p>

      <div className="mt-8 flex flex-col gap-3 sm:flex-row">
        <Link
          to="/"
          className="inline-flex items-center justify-center gap-2 rounded-lg bg-blue-700 px-5 py-2.5 text-sm font-semibold text-white transition-colors hover:bg-blue-800"
        >
          <Home className="h-4 w-4" aria-hidden="true" />
          <span>Back to Home</span>
        </Link>
        <Link
          to="/subscribe"
          className="inline-flex items-center justify-center gap-2 rounded-lg border border-stone-300 bg-white px-5 py-2.5 text-sm font-semibold text-slate-700 transition-colors hover:bg-stone-50"
        >
          <ArrowLeft className="h-4 w-4" aria-hidden="true" />
          <span>Go to Subscription</span>
        </Link>
      </div>
    </section>
  );
}
