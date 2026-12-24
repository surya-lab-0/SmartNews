import { ArrowRight } from 'lucide-react';
import { Link } from 'react-router-dom';

export default function CategoryCard({ category }) {
  const Icon = category.icon;

  return (
    <article className="editorial-card group relative flex h-full flex-col justify-between overflow-hidden rounded-xl border border-stone-200 bg-white p-3.5 shadow-xs hover:border-blue-200 sm:rounded-2xl sm:p-6">
      {/* Sweeping top editorial hairline rule on hover */}
      <span
        aria-hidden="true"
        className="absolute inset-x-0 top-0 h-[3px] origin-left scale-x-0 bg-blue-700 transition-transform duration-500 ease-[cubic-bezier(0.22,1,0.36,1)] group-hover:scale-x-100"
      />

      <div>
        <div className="flex items-center justify-between gap-2 sm:gap-3">
          <div className="inline-flex h-9 w-9 items-center justify-center rounded-full border border-stone-200 bg-[#FAF8F5] text-slate-800 transition-all duration-300 ease-[cubic-bezier(0.22,1,0.36,1)] group-hover:scale-105 group-hover:border-blue-700 group-hover:bg-blue-700 group-hover:text-white group-hover:ring-4 group-hover:ring-blue-100/80 sm:h-11 sm:w-11">
            <Icon className="h-4 w-4 sm:h-5 sm:w-5" aria-hidden="true" />
          </div>

          {category.topics?.length > 0 && (
            <span className="hidden text-[11px] font-medium text-slate-400 transition-colors duration-200 group-hover:text-slate-600 sm:inline">
              {category.topics.join(' · ')}
            </span>
          )}
        </div>

        <h3 className="mt-3 font-serif text-sm font-bold leading-snug tracking-tight text-slate-900 transition-colors duration-200 group-hover:text-[#132238] sm:mt-5 sm:text-xl">
          {category.title}
        </h3>

        <p className="mt-2 hidden text-sm leading-relaxed text-slate-600 sm:block">
          {category.description}
        </p>
      </div>

      <div className="mt-2 border-t border-stone-100 pt-1.5 sm:mt-6 sm:pt-4">
        <Link
          to={`/subscribe?category=${encodeURIComponent(category.id)}`}
          className="inline-flex min-h-[44px] items-center gap-1.5 py-2 text-xs font-semibold text-blue-700 no-underline transition-colors duration-200 hover:text-blue-900 sm:min-h-0 sm:py-0 sm:text-sm"
          aria-label={`Explore ${category.title} news`}
        >
          <span>
            Explore<span className="sr-only sm:not-sr-only"> {category.title}</span>
          </span>
          <ArrowRight
            className="h-3.5 w-3.5 transition-transform duration-300 ease-[cubic-bezier(0.22,1,0.36,1)] group-hover:translate-x-1.5 sm:h-4 sm:w-4"
            aria-hidden="true"
          />
        </Link>
      </div>
    </article>
  );
}
