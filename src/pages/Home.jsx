import { useEffect, useState } from 'react';
import {
  ArrowRight,
  ExternalLink,
  Newspaper,
} from 'lucide-react';
import { Link, useLocation } from 'react-router-dom';
import {
  CategoriesBeatEmblem,
  ConciseSummaryEmblem,
  PersonalizedEmblem,
  ScheduledDispatchEmblem,
  SourceCitationEmblem,
} from '../components/BenefitEmblems';
import CategoryCard from '../components/CategoryCard';
import CTASection from '../components/CTASection';
import FeatureCard from '../components/FeatureCard';
import HeroSection from '../components/HeroSection';
import { NEWS_CATEGORIES } from '../data/categories';
import { getLatestNews } from '../services/newsService';

const BENEFITS = [
  {
    title: 'Personalized news',
    description:
      'Every edition is organized around the exact topics you choose, keeping irrelevant noise out of your inbox.',
    icon: PersonalizedEmblem,
  },
  {
    title: 'Multiple news categories',
    description:
      'Follow one subject closely or combine up to nine categories across technology, science, policy, and regional coverage.',
    icon: CategoriesBeatEmblem,
  },
  {
    title: 'Automated delivery',
    description:
      'Select a daily, weekly, or monthly cadence so briefings arrive consistently on the schedule that fits your routine.',
    icon: ScheduledDispatchEmblem,
  },
  {
    title: 'Time-saving summaries',
    description:
      'Scan clear, structured highlights in minutes before deciding which full stories deserve deeper reading.',
    icon: ConciseSummaryEmblem,
  },
  {
    title: 'Original article links',
    description:
      'Every summary points directly back to the original publisher so you can read full reporting at the source.',
    icon: SourceCitationEmblem,
  },
];

const HIGHLIGHT_PERIODS = [
  { id: 'day', label: 'Today' },
  { id: 'week', label: 'This Week' },
  { id: 'month', label: 'This Month' },
];

