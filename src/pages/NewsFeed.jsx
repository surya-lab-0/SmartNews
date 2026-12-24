import { useEffect, useState } from 'react';
import { ExternalLink, Newspaper, Search } from 'lucide-react';
import { useSearchParams } from 'react-router-dom';
import ErrorMessage from '../components/ErrorMessage';
import LoadingIndicator from '../components/LoadingIndicator';
import PageHeader from '../components/PageHeader';
import { getNewsCategories, listNews } from '../services/newsService';

const VALID_PERIODS = new Set(['day', 'week', 'month']);

export default function NewsFeed() {
  const [searchParams, setSearchParams] = useSearchParams();
  const [articles, setArticles] = useState([]);
  const [categories, setCategories] = useState([]);

  const selectedCategory = searchParams.get('category') || '';
  const rawPeriod = searchParams.get('period') || '';
  const selectedPeriod = VALID_PERIODS.has(rawPeriod) ? rawPeriod : '';
  const urlSearch = searchParams.get('search') || '';
  const parsedPage = Number.parseInt(searchParams.get('page') || '1', 10);
  const page = Number.isFinite(parsedPage) && parsedPage >= 1 ? parsedPage : 1;

  const [searchQuery, setSearchQuery] = useState(urlSearch);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  const pageSize = 9;

  useEffect(() => {
    setSearchQuery(urlSearch);
  }, [urlSearch]);

  const updateUrlParams = (updates, { resetPage = true, replace = false } = {}) => {
    const next = new URLSearchParams(searchParams);
    if ('category' in updates) {
      if (updates.category) next.set('category', updates.category);
      else next.delete('category');
    }
    if ('period' in updates) {
      if (updates.period) next.set('period', updates.period);
      else next.delete('period');
    }
    if ('search' in updates) {
      if (updates.search) next.set('search', updates.search);
      else next.delete('search');
    }

    const targetPage = resetPage
      ? 1
      : Math.max(1, updates.page ?? page);
    if (targetPage > 1) {
      next.set('page', String(targetPage));
    } else {
      next.delete('page');
    }
    setSearchParams(next, { replace });
  };

  useEffect(() => {
    getNewsCategories()
      .then((data) => setCategories(data || []))
      .catch(() => {});
  }, []);

  useEffect(() => {
    const trimmed = searchQuery.trim();
    if (trimmed === urlSearch) return undefined;
    const timer = setTimeout(() => {
      updateUrlParams({ search: trimmed }, { resetPage: true });
    }, 250);
    return () => clearTimeout(timer);
  }, [searchQuery, urlSearch]);

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    setError('');

    const params = { page, page_size: pageSize };
    if (selectedCategory) params.category = selectedCategory;
    if (selectedPeriod) params.period = selectedPeriod;
    if (urlSearch) params.search = urlSearch;

    listNews(params)
      .then((res) => {
        if (cancelled) return;
        setArticles(res?.items || []);
        setTotal(res?.total || 0);
      })
      .catch((err) => {
        if (cancelled) return;
        setError(err?.message || 'Unable to load news articles right now.');
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });

    return () => {
      cancelled = true;
    };
  }, [selectedCategory, selectedPeriod, urlSearch, page]);

  const totalPages = Math.max(1, Math.ceil(total / pageSize));

  return (
    <div>
      <PageHeader
        eyebrow="Editorial Feed"
        title="Latest Collected Stories"
        description="Browse recently collected headlines organized across Auvyrix topics."
      />

      <div className="mx-auto max-w-6xl px-4 py-10 sm:px-6 lg:px-8">
        {/* Filters */}
        <div className="flex flex-col gap-4 rounded-xl border border-stone-200 bg-white p-4 shadow-xs sm:flex-row sm:items-center sm:justify-between">
          <div className="relative flex-1">
            <Search
              className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400"
              aria-hidden="true"
            />
            <input
              type="search"
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              placeholder="Search headlines..."
              aria-label="Search headlines"
              className="w-full rounded-lg border border-stone-300 bg-white py-2 pl-9 pr-3 text-sm text-slate-900 placeholder:text-slate-400 focus:border-blue-700 focus:ring-2 focus:ring-blue-100 focus:outline-none"
            />
          </div>

          <select
            value={selectedPeriod}
            onChange={(e) => {
              updateUrlParams({ period: e.target.value }, { resetPage: true });
            }}
            aria-label="Filter by timeframe"
            className="rounded-lg border border-stone-300 bg-white px-3.5 py-2 text-sm text-slate-900 focus:border-blue-700 focus:ring-2 focus:ring-blue-100 focus:outline-none"
          >
            <option value="">All Time</option>
            <option value="day">Today&apos;s Highlights</option>
            <option value="week">This Week&apos;s Highlights</option>
            <option value="month">This Month&apos;s Highlights</option>
          </select>

          <select
            value={selectedCategory}
            onChange={(e) => {
              updateUrlParams({ category: e.target.value }, { resetPage: true });
            }}
            aria-label="Filter by category"
            className="rounded-lg border border-stone-300 bg-white px-3.5 py-2 text-sm text-slate-900 focus:border-blue-700 focus:ring-2 focus:ring-blue-100 focus:outline-none"
          >
            <option value="">All Categories</option>
            {categories.map((cat) => (
              <option key={cat.id} value={cat.category_name}>
                {cat.category_name} ({cat.article_count})
              </option>
            ))}
          </select>
        </div>

        <div className="mt-8">
          {loading ? (
            <div className="rounded-2xl border border-stone-200 bg-white p-12 shadow-xs">
              <LoadingIndicator label="Loading collected articles..." />
            </div>
          ) : error ? (
            <ErrorMessage title="Unable to Load Articles" message={error} />
          ) : articles.length === 0 ? (
            <div className="rounded-2xl border border-stone-200 bg-white p-10 text-center shadow-xs">
              <Newspaper
                className="mx-auto h-8 w-8 text-slate-400"
                aria-hidden="true"
              />
              <h2 className="mt-3 font-serif text-xl font-semibold text-slate-900">
                No articles match your current filter
              </h2>
              <p className="mt-1.5 text-sm text-slate-600">
                Try clearing your search or category filter, or check back soon
                for new editions.
              </p>
            </div>
          ) : (
            <>
              <div className="grid grid-cols-1 gap-5 md:grid-cols-2 lg:grid-cols-3">
                {articles.map((article) => (
                  <article
                    key={article.id}
                    className="editorial-card group relative flex h-full flex-col justify-between overflow-hidden rounded-xl border border-stone-200 bg-white p-6 shadow-xs hover:border-blue-200"
                  >
                    <span
                      aria-hidden="true"
                      className="absolute inset-x-0 top-0 h-[3px] origin-left scale-x-0 bg-blue-700 transition-transform duration-500 ease-[cubic-bezier(0.22,1,0.36,1)] group-hover:scale-x-100"
                    />
                    <div>
                      <div className="flex flex-wrap gap-1.5">
                        {article.categories.map((catName) => (
                          <span
                            key={catName}
                            className="rounded-full border border-blue-200 bg-blue-50 px-2.5 py-0.5 text-[11px] font-semibold text-blue-800"
                          >
                            {catName}
                          </span>
                        ))}
                      </div>
                      <h2 className="mt-3 font-serif text-lg font-semibold leading-snug text-slate-900">
                        <a
                          href={article.url}
                          target="_blank"
                          rel="noopener noreferrer"
                          className="no-underline transition-colors hover:text-blue-700"
                        >
                          {article.title}
                        </a>
                      </h2>
                      <p className="mt-2 line-clamp-3 text-sm leading-relaxed text-slate-600">
                        {article.summary || 'Open the original publisher link for full coverage.'}
                      </p>
                    </div>

                    <div className="mt-5 flex items-center justify-between gap-3 border-t border-stone-100 pt-3 text-xs text-slate-500">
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
                        className="-mr-2 inline-flex min-h-[44px] shrink-0 items-center gap-1 px-2 font-semibold text-blue-700 no-underline transition-colors hover:text-blue-900 sm:mr-0 sm:min-h-0 sm:px-0"
                      >
                        <span>Read source</span>
                        <ExternalLink className="h-3.5 w-3.5" aria-hidden="true" />
                      </a>
                    </div>
                  </article>
                ))}
              </div>

              {totalPages > 1 && (
                <div className="mt-8 flex items-center justify-between border-t border-stone-200 pt-5 text-sm">
                  <span className="text-slate-600">
                    Page {page} of {totalPages} ({total} articles)
                  </span>
                  <div className="flex gap-2">
                    <button
                      type="button"
                      disabled={page <= 1}
                      onClick={() =>
                        updateUrlParams({ page: Math.max(1, page - 1) }, { resetPage: false })
                      }
                      className="min-h-[44px] rounded-lg border border-stone-300 bg-white px-4 py-2 font-medium text-slate-700 hover:bg-stone-50 disabled:opacity-50 sm:min-h-0 sm:px-3.5 sm:py-1.5"
                    >
                      Previous
                    </button>
                    <button
                      type="button"
                      disabled={page >= totalPages}
                      onClick={() =>
                        updateUrlParams(
                          { page: Math.min(totalPages, page + 1) },
                          { resetPage: false }
                        )
                      }
                      className="min-h-[44px] rounded-lg border border-stone-300 bg-white px-4 py-2 font-medium text-slate-700 hover:bg-stone-50 disabled:opacity-50 sm:min-h-0 sm:px-3.5 sm:py-1.5"
                    >
                      Next
                    </button>
                  </div>
                </div>
              )}
            </>
          )}
        </div>
      </div>
    </div>
  );
}
