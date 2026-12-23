import { Link } from 'react-router-dom';
import { useUnsavedChanges } from '../context/UnsavedChangesContext';
import SmartNewsLogo from './SmartNewsLogo';

export default function Footer() {
  const { requestNavigation } = useUnsavedChanges();

  const handleLinkClick = (event, to) => {
    requestNavigation(to, event);
  };

  return (
    <footer className="border-t border-stone-200 bg-white text-slate-600">
      <div className="mx-auto max-w-6xl px-4 py-12 sm:px-6 lg:px-8">
        <div className="grid grid-cols-1 gap-10 md:grid-cols-4">
          <div className="md:col-span-2">
            <Link
              to="/"
              onClick={(e) => handleLinkClick(e, '/')}
              className="inline-flex items-center transition-opacity hover:opacity-90"
            >
              <SmartNewsLogo size="sm" />
            </Link>
            <p className="mt-3 max-w-md text-sm leading-relaxed text-slate-600">
              A personalized editorial news subscription platform designed to
              deliver curated briefings matched to your interests and schedule.
            </p>
          </div>

          <div>
            <h2 className="text-xs font-semibold uppercase tracking-wider text-slate-900">
              Navigation
            </h2>
            <ul className="mt-3 space-y-2.5 text-sm">
              <li>
                <Link
                  to="/"
                  onClick={(e) => handleLinkClick(e, '/')}
                  className="transition-colors hover:text-blue-700"
                >
                  Home
                </Link>
              </li>
              <li>
                <Link
                  to="/#categories"
                  onClick={(e) => handleLinkClick(e, '/#categories')}
                  className="transition-colors hover:text-blue-700"
                >
                  Explore Categories
                </Link>
              </li>
              <li>
                <Link
                  to="/news"
                  onClick={(e) => handleLinkClick(e, '/news')}
                  className="transition-colors hover:text-blue-700"
                >
                  Latest News
                </Link>
              </li>
              <li>
                <Link
                  to="/subscribe"
                  onClick={(e) => handleLinkClick(e, '/subscribe')}
                  className="transition-colors hover:text-blue-700"
                >
                  Subscribe
                </Link>
              </li>
              <li>
                <Link
                  to="/preferences"
                  onClick={(e) => handleLinkClick(e, '/preferences')}
                  className="transition-colors hover:text-blue-700"
                >
                  Manage Preferences
                </Link>
              </li>
              <li>
                <Link
                  to="/sign-in"
                  onClick={(e) => handleLinkClick(e, '/sign-in')}
                  className="transition-colors hover:text-blue-700"
                >
                  Sign In
                </Link>
              </li>
            </ul>
          </div>

          <div>
            <h2 className="text-xs font-semibold uppercase tracking-wider text-slate-900">
              Platform &amp; Policies
            </h2>
            <ul className="mt-3 space-y-2.5 text-sm">
              <li>
                <Link
                  to="/about"
                  onClick={(e) => handleLinkClick(e, '/about')}
                  className="transition-colors hover:text-blue-700"
                >
                  About SmartNews
                </Link>
              </li>
              <li>
                <Link
                  to="/privacy"
                  onClick={(e) => handleLinkClick(e, '/privacy')}
                  className="transition-colors hover:text-blue-700"
                >
                  Privacy Policy (Placeholder)
                </Link>
              </li>
              <li>
                <Link
                  to="/terms"
                  onClick={(e) => handleLinkClick(e, '/terms')}
                  className="transition-colors hover:text-blue-700"
                >
                  Terms &amp; Conditions (Placeholder)
                </Link>
              </li>
              <li>
                <Link
                  to="/contact"
                  onClick={(e) => handleLinkClick(e, '/contact')}
                  className="transition-colors hover:text-blue-700"
                >
                  Contact (Placeholder)
                </Link>
              </li>
            </ul>
          </div>
        </div>

        <div className="mt-10 flex flex-col items-start justify-between gap-4 border-t border-stone-200 pt-6 text-xs text-slate-500 sm:flex-row sm:items-center">
          <p>&copy; {new Date().getFullYear()} SmartNews. All rights reserved.</p>
          <p>Curated editorial news briefings tailored to your interests.</p>
        </div>
      </div>
    </footer>
  );
}
