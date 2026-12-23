import { CheckCircle2, X } from 'lucide-react';

export default function SuccessNotification({
  title,
  message,
  onDismiss,
  className = '',
}) {
  if (!message && !title) return null;

  return (
    <div
      role="status"
      aria-live="polite"
      className={`flex items-start gap-3 rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-950 ${className}`}
    >
      <CheckCircle2
        className="mt-0.5 h-4 w-4 shrink-0 text-emerald-700"
        aria-hidden="true"
      />
      <div className="min-w-0 flex-1">
        {title && <p className="font-semibold">{title}</p>}
        {message && (
          <p className={title ? 'mt-0.5 text-emerald-900' : 'text-emerald-900'}>
            {message}
          </p>
        )}
      </div>
      {onDismiss && (
        <button
          type="button"
          onClick={onDismiss}
          aria-label="Dismiss notification"
          className="rounded p-1 text-emerald-700 transition-colors hover:bg-emerald-100 hover:text-emerald-950"
        >
          <X className="h-4 w-4" aria-hidden="true" />
        </button>
      )}
    </div>
  );
}
