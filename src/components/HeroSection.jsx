import { useEffect, useState } from 'react';
import { ArrowRight, BookOpen, CalendarClock, CheckCircle2, ExternalLink } from 'lucide-react';
import { Link } from 'react-router-dom';
import { getLatestNews } from '../services/newsService';

const SAMPLE_EDITIONS = [
  {
    id: 'morning',
    tabLabel: 'Morning',
    cadence: 'Daily',
    title: 'Auvyrix Morning Briefing',
    stories: [
      {
        category: 'Technology',
        readTime: '3 min read',
        headline: 'Open standards reshape enterprise cloud infrastructure',
        summary:
          'Engineering teams prioritize portability, automated security audits, and resilient multi-region systems.',
      },
      {
        category: 'Science',
        readTime: '4 min read',
        headline: 'New atmospheric sensors map urban heat patterns',
        summary:
          'High-resolution climate telemetry guides city planners toward cooler, greener transit corridors.',
      },
    ],
  },
  {
    id: 'ai-tech',
    tabLabel: 'AI & Tech',
    cadence: 'Weekly',
    title: 'AI & Engineering Digest',
    stories: [
      {
        category: 'Artificial Intelligence',
        readTime: '4 min read',
        headline: 'Transparent evaluation benchmarks gain industry adoption',
        summary:
          'Research labs publish reproducible testing suites for reliability, latency, and domain accuracy.',
      },
      {
        category: 'Business',
        readTime: '3 min read',
        headline: 'Enterprise software budgets shift toward automation',
        summary:
          'Product teams invest in measurable workflow tools and streamlined developer tooling.',
      },
    ],
  },
  {
    id: 'india-world',
    tabLabel: 'India & World',
    cadence: 'Monthly',
    title: 'India & Global Roundup',
    stories: [
      {
        category: 'Indian News',
        readTime: '5 min read',
        headline: 'Digital public infrastructure expands regional access',
        summary:
          'New civic platforms streamline education, payments, and local service delivery across states.',
      },
      {
        category: 'World News',
        readTime: '4 min read',
        headline: 'Global energy summits accelerate grid modernization',
        summary:
          'Cross-border clean power corridors target storage resilience and industrial decarbonization.',
      },
    ],
  },
];

