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
            <ul className="mt-2 space-y-0.5 text-sm sm:mt-3 sm:space-y-2.5">
              <li>
                <Link
                  to="/"
                  onClick={(e) => handleLinkClick(e, '/')}
                  className="inline-flex min-h-[44px] items-center transition-colors hover:text-blue-700 sm:min-h-0"
                >
                  Home
                </Link>
              </li>
              <li>
                <Link
                  to="/#categories"
                  onClick={(e) => handleLinkClick(e, '/#categories')}
                  className="inline-flex min-h-[44px] items-center transition-colors hover:text-blue-700 sm:min-h-0"
                >
                  Explore Categories
                </Link>
              </li>
              <li>
                <Link
                  to="/news"
                  onClick={(e) => handleLinkClick(e, '/news')}
                  className="inline-flex min-h-[44px] items-center transition-colors hover:text-blue-700 sm:min-h-0"
                >
                  Latest News
                </Link>
              </li>
              <li>
                <Link
                  to="/subscribe"
                  onClick={(e) => handleLinkClick(e, '/subscribe')}
                  className="inline-flex min-h-[44px] items-center transition-colors hover:text-blue-700 sm:min-h-0"
                >
                  Subscribe
                </Link>
              </li>
              <li>
                <Link
                  to="/preferences"
                  onClick={(e) => handleLinkClick(e, '/preferences')}
                  className="inline-flex min-h-[44px] items-center transition-colors hover:text-blue-700 sm:min-h-0"
                >
                  Manage Preferences
                </Link>
              </li>
              <li>
                <Link
                  to="/sign-in"
                  onClick={(e) => handleLinkClick(e, '/sign-in')}
                  className="inline-flex min-h-[44px] items-center transition-colors hover:text-blue-700 sm:min-h-0"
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
            <ul className="mt-2 space-y-0.5 text-sm sm:mt-3 sm:space-y-2.5">
              <li>
                <Link
                  to="/about"
                  onClick={(e) => handleLinkClick(e, '/about')}
                  className="inline-flex min-h-[44px] items-center transition-colors hover:text-blue-700 sm:min-h-0"
                >
                  About Auvyrix
                </Link>
              </li>
              <li>
                <Link
                  to="/privacy"
                  onClick={(e) => handleLinkClick(e, '/privacy')}
                  className="inline-flex min-h-[44px] items-center transition-colors hover:text-blue-700 sm:min-h-0"
                >
                  Privacy Policy
                </Link>
              </li>
              <li>
                <Link
                  to="/terms"
                  onClick={(e) => handleLinkClick(e, '/terms')}
                  className="inline-flex min-h-[44px] items-center transition-colors hover:text-blue-700 sm:min-h-0"
                >
                  Terms &amp; Conditions
                </Link>
              </li>
              <li>
                <Link
                  to="/contact"
                  onClick={(e) => handleLinkClick(e, '/contact')}
                  className="inline-flex min-h-[44px] items-center transition-colors hover:text-blue-700 sm:min-h-0"
                >
                  Contact
                </Link>
              </li>
            </ul>
          </div>
        </div>

        <div className="mt-10 flex flex-col items-start justify-between gap-4 border-t border-stone-200 pt-6 text-xs text-slate-500 sm:flex-row sm:items-center">
          <p>&copy; {new Date().getFullYear()} Auvyrix. All rights reserved.</p>
          <p>Curated editorial news briefings tailored to your interests.</p>
        </div>
      </div>
    </footer>
  );
}
