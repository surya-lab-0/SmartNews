export default function PageHeader({
  eyebrow,
  title,
  description,
  children,
}) {
  return (
    <header className="border-b border-stone-200 bg-white">
      <div className="mx-auto max-w-6xl px-4 py-10 sm:px-6 sm:py-12 lg:px-8">
        {eyebrow && (
          <p className="text-xs font-semibold uppercase tracking-widest text-blue-700">
            {eyebrow}
          </p>
        )}
        <h1 className="mt-2 font-serif text-3xl font-semibold tracking-tight text-slate-900 sm:text-4xl">
          {title}
        </h1>
        {description && (
          <p className="mt-3 max-w-2xl text-base leading-relaxed text-slate-600 sm:text-lg">
            {description}
          </p>
        )}
        {children && <div className="mt-5">{children}</div>}
      </div>
    </header>
  );
}