export default function Home() {
  const location = useLocation();
  const [highlightPeriod, setHighlightPeriod] = useState('day');
  const [highlights, setHighlights] = useState([]);
  const [loadingHighlights, setLoadingHighlights] = useState(false);

  useEffect(() => {
    if (!location.hash) return;
    const sectionId = location.hash.replace('#', '');
    const target = document.getElementById(sectionId);
    if (target && typeof target.scrollIntoView === 'function') {
      target.scrollIntoView({ behavior: 'smooth', block: 'start' });
    }
  }, [location.hash]);

  useEffect(() => {
    let active = true;
    setLoadingHighlights(true);

    getLatestNews({ period: highlightPeriod, limit: 6 })
      .then((items) => {
        if (!active) return;
        setHighlights(Array.isArray(items) ? items : []);
      })
      .catch(() => {
        if (!active) return;
        setHighlights([]);
      })
      .finally(() => {
        if (active) setLoadingHighlights(false);
      });

    return () => {
      active = false;
    };
  }, [highlightPeriod]);

  return (
    <div>
      <HeroSection />

      {/* Featured News Categories */}
      <section
        id="categories"
        aria-labelledby="featured-categories-heading"
        className="scroll-mt-20 bg-[#FAF8F5] py-10 sm:py-20"
      >
        <div className="mx-auto max-w-6xl px-4 sm:px-6 lg:px-8">
          <div className="max-w-2xl">
            <p className="text-xs font-semibold uppercase tracking-widest text-blue-700">
              Featured News Categories
            </p>
            <h2
              id="featured-categories-heading"
              className="mt-1.5 font-serif text-2xl font-semibold tracking-tight text-slate-900 sm:mt-2 sm:text-4xl"
            >
              Coverage across nine essential beats
            </h2>
            <p className="mt-2 text-sm leading-relaxed text-slate-600 sm:mt-3 sm:text-base">
              Combine the topics that shape your work and curiosity. Click any
              category to start building your personalized subscription.
            </p>
          </div>

          <div className="mt-6 grid grid-cols-2 gap-2.5 sm:mt-10 sm:grid-cols-2 sm:gap-5 lg:grid-cols-3">
            {NEWS_CATEGORIES.map((category) => (
              <CategoryCard key={category.id} category={category} />
            ))}
          </div>
        </div>
      </section>

      {/* Latest News Highlights (Day / Week / Month) */}
      <section
        aria-labelledby="latest-highlights-heading"
        className="border-t border-stone-200 bg-white py-10 sm:py-20"
      >
        <div className="mx-auto max-w-6xl px-4 sm:px-6 lg:px-8">
          <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-end">
            <div className="max-w-2xl">
              <p className="text-xs font-semibold uppercase tracking-widest text-blue-700">
                Latest News Highlights
              </p>
              <h2
                id="latest-highlights-heading"
                className="mt-2 font-serif text-3xl font-semibold tracking-tight text-slate-900 sm:text-4xl"
              >
                Fresh stories across your day, week, and month
              </h2>
            </div>

            <div className="flex flex-wrap items-center gap-2">
              <div
                role="tablist"
                aria-label="News highlight timeframe"
                className="inline-flex rounded-lg border border-stone-200 bg-stone-50 p-1"
              >
                {HIGHLIGHT_PERIODS.map((period) => {
                  const selected = highlightPeriod === period.id;
                  return (
                    <button
                      key={period.id}
                      type="button"
                      role="tab"
                      aria-selected={selected}
                      onClick={() => setHighlightPeriod(period.id)}
                      className={`inline-flex min-h-[44px] items-center rounded-md px-3.5 py-2 text-xs font-semibold transition-colors sm:min-h-0 sm:px-3 sm:py-1.5 ${
                        selected
                          ? 'bg-blue-700 text-white shadow-xs'
                          : 'text-slate-600 hover:text-slate-900'
                      }`}
                    >
                      {period.label}
                    </button>
                  );
                })}
              </div>

              <Link
                to="/news"
                className="inline-flex min-h-[44px] items-center gap-1.5 rounded-lg border border-stone-300 bg-white px-3.5 py-2 text-xs font-semibold text-slate-700 transition-colors hover:bg-stone-50 sm:min-h-0"
              >
                <span>All Latest News</span>
                <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
              </Link>
            </div>
          </div>

          <div className="mt-8">
            {loadingHighlights ? (
              <div className="grid grid-cols-1 gap-5 md:grid-cols-2 lg:grid-cols-3">
                {[1, 2, 3].map((slot) => (
                  <div
                    key={slot}
                    className="h-44 animate-pulse rounded-xl border border-stone-200 bg-stone-50 p-6"
                  />
                ))}
              </div>
            ) : highlights.length === 0 ? (
              <div className="rounded-xl border border-stone-200 bg-stone-50/70 p-8 text-center">
                <Newspaper
                  className="mx-auto h-7 w-7 text-slate-400"
                  aria-hidden="true"
                />
                <p className="mt-3 text-sm font-medium text-slate-700">
                  No collected stories found for this timeframe yet.
                </p>
                <p className="mt-1 text-xs text-slate-500">
                  Try switching the timeframe tab or check the Latest News page
                  for all stories.
                </p>
              </div>
            ) : (
              <div className="grid grid-cols-1 gap-5 md:grid-cols-2 lg:grid-cols-3">
                {highlights.map((article) => (
                  <article
                    key={article.id}
                    className="editorial-card group relative flex h-full flex-col justify-between overflow-hidden rounded-xl border border-stone-200 bg-[#FAF8F5]/70 p-5 hover:border-blue-200 hover:bg-white"
                  >
                    <span
                      aria-hidden="true"
                      className="absolute inset-y-0 left-0 w-[3px] origin-top scale-y-0 bg-blue-700 transition-transform duration-400 ease-[cubic-bezier(0.22,1,0.36,1)] group-hover:scale-y-100"
                    />
                    <div>
                      <div className="flex flex-wrap items-center justify-between gap-2 text-[11px] font-semibold uppercase tracking-wider text-blue-700">
                        <span>{article.categories?.[0] || 'News'}</span>
                        <span className="text-slate-400">
                          {new Date(
                            article.published_at || article.fetched_at
                          ).toLocaleDateString(undefined, {
                            month: 'short',
                            day: 'numeric',
                          })}
                        </span>
                      </div>
                      <h3 className="mt-2 font-serif text-lg font-semibold leading-snug text-slate-900">
                        <a
                          href={article.url}
                          target="_blank"
                          rel="noopener noreferrer"
                          className="no-underline transition-colors duration-200 group-hover:text-blue-700"
                        >
                          {article.title}
                        </a>
                      </h3>
                      <p className="mt-2 line-clamp-2 text-xs leading-relaxed text-slate-600">
                        {article.summary || 'Open the original publisher link for full coverage.'}
                      </p>
                    </div>

                    <div className="mt-4 flex items-center justify-between gap-3 border-t border-stone-200/80 pt-3 text-xs text-slate-500">
                      <span
                        title={article.source}
                        className="min-w-0 truncate font-medium text-slate-700"
                      >
                        {article.source}
                      </span>
                      <a
                        href={article.url}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="-mr-2 inline-flex min-h-[44px] shrink-0 items-center gap-1 px-2 font-semibold text-blue-700 no-underline transition-colors hover:text-blue-900 sm:min-h-0 sm:px-0 sm:mr-0"
                      >
                        <span>Read</span>
                        <ExternalLink
                          className="h-3 w-3 transition-transform duration-300 group-hover:translate-x-0.5 group-hover:-translate-y-0.5"
                          aria-hidden="true"
                        />
                      </a>
                    </div>
                  </article>
                ))}
              </div>
            )}
          </div>
        </div>
      </section>

      {/* Benefits Section */}
      <section
        aria-labelledby="benefits-heading"
        className="border-t border-stone-200 bg-[#F4F1EA] py-10 sm:py-20"
      >
        <div className="mx-auto max-w-6xl px-4 sm:px-6 lg:px-8">
          <div className="max-w-2xl">
            <p className="text-xs font-semibold uppercase tracking-widest text-blue-700">
              Why Auvyrix
            </p>
            <h2
              id="benefits-heading"
              className="mt-1.5 font-serif text-2xl font-semibold tracking-tight text-slate-900 sm:mt-2 sm:text-4xl"
            >
              Designed for clarity, relevance, and focus
            </h2>
            <p className="mt-2 text-sm leading-relaxed text-slate-600 sm:mt-3 sm:text-base">
              Skip crowded social feeds and fragmented bookmarks with a clean
              newsletter experience built around your priorities.
            </p>
          </div>

          <div className="mt-6 grid grid-cols-1 gap-3 sm:mt-10 sm:grid-cols-2 sm:gap-5 lg:grid-cols-3">
            {BENEFITS.map((benefit) => (
              <FeatureCard
                key={benefit.title}
                icon={benefit.icon}
                title={benefit.title}
                description={benefit.description}
              />
            ))}
          </div>
        </div>
      </section>

      <CTASection />
    </div>
  );
}
