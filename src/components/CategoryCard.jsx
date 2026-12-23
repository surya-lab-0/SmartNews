import { ArrowRight } from 'lucide-react';
import { Link } from 'react-router-dom';

export default function CategoryCard({ category }) {
  const Icon = category.icon;

  return (
    <article className="editorial-card group relative flex h-full flex-col justify-between overflow-hidden rounded-2xl border border-stone-200 bg-white p-6 shadow-xs hover:border-blue-200">
      {/* Sweeping top editorial hairline rule on hover */}
      <span
        aria-hidden="true"
        className="absolute inset-x-0 top-0 h-[3px] origin-left scale-x-0 bg-blue-700 transition-transform duration-500 ease-[cubic-bezier(0.22,1,0.36,1)] group-hover:scale-x-100"
      />

      <div>
        <div className="flex items-center justify-between gap-3">
          <div className="inline-flex h-11 w-11 items-center justify-center rounded-full border border-stone-200 bg-[#FAF8F5] text-slate-800 transition-all duration-300 ease-[cubic-bezier(0.22,1,0.36,1)] group-hover:scale-105 group-hover:border-blue-700 group-hover:bg-blue-700 group-hover:text-white group-hover:ring-4 group-hover:ring-blue-100/80">
            <Icon className="h-5 w-5" aria-hidden="true" />
          </div>

          {category.topics?.length > 0 && (
            <span className="text-[11px] font-medium text-slate-400 transition-colors duration-200 group-hover:text-slate-600">
              {category.topics.join(' · ')}
            </span>
          )}
        </div>

        <h3 className="mt-5 font-serif text-xl font-bold tracking-tight text-slate-900 transition-colors duration-200 group-hover:text-[#132238]">
          {category.title}
        </h3>

        <p className="mt-2 text-sm leading-relaxed text-slate-600">
          {category.description}
        </p>
      </div>

      <div className="mt-6 border-t border-stone-100 pt-4">
        <Link
          to={`/subscribe?category=${encodeURIComponent(category.id)}`}
          className="inline-flex items-center gap-1.5 text-sm font-semibold text-blue-700 no-underline transition-colors duration-200 hover:text-blue-900"
          aria-label={`Explore ${category.title} news`}
        >
          <span>Explore {category.title}</span>
          <ArrowRight
            className="h-4 w-4 transition-transform duration-300 ease-[cubic-bezier(0.22,1,0.36,1)] group-hover:translate-x-1.5"
            aria-hidden="true"
          />
        </Link>
      </div>
    </article>
  );
}