export default function HeroSection() {
  const [editions, setEditions] = useState(SAMPLE_EDITIONS);
  const [isLiveNews, setIsLiveNews] = useState(false);
  const [activeIndex, setActiveIndex] = useState(0);
  const [isPaused, setIsPaused] = useState(false);

  useEffect(() => {
    let active = true;
    getLatestNews({ limit: 6 })
      .then((articles) => {
        if (!active || !Array.isArray(articles) || articles.length === 0) return;

        const formatPublished = (iso) => {
          if (!iso) return 'Latest';
          try {
            return new Date(iso).toLocaleDateString(undefined, {
              month: 'short',
              day: 'numeric',
            });
          } catch {
            return 'Latest';
          }
        };

        const mapped = articles.map((art) => ({
          category: art.categories?.[0] || 'Top Story',
          readTime: `${art.source} · ${formatPublished(art.published_at || art.fetched_at)}`,
          headline: art.title,
          summary: art.summary || 'Open the original publisher link for full coverage.',
          url: art.url,
        }));

        const liveEditions = [];
        for (let i = 0; i < mapped.length; i += 2) {
          const chunk = mapped.slice(i, i + 2);
          if (chunk.length > 0) {
            const idx = liveEditions.length;
            liveEditions.push({
              id: `live-${idx}`,
              tabLabel: idx === 0 ? 'Latest Now' : idx === 1 ? 'Top Picks' : 'More News',
              cadence: 'Live Feed',
              title: idx === 0 ? 'Latest Collected Headlines' : `Today’s Highlights #${idx + 1}`,
              stories: chunk,
            });
          }
        }
        if (liveEditions.length > 0) {
          setEditions(liveEditions);
          setActiveIndex(0);
          setIsLiveNews(true);
        }
      })
      .catch(() => {
        // Keep curated sample briefing preview if backend is unreachable or empty
      });

    return () => {
      active = false;
    };
  }, []);

  useEffect(() => {
    if (isPaused || editions.length <= 1) return undefined;
    const timer = setInterval(() => {
      setActiveIndex((prev) => (prev + 1) % editions.length);
    }, 4500);
    return () => clearInterval(timer);
  }, [isPaused, editions.length]);

  const activeEdition = editions[activeIndex] || editions[0];

  const handleExploreClick = (event) => {
    const target = document.getElementById('categories');
    if (target) {
      event.preventDefault();
      target.scrollIntoView({ behavior: 'smooth', block: 'start' });
    }
  };

  return (
    <section className="relative overflow-hidden border-b border-stone-200/90 bg-white">
      {/* Complementary warm-cool ambient editorial backdrop (60-30-10 color balance) */}
      <div
        aria-hidden="true"
        className="pointer-events-none absolute -top-28 right-0 h-96 w-96 rounded-full bg-blue-100/55 blur-3xl"
      />
      <div
        aria-hidden="true"
        className="pointer-events-none absolute -bottom-24 -left-10 h-80 w-80 rounded-full bg-amber-100/45 blur-3xl"
      />

      <div className="relative mx-auto grid max-w-6xl grid-cols-1 items-center gap-12 px-4 py-14 sm:px-6 sm:py-20 lg:grid-cols-12 lg:px-8">
        {/* Left editorial copy with staggered opening reveal */}
        <div className="lg:col-span-7">
          <div className="animate-hero-1 inline-flex items-center gap-2.5 rounded-full border border-stone-200/90 bg-white/95 px-3.5 py-1.5 text-xs shadow-xs backdrop-blur-xs">
            <span className="relative flex h-2 w-2" aria-hidden="true">
              <span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-amber-400 opacity-75" />
              <span className="relative inline-flex h-2 w-2 rounded-full bg-amber-500" />
            </span>
            <span className="font-semibold tracking-tight text-[#132238]">
              Curated for Your Inbox
            </span>
            <span aria-hidden="true" className="h-3 w-px bg-stone-300" />
            <span className="font-semibold text-blue-700">Zero Noise</span>
          </div>

          <h1 className="animate-hero-2 mt-5 font-serif text-4xl font-bold tracking-tight text-slate-900 sm:text-5xl lg:text-[3.4rem] lg:leading-[1.08]">
            Stay Informed.{' '}
            <span className="text-blue-700">Stay Ahead.</span>
          </h1>

          <p className="animate-hero-3 mt-5 max-w-xl text-base leading-relaxed text-slate-600 sm:text-lg">
            Your interests, your news. Discover the stories that matter to you,
            delivered straight to your inbox.
          </p>

          <div className="animate-hero-4 mt-8 flex flex-col gap-3 sm:flex-row sm:items-center">
            <Link
              to="/subscribe"
              className="group inline-flex items-center justify-center gap-2 rounded-lg bg-blue-700 px-6 py-3.5 text-sm font-semibold text-white shadow-md shadow-blue-700/15 transition-all duration-200 hover:-translate-y-0.5 hover:bg-blue-800 hover:shadow-lg hover:shadow-blue-700/20"
            >
              <span>Start Your Subscription</span>
              <ArrowRight
                className="h-4 w-4 transition-transform duration-200 group-hover:translate-x-1"
                aria-hidden="true"
              />
            </Link>
            <a
              href="#categories"
              onClick={handleExploreClick}
              className="inline-flex items-center justify-center rounded-lg border border-stone-300 bg-[#FAF8F5] px-6 py-3.5 text-sm font-semibold text-slate-800 transition-all duration-200 hover:-translate-y-0.5 hover:border-slate-400 hover:bg-stone-100"
            >
              Explore Categories
            </a>
          </div>

          <div className="animate-hero-5 mt-8 flex flex-wrap items-center gap-x-6 gap-y-2 text-xs font-medium text-slate-500">
            <span className="inline-flex items-center gap-1.5">
              <CheckCircle2 className="h-4 w-4 text-blue-700" aria-hidden="true" />
              9 curated news topics
            </span>
            <span className="inline-flex items-center gap-1.5">
              <CalendarClock className="h-4 w-4 text-blue-700" aria-hidden="true" />
              Daily, weekly, or monthly cadence
            </span>
            <span className="inline-flex items-center gap-1.5">
              <BookOpen className="h-4 w-4 text-blue-700" aria-hidden="true" />
              Concise summaries with source links
            </span>
          </div>
        </div>

        {/* Right animated editorial briefing deck */}
        <div
          className="animate-hero-deck relative lg:col-span-5"
          onMouseEnter={() => setIsPaused(true)}
          onMouseLeave={() => setIsPaused(false)}
          onFocus={() => setIsPaused(true)}
          onBlur={() => setIsPaused(false)}
        >
          {/* Layered paper sheet behind main card */}
          <div
            aria-hidden="true"
            className="absolute inset-0 translate-x-2.5 translate-y-2.5 rotate-1 rounded-2xl border border-stone-200 bg-[#EFEAE0]"
          />

          <div
            role="img"
            aria-label="Interactive illustration of a personalized Auvyrix email briefing preview"
            className="animate-hero-float relative overflow-hidden rounded-2xl border border-stone-200 bg-[#FAF8F5] p-4 shadow-lg shadow-slate-900/5"
          >
            <div className="relative overflow-hidden rounded-xl border border-stone-200 bg-white shadow-xs">
              {/* Animated edition timer bar */}
              {!isPaused && (
                <div
                  key={`progress-${activeEdition.id}`}
                  aria-hidden="true"
                  className="animate-edition-progress absolute inset-x-0 top-0 z-10 h-0.5 bg-amber-400"
                />
              )}

              {/* Pine-Charcoal Masthead anchoring the preview */}
              <div className="flex flex-wrap items-center justify-between gap-2 bg-[#132238] px-5 py-4 text-white">
                <div>
                  <p className="text-[11px] font-semibold uppercase tracking-widest text-amber-300">
                    {isLiveNews ? 'Live News Feed' : 'Sample Edition Preview'}
                  </p>
                  <p className="mt-0.5 font-serif text-lg font-bold text-white">
                    {activeEdition.title}
                  </p>
                </div>
                <span className="rounded-full border border-blue-800 bg-blue-950/80 px-2.5 py-1 text-[11px] font-semibold text-blue-200">
                  {activeEdition.cadence}
                </span>
              </div>

              <div className="p-5">
                {/* Edition selector pills */}
                <div
                  role="tablist"
                  aria-label="Preview newsletter editions"
                  className="flex flex-wrap gap-1.5"
                >
                  {editions.map((edition, idx) => {
                    const selected = idx === activeIndex;
                    return (
                      <button
                        key={edition.id}
                        type="button"
                        role="tab"
                        aria-selected={selected}
                        onClick={() => setActiveIndex(idx)}
                        className={`inline-flex min-h-[44px] items-center rounded-full px-3.5 py-2 text-[11px] font-semibold transition-colors sm:min-h-0 sm:px-3 sm:py-1 ${
                          selected
                            ? 'bg-blue-700 text-white shadow-2xs'
                            : 'bg-stone-100 text-slate-600 hover:bg-stone-200 hover:text-slate-900'
                        }`}
                      >
                        {edition.tabLabel}
                      </button>
                    );
                  })}
                </div>

                <div
                  key={activeEdition.id}
                  className="animate-edition-swap mt-4 space-y-3.5"
                >
                  {activeEdition.stories.map((story) => (
                    <div
                      key={story.headline}
                      className="rounded-lg border border-stone-200/80 bg-[#FAF8F5] p-3.5 transition-colors hover:border-blue-200 hover:bg-blue-50/35"
                    >
                      <div className="flex items-center justify-between gap-2 text-[11px] font-semibold uppercase tracking-wider text-blue-700">
                        <span>{story.category}</span>
                        <span className="truncate text-slate-400">{story.readTime}</span>
                      </div>
                      {story.url ? (
                        <a
                          href={story.url}
                          target="_blank"
                          rel="noopener noreferrer"
                          className="mt-1.5 inline-flex items-start gap-1 font-serif text-sm font-semibold text-slate-900 no-underline transition-colors hover:text-blue-700"
                        >
                          <span>{story.headline}</span>
                          <ExternalLink className="mt-0.5 h-3 w-3 shrink-0" aria-hidden="true" />
                        </a>
                      ) : (
                        <p className="mt-1.5 font-serif text-sm font-semibold text-slate-900">
                          {story.headline}
                        </p>
                      )}
                      <p className="mt-1 line-clamp-2 text-xs leading-relaxed text-slate-600">
                        {story.summary}
                      </p>
                    </div>
                  ))}

                  <div className="flex items-center justify-between border-t border-stone-100 pt-3 text-xs text-slate-500">
                    <span>Tailored to your selected topics</span>
                    <span className="font-semibold text-blue-700">
                      Original source links &rarr;
                    </span>
                  </div>
                </div>
              </div>
            </div>
          </div>
        </div>
      </div>
    </section>
  );
}
