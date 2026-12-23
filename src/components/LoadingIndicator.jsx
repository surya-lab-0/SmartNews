import { Loader2 } from 'lucide-react';

export default function LoadingIndicator({
  label = 'Loading...',
  size = 'md',
  inline = false,
  className = '',
}) {
  const iconSize = size === 'sm' ? 'h-4 w-4' : size === 'lg' ? 'h-6 w-6' : 'h-5 w-5';

  if (inline) {
    return (
      <span
        role="status"
        aria-live="polite"
        className={`inline-flex items-center gap-2 ${className}`}
      >
        <Loader2 className={`${iconSize} animate-spin`} aria-hidden="true" />
        <span>{label}</span>
      </span>
    );
  }

  return (
    <div
      role="status"
      aria-live="polite"
      className={`flex items-center justify-center gap-2.5 text-sm font-medium text-slate-600 ${className}`}
    >
      <Loader2
        className={`${iconSize} animate-spin text-blue-700`}
        aria-hidden="true"
      />
      <span>{label}</span>
    </div>
  );
}
