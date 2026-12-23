import { AlertCircle, Check } from 'lucide-react';
import { NEWS_CATEGORIES } from '../data/categories';

export default function CategorySelector({
  selectedCategories = [],
  onToggle,
  error = '',
  disabled = false,
  headingId = 'news-categories-heading',
}) {
  const selectedSet = new Set(selectedCategories);
  const selectedCount = selectedCategories.length;

  return (
    <div>
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p className="text-sm text-slate-600">
          Select one or more topics you want included in your newsletter.
        </p>
        <span
          aria-live="polite"
          className={`inline-flex items-center rounded-full px-3 py-1 text-xs font-semibold ${
            selectedCount > 0
              ? 'border border-blue-200 bg-blue-50 text-blue-800'
              : 'border border-stone-200 bg-stone-100 text-slate-600'
          }`}
        >
          {selectedCount} {selectedCount === 1 ? 'category' : 'categories'} selected
        </span>
      </div>

      <div
        role="group"
        aria-labelledby={headingId}
        aria-describedby={error ? `${headingId}-error` : undefined}
        className="mt-4 grid grid-cols-1 gap-3.5 sm:grid-cols-2 lg:grid-cols-3"
      >
        {NEWS_CATEGORIES.map((category) => {
          const Icon = category.icon;
          const isSelected = selectedSet.has(category.id);

          return (
            <button
              key={category.id}
              type="button"
              disabled={disabled}
              aria-pressed={isSelected}
              onClick={() => onToggle(category.id)}
              className={`group flex h-full flex-col justify-between rounded-2xl border p-4 text-left transition-all duration-200 disabled:cursor-not-allowed disabled:opacity-60 ${
                isSelected
                  ? 'border-blue-700 bg-blue-50/70 ring-1 ring-blue-700 shadow-xs'
                  : 'border-stone-200 bg-white hover:border-blue-200 hover:bg-stone-50/60'
              }`}
            >
              <div className="flex w-full items-start justify-between gap-3">
                <div
                  className={`inline-flex h-10 w-10 shrink-0 items-center justify-center rounded-full border transition-colors ${
                    isSelected
                      ? 'border-blue-700 bg-blue-700 text-white'
                      : 'border-stone-200 bg-stone-50 text-slate-800 group-hover:border-blue-200 group-hover:text-blue-700'
                  }`}
                >
                  <Icon className="h-4 w-4" aria-hidden="true" />
                </div>

                <span
                  className={`inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-xs font-semibold ${
                    isSelected
                      ? 'bg-blue-700 text-white'
                      : 'border border-stone-200 bg-stone-50 text-slate-500'
                  }`}
                >
                  {isSelected ? (
                    <>
                      <Check className="h-3 w-3" aria-hidden="true" />
                      <span>Selected</span>
                    </>
                  ) : (
                    <span>Select</span>
                  )}
                </span>
              </div>

              <div className="mt-3.5">
                <span className="block font-serif text-base font-bold text-slate-900">
                  {category.title}
                </span>
                <span className="mt-1 block text-xs leading-relaxed text-slate-600">
                  {category.description}
                </span>
              </div>
            </button>
          );
        })}
      </div>

      {error && (
        <p
          id={`${headingId}-error`}
          role="alert"
          className="mt-3 flex items-center gap-1.5 text-xs font-medium text-red-700"
        >
          <AlertCircle className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
          <span>{error}</span>
        </p>
      )}
    </div>
  );
}
