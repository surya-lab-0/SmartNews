import { useEffect } from 'react';
import { Route, Routes, useLocation } from 'react-router-dom';
import ErrorBoundary from './components/ErrorBoundary';
import Footer from './components/Footer';
import Navbar from './components/Navbar';
import { AuthProvider } from './context/AuthContext';
import { UnsavedChangesProvider } from './context/UnsavedChangesContext';
import About from './pages/About';
import AdminDashboard from './pages/AdminDashboard';
import Contact from './pages/Contact';
import ForgotPassword from './pages/ForgotPassword';
import Home from './pages/Home';
import NewsFeed from './pages/NewsFeed';
import NotFound from './pages/NotFound';
import Preferences from './pages/Preferences';
import PrivacyPolicy from './pages/PrivacyPolicy';
import ResetPassword from './pages/ResetPassword';
import SignIn from './pages/SignIn';
import Subscribe from './pages/Subscribe';
import TermsOfService from './pages/TermsOfService';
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
