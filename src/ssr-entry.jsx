import { createElement } from 'react';
import { renderToString } from 'react-dom/server';
import { Route, Routes, StaticRouter } from 'react-router-dom';
import App from './App';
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

function EagerRoutes() {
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

export async function renderRouteToHtml(routePath) {
  return renderToString(
    createElement(
      StaticRouter,
      { location: routePath },
      createElement(App, { initialUser: null, routesElement: createElement(EagerRoutes) })
    )
  );
}
