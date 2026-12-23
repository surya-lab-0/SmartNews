import { AlertCircle, CheckCircle2, Circle } from 'lucide-react';
import { DELIVERY_FREQUENCIES } from '../data/frequencies';

export default function FrequencySelector({
  selectedFrequency,
  onSelect,
  error = '',
  disabled = false,
  headingId = 'delivery-frequency-heading',
}) {
  const handleKeyDown = (event, index) => {
    if (disabled) return;
    let nextIndex = null;
    if (event.key === 'ArrowRight' || event.key === 'ArrowDown') {
      event.preventDefault();
      nextIndex = (index + 1) % DELIVERY_FREQUENCIES.length;
    } else if (event.key === 'ArrowLeft' || event.key === 'ArrowUp') {
      event.preventDefault();
      nextIndex =
        (index - 1 + DELIVERY_FREQUENCIES.length) % DELIVERY_FREQUENCIES.length;
    }
    if (nextIndex !== null) {
      const nextFreq = DELIVERY_FREQUENCIES[nextIndex];
      onSelect(nextFreq.id);
      const nextButton = event.currentTarget.parentElement?.querySelectorAll(
        '[role="radio"]'
      )?.[nextIndex];
      nextButton?.focus();
    }
  };

  return (
    <div>
      <p className="text-sm text-slate-600">
        Choose how often you would like SmartNews to deliver your curated edition.
      </p>

      <div
        role="radiogroup"
        aria-labelledby={headingId}
        aria-describedby={error ? `${headingId}-error` : undefined}
        className="mt-4 grid grid-cols-1 gap-3 sm:grid-cols-3"
      >
        {DELIVERY_FREQUENCIES.map((option, index) => {
          const Icon = option.icon;
          const isSelected = selectedFrequency === option.id;

          return (
            <button
              key={option.id}
              type="button"
              role="radio"
              aria-checked={isSelected}
              disabled={disabled}
              onClick={() => onSelect(option.id)}
              onKeyDown={(e) => handleKeyDown(e, index)}
              className={`flex h-full flex-col justify-between rounded-xl border p-4 text-left transition-all duration-150 disabled:cursor-not-allowed disabled:opacity-60 ${
                isSelected
                  ? 'border-blue-700 bg-blue-50/70 ring-1 ring-blue-700 shadow-xs'
                  : 'border-stone-200 bg-white hover:border-stone-300 hover:bg-stone-50/60'
              }`}
            >
              <div className="flex w-full items-start justify-between gap-2">
                <div
                  className={`inline-flex h-9 w-9 items-center justify-center rounded-lg border ${
                    isSelected
                      ? 'border-blue-200 bg-blue-700 text-white'
                      : 'border-stone-200 bg-stone-50 text-slate-700'
                  }`}
                >
                  <Icon className="h-4 w-4" aria-hidden="true" />
                </div>

                {isSelected ? (
                  <span className="inline-flex items-center gap-1 rounded-full bg-blue-700 px-2 py-0.5 text-xs font-medium text-white">
                    <CheckCircle2 className="h-3 w-3" aria-hidden="true" />
                    <span>Selected</span>
                  </span>
                ) : (
                  <Circle
                    className="h-4 w-4 text-stone-300"
                    aria-hidden="true"
                  />
                )}
              </div>

              <div className="mt-3">
                <div className="flex items-baseline justify-between gap-2">
                  <span className="text-sm font-semibold text-slate-900">
                    {option.name}
                  </span>
                  <span className="text-xs font-medium text-slate-500">
                    {option.cadence}
                  </span>
                </div>
                <p className="mt-1.5 text-xs leading-relaxed text-slate-600">
                  {option.description}
                </p>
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
