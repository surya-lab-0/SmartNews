import { useCallback, useEffect, useState } from 'react';
import {
  Activity,
  CheckCircle2,
  Database,
  ExternalLink,
  FlaskConical,
  Mail,
  Newspaper,
  Send,
  Server,
  ShieldAlert,
  Trash2,
  Users,
} from 'lucide-react';
import { Link } from 'react-router-dom';
import ErrorMessage from '../components/ErrorMessage';
import LoadingIndicator from '../components/LoadingIndicator';
import PageHeader from '../components/PageHeader';
import SuccessNotification from '../components/SuccessNotification';
import { useAuth } from '../context/AuthContext';
import {
  clearDatabaseScope,
  deleteDatabaseRow,
  dispatchNewslettersToSubscribers,
  getAdminEmailLogs,
  getAdminNewsletterLogs,
  getAdminStatistics,
  getAdminSubscribers,
  getCollectionLogs,
  getDatabaseOverview,
  getDatabaseTableRows,
  getFeedCollectionLogs,
  getInspectableArticles,
  getNewsletterRecipientPreview,
  getSelectionLogs,
  reauthenticateAdmin,
  verifyFullPipeline,
} from '../services/adminService';
import { resendVerification } from '../services/subscriptionService';

function formatTimestamp(isoString) {
  if (!isoString) return 'Never';
  try {
    return new Date(isoString).toLocaleString();
  } catch {
    return isoString;
  }
}

