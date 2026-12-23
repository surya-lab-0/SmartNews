import { ArrowRight } from 'lucide-react';
import { Link } from 'react-router-dom';

export default function CTASection({
  eyebrow = 'Ready to Personalize Your Inbox?',
  title = 'Build your custom news digest today.',
  description = 'Select the topics you care about, choose your preferred schedule, and start your personalized SmartNews subscription.',
  primaryLabel = 'Start Your Subscription',
  primaryTo = '/subscribe',
  secondaryLabel = 'About SmartNews',
  secondaryTo = '/about',
}) {
  return (
    <section className="py-16 sm:py-20">
      <div className="mx-auto max-w-6xl px-4 sm:px-6 lg:px-8">
        <div className="relative overflow-hidden rounded-2xl border border-slate-800 bg-[#132238] px-6 py-12 text-white shadow-md sm:px-12 sm:py-14">
          <div
            aria-hidden="true"
            className="pointer-events-none absolute -right-12 -top-12 h-56 w-56 rounded-full bg-blue-600/15 blur-2xl"
          />
          <div className="relative flex flex-col justify-between gap-8 lg:flex-row lg:items-center">
            <div className="max-w-2xl">
              <p className="text-xs font-semibold uppercase tracking-widest text-amber-300">
                {eyebrow}
              </p>
              <h2 className="mt-2 font-serif text-3xl font-semibold tracking-tight text-white sm:text-4xl">
                {title}
              </h2>
              <p className="mt-3 text-base leading-relaxed text-slate-300">
                {description}
              </p>
            </div>

            <div className="flex flex-col gap-3 sm:flex-row lg:shrink-0">
              <Link
                to={primaryTo}
                className="inline-flex items-center justify-center gap-2 rounded-lg bg-blue-600 px-6 py-3.5 text-sm font-semibold text-white shadow-sm transition-colors hover:bg-blue-500"
              >
                <span>{primaryLabel}</span>
                <ArrowRight className="h-4 w-4" aria-hidden="true" />
              </Link>
              {secondaryLabel && secondaryTo && (
                <Link
                  to={secondaryTo}
                  className="inline-flex items-center justify-center rounded-lg border border-slate-600 bg-slate-800/70 px-6 py-3.5 text-sm font-semibold text-slate-100 transition-colors hover:bg-slate-700"
                >
                  {secondaryLabel}
                </Link>
              )}
            </div>
          </div>
        </div>
      </div>
    </section>
  );
}
