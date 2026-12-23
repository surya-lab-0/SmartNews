import { useEffect, useState } from 'react';
import { LogOut, Menu, Shield, X } from 'lucide-react';
import { Link, useLocation, useNavigate } from 'react-router-dom';
import { useAuth } from '../context/AuthContext';
import { useUnsavedChanges } from '../context/UnsavedChangesContext';
import SmartNewsLogo from './SmartNewsLogo';

const BASE_NAV_LINKS = [
  { label: 'Home', to: '/', type: 'route' },
  {
    label: 'Explore Categories',
    to: '/#categories',
    hash: '#categories',
    sectionId: 'categories',
    type: 'section',
  },
  { label: 'Latest News', to: '/news', type: 'route' },
  { label: 'Preferences', to: '/preferences', type: 'route' },
  { label: 'About', to: '/about', type: 'route' },
];

export default function Navbar() {
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const location = useLocation();
  const navigate = useNavigate();
  const { requestNavigation } = useUnsavedChanges();
  const { isAuthenticated, isAdmin, logout } = useAuth();

  useEffect(() => {
    setMobileMenuOpen(false);
  }, [location.pathname, location.hash]);

  useEffect(() => {
    if (!mobileMenuOpen) return undefined;
    const handleEscape = (event) => {
      if (event.key === 'Escape') {
        setMobileMenuOpen(false);
      }
    };
    window.addEventListener('keydown', handleEscape);
    return () => window.removeEventListener('keydown', handleEscape);
  }, [mobileMenuOpen]);

  const isLinkActive = (item) => {
    if (item.type === 'section') {
      return location.pathname === '/' && location.hash === item.hash;
    }
    if (item.to === '/') {
      return location.pathname === '/' && !location.hash;
    }
    return location.pathname === item.to;
  };

  const handleNavClick = (event, item) => {
    setMobileMenuOpen(false);

    if (!requestNavigation(item.to, event)) {
      return;
    }

    if (item.type === 'section' && location.pathname === '/') {
      event.preventDefault();
      const target = document.getElementById(item.sectionId);
      if (target) {
        target.scrollIntoView({ behavior: 'smooth', block: 'start' });
      }
      navigate(item.to, { replace: false });
    }
  };

  const handleSimpleLinkClick = (event, to) => {
    setMobileMenuOpen(false);
    requestNavigation(to, event);
  };

  const handleLogout = async () => {
    setMobileMenuOpen(false);
    await logout();
    navigate('/');
  };

  return (
    <header className="sticky top-0 z-40 border-b border-stone-200 bg-white/95 backdrop-blur-sm">
      <nav
        aria-label="Primary navigation"
        className="mx-auto flex max-w-6xl items-center justify-between gap-4 px-4 py-3.5 sm:px-6 lg:px-8"
      >
        <Link
          to="/"
          onClick={(e) => handleSimpleLinkClick(e, '/')}
          className="inline-flex items-center rounded-lg py-1 pr-2 transition-opacity hover:opacity-90"
        >
          <SmartNewsLogo />
        </Link>

        {/* Desktop navigation */}
        <div className="hidden items-center gap-1 lg:flex">
          {BASE_NAV_LINKS.map((item) => {
            const active = isLinkActive(item);
            return (
              <Link
                key={item.label}
                to={item.to}
                onClick={(e) => handleNavClick(e, item)}
                aria-current={active ? 'page' : undefined}
                className={`rounded-lg px-2.5 py-2 text-sm font-medium transition-colors ${
                  active
                    ? 'bg-blue-50 text-blue-800'
                    : 'text-slate-600 hover:bg-stone-100 hover:text-slate-900'
                }`}
              >
                {item.label}
              </Link>
            );
          })}
          {isAdmin && (
            <Link
              to="/admin"
              onClick={(e) => handleSimpleLinkClick(e, '/admin')}
              aria-current={location.pathname === '/admin' ? 'page' : undefined}
              className={`inline-flex items-center gap-1 rounded-lg px-2.5 py-2 text-sm font-medium transition-colors ${
                location.pathname === '/admin'
                  ? 'bg-blue-50 text-blue-800'
                  : 'text-slate-600 hover:bg-stone-100 hover:text-slate-900'
              }`}
            >
              <Shield className="h-3.5 w-3.5" aria-hidden="true" />
              <span>Admin</span>
            </Link>
          )}
        </div>

        {/* Desktop actions */}
        <div className="hidden items-center gap-2.5 lg:flex">
          {isAuthenticated ? (
            <button
              type="button"
              onClick={handleLogout}
              className="inline-flex items-center gap-1.5 rounded-lg border border-stone-300 bg-white px-3.5 py-2 text-sm font-medium text-slate-700 transition-colors hover:bg-stone-50"
            >
              <LogOut className="h-4 w-4" aria-hidden="true" />
              <span>Sign Out</span>
            </button>
          ) : (
            <>
              <Link
                to="/sign-in"
                onClick={(e) => handleSimpleLinkClick(e, '/sign-in')}
                aria-current={location.pathname === '/sign-in' ? 'page' : undefined}
                className={`rounded-lg px-3.5 py-2 text-sm font-medium transition-colors ${
                  location.pathname === '/sign-in'
                    ? 'bg-blue-50 text-blue-800'
                    : 'text-slate-700 hover:bg-stone-100 hover:text-slate-900'
                }`}
              >
                Sign In
              </Link>
              <Link
                to="/subscribe"
                onClick={(e) => handleSimpleLinkClick(e, '/subscribe')}
                aria-current={location.pathname === '/subscribe' ? 'page' : undefined}
                className={`rounded-lg px-4 py-2 text-sm font-semibold shadow-xs transition-colors ${
                  location.pathname === '/subscribe'
                    ? 'bg-blue-900 text-white'
                    : 'bg-blue-700 text-white hover:bg-blue-800'
                }`}
              >
                Subscribe
              </Link>
            </>
          )}
        </div>

        {/* Mobile menu toggle */}
        <button
          type="button"
          onClick={() => setMobileMenuOpen((prev) => !prev)}
          aria-expanded={mobileMenuOpen}
          aria-controls="mobile-navigation"
          aria-label={mobileMenuOpen ? 'Close navigation menu' : 'Open navigation menu'}
          className="inline-flex h-10 w-10 items-center justify-center rounded-lg border border-stone-200 bg-white text-slate-700 transition-colors hover:bg-stone-50 hover:text-slate-900 lg:hidden"
        >
          {mobileMenuOpen ? (
            <X className="h-5 w-5" aria-hidden="true" />
          ) : (
            <Menu className="h-5 w-5" aria-hidden="true" />
          )}
        </button>
      </nav>

      {/* Mobile navigation panel */}
      {mobileMenuOpen && (
        <div
          id="mobile-navigation"
          className="border-t border-stone-200 bg-white px-4 pb-5 pt-3 shadow-sm lg:hidden"
        >
          <div className="flex flex-col space-y-1">
            {BASE_NAV_LINKS.map((item) => {
              const active = isLinkActive(item);
              return (
                <Link
                  key={item.label}
                  to={item.to}
                  onClick={(e) => handleNavClick(e, item)}
                  aria-current={active ? 'page' : undefined}
                  className={`rounded-lg px-3 py-2.5 text-sm font-medium transition-colors ${
                    active
                      ? 'bg-blue-50 text-blue-800'
                      : 'text-slate-700 hover:bg-stone-100 hover:text-slate-900'
                  }`}
                >
                  {item.label}
                </Link>
              );
            })}
            {isAdmin && (
              <Link
                to="/admin"
                onClick={(e) => handleSimpleLinkClick(e, '/admin')}
                className="rounded-lg px-3 py-2.5 text-sm font-medium text-slate-700 hover:bg-stone-100"
              >
                Admin Dashboard
              </Link>
            )}
          </div>

          <div className="mt-4 flex flex-col gap-2 border-t border-stone-200 pt-4">
            {isAuthenticated ? (
              <button
                type="button"
                onClick={handleLogout}
                className="w-full rounded-lg border border-stone-300 bg-white px-4 py-2.5 text-center text-sm font-semibold text-slate-700 transition-colors hover:bg-stone-50"
              >
                Sign Out
              </button>
            ) : (
              <>
                <Link
                  to="/sign-in"
                  onClick={(e) => handleSimpleLinkClick(e, '/sign-in')}
                  aria-current={location.pathname === '/sign-in' ? 'page' : undefined}
                  className="w-full rounded-lg border border-stone-300 bg-white px-4 py-2.5 text-center text-sm font-semibold text-slate-700 transition-colors hover:bg-stone-50"
                >
                  Sign In
                </Link>
                <Link
                  to="/subscribe"
                  onClick={(e) => handleSimpleLinkClick(e, '/subscribe')}
                  aria-current={location.pathname === '/subscribe' ? 'page' : undefined}
                  className="w-full rounded-lg bg-blue-700 px-4 py-2.5 text-center text-sm font-semibold text-white transition-colors hover:bg-blue-800"
                >
                  Subscribe
                </Link>
              </>
            )}
          </div>
        </div>
      )}
    </header>
  );
}
