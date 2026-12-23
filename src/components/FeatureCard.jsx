export default function FeatureCard({ icon: Icon, title, description }) {
  return (
    <div className="editorial-card group relative flex h-full flex-col overflow-hidden rounded-2xl border border-stone-200/90 bg-white p-6 shadow-xs hover:border-blue-200">
      <span
        aria-hidden="true"
        className="absolute inset-x-0 top-0 h-[3px] origin-left scale-x-0 bg-blue-700 transition-transform duration-500 ease-[cubic-bezier(0.22,1,0.36,1)] group-hover:scale-x-100"
      />
      {Icon && (
        <div className="inline-flex h-11 w-11 items-center justify-center rounded-full border border-stone-200 bg-[#FAF8F5] text-slate-800 transition-all duration-300 ease-[cubic-bezier(0.22,1,0.36,1)] group-hover:scale-105 group-hover:border-blue-700 group-hover:bg-blue-700 group-hover:text-white group-hover:ring-4 group-hover:ring-blue-100/80">
          <Icon className="h-5 w-5" aria-hidden="true" />
        </div>
      )}
      <h3 className="mt-4 font-serif text-lg font-bold text-slate-900 transition-colors duration-200 group-hover:text-[#132238]">
        {title}
      </h3>
      <p className="mt-2 text-sm leading-relaxed text-slate-600">
        {description}
      </p>
    </div>
  );
}
