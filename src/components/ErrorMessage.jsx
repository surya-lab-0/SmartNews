import { AlertCircle } from 'lucide-react';

export default function ErrorMessage({
  title,
  message,
  id,
  className = '',
}) {
  if (!message) return null;

  return (
    <div
      id={id}
      role="alert"
      className={`flex items-start gap-3 rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-900 ${className}`}
    >
      <AlertCircle
        className="mt-0.5 h-4 w-4 shrink-0 text-red-700"
        aria-hidden="true"
      />
      <div className="min-w-0 flex-1">
        {title && <p className="font-semibold text-red-950">{title}</p>}
        <p className={title ? 'mt-0.5 text-red-800' : 'text-red-800'}>
          {message}
        </p>
      </div>
    </div>
  );
}
