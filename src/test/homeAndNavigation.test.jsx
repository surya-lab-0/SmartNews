import { StrictMode } from 'react';
import { act, render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter, createMemoryRouter, RouterProvider } from 'react-router-dom';
import { describe, expect, it, vi } from 'vitest';
import App, { AppRoutes } from '../App';
import Footer from '../components/Footer';
import Navbar from '../components/Navbar';
import { AuthProvider } from '../context/AuthContext';
import { UnsavedChangesProvider } from '../context/UnsavedChangesContext';
import { NEWS_CATEGORIES } from '../data/categories';

vi.mock('../services/subscriptionService', async (importOriginal) => {
  const actual = await importOriginal();
  return {
    ...actual,
    getCurrentUser: vi.fn().mockRejectedValue(new Error('Not signed in')),
  };
});

vi.mock('../services/newsService', async (importOriginal) => {
  const actual = await importOriginal();
  return {
    ...actual,
    getLatestNews: vi.fn().mockResolvedValue([]),
  };
});

function renderWithRoute(initialEntries = ['/']) {
  return render(
    <MemoryRouter initialEntries={initialEntries}>
      <App initialUser={null} />
    </MemoryRouter>
  );
}

describe('Homepage, Navigation, Responsive UI & Routing', () => {
  it('renders hero content, all 9 news categories, benefits, and footer without architecture or how-it-works sections', async () => {
    renderWithRoute(['/']);

    expect(
      screen.getByRole('heading', { name: 'Stay Informed. Stay Ahead.' })
    ).toBeInTheDocument();
    expect(
      screen.getByText(
        /Your interests, your news\. Discover the stories that matter to you, delivered straight to your inbox\./i
      )
    ).toBeInTheDocument();

    const startLinks = screen.getAllByRole('link', {
      name: /Start Your Subscription/i,
    });
    expect(startLinks.length).toBeGreaterThanOrEqual(1);
    expect(startLinks[0]).toHaveAttribute('href', '/subscribe');

    const categoriesSection = document.getElementById('categories');
    expect(categoriesSection).toBeTruthy();

    const expectedCategoryTitles = [
      'Technology',
      'Artificial Intelligence',
      'Science',
      'Business',
      'Sports',
      'Politics',
      'Education',
      'Indian News',
      'World News',
    ];
    expect(NEWS_CATEGORIES.map((c) => c.title)).toEqual(expectedCategoryTitles);
    expectedCategoryTitles.forEach((title) => {
      expect(
        within(categoriesSection).getByRole('heading', { name: title })
      ).toBeInTheDocument();
    });
    expect(within(categoriesSection).getAllByRole('article')).toHaveLength(9);

    expect(screen.queryByText('How It Works')).not.toBeInTheDocument();
    expect(screen.queryByText('Choose Your Interests')).not.toBeInTheDocument();

    // Interactive hero edition tabs switch briefing preview content
    expect(screen.getByText('Auvyrix Morning Briefing')).toBeInTheDocument();
    await userEvent.setup().click(screen.getByRole('tab', { name: 'AI & Tech' }));
    expect(screen.getByText('AI & Engineering Digest')).toBeInTheDocument();

    // Highlights timeframe tabs render cleanly
    expect(screen.getByRole('tab', { name: 'Today' })).toHaveAttribute('aria-selected', 'true');
    await userEvent.setup().click(screen.getByRole('tab', { name: 'This Week' }));
    expect(screen.getByRole('tab', { name: 'This Week' })).toHaveAttribute('aria-selected', 'true');

    expect(screen.getByText('Personalized news')).toBeInTheDocument();
    expect(screen.getByText('Multiple news categories')).toBeInTheDocument();
    expect(screen.getByText('Automated delivery')).toBeInTheDocument();
    expect(screen.getByText('Time-saving summaries')).toBeInTheDocument();
    expect(screen.getByText('Original article links')).toBeInTheDocument();

    const categoryGrid = categoriesSection.querySelector('.grid');
    expect(categoryGrid).toHaveClass('grid-cols-2', 'sm:grid-cols-2', 'lg:grid-cols-3');

    const footer = screen.getByRole('contentinfo');
    expect(within(footer).getByRole('link', { name: 'Privacy Policy' })).toBeInTheDocument();
    expect(within(footer).getByRole('link', { name: 'Terms & Conditions' })).toBeInTheDocument();
    expect(within(footer).getByRole('link', { name: 'Contact' })).toBeInTheDocument();
    expect(within(footer).queryByText(/Placeholder/i)).not.toBeInTheDocument();
  });

  it('navigates across pages from the primary navigation bar', async () => {
    const user = userEvent.setup();
    renderWithRoute(['/']);

    const nav = screen.getByRole('navigation', { name: /Primary navigation/i });

    await user.click(within(nav).getByRole('link', { name: 'About' }));
    expect(
      await screen.findByRole('heading', {
        name: /Thoughtful News Curation, Built Around Your Interests/i,
      })
    ).toBeInTheDocument();

    await user.click(within(nav).getByRole('link', { name: 'Sign In' }));
    expect(
      await screen.findByRole('heading', { name: /Sign In to Auvyrix/i })
    ).toBeInTheDocument();

    await user.click(within(nav).getByRole('link', { name: 'Subscribe' }));
    expect(
      await screen.findByRole('heading', { name: /Start Your Auvyrix Subscription/i })
    ).toBeInTheDocument();
  });

  it('opens mobile navigation menu, closes when a link is clicked, and closes on Escape', async () => {
    const user = userEvent.setup();
    renderWithRoute(['/']);

    const toggleButton = screen.getByRole('button', {
      name: /Open navigation menu/i,
    });
    expect(toggleButton).toHaveClass('lg:hidden');
    expect(toggleButton).toHaveAttribute('aria-expanded', 'false');

    await user.click(toggleButton);
    expect(toggleButton).toHaveAttribute('aria-expanded', 'true');
    const mobileMenu = document.getElementById('mobile-navigation');
    expect(mobileMenu).toBeInTheDocument();

    await user.click(within(mobileMenu).getByRole('link', { name: 'About' }));
    expect(document.getElementById('mobile-navigation')).not.toBeInTheDocument();
    expect(
      await screen.findByRole('heading', {
        name: /Thoughtful News Curation, Built Around Your Interests/i,
      })
    ).toBeInTheDocument();

    await user.click(
      screen.getByRole('button', { name: /Open navigation menu/i })
    );
    expect(document.getElementById('mobile-navigation')).toBeInTheDocument();
    await user.keyboard('{Escape}');
    expect(document.getElementById('mobile-navigation')).not.toBeInTheDocument();
  });

  it('renders custom 404 page for unknown routes', async () => {
    renderWithRoute(['/some-unknown-page']);

    expect(await screen.findByText(/404 — Page Not Found/i)).toBeInTheDocument();
    expect(
      screen.getByRole('heading', { name: /We couldn’t find that edition/i })
    ).toBeInTheDocument();
    expect(screen.getByRole('link', { name: /Back to Home/i })).toHaveAttribute(
      'href',
      '/'
    );
  });

  it('verifies email cleanly at /verify-email even under React StrictMode', async () => {
    const subService = await import('../services/subscriptionService');
    const verifySpy = vi
      .spyOn(subService, 'verifyEmail')
      .mockResolvedValue({ message: 'Email verified for reader@example.com.' });

    render(
      <StrictMode>
        <MemoryRouter initialEntries={['/verify-email?token=strict-mode-token-123']}>
          <App initialUser={null} />
        </MemoryRouter>
      </StrictMode>
    );

    await waitFor(() => {
      expect(screen.getByRole('heading', { name: 'Email Verified' })).toBeInTheDocument();
    });
    expect(verifySpy).toHaveBeenCalledTimes(1);
    expect(verifySpy).toHaveBeenCalledWith('strict-mode-token-123');
  });

  it('supports browser back and forward navigation between routes', async () => {
    const user = userEvent.setup();
    const router = createMemoryRouter(
      [
        {
          path: '*',
          element: (
            <AuthProvider initialUser={null}>
              <UnsavedChangesProvider>
                <div className="flex min-h-screen flex-col">
                  <Navbar />
                  <main className="flex-1">
                    <AppRoutes />
                  </main>
                  <Footer />
                </div>
              </UnsavedChangesProvider>
            </AuthProvider>
          ),
        },
      ],
      { initialEntries: ['/'] }
    );

    render(<RouterProvider router={router} />);

    const nav = screen.getByRole('navigation', { name: /Primary navigation/i });
    await user.click(within(nav).getByRole('link', { name: 'About' }));
    expect(router.state.location.pathname).toBe('/about');

    await act(async () => {
      await router.navigate(-1);
    });
    expect(router.state.location.pathname).toBe('/');

    await act(async () => {
      await router.navigate(1);
    });
    expect(router.state.location.pathname).toBe('/about');
  });
});
