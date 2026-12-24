import { lazy, Suspense, useEffect } from 'react';
import { Route, Routes, useLocation } from 'react-router-dom';
import ErrorBoundary from './components/ErrorBoundary';
import Footer from './components/Footer';
import LoadingIndicator from './components/LoadingIndicator';
import Navbar from './components/Navbar';
import SeoHead from './components/SeoHead';
import { AuthProvider } from './context/AuthContext';
import { UnsavedChangesProvider } from './context/UnsavedChangesContext';
import Home from './pages/Home';

const About = lazy(() => import('./pages/About'));
const AdminDashboard = lazy(() => import('./pages/AdminDashboard'));
const Contact = lazy(() => import('./pages/Contact'));
const ForgotPassword = lazy(() => import('./pages/ForgotPassword'));
const NewsFeed = lazy(() => import('./pages/NewsFeed'));
const NotFound = lazy(() => import('./pages/NotFound'));
const Preferences = lazy(() => import('./pages/Preferences'));
const PrivacyPolicy = lazy(() => import('./pages/PrivacyPolicy'));
const ResetPassword = lazy(() => import('./pages/ResetPassword'));
const SignIn = lazy(() => import('./pages/SignIn'));
const Subscribe = lazy(() => import('./pages/Subscribe'));
const TermsOfService = lazy(() => import('./pages/TermsOfService'));
const Unsubscribe = lazy(() => import('./pages/Unsubscribe'));
const VerifyEmail = lazy(() => import('./pages/VerifyEmail'));

function ScrollToTop() {
  const { pathname, hash } = useLocation();

  useEffect(() => {
    if (!hash && typeof window.scrollTo === 'function') {
      window.scrollTo(0, 0);
    }
  }, [pathname, hash]);

  return null;
}

export function AppRoutes() {
  return (
    <Suspense
      fallback={
        <div className="mx-auto max-w-6xl px-4 py-12 sm:px-6 lg:px-8">
          <LoadingIndicator label="Loading page..." />
        </div>
      }
    >
      <Routes>
        <Route path="/" element={<Home />} />
        <Route path="/subscribe" element={<Subscribe />} />
        <Route path="/verify-email/*" element={<VerifyEmail />} />
        <Route path="/unsubscribe/*" element={<Unsubscribe />} />
        <Route path="/sign-in" element={<SignIn />} />
        <Route path="/forgot-password" element={<ForgotPassword />} />
        <Route path="/reset-password/*" element={<ResetPassword />} />
        <Route path="/preferences" element={<Preferences />} />
        <Route path="/news" element={<NewsFeed />} />
        <Route path="/admin" element={<AdminDashboard />} />
        <Route path="/about" element={<About />} />
        <Route path="/privacy" element={<PrivacyPolicy />} />
        <Route path="/terms" element={<TermsOfService />} />
        <Route path="/contact" element={<Contact />} />
        <Route path="*" element={<NotFound />} />
      </Routes>
    </Suspense>
  );
}

export default function App({ initialUser = undefined, routesElement = null }) {
  return (
    <ErrorBoundary>
      <AuthProvider initialUser={initialUser}>
        <UnsavedChangesProvider>
          <SeoHead />
          <ScrollToTop />
          <div className="flex min-h-screen flex-col bg-stone-50 text-slate-900">
            <Navbar />
            <main id="main-content" className="flex-1">
              {routesElement || <AppRoutes />}
            </main>
            <Footer />
          </div>
        </UnsavedChangesProvider>
      </AuthProvider>
    </ErrorBoundary>
  );
}
