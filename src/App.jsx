import { useEffect } from 'react';
import { Route, Routes, useLocation } from 'react-router-dom';
import ErrorBoundary from './components/ErrorBoundary';
import Footer from './components/Footer';
import Navbar from './components/Navbar';
import { AuthProvider } from './context/AuthContext';
import { UnsavedChangesProvider } from './context/UnsavedChangesContext';
import About from './pages/About';
import AdminDashboard from './pages/AdminDashboard';
import Home from './pages/Home';
import LegalPlaceholder from './pages/LegalPlaceholder';
import NewsFeed from './pages/NewsFeed';
import NotFound from './pages/NotFound';
import Preferences from './pages/Preferences';
import SignIn from './pages/SignIn';
import Subscribe from './pages/Subscribe';
import Unsubscribe from './pages/Unsubscribe';
import VerifyEmail from './pages/VerifyEmail';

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
    <Routes>
      <Route path="/" element={<Home />} />
      <Route path="/subscribe" element={<Subscribe />} />
      <Route path="/verify-email/*" element={<VerifyEmail />} />
      <Route path="/unsubscribe/*" element={<Unsubscribe />} />
      <Route path="/sign-in" element={<SignIn />} />
      <Route path="/preferences" element={<Preferences />} />
      <Route path="/news" element={<NewsFeed />} />
      <Route path="/admin" element={<AdminDashboard />} />
      <Route path="/about" element={<About />} />
      <Route path="/privacy" element={<LegalPlaceholder type="privacy" />} />
      <Route path="/terms" element={<LegalPlaceholder type="terms" />} />
      <Route path="/contact" element={<LegalPlaceholder type="contact" />} />
      <Route path="*" element={<NotFound />} />
    </Routes>
  );
}

export default function App({ initialUser = undefined }) {
  return (
    <ErrorBoundary>
      <AuthProvider initialUser={initialUser}>
        <UnsavedChangesProvider>
          <ScrollToTop />
          <div className="flex min-h-screen flex-col bg-stone-50 text-slate-900">
            <Navbar />
            <main id="main-content" className="flex-1">
              <AppRoutes />
            </main>
            <Footer />
          </div>
        </UnsavedChangesProvider>
      </AuthProvider>
    </ErrorBoundary>
  );
}
