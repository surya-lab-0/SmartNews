export default function SmartNewsLogo({ size = 'md', className = '' }) {
  const iconSize = size === 'sm' ? 'h-8 w-8' : 'h-9 w-9';
  const textSize = size === 'sm' ? 'text-lg' : 'text-xl';

  return (
    <span className={`inline-flex items-center gap-2.5 ${className}`}>
      <svg
        viewBox="0 0 40 40"
        fill="none"
        xmlns="http://www.w3.org/2000/svg"
        aria-hidden="true"
        className={`${iconSize} shrink-0 drop-shadow-2xs`}
      >
        {/* Deep Midnight Navy Seal */}
        <rect x="2" y="2" width="36" height="36" rx="10" fill="#132238" />
        <rect
          x="2.75"
          y="2.75"
          width="34.5"
          height="34.5"
          rx="9.25"
          stroke="#273B59"
          strokeWidth="1.5"
        />

        {/* Folded Editorial Broadsheet */}
        <path
          d="M10.5 11.5C10.5 10.6716 11.1716 10 12 10H24.5C25.3284 10 26 10.6716 26 11.5V28.5C26 29.3284 25.3284 30 24.5 30H12C11.1716 30 10.5 29.3284 10.5 28.5V11.5Z"
          fill="#FAF8F5"
        />
        <path
          d="M26 15.5H28.25C29.0784 15.5 29.75 16.1716 29.75 17V27.5C29.75 28.8807 28.6307 30 27.25 30H24.5"
          stroke="#93C5FD"
          strokeWidth="1.75"
          strokeLinecap="round"
        />

        {/* Editorial Headline & Copy Lines */}
        <rect x="13.25" y="13.25" width="9.75" height="3" rx="1" fill="#1D4ED8" />
        <path
          d="M13.25 19.25H23M13.25 22.5H23M13.25 25.75H19.5"
          stroke="#132238"
          strokeWidth="1.75"
          strokeLinecap="round"
        />

        {/* Smart Signal Beacon */}
        <circle cx="29.5" cy="10.5" r="3" fill="#F59E0B" />
      </svg>

      <span
        className={`font-serif ${textSize} leading-none font-bold tracking-tight text-[#132238]`}
      >
        Smart<span className="text-blue-700">News</span>
      </span>
    </span>
  );
}
