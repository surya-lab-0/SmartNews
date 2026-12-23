/* Minimalist editorial line emblems (24x24, 1.5px stroke) for the 9 SmartNews beats. */

export function TechEmblem({ className = 'h-5 w-5', ...props }) {
  return (
    <svg
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.5"
      strokeLinecap="round"
      strokeLinejoin="round"
      className={className}
      {...props}
    >
      <rect x="6" y="6" width="12" height="12" rx="2" />
      <path d="M9.5 10.5 8 12l1.5 1.5" />
      <path d="M14.5 10.5 16 12l-1.5 1.5" />
      <path d="M12.5 9.5 11.5 14.5" />
      <path d="M9 3v3M15 3v3M9 18v3M15 18v3M3 9h3M3 15h3M18 9h3M18 15h3" />
    </svg>
  );
}

export function AIEmblem({ className = 'h-5 w-5', ...props }) {
  return (
    <svg
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.5"
      strokeLinecap="round"
      strokeLinejoin="round"
      className={className}
      {...props}
    >
      <circle cx="12" cy="5.5" r="2" />
      <circle cx="5.5" cy="17" r="2" />
      <circle cx="18.5" cy="17" r="2" />
      <circle cx="12" cy="13" r="2.25" />
      <path d="M12 7.5v3.25M10.1 14.2 7.2 15.9M13.9 14.2l2.9 1.7" />
      <path d="M10.2 6.4 6.4 15.1M13.8 6.4l3.8 8.7M7.5 17h9" strokeOpacity="0.45" />
    </svg>
  );
}

export function ScienceEmblem({ className = 'h-5 w-5', ...props }) {
  return (
    <svg
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.5"
      strokeLinecap="round"
      strokeLinejoin="round"
      className={className}
      {...props}
    >
      <path d="M9 3h6" />
      <path d="M10 3v5.4L5.2 17.2A2 2 0 0 0 7 20h10a2 2 0 0 0 1.8-2.8L14 8.4V3" />
      <path d="M7.5 14.5h9" />
      <circle cx="10.5" cy="17" r="0.75" fill="currentColor" stroke="none" />
      <circle cx="13.8" cy="16.2" r="0.9" fill="currentColor" stroke="none" />
    </svg>
  );
}

export function BusinessEmblem({ className = 'h-5 w-5', ...props }) {
  return (
    <svg
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.5"
      strokeLinecap="round"
      strokeLinejoin="round"
      className={className}
      {...props}
    >
      <path d="M4 19.5h16" />
      <path d="M6.5 16v-4.5" />
      <path d="M11.5 16V9.5" />
      <path d="M16.5 16V6" />
      <path d="m6 9.5 4.5-3.5 3.5 2 4.5-4" />
      <path d="M15.5 4h3v3" />
    </svg>
  );
}

export function SportsEmblem({ className = 'h-5 w-5', ...props }) {
  return (
    <svg
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.5"
      strokeLinecap="round"
      strokeLinejoin="round"
      className={className}
      {...props}
    >
      <circle cx="12" cy="12" r="8.5" />
      <path d="M6.4 6.6c2.6 2.8 2.6 8 0 10.8" />
      <path d="M17.6 6.6c-2.6 2.8-2.6 8 0 10.8" />
      <path d="M3.5 12h17" />
      <path d="M12 3.5v17" />
    </svg>
  );
}

export function PoliticsEmblem({ className = 'h-5 w-5', ...props }) {
  return (
    <svg
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.5"
      strokeLinecap="round"
      strokeLinejoin="round"
      className={className}
      {...props}
    >
      <path d="M3.5 9.5 12 4l8.5 5.5" />
      <path d="M4.5 9.5h15" />
      <path d="M7 9.5v8M10.3 9.5v8M13.7 9.5v8M17 9.5v8" />
      <path d="M4 17.5h16M3 20h18" />
    </svg>
  );
}

export function EducationEmblem({ className = 'h-5 w-5', ...props }) {
  return (
    <svg
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.5"
      strokeLinecap="round"
      strokeLinejoin="round"
      className={className}
      {...props}
    >
      <path d="M12 6.5C9.8 5.2 6.8 4.8 4 5.3v12.8c2.8-.5 5.8-.1 8 1.2 2.2-1.3 5.2-1.7 8-1.2V5.3c-2.8-.5-5.8-.1-8 1.2Z" />
      <path d="M12 6.5v12.8" />
      <path d="M6.8 9.2h2.7M6.8 12.2h2.7M14.5 9.2h2.7M14.5 12.2h2.7" />
    </svg>
  );
}

export function IndianNewsEmblem({ className = 'h-5 w-5', ...props }) {
  return (
    <svg
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.5"
      strokeLinecap="round"
      strokeLinejoin="round"
      className={className}
      {...props}
    >
      <path d="M5 19.5h14" />
      <path d="M7 19.5v-8.5a5 5 0 0 1 10 0v8.5" />
      <path d="M10 19.5v-5a2 2 0 0 1 4 0v5" />
      <path d="M5.5 11h13" />
      <path d="M8.5 6.5h7" />
      <path d="M12 4.5v2" />
    </svg>
  );
}

export function WorldNewsEmblem({ className = 'h-5 w-5', ...props }) {
  return (
    <svg
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.5"
      strokeLinecap="round"
      strokeLinejoin="round"
      className={className}
      {...props}
    >
      <circle cx="12" cy="12" r="8.5" />
      <ellipse cx="12" cy="12" rx="3.8" ry="8.5" />
      <path d="M3.8 9.5h16.4M3.8 14.5h16.4" />
    </svg>
  );
}