export default function AdminDashboard() {
  const { isAuthenticated, isAdmin, loading: authLoading } = useAuth();

  const [stats, setStats] = useState(null);
  const [collectionLogs, setCollectionLogs] = useState([]);
  const [feedLogs, setFeedLogs] = useState([]);
  const [selectionLogs, setSelectionLogs] = useState([]);
  const [inspectedArticles, setInspectedArticles] = useState([]);
  const [newsletterLogs, setNewsletterLogs] = useState([]);
  const [emailLogs, setEmailLogs] = useState([]);
  const [subscribers, setSubscribers] = useState([]);
  const [dbOverview, setDbOverview] = useState(null);
  const [selectedTable, setSelectedTable] = useState('articles');
  const [tableData, setTableData] = useState(null);
  const [rawJsonMode, setRawJsonMode] = useState(false);
  const [pendingClearScope, setPendingClearScope] = useState('');
  const [clearConfirmationPhrase, setClearConfirmationPhrase] = useState('');
  const [clearAdminPassword, setClearAdminPassword] = useState('');
  const [clearingDb, setClearingDb] = useState(false);

  const [dispatchFrequency, setDispatchFrequency] = useState('daily');
  const [dispatchPreview, setDispatchPreview] = useState(null);
  const [showDispatchConfirm, setShowDispatchConfirm] = useState(false);
  const [dispatchAdminPassword, setDispatchAdminPassword] = useState('');
  const [dispatchingNewsletters, setDispatchingNewsletters] = useState(false);

  const [rowReauthExpiresAt, setRowReauthExpiresAt] = useState(null);
  const [pendingRowDelete, setPendingRowDelete] = useState(null);
  const [rowDeletePassword, setRowDeletePassword] = useState('');
  const [activeTab, setActiveTab] = useState('collection');

  const [loadingData, setLoadingData] = useState(false);
  const [loadingTable, setLoadingTable] = useState(false);
  const [verifyingPipeline, setVerifyingPipeline] = useState(false);
  const [verificationReport, setVerificationReport] = useState(null);
  const [statusMessage, setStatusMessage] = useState('');
  const [errorMessage, setErrorMessage] = useState('');

  const loadTableRows = useCallback(async (tableName) => {
    setLoadingTable(true);
    try {
      const res = await getDatabaseTableRows(tableName, 30, 0);
      setTableData(res);
    } catch (err) {
      setErrorMessage(err?.message || `Unable to load table ${tableName}.`);
    } finally {
      setLoadingTable(false);
    }
  }, []);

  const loadDashboardData = useCallback(async () => {
    setLoadingData(true);
    setErrorMessage('');
    try {
      const [
        statsRes,
        colLogsRes,
        nlLogsRes,
        emailLogsRes,
        subsRes,
        dbRes,
        feedLogsRes,
        selLogsRes,
        inspectRes,
      ] = await Promise.all([
        getAdminStatistics(),
        getCollectionLogs(15),
        getAdminNewsletterLogs(20),
        getAdminEmailLogs(20),
        getAdminSubscribers(50),
        getDatabaseOverview(),
        getFeedCollectionLogs(30),
        getSelectionLogs(40),
        getInspectableArticles(25),
      ]);
      setStats(statsRes);
      setCollectionLogs(colLogsRes || []);
      setNewsletterLogs(nlLogsRes || []);
      setEmailLogs(emailLogsRes || []);
      setSubscribers(subsRes || []);
      setDbOverview(dbRes);
      setFeedLogs(feedLogsRes || []);
      setSelectionLogs(selLogsRes || []);
      setInspectedArticles(inspectRes || []);
    } catch (err) {
      setErrorMessage(
        err?.message || 'Unable to load administrator dashboard data.'
      );
    } finally {
      setLoadingData(false);
    }
  }, []);

  useEffect(() => {
    if (!authLoading && isAuthenticated && isAdmin) {
      loadDashboardData();
    }
  }, [authLoading, isAuthenticated, isAdmin, loadDashboardData]);

  useEffect(() => {
    if (activeTab === 'database' && isAuthenticated && isAdmin) {
      loadTableRows(selectedTable);
    }
  }, [activeTab, selectedTable, isAuthenticated, isAdmin, loadTableRows]);

  useEffect(() => {
    if (!authLoading && isAuthenticated && isAdmin) {
      getNewsletterRecipientPreview(dispatchFrequency)
        .then((res) => setDispatchPreview(res))
        .catch(() => setDispatchPreview(null));
    }
  }, [dispatchFrequency, authLoading, isAuthenticated, isAdmin]);

  const handleVerifyPipeline = async () => {
    if (verifyingPipeline) return;
    setVerifyingPipeline(true);
    setStatusMessage('');
    setErrorMessage('');
    try {
      const report = await verifyFullPipeline({ frequency: 'daily' });
      setVerificationReport(report);
      if (report.newsletter?.smtp_status === 'smtp_accepted') {
        setStatusMessage(
          `All checks passed: collected ${report.collector.articles_found} articles (${report.collector.articles_inserted} new) and mailed ${report.newsletter.articles_included} articles to admin (${report.newsletter.recipient_email}).`
        );
      } else {
        setStatusMessage(
          `Collectors & backend verified (${report.collector.articles_found} articles found), but newsletter email status was: ${report.newsletter?.smtp_status}.`
        );
      }
      await loadDashboardData();
    } catch (err) {
      setErrorMessage(err?.message || 'Pipeline verification failed.');
    } finally {
      setVerifyingPipeline(false);
    }
  };

  const handleDeleteRow = async (tableName, rowId) => {
    setStatusMessage('');
    setErrorMessage('');
    const reauthValid =
      rowReauthExpiresAt && new Date(rowReauthExpiresAt).getTime() > Date.now();
    if (!reauthValid) {
      setPendingRowDelete({ tableName, rowId });
      setRowDeletePassword('');
      return;
    }
    try {
      const res = await deleteDatabaseRow(tableName, rowId);
      setStatusMessage(res?.message || `Deleted row #${rowId}.`);
      await Promise.all([loadDashboardData(), loadTableRows(tableName)]);
    } catch (err) {
      if (err?.status === 403) {
        setRowReauthExpiresAt(null);
        setPendingRowDelete({ tableName, rowId });
      } else {
        setErrorMessage(err?.message || 'Unable to delete database row.');
      }
    }
  };

  const handleConfirmRowDeleteWithPassword = async (event) => {
    event.preventDefault();
    if (!pendingRowDelete || !rowDeletePassword) return;
    setStatusMessage('');
    setErrorMessage('');
    try {
      const reauthRes = await reauthenticateAdmin(rowDeletePassword);
      setRowReauthExpiresAt(reauthRes?.expires_at || null);
      const res = await deleteDatabaseRow(
        pendingRowDelete.tableName,
        pendingRowDelete.rowId,
        rowDeletePassword
      );
      setStatusMessage(res?.message || `Deleted row #${pendingRowDelete.rowId}.`);
      const targetTable = pendingRowDelete.tableName;
      setPendingRowDelete(null);
      setRowDeletePassword('');
      await Promise.all([loadDashboardData(), loadTableRows(targetTable)]);
    } catch (err) {
      setErrorMessage(err?.message || 'Administrator password verification failed.');
    }
  };

  const handleConfirmClearDb = async (event) => {
    event.preventDefault();
    if (!pendingClearScope || clearingDb) return;
    setClearingDb(true);
    setStatusMessage('');
    setErrorMessage('');
    try {
      const res = await clearDatabaseScope({
        scope: pendingClearScope,
        confirmationPhrase: clearConfirmationPhrase,
        adminPassword: clearAdminPassword,
      });
      setStatusMessage(res?.message || 'Database cleared.');
      setPendingClearScope('');
      setClearConfirmationPhrase('');
      setClearAdminPassword('');
      await Promise.all([loadDashboardData(), loadTableRows(selectedTable)]);
    } catch (err) {
      setErrorMessage(err?.message || 'Unable to clear database.');
    } finally {
      setClearingDb(false);
    }
  };

  const handleDispatchSubscribers = async (event) => {
    event.preventDefault();
    if (dispatchingNewsletters) return;
    if (!dispatchAdminPassword) {
      setErrorMessage('Please enter your administrator password to confirm dispatch.');
      return;
    }
    setDispatchingNewsletters(true);
    setStatusMessage('');
    setErrorMessage('');
    try {
      const res = await dispatchNewslettersToSubscribers({
        frequency: dispatchFrequency,
        adminPassword: dispatchAdminPassword,
      });
      setStatusMessage(res?.message || 'Subscriber newsletters processed.');
      setShowDispatchConfirm(false);
      setDispatchAdminPassword('');
      await loadDashboardData();
    } catch (err) {
      setErrorMessage(err?.message || 'Unable to send subscriber newsletters.');
    } finally {
      setDispatchingNewsletters(false);
    }
  };

  const handleResendSubscriberVerification = async (email) => {
    setStatusMessage('');
    setErrorMessage('');
    try {
      const res = await resendVerification(email);
      setStatusMessage(
        res?.message || `Verification link requested for ${email}.`
      );
    } catch (err) {
      setErrorMessage(err?.message || `Unable to resend verification to ${email}.`);
    }
  };

  if (authLoading) {
    return (
      <div className="mx-auto max-w-4xl px-4 py-16">
        <LoadingIndicator label="Verifying administrator session..." />
      </div>
    );
  }

  if (!isAuthenticated || !isAdmin) {
    return (
      <div>
        <PageHeader
          eyebrow="Restricted Area"
          title="Administrator Access Required"
          description="Only authenticated Auvyrix administrators may access collection controls and system metrics."
        />
        <div className="mx-auto max-w-lg px-4 py-12">
          <div className="rounded-2xl border border-stone-200 bg-white p-8 text-center shadow-xs">
            <ShieldAlert
              className="mx-auto h-10 w-10 text-amber-700"
              aria-hidden="true"
            />
            <h2 className="mt-4 font-serif text-2xl font-semibold text-slate-900">
              Access Denied
            </h2>
            <p className="mt-2 text-sm text-slate-600">
              Please sign in with an administrator account created through the
              backend CLI.
            </p>
            <div className="mt-6 flex justify-center gap-3">
              <Link
                to="/sign-in"
                className="rounded-lg bg-blue-700 px-5 py-2.5 text-sm font-semibold text-white hover:bg-blue-800"
              >
                Sign In
              </Link>
              <Link
                to="/"
                className="rounded-lg border border-stone-300 bg-white px-5 py-2.5 text-sm font-semibold text-slate-700 hover:bg-stone-50"
              >
                Return Home
              </Link>
            </div>
          </div>
        </div>
      </div>
    );
  }

  return (
    <div>
      <PageHeader
        eyebrow="Operations Console"
        title="Auvyrix Admin Dashboard"
        description="Monitor RSS collection runs, subscriber counts, category distribution, and newsletter delivery logs."
      >
        <div className="flex flex-wrap items-center gap-3">
          <button
            type="button"
            onClick={handleVerifyPipeline}
            disabled={verifyingPipeline || loadingData}
            className="inline-flex items-center gap-2 rounded-lg bg-blue-700 px-5 py-2.5 text-sm font-semibold text-white shadow-xs transition-colors hover:bg-blue-800 disabled:bg-blue-400"
          >
            {verifyingPipeline ? (
              <LoadingIndicator
                inline
                size="sm"
                label="Running Collectors, Backend Check & Mailing Admin..."
              />
            ) : (
              <>
                <FlaskConical className="h-4 w-4" aria-hidden="true" />
                <span>Run All &amp; Email Admin</span>
              </>
            )}
          </button>
        </div>
      </PageHeader>

      <div className="mx-auto max-w-6xl space-y-8 px-4 py-10 sm:px-6 lg:px-8">
        {statusMessage && (
          <SuccessNotification
            title="Operation Completed"
            message={statusMessage}
            onDismiss={() => setStatusMessage('')}
          />
        )}
        {errorMessage && (
          <ErrorMessage title="Dashboard Error" message={errorMessage} />
        )}

        {verificationReport && (
          <section
            aria-labelledby="verification-report-heading"
            className="space-y-6 rounded-2xl border border-blue-200 bg-white p-6 shadow-xs"
          >
            <div className="flex flex-wrap items-center justify-between gap-3 border-b border-stone-200 pb-4">
              <div>
                <p className="text-xs font-semibold uppercase tracking-widest text-blue-700">
                  End-to-End Verification Report
                </p>
                <h2
                  id="verification-report-heading"
                  className="mt-1 font-serif text-xl font-semibold text-slate-900"
                >
                  Backend, Collectors &amp; Newsletter Email Links
                </h2>
              </div>
              <button
                type="button"
                onClick={() => setVerificationReport(null)}
                className="rounded-lg border border-stone-300 px-3 py-1.5 text-xs font-semibold text-slate-700 hover:bg-stone-50"
              >
                Dismiss Report
              </button>
            </div>

            <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
              <div className="rounded-xl border border-stone-200 bg-stone-50/70 p-4 text-sm">
                <p className="text-xs font-semibold uppercase tracking-wider text-slate-500">
                  Backend &amp; SQLite
                </p>
                <p className="mt-1.5 font-semibold text-emerald-800">
                  API: {verificationReport.backend_status} &middot; DB:{' '}
                  {verificationReport.database_status} ({verificationReport.database_dialect})
                </p>
              </div>

              <div className="rounded-xl border border-stone-200 bg-stone-50/70 p-4 text-sm">
                <p className="text-xs font-semibold uppercase tracking-wider text-slate-500">
                  RSS &amp; Scraper Collectors
                </p>
                <p className="mt-1.5 font-semibold text-slate-900">
                  Status: {verificationReport.collector.status}
                </p>
                <p className="mt-1 text-xs text-slate-600">
                  Feeds: {verificationReport.collector.feeds_succeeded}/
                  {verificationReport.collector.feeds_checked} succeeded &middot; Found{' '}
                  {verificationReport.collector.articles_found} &middot; Inserted{' '}
                  {verificationReport.collector.articles_inserted}
                </p>
              </div>

              <div className="rounded-xl border border-stone-200 bg-stone-50/70 p-4 text-sm">
                <p className="text-xs font-semibold uppercase tracking-wider text-slate-500">
                  Newsletter SMTP Dispatch
                </p>
                <p className="mt-1.5 font-semibold text-slate-900">
                  Status: {verificationReport.newsletter.smtp_status}
                </p>
                <p className="mt-1 text-xs text-slate-600">
                  To: {verificationReport.newsletter.recipient_email} &middot;{' '}
                  {verificationReport.newsletter.articles_included} articles mailed
                </p>
              </div>
            </div>

            {verificationReport.collector.unavailable_feeds?.length > 0 && (
              <div className="rounded-xl border border-amber-200 bg-amber-50 p-4 text-xs text-amber-950">
                <p className="font-semibold">
                  Unavailable RSS feeds during this run (
                  {verificationReport.collector.unavailable_feeds.length}):
                </p>
                <ul className="mt-1.5 list-disc space-y-1 pl-4">
                  {verificationReport.collector.unavailable_feeds.map((feed) => (
                    <li key={feed.url}>
                      <strong>{feed.name}</strong> ({feed.category}): {feed.error}
                    </li>
                  ))}
                </ul>
              </div>
            )}

            {/* Mailed Newsletter Links Preview */}
            <div className="space-y-4 rounded-xl border border-stone-200 bg-stone-50/50 p-5">
              <div>
                <h3 className="font-serif text-lg font-semibold text-slate-900">
                  Mailed Newsletter Content &amp; Verified Links
                </h3>
                <p className="mt-1 text-xs text-slate-600">
                  Subject: <strong>{verificationReport.newsletter.subject}</strong>
                </p>
                <div className="mt-2 flex flex-wrap gap-4 text-xs">
                  <a
                    href={verificationReport.newsletter.preferences_url}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="inline-flex items-center gap-1 font-semibold text-blue-700 underline"
                  >
                    <span>Manage Preferences Link</span>
                    <ExternalLink className="h-3 w-3" aria-hidden="true" />
                  </a>
                  <a
                    href={verificationReport.newsletter.unsubscribe_url}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="inline-flex items-center gap-1 font-semibold text-blue-700 underline"
                  >
                    <span>Signed Unsubscribe Link</span>
                    <ExternalLink className="h-3 w-3" aria-hidden="true" />
                  </a>
                </div>
              </div>

              {verificationReport.newsletter.sections?.length > 0 ? (
                <div className="space-y-4">
                  {verificationReport.newsletter.sections.map((section) => (
                    <div
                      key={section.category_name}
                      className="rounded-lg border border-stone-200 bg-white p-4"
                    >
                      <p className="text-xs font-semibold uppercase tracking-wider text-blue-700">
                        {section.category_name}
                      </p>
                      <ul className="mt-2 space-y-2.5">
                        {section.articles.map((art) => (
                          <li key={art.id} className="text-sm">
                            <a
                              href={art.url}
                              target="_blank"
                              rel="noopener noreferrer"
                              className="inline-flex items-center gap-1.5 font-medium text-slate-900 no-underline hover:text-blue-700"
                            >
                              <span>{art.title}</span>
                              <ExternalLink
                                className="h-3.5 w-3.5 shrink-0 text-blue-700"
                                aria-hidden="true"
                              />
                            </a>
                            <p className="text-xs text-slate-500">
                              {art.source}
                              {art.published_label ? ` · ${art.published_label}` : ''} ·{' '}
                              <span className="break-all">{art.url}</span>
                            </p>
                          </li>
                        ))}
                      </ul>
                    </div>
                  ))}
                </div>
              ) : (
                <p className="text-xs text-slate-600">
                  {verificationReport.newsletter.error_message ||
                    'No articles were available to include in this preview.'}
                </p>
              )}
            </div>

            {/* Latest Collected Sample Articles */}
            {verificationReport.collector.sample_articles?.length > 0 && (
              <div>
                <h3 className="font-serif text-base font-semibold text-slate-900">
                  Recent Articles Stored in SQLite
                </h3>
                <ul className="mt-3 divide-y divide-stone-200 rounded-xl border border-stone-200 bg-white">
                  {verificationReport.collector.sample_articles.map((art) => (
                    <li
                      key={art.id}
                      className="flex flex-col justify-between gap-2 px-4 py-3 text-sm sm:flex-row sm:items-center"
                    >
                      <div className="min-w-0">
                        <a
                          href={art.url}
                          target="_blank"
                          rel="noopener noreferrer"
                          className="font-medium text-slate-900 no-underline hover:text-blue-700"
                        >
                          {art.title}
                        </a>
                        <p className="mt-0.5 text-xs text-slate-500">
                          {art.source} &middot; Categories:{' '}
                          {art.categories.join(', ') || 'General'} &middot; Extraction:{' '}
                          {art.extraction_status}
                        </p>
                      </div>
                      <a
                        href={art.url}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="inline-flex shrink-0 items-center gap-1 text-xs font-semibold text-blue-700 hover:text-blue-900"
                      >
                        <span>Open Link</span>
                        <ExternalLink className="h-3.5 w-3.5" aria-hidden="true" />
                      </a>
                    </li>
                  ))}
                </ul>
              </div>
            )}
          </section>
        )}

        {stats && (
          <>
            {/* Top KPI Cards */}
            <section
              aria-label="System Metrics"
              className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4"
            >
              <div className="rounded-xl border border-stone-200 bg-white p-5 shadow-xs">
                <div className="flex items-center justify-between text-slate-500">
                  <span className="text-xs font-semibold uppercase tracking-wider">
                    Subscribers
                  </span>
                  <Users className="h-4 w-4 text-blue-700" aria-hidden="true" />
                </div>
                <p className="mt-2 font-serif text-3xl font-bold text-slate-900">
                  {stats.total_subscribers}
                </p>
                <p className="mt-1 text-xs text-slate-600">
                  {stats.verified_subscribers} verified &middot;{' '}
                  {stats.active_subscribers} active
                </p>
              </div>

              <div className="rounded-xl border border-stone-200 bg-white p-5 shadow-xs">
                <div className="flex items-center justify-between text-slate-500">
                  <span className="text-xs font-semibold uppercase tracking-wider">
                    Collected Articles
                  </span>
                  <Newspaper className="h-4 w-4 text-blue-700" aria-hidden="true" />
                </div>
                <p className="mt-2 font-serif text-3xl font-bold text-slate-900">
                  {stats.total_articles}
                </p>
                <p className="mt-1 text-xs text-slate-600">
                  {stats.articles_collected_today} collected today
                </p>
              </div>

              <div className="rounded-xl border border-stone-200 bg-white p-5 shadow-xs">
                <div className="flex items-center justify-between text-slate-500">
                  <span className="text-xs font-semibold uppercase tracking-wider">
                    Last Collection
                  </span>
                  <Activity className="h-4 w-4 text-blue-700" aria-hidden="true" />
                </div>
                <p className="mt-2 text-lg font-bold capitalize text-slate-900">
                  {stats.last_collection_status || 'None yet'}
                </p>
                <p className="mt-1 text-xs text-slate-600">
                  {formatTimestamp(stats.last_collection_time)} &middot;{' '}
                  {stats.failed_collections} failed runs
                </p>
              </div>

              <div className="rounded-xl border border-stone-200 bg-white p-5 shadow-xs">
                <div className="flex items-center justify-between text-slate-500">
                  <span className="text-xs font-semibold uppercase tracking-wider">
                    Newsletters &amp; Email
                  </span>
                  <Mail className="h-4 w-4 text-blue-700" aria-hidden="true" />
                </div>
                <p className="mt-2 font-serif text-3xl font-bold text-slate-900">
                  {stats.total_newsletters_sent}
                </p>
                <p className="mt-1 text-xs text-slate-600">
                  {stats.failed_newsletters} failed newsletters &middot;{' '}
                  {stats.failed_emails} email errors
                </p>
              </div>
            </section>

            {/* SMTP Status Panel */}
            {stats.smtp && (
              <section
                aria-labelledby="smtp-status-heading"
                className="flex flex-col justify-between gap-4 rounded-2xl border border-stone-200 bg-white p-6 shadow-xs sm:flex-row sm:items-center"
              >
                <div className="space-y-1">
                  <div className="flex items-center gap-2">
                    <Server className="h-4 w-4 text-blue-700" aria-hidden="true" />
                    <h2
                      id="smtp-status-heading"
                      className="font-serif text-lg font-semibold text-slate-900"
                    >
                      SMTP Email Configuration
                    </h2>
                    <span
                      className={`inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-xs font-semibold ${
                        stats.smtp.configured
                          ? 'border border-emerald-200 bg-emerald-50 text-emerald-800'
                          : 'border border-amber-200 bg-amber-50 text-amber-900'
                      }`}
                    >
                      {stats.smtp.configured && (
                        <CheckCircle2 className="h-3 w-3" aria-hidden="true" />
                      )}
                      {stats.smtp.configured ? 'Configured' : 'Not Configured'}
                    </span>
                  </div>
                  <p className="text-xs text-slate-600">
                    Host: <strong>{stats.smtp.host}</strong> &middot; Port:{' '}
                    <strong>{stats.smtp.port}</strong> &middot; TLS:{' '}
                    <strong>{stats.smtp.use_tls ? 'On' : 'Off'}</strong> &middot;
                    From: <strong>{stats.smtp.from_email}</strong>
                  </p>
                </div>
                <span className="text-xs font-medium text-slate-500">
                  Test emails are sent exclusively to the signed-in admin account
                </span>
              </section>
            )}

            {/* Send Newsletters to Verified Subscribers */}
            <section
              aria-labelledby="dispatch-subscribers-heading"
              className="space-y-4 rounded-2xl border border-stone-200 bg-white p-6 shadow-xs"
            >
              <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-center">
                <div className="space-y-1">
                  <div className="flex items-center gap-2">
                    <Send className="h-4 w-4 text-blue-700" aria-hidden="true" />
                    <h2
                      id="dispatch-subscribers-heading"
                      className="font-serif text-lg font-semibold text-slate-900"
                    >
                      Send News to Subscribers
                    </h2>
                  </div>
                  <p className="text-xs text-slate-600">
                    Frequency: <strong className="capitalize">{dispatchFrequency}</strong> &middot;{' '}
                    Exact eligible recipients:{' '}
                    <strong>{dispatchPreview?.recipient_count ?? '—'}</strong> (of{' '}
                    {stats.active_subscribers} verified active total).
                  </p>
                </div>

                <div className="flex shrink-0 flex-wrap items-center gap-2.5">
                  <select
                    value={dispatchFrequency}
                    onChange={(e) => {
                      setDispatchFrequency(e.target.value);
                      setShowDispatchConfirm(false);
                    }}
                    disabled={dispatchingNewsletters}
                    aria-label="Subscriber newsletter frequency"
                    className="rounded-lg border border-stone-300 bg-white px-3 py-2 text-sm font-medium text-slate-900 focus:border-blue-700 focus:ring-2 focus:ring-blue-100 focus:outline-none"
                  >
                    <option value="daily">Daily Subscribers</option>
                    <option value="weekly">Weekly Subscribers</option>
                    <option value="monthly">Monthly Subscribers</option>
                  </select>

                  <button
                    type="button"
                    onClick={() => {
                      setShowDispatchConfirm((prev) => !prev);
                      setDispatchAdminPassword('');
                    }}
                    disabled={dispatchingNewsletters || !stats.smtp?.configured}
                    className="inline-flex items-center justify-center gap-2 rounded-lg bg-[#132238] px-4 py-2 text-sm font-semibold text-white shadow-xs transition-colors hover:bg-slate-800 disabled:cursor-not-allowed disabled:opacity-50"
                  >
                    <Send className="h-4 w-4" aria-hidden="true" />
                    <span>Send to Subscribers</span>
                  </button>
                </div>
              </div>

              {showDispatchConfirm && (
                <form
                  onSubmit={handleDispatchSubscribers}
                  className="flex flex-col justify-between gap-3 rounded-xl border border-amber-300 bg-amber-50 p-4 sm:flex-row sm:items-end"
                >
                  <div className="flex-1 space-y-2">
                    <p className="text-xs font-semibold text-amber-950">
                      Confirm sending the <span className="uppercase">{dispatchFrequency}</span>{' '}
                      edition to {dispatchPreview?.recipient_count ?? 0} verified subscriber(s). Sent
                      emails cannot be recalled.
                    </p>
                    <input
                      type="password"
                      value={dispatchAdminPassword}
                      onChange={(e) => setDispatchAdminPassword(e.target.value)}
                      placeholder="Re-enter administrator password"
                      required
                      disabled={dispatchingNewsletters}
                      className="w-full max-w-sm rounded-lg border border-amber-300 bg-white px-3 py-1.5 text-sm text-slate-900 focus:border-blue-700 focus:outline-none"
                    />
                  </div>
                  <div className="flex shrink-0 gap-2">
                    <button
                      type="button"
                      disabled={dispatchingNewsletters}
                      onClick={() => {
                        setShowDispatchConfirm(false);
                        setDispatchAdminPassword('');
                      }}
                      className="rounded-lg border border-stone-300 bg-white px-3 py-1.5 text-xs font-semibold text-slate-700 hover:bg-stone-50"
                    >
                      Cancel
                    </button>
                    <button
                      type="submit"
                      disabled={dispatchingNewsletters}
                      className="rounded-lg bg-[#132238] px-4 py-1.5 text-xs font-semibold text-white hover:bg-slate-800 disabled:opacity-60"
                    >
                      {dispatchingNewsletters ? 'Sending...' : 'Confirm & Send'}
                    </button>
                  </div>
                </form>
              )}
            </section>

            {/* Category Breakdown */}
            <section
              aria-labelledby="category-stats-heading"
              className="rounded-2xl border border-stone-200 bg-white p-6 shadow-xs"
            >
              <h2
                id="category-stats-heading"
                className="font-serif text-xl font-semibold text-slate-900"
              >
                Articles by Category
              </h2>
              <div className="mt-4 grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-5">
                {stats.category_counts.map((item) => (
                  <div
                    key={item.category_name}
                    className="rounded-lg border border-stone-200 bg-stone-50/70 p-3"
                  >
                    <p className="text-xs font-medium text-slate-600">
                      {item.category_name}
                    </p>
                    <p className="mt-1 text-lg font-bold text-slate-900">
                      {item.count}
                    </p>
                  </div>
                ))}
              </div>
            </section>

            {/* Intelligence, Extraction & Importance Analytics (Part E) */}
            <section
              aria-labelledby="intelligence-metrics-heading"
              className="rounded-2xl border border-stone-200 bg-white p-6 shadow-xs space-y-5"
            >
              <div className="flex flex-col justify-between gap-2 sm:flex-row sm:items-center">
                <div>
                  <h2
                    id="intelligence-metrics-heading"
                    className="font-serif text-xl font-semibold text-slate-900"
                  >
                    Extraction Quality &amp; Importance Analytics
                  </h2>
                  <p className="text-xs text-slate-600">
                    Global news importance and extraction telemetry (evaluated independently of subscriber counts).
                  </p>
                </div>
                <span className="inline-flex items-center rounded-full bg-blue-50 px-3 py-1 text-xs font-semibold text-blue-800">
                  {stats.total_rss_feeds ?? 0} Active RSS Feeds · Monitor every{' '}
                  {stats.news_collection_interval_minutes ?? 60}m
                </span>
              </div>

              {/* Continuous Collection & Window Telemetry */}
              <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-6">
                <div className="rounded-lg border border-stone-200 bg-stone-50/70 p-3">
                  <p className="text-xs font-medium text-slate-600">Last Success</p>
                  <p className="mt-1 text-xs font-semibold text-slate-900">
                    {formatTimestamp(stats.last_successful_collection_time)}
                  </p>
                </div>
                <div className="rounded-lg border border-stone-200 bg-stone-50/70 p-3">
                  <p className="text-xs font-medium text-slate-600">Next Scheduled</p>
                  <p className="mt-1 text-xs font-semibold text-blue-800">
                    {formatTimestamp(stats.next_scheduled_collection_time)}
                  </p>
                </div>
                <div className="rounded-lg border border-stone-200 bg-stone-50/70 p-3">
                  <p className="text-xs font-medium text-slate-600">24h / 7d / Month</p>
                  <p className="mt-1 text-sm font-bold text-slate-900">
                    {stats.articles_last_24h ?? 0} / {stats.articles_last_7d ?? 0} /{' '}
                    {stats.articles_current_month ?? 0}
                  </p>
                </div>
                <div className="rounded-lg border border-stone-200 bg-stone-50/70 p-3">
                  <p className="text-xs font-medium text-slate-600">Newly Discovered</p>
                  <p className="mt-1 text-lg font-bold text-slate-900">
                    {stats.newly_discovered_articles ?? 0}
                  </p>
                </div>
                <div className="rounded-lg border border-stone-200 bg-stone-50/70 p-3">
                  <p className="text-xs font-medium text-slate-600">Awaiting Retry</p>
                  <p className="mt-1 text-lg font-bold text-amber-700">
                    {stats.articles_awaiting_retry ?? 0}
                  </p>
                </div>
                <div className="rounded-lg border border-stone-200 bg-stone-50/70 p-3">
                  <p className="text-xs font-medium text-slate-600">Feed Runs OK / Fail</p>
                  <p className="mt-1 text-lg font-bold text-slate-900">
                    {stats.successful_feed_collections ?? 0} /{' '}
                    <span className="text-red-700">{stats.failed_feed_collections ?? 0}</span>
                  </p>
                </div>
              </div>

              <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-5">
                <div className="rounded-lg border border-stone-200 bg-stone-50/70 p-3">
                  <p className="text-xs font-medium text-slate-600">Full Extracted</p>
                  <p className="mt-1 text-lg font-bold text-emerald-700">
                    {stats.extracted_articles_count ?? 0}
                  </p>
                </div>
                <div className="rounded-lg border border-stone-200 bg-stone-50/70 p-3">
                  <p className="text-xs font-medium text-slate-600">Partial / Failed</p>
                  <p className="mt-1 text-lg font-bold text-slate-900">
                    {stats.partial_articles_count ?? 0} /{' '}
                    <span className="text-amber-700">{stats.failed_extractions_count ?? 0}</span>
                  </p>
                </div>
                <div className="rounded-lg border border-stone-200 bg-stone-50/70 p-3">
                  <p className="text-xs font-medium text-slate-600">Fallback Used</p>
                  <p className="mt-1 text-lg font-bold text-slate-900">
                    {stats.fallback_extraction_count ?? 0}
                  </p>
                </div>
                <div className="rounded-lg border border-stone-200 bg-stone-50/70 p-3">
                  <p className="text-xs font-medium text-slate-600">Duplicates Flagged</p>
                  <p className="mt-1 text-lg font-bold text-slate-900">
                    {stats.duplicates_detected_count ?? 0}
                  </p>
                </div>
                <div className="rounded-lg border border-stone-200 bg-stone-50/70 p-3">
                  <p className="text-xs font-medium text-slate-600">Emails Sent / Failed</p>
                  <p className="mt-1 text-lg font-bold text-slate-900">
                    {stats.successful_emails ?? 0} /{' '}
                    <span className="text-red-700">{stats.failed_emails ?? 0}</span>
                  </p>
                </div>
              </div>

              {/* Frequency Window Monitoring (Daily 24h / Weekly 7d / Monthly Calendar) */}
              {(stats.frequency_summaries || []).length > 0 && (
                <div className="space-y-2">
                  <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-500">
                    Newsletter Time-Window Status (Asia/Kolkata Delivery Periods)
                  </h3>
                  <div className="grid grid-cols-1 gap-3 lg:grid-cols-3">
                    {stats.frequency_summaries.map((item) => (
                      <div
                        key={item.frequency}
                        className="rounded-xl border border-stone-200 bg-stone-50/60 p-4 text-xs"
                      >
                        <div className="flex items-center justify-between">
                          <span className="font-serif text-sm font-bold capitalize text-slate-900">
                            {item.frequency} Edition
                          </span>
                          <span className="rounded bg-blue-50 px-2 py-0.5 font-semibold text-blue-800">
                            {item.last_status}
                          </span>
                        </div>
                        <p className="mt-1 text-[11px] text-slate-500">
                          Window: {formatTimestamp(item.period_start)} &rarr;{' '}
                          {formatTimestamp(item.period_end)}
                        </p>
                        <p className="mt-2 text-slate-700">
                          Eligible: <strong>{item.eligible_articles}</strong> &middot; Selected:{' '}
                          <strong>{item.articles_selected}</strong> &middot; Runs:{' '}
                          <strong>{item.subscribers_processed}</strong>
                        </p>
                        <p className="mt-1 text-[11px] text-slate-600">
                          Emails OK/Fail: <strong>{item.successful_emails}</strong> /{' '}
                          <strong>{item.failed_emails}</strong> &middot; Excluded (Dup/Old/Low):{' '}
                          {item.excluded_duplicates}/{item.excluded_old}/{item.excluded_low_importance}
                        </p>
                      </div>
                    ))}
                  </div>
                </div>
              )}

              {/* Importance Tier Distribution & Newsletter Selection Breakdown */}
              <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
                <div className="rounded-xl border border-stone-200 bg-stone-50/50 p-4">
                  <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-500">
                    Articles by Global Importance Level
                  </h3>
                  <div className="mt-3 grid grid-cols-4 gap-2">
                    {(stats.importance_level_counts || []).map((lvl) => (
                      <div
                        key={lvl.importance_level}
                        className="rounded-lg border border-stone-200 bg-white p-2.5 text-center"
                      >
                        <p className="text-[11px] font-bold text-slate-600">
                          {lvl.importance_level}
                        </p>
                        <p className="mt-1 text-base font-bold text-slate-900">
                          {lvl.count}
                        </p>
                      </div>
                    ))}
                  </div>
                </div>

                <div className="rounded-xl border border-stone-200 bg-stone-50/50 p-4">
                  <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-500">
                    Newsletter Selection Decisions ({stats.newsletter_articles_selected ?? 0} Selected ·{' '}
                    {stats.newsletter_articles_excluded ?? 0} Excluded)
                  </h3>
                  {(stats.exclusion_reasons || []).length > 0 ? (
                    <ul className="mt-2.5 space-y-1 text-xs text-slate-600">
                      {stats.exclusion_reasons.slice(0, 4).map((item) => (
                        <li key={item.reason} className="flex items-center justify-between gap-2">
                          <span className="truncate">{item.reason}</span>
                          <span className="shrink-0 font-semibold text-slate-900">{item.count}</span>
                        </li>
                      ))}
                    </ul>
                  ) : (
                    <p className="mt-2.5 text-xs text-slate-500">
                      No selection or exclusion events logged yet.
                    </p>
                  )}
                </div>
              </div>
            </section>
          </>
        )}

        {/* Log & Subscriber Tabs */}
        <section className="rounded-2xl border border-stone-200 bg-white shadow-xs">
          <div className="flex flex-wrap gap-2 border-b border-stone-200 px-6 pt-4">
            {[
              { id: 'collection', label: 'Collection Logs' },
              { id: 'inspector', label: 'Article Scores & Extraction' },
              { id: 'intelligence_logs', label: 'Feed & Selection Logs' },
              { id: 'newsletter', label: 'Newsletter Logs' },
              { id: 'email', label: 'Email Delivery Logs' },
              { id: 'subscribers', label: 'Subscribers' },
              { id: 'database', label: 'Raw Database' },
            ].map((tab) => (
              <button
                key={tab.id}
                type="button"
                onClick={() => setActiveTab(tab.id)}
                className={`border-b-2 px-3 pb-3 text-sm font-semibold transition-colors ${
                  activeTab === tab.id
                    ? 'border-blue-700 text-blue-800'
                    : 'border-transparent text-slate-600 hover:text-slate-900'
                }`}
              >
                {tab.label}
              </button>
            ))}
          </div>

          <div className="overflow-x-auto p-6">
            {activeTab === 'collection' && (
              <table className="min-w-full divide-y divide-stone-200 text-left text-sm">
                <thead>
                  <tr className="text-xs uppercase tracking-wider text-slate-500">
                    <th className="py-2 pr-4">Started</th>
                    <th className="py-2 pr-4">Status</th>
                    <th className="py-2 pr-4">Feeds</th>
                    <th className="py-2 pr-4">Found</th>
                    <th className="py-2 pr-4">Inserted</th>
                    <th className="py-2">Scrape Failures</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-stone-100">
                  {collectionLogs.length === 0 ? (
                    <tr>
                      <td colSpan={6} className="py-6 text-center text-slate-500">
                        No collection runs recorded yet.
                      </td>
                    </tr>
                  ) : (
                    collectionLogs.map((log) => (
                      <tr key={log.id}>
                        <td className="py-3 pr-4 text-slate-700">
                          {formatTimestamp(log.started_at)}
                        </td>
                        <td className="py-3 pr-4 font-semibold capitalize text-slate-900">
                          {log.collection_status}
                        </td>
                        <td className="py-3 pr-4 text-slate-600">
                          {log.feeds_checked}
                        </td>
                        <td className="py-3 pr-4 text-slate-600">
                          {log.articles_found}
                        </td>
                        <td className="py-3 pr-4 text-slate-600">
                          {log.articles_inserted}
                        </td>
                        <td className="py-3 text-slate-600">
                          {log.extraction_failures}
                        </td>
                      </tr>
                    ))
                  )}
                </tbody>
              </table>
            )}

            {activeTab === 'inspector' && (
              <div className="space-y-4">
                {inspectedArticles.length === 0 ? (
                  <p className="py-6 text-center text-sm text-slate-500">
                    No scored articles found yet. Run the collector to evaluate article extraction &amp; importance.
                  </p>
                ) : (
                  <table className="min-w-full divide-y divide-stone-200 text-left text-sm">
                    <thead>
                      <tr className="text-xs uppercase tracking-wider text-slate-500">
                        <th className="py-2 pr-4">Article</th>
                        <th className="py-2 pr-4">Extraction / Quality</th>
                        <th className="py-2 pr-4">Importance</th>
                        <th className="py-2 pr-4">Score Components</th>
                        <th className="py-2">Qualification</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-stone-100">
                      {inspectedArticles.map((art) => (
                        <tr key={art.id}>
                          <td className="max-w-xs py-3 pr-4">
                            <a
                              href={art.url}
                              target="_blank"
                              rel="noopener noreferrer"
                              className="font-medium text-slate-900 hover:text-blue-700"
                            >
                              {art.title}
                            </a>
                            <p className="mt-0.5 text-xs text-slate-500">
                              {art.source} · {art.categories.join(', ') || 'General'}
                            </p>
                            <p className="mt-0.5 text-[11px] text-slate-400">
                              Pub: {art.is_date_known ? formatTimestamp(art.published_at) : 'Unknown'} ·
                              Disc: {formatTimestamp(art.discovered_at)} ·
                              Ext: {formatTimestamp(art.extracted_at)}
                            </p>
                          </td>
                          <td className="py-3 pr-4 text-xs text-slate-700">
                            <span className="font-semibold">{art.extraction_method}</span>
                            <p className="text-slate-500">
                              Quality: {art.quality_score.toFixed(0)}/100 ({art.quality_status})
                            </p>
                            {art.extraction_error && (
                              <p className="text-red-600">{art.extraction_error}</p>
                            )}
                          </td>
                          <td className="py-3 pr-4 text-xs">
                            <span
                              className={`inline-block rounded-full px-2.5 py-0.5 font-bold ${
                                art.importance_level === 'CRITICAL'
                                  ? 'bg-red-50 text-red-700'
                                  : art.importance_level === 'HIGH'
                                  ? 'bg-blue-50 text-blue-700'
                                  : art.importance_level === 'MEDIUM'
                                  ? 'bg-amber-50 text-amber-800'
                                  : 'bg-stone-100 text-slate-600'
                              }`}
                            >
                              {art.importance_level} ({art.importance_score.toFixed(1)})
                            </span>
                            {art.is_duplicate && (
                              <p className="mt-1 text-[11px] text-amber-700">
                                Duplicate of #{art.duplicate_of_id} ({art.duplicate_reason})
                              </p>
                            )}
                          </td>
                          <td className="py-3 pr-4 text-[11px] text-slate-600">
                            Imp {art.impact_score.toFixed(0)} · Nov {art.novelty_score.toFixed(0)} ·
                            Cred {art.source_credibility_score.toFixed(0)} · Rel{' '}
                            {art.relevance_score.toFixed(0)} · Time {art.timeliness_score.toFixed(0)} ·
                            Cov {art.coverage_score.toFixed(0)} ({art.coverage_count} src)
                          </td>
                          <td className="py-3 text-xs text-slate-600">
                            <span
                              className={
                                art.is_qualified
                                  ? 'font-semibold text-emerald-700'
                                  : 'font-semibold text-slate-500'
                              }
                            >
                              {art.is_qualified ? 'Qualified' : 'Excluded'}
                            </span>
                            {art.qualification_reason && (
                              <p className="text-[11px] text-slate-500">
                                {art.qualification_reason}
                              </p>
                            )}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                )}
              </div>
            )}

            {activeTab === 'intelligence_logs' && (
              <div className="space-y-8">
                <div>
                  <h3 className="font-serif text-base font-semibold text-slate-900">
                    Recent RSS Feed Collection Logs
                  </h3>
                  <table className="mt-3 min-w-full divide-y divide-stone-200 text-left text-sm">
                    <thead>
                      <tr className="text-xs uppercase tracking-wider text-slate-500">
                        <th className="py-2 pr-4">Feed Name</th>
                        <th className="py-2 pr-4">Category</th>
                        <th className="py-2 pr-4">Status</th>
                        <th className="py-2 pr-4">Discovered</th>
                        <th className="py-2 pr-4">Retries</th>
                        <th className="py-2">Error / Timing</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-stone-100">
                      {feedLogs.length === 0 ? (
                        <tr>
                          <td colSpan={6} className="py-4 text-center text-slate-500">
                            No feed-level logs recorded yet.
                          </td>
                        </tr>
                      ) : (
                        feedLogs.map((item) => (
                          <tr key={item.id}>
                            <td className="py-2.5 pr-4 font-medium text-slate-900">
                              {item.feed_name}
                            </td>
                            <td className="py-2.5 pr-4 text-slate-600">{item.primary_category}</td>
                            <td className="py-2.5 pr-4 font-semibold text-slate-800">
                              {item.status}
                            </td>
                            <td className="py-2.5 pr-4 text-slate-700">
                              {item.articles_discovered}
                            </td>
                            <td className="py-2.5 pr-4 text-slate-700">{item.retry_count}</td>
                            <td className="py-2.5 text-xs text-slate-600">
                              {item.error_message || `${item.duration_ms} ms`}
                            </td>
                          </tr>
                        ))
                      )}
                    </tbody>
                  </table>
                </div>

                <div>
                  <h3 className="font-serif text-base font-semibold text-slate-900">
                    Recent Newsletter Selection &amp; Exclusion Decisions
                  </h3>
                  <table className="mt-3 min-w-full divide-y divide-stone-200 text-left text-sm">
                    <thead>
                      <tr className="text-xs uppercase tracking-wider text-slate-500">
                        <th className="py-2 pr-4">Decision</th>
                        <th className="py-2 pr-4">Article #</th>
                        <th className="py-2 pr-4">Subscriber #</th>
                        <th className="py-2 pr-4">Importance</th>
                        <th className="py-2">Reason</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-stone-100">
                      {selectionLogs.length === 0 ? (
                        <tr>
                          <td colSpan={5} className="py-4 text-center text-slate-500">
                            No selection decisions logged yet.
                          </td>
                        </tr>
                      ) : (
                        selectionLogs.map((sel) => (
                          <tr key={sel.id}>
                            <td className="py-2.5 pr-4 font-semibold capitalize text-slate-800">
                              {sel.decision}
                            </td>
                            <td className="py-2.5 pr-4 text-slate-700">
                              #{sel.article_id ?? '—'}
                            </td>
                            <td className="py-2.5 pr-4 text-slate-700">
                              #{sel.subscriber_id ?? '—'}
                            </td>
                            <td className="py-2.5 pr-4 text-slate-700">
                              {sel.importance_level} ({sel.importance_score.toFixed(1)})
                            </td>
                            <td className="py-2.5 text-xs text-slate-600">{sel.reason}</td>
                          </tr>
                        ))
                      )}
                    </tbody>
                  </table>
                </div>
              </div>
            )}

            {activeTab === 'newsletter' && (
              <table className="min-w-full divide-y divide-stone-200 text-left text-sm">
                <thead>
                  <tr className="text-xs uppercase tracking-wider text-slate-500">
                    <th className="py-2 pr-4">Sent At</th>
                    <th className="py-2 pr-4">Subscriber</th>
                    <th className="py-2 pr-4">Frequency &amp; Window</th>
                    <th className="py-2 pr-4">Status</th>
                    <th className="py-2">Notes / Error</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-stone-100">
                  {newsletterLogs.length === 0 ? (
                    <tr>
                      <td colSpan={5} className="py-6 text-center text-slate-500">
                        No newsletter runs recorded yet.
                      </td>
                    </tr>
                  ) : (
                    newsletterLogs.map((log) => (
                      <tr key={log.id}>
                        <td className="py-3 pr-4 text-slate-700">
                          {formatTimestamp(log.sent_at)}
                        </td>
                        <td className="py-3 pr-4 text-slate-700">
                          {log.subscriber_email}
                        </td>
                        <td className="py-3 pr-4 text-xs text-slate-700">
                          <span className="font-semibold capitalize">{log.frequency}</span>
                          {log.is_recovered_run && (
                            <span className="ml-1.5 rounded bg-amber-50 px-1.5 py-0.5 text-[10px] font-semibold text-amber-800">
                              Recovered
                            </span>
                          )}
                          <p className="text-[11px] text-slate-500">
                            {formatTimestamp(log.period_start)} &rarr; {formatTimestamp(log.period_end)}
                          </p>
                        </td>
                        <td className="py-3 pr-4 font-semibold text-slate-800">
                          {log.delivery_status}
                          <p className="text-[11px] font-normal text-slate-500">
                            Selected {log.articles_selected ?? 0} · Excluded {log.articles_excluded ?? 0}
                          </p>
                        </td>
                        <td className="py-3 text-xs text-slate-600">
                          {log.error_message || '—'}
                        </td>
                      </tr>
                    ))
                  )}
                </tbody>
              </table>
            )}

            {activeTab === 'email' && (
              <table className="min-w-full divide-y divide-stone-200 text-left text-sm">
                <thead>
                  <tr className="text-xs uppercase tracking-wider text-slate-500">
                    <th className="py-2 pr-4">Timestamp</th>
                    <th className="py-2 pr-4">Subscriber</th>
                    <th className="py-2 pr-4">Article</th>
                    <th className="py-2 pr-4">Status</th>
                    <th className="py-2">Error</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-stone-100">
                  {emailLogs.length === 0 ? (
                    <tr>
                      <td colSpan={5} className="py-6 text-center text-slate-500">
                        No email delivery logs recorded yet.
                      </td>
                    </tr>
                  ) : (
                    emailLogs.map((log) => (
                      <tr key={log.id}>
                        <td className="py-3 pr-4 text-slate-700">
                          {formatTimestamp(log.sent_at)}
                        </td>
                        <td className="py-3 pr-4 text-slate-700">
                          {log.subscriber_email}
                        </td>
                        <td className="py-3 pr-4 text-slate-900">
                          {log.article_title}
                        </td>
                        <td className="py-3 pr-4 font-semibold text-slate-800">
                          {log.delivery_status}
                        </td>
                        <td className="py-3 text-xs text-red-700">
                          {log.error_message || '—'}
                        </td>
                      </tr>
                    ))
                  )}
                </tbody>
              </table>
            )}

            {activeTab === 'subscribers' && (
              <table className="min-w-full divide-y divide-stone-200 text-left text-sm">
                <thead>
                  <tr className="text-xs uppercase tracking-wider text-slate-500">
                    <th className="py-2 pr-4">Name</th>
                    <th className="py-2 pr-4">Email</th>
                    <th className="py-2 pr-4">Verified</th>
                    <th className="py-2 pr-4">Active</th>
                    <th className="py-2 pr-4">Frequency</th>
                    <th className="py-2">Categories</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-stone-100">
                  {subscribers.length === 0 ? (
                    <tr>
                      <td colSpan={6} className="py-6 text-center text-slate-500">
                        No subscribers registered yet.
                      </td>
                    </tr>
                  ) : (
                    subscribers.map((sub) => (
                      <tr key={sub.id}>
                        <td className="py-3 pr-4 font-medium text-slate-900">
                          {sub.full_name}
                          {sub.is_admin && (
                            <span className="ml-2 rounded bg-slate-900 px-1.5 py-0.5 text-[10px] font-semibold text-white">
                              Admin
                            </span>
                          )}
                        </td>
                        <td className="py-3 pr-4 text-slate-700">{sub.email}</td>
                        <td className="py-3 pr-4">
                          {sub.is_verified ? (
                            <span className="font-medium text-emerald-700">Yes</span>
                          ) : (
                            <div className="flex flex-wrap items-center gap-2">
                              <span className="font-medium text-amber-800">
                                Unverified
                              </span>
                              <button
                                type="button"
                                onClick={() =>
                                  handleResendSubscriberVerification(sub.email)
                                }
                                className="rounded border border-blue-200 bg-blue-50 px-2 py-0.5 text-[11px] font-semibold text-blue-800 hover:bg-blue-100"
                              >
                                Resend Verification
                              </button>
                            </div>
                          )}
                        </td>
                        <td className="py-3 pr-4">
                          {sub.is_active ? 'Active' : 'Unsubscribed'}
                        </td>
                        <td className="py-3 pr-4 capitalize text-slate-700">
                          {sub.delivery_frequency}
                        </td>
                        <td className="py-3 text-xs text-slate-600">
                          {sub.categories.join(', ') || '—'}
                        </td>
                      </tr>
                    ))
                  )}
                </tbody>
              </table>
            )}

            {activeTab === 'database' && (
              <div className="space-y-6">
                {/* SQLite File Info & Clear Controls */}
                <div className="flex flex-col justify-between gap-4 rounded-xl border border-stone-200 bg-stone-50/70 p-4 lg:flex-row lg:items-center">
                  <div className="space-y-1">
                    <div className="flex items-center gap-2 text-sm font-semibold text-slate-900">
                      <Database className="h-4 w-4 text-blue-700" aria-hidden="true" />
                      <span>{dbOverview?.database_name || 'smartnews.db'}</span>
                      <span className="rounded bg-stone-200 px-2 py-0.5 text-xs font-medium text-slate-700">
                        {dbOverview
                          ? `${(dbOverview.size_bytes / 1024).toFixed(1)} KB`
                          : '—'}
                      </span>
                      <span className="rounded bg-blue-50 px-2 py-0.5 text-xs font-semibold uppercase text-blue-800">
                        {dbOverview?.journal_mode || 'WAL'}
                      </span>
                    </div>
                    <p className="break-all text-xs text-slate-500">
                      Path: {dbOverview?.database_path || 'backend/smartnews.db'}
                    </p>
                  </div>

                  <div className="flex flex-wrap gap-2">
                    <button
                      type="button"
                      onClick={() => setPendingClearScope('logs')}
                      className="inline-flex items-center gap-1.5 rounded-lg border border-stone-300 bg-white px-3 py-1.5 text-xs font-semibold text-slate-700 hover:bg-stone-50"
                    >
                      <Trash2 className="h-3.5 w-3.5" aria-hidden="true" />
                      <span>Clear Logs</span>
                    </button>
                    <button
                      type="button"
                      onClick={() => setPendingClearScope('articles')}
                      className="inline-flex items-center gap-1.5 rounded-lg border border-amber-300 bg-amber-50 px-3 py-1.5 text-xs font-semibold text-amber-900 hover:bg-amber-100"
                    >
                      <Trash2 className="h-3.5 w-3.5" aria-hidden="true" />
                      <span>Clear Articles &amp; Logs</span>
                    </button>
                    <button
                      type="button"
                      onClick={() => setPendingClearScope('subscribers')}
                      className="inline-flex items-center gap-1.5 rounded-lg border border-amber-300 bg-amber-50 px-3 py-1.5 text-xs font-semibold text-amber-900 hover:bg-amber-100"
                    >
                      <Trash2 className="h-3.5 w-3.5" aria-hidden="true" />
                      <span>Clear Non-Admin Subscribers</span>
                    </button>
                    <button
                      type="button"
                      onClick={() => setPendingClearScope('all')}
                      className="inline-flex items-center gap-1.5 rounded-lg bg-red-700 px-3 py-1.5 text-xs font-semibold text-white hover:bg-red-800"
                    >
                      <Trash2 className="h-3.5 w-3.5" aria-hidden="true" />
                      <span>Clear Entire Database</span>
                    </button>
                  </div>
                </div>

                {/* Confirmation Bar for Destructive Clear */}
                {pendingClearScope && (
                  <form
                    onSubmit={handleConfirmClearDb}
                    role="alertdialog"
                    aria-label="Confirm database clear"
                    className="space-y-3 rounded-xl border border-red-300 bg-red-50 p-4"
                  >
                    <p className="text-xs font-medium text-red-900">
                      To clear scope <strong className="uppercase">{pendingClearScope}</strong>,
                      type <code>CLEAR {pendingClearScope.toUpperCase()}</code> and re-enter your
                      administrator password. Disabled in production unless{' '}
                      <code>ALLOW_ADMIN_DB_CLEAR=true</code>.
                    </p>
                    <div className="flex flex-wrap gap-2">
                      <input
                        type="text"
                        value={clearConfirmationPhrase}
                        onChange={(e) => setClearConfirmationPhrase(e.target.value)}
                        placeholder={`Type CLEAR ${pendingClearScope.toUpperCase()}`}
                        required
                        disabled={clearingDb}
                        className="rounded-lg border border-red-300 bg-white px-3 py-1.5 text-xs text-slate-900 focus:border-red-600 focus:outline-none"
                      />
                      <input
                        type="password"
                        value={clearAdminPassword}
                        onChange={(e) => setClearAdminPassword(e.target.value)}
                        placeholder="Administrator password"
                        required
                        disabled={clearingDb}
                        className="rounded-lg border border-red-300 bg-white px-3 py-1.5 text-xs text-slate-900 focus:border-red-600 focus:outline-none"
                      />
                      <button
                        type="button"
                        onClick={() => {
                          setPendingClearScope('');
                          setClearConfirmationPhrase('');
                          setClearAdminPassword('');
                        }}
                        disabled={clearingDb}
                        className="rounded-lg border border-stone-300 bg-white px-3 py-1.5 text-xs font-semibold text-slate-700 hover:bg-stone-50"
                      >
                        Cancel
                      </button>
                      <button
                        type="submit"
                        disabled={clearingDb}
                        className="rounded-lg bg-red-700 px-3 py-1.5 text-xs font-semibold text-white hover:bg-red-800 disabled:opacity-60"
                      >
                        {clearingDb ? 'Clearing...' : 'Confirm Delete'}
                      </button>
                    </div>
                  </form>
                )}

                {pendingRowDelete && (
                  <form
                    onSubmit={handleConfirmRowDeleteWithPassword}
                    role="alertdialog"
                    aria-label="Verify password for row deletion"
                    className="flex flex-col justify-between gap-3 rounded-xl border border-amber-300 bg-amber-50 p-4 sm:flex-row sm:items-center"
                  >
                    <p className="text-xs font-medium text-amber-950">
                      Re-enter administrator password to delete record #{pendingRowDelete.rowId} from{' '}
                      <strong>{pendingRowDelete.tableName}</strong> (valid for 5 minutes):
                    </p>
                    <div className="flex flex-wrap gap-2">
                      <input
                        type="password"
                        value={rowDeletePassword}
                        onChange={(e) => setRowDeletePassword(e.target.value)}
                        placeholder="Administrator password"
                        required
                        className="rounded-lg border border-amber-300 bg-white px-3 py-1.5 text-xs text-slate-900 focus:border-blue-700 focus:outline-none"
                      />
                      <button
                        type="button"
                        onClick={() => {
                          setPendingRowDelete(null);
                          setRowDeletePassword('');
                        }}
                        className="rounded-lg border border-stone-300 bg-white px-3 py-1.5 text-xs font-semibold text-slate-700 hover:bg-stone-50"
                      >
                        Cancel
                      </button>
                      <button
                        type="submit"
                        className="rounded-lg bg-red-700 px-3 py-1.5 text-xs font-semibold text-white hover:bg-red-800"
                      >
                        Verify &amp; Delete
                      </button>
                    </div>
                  </form>
                )}

                {/* Table Selector Pills & View Mode Toggle */}
                <div className="flex flex-col justify-between gap-3 sm:flex-row sm:items-center">
                  <div className="flex flex-wrap gap-1.5">
                    {(dbOverview?.tables || []).map((tbl) => {
                      const active = selectedTable === tbl.name;
                      return (
                        <button
                          key={tbl.name}
                          type="button"
                          onClick={() => setSelectedTable(tbl.name)}
                          className={`rounded-full px-3 py-1 text-xs font-semibold transition-colors ${
                            active
                              ? 'bg-blue-700 text-white'
                              : 'border border-stone-200 bg-stone-50 text-slate-700 hover:bg-stone-100'
                          }`}
                        >
                          {tbl.name} ({tbl.row_count})
                        </button>
                      );
                    })}
                  </div>

                  <button
                    type="button"
                    onClick={() => setRawJsonMode((prev) => !prev)}
                    className="shrink-0 self-start rounded-lg border border-stone-300 bg-white px-3 py-1.5 text-xs font-semibold text-slate-700 hover:bg-stone-50"
                  >
                    {rawJsonMode ? 'Switch to Table View' : 'View Raw JSON'}
                  </button>
                </div>

                {/* Raw Table Contents */}
                {loadingTable ? (
                  <LoadingIndicator label={`Loading ${selectedTable} records...`} />
                ) : !tableData || tableData.rows.length === 0 ? (
                  <p className="rounded-xl border border-stone-200 bg-stone-50 p-6 text-center text-sm text-slate-500">
                    Table <strong>{selectedTable}</strong> has 0 rows.
                  </p>
                ) : rawJsonMode ? (
                  <pre className="max-h-[480px] overflow-auto rounded-xl border border-stone-200 bg-slate-900 p-4 text-xs leading-relaxed text-slate-100">
                    {JSON.stringify(tableData.rows, null, 2)}
                  </pre>
                ) : (
                  <div className="overflow-x-auto rounded-xl border border-stone-200">
                    <table className="min-w-full divide-y divide-stone-200 text-left text-xs">
                      <thead className="bg-stone-50">
                        <tr className="uppercase tracking-wider text-slate-500">
                          {tableData.columns.map((col) => (
                            <th key={col} className="px-3 py-2.5 font-semibold">
                              {col}
                            </th>
                          ))}
                          {['articles', 'collection_logs', 'feed_collection_logs', 'extraction_attempt_logs', 'email_delivery_logs', 'newsletter_logs', 'newsletter_selection_logs', 'subscribers'].includes(
                            tableData.table_name
                          ) && <th className="px-3 py-2.5 font-semibold">Action</th>}
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-stone-100 bg-white">
                        {tableData.rows.map((row) => (
                          <tr key={row.id}>
                            {tableData.columns.map((col) => {
                              const val = row[col];
                              const display =
                                val === null || val === undefined
                                  ? '—'
                                  : String(val);
                              return (
                                <td
                                  key={col}
                                  title={display}
                                  className="max-w-[240px] truncate px-3 py-2.5 text-slate-700"
                                >
                                  {display}
                                </td>
                              );
                            })}
                            {['articles', 'collection_logs', 'feed_collection_logs', 'extraction_attempt_logs', 'email_delivery_logs', 'newsletter_logs', 'newsletter_selection_logs', 'subscribers'].includes(
                              tableData.table_name
                            ) && (
                              <td className="px-3 py-2.5">
                                <button
                                  type="button"
                                  onClick={() =>
                                    handleDeleteRow(tableData.table_name, row.id)
                                  }
                                  className="inline-flex items-center gap-1 rounded border border-red-200 bg-red-50 px-2 py-1 text-[11px] font-semibold text-red-700 hover:bg-red-100"
                                >
                                  <Trash2 className="h-3 w-3" aria-hidden="true" />
                                  <span>Delete</span>
                                </button>
                              </td>
                            )}
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </div>
            )}
          </div>
        </section>
      </div>
    </div>
  );
}
