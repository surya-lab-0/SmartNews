import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router-dom';
import { describe, expect, it, vi } from 'vitest';
import { AppRoutes } from '../App';
import { AuthProvider } from '../context/AuthContext';
import { UnsavedChangesProvider } from '../context/UnsavedChangesContext';
import * as newsService from '../services/newsService';
import * as subscriptionService from '../services/subscriptionService';

function renderRoute(route, initialUser = null) {
  return render(
    <MemoryRouter initialEntries={[route]}>
      <AuthProvider initialUser={initialUser}>
        <UnsavedChangesProvider>
          <AppRoutes />
        </UnsavedChangesProvider>
      </AuthProvider>
    </MemoryRouter>
  );
}

describe('Phase 1 Legal, Contact, Password Reset, and Account Deletion Pages', () => {
  it('renders accurate Privacy, Terms, and Contact pages without placeholder falsehoods', async () => {
    const { unmount } = renderRoute('/privacy');
    expect(await screen.findByRole('heading', { name: /How Auvyrix Handles Your Data/i })).toBeInTheDocument();
    expect(screen.getAllByText(/Neon PostgreSQL/i).length).toBeGreaterThanOrEqual(1);
    expect(screen.getByText(/Gmail SMTP/i)).toBeInTheDocument();
    expect(screen.getByText(/Google Fonts/i)).toBeInTheDocument();
    expect(screen.queryByText(/no personal information is transmitted/i)).not.toBeInTheDocument();
    expect(screen.queryByText(/Placeholder/i)).not.toBeInTheDocument();
    expect(screen.queryByText(/frontend phase/i)).not.toBeInTheDocument();
    unmount();

    const termsView = renderRoute('/terms');
    expect(await screen.findByRole('heading', { name: /Auvyrix Terms of Service/i })).toBeInTheDocument();
    expect(screen.queryByText(/No real newsletter subscriptions/i)).not.toBeInTheDocument();
    expect(screen.queryByText(/Placeholder/i)).not.toBeInTheDocument();
    termsView.unmount();

    renderRoute('/contact');
    expect(await screen.findByRole('heading', { name: /Contact Auvyrix/i })).toBeInTheDocument();
    expect(screen.getByText('selibomlayor@gmail.com')).toBeInTheDocument();
    expect(screen.getByText(/operated by Surya Boganadhula in India/i)).toBeInTheDocument();
    expect(screen.queryByText(/^India$/i)).not.toBeInTheDocument();
    expect(screen.queryByText(/Placeholder/i)).not.toBeInTheDocument();
  });

  it('renders Forgot Password and Reset Password routes and links from Sign In', async () => {
    const signInView = renderRoute('/sign-in');
    const forgotLink = await screen.findByRole('link', { name: /Forgot password\?/i });
    expect(forgotLink).toHaveAttribute('href', '/forgot-password');
    signInView.unmount();

    const forgotView = renderRoute('/forgot-password');
    expect(await screen.findByRole('heading', { name: /Forgot Your Password\?/i })).toBeInTheDocument();
    forgotView.unmount();

    renderRoute('/reset-password?token=test-reset-token-123');
    expect(await screen.findByRole('heading', { name: /Choose a New Password/i })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /Reset Password/i })).toBeInTheDocument();
  });

  it('exposes Delete my account inside Preferences for authenticated subscribers', async () => {
    vi.spyOn(subscriptionService, 'getSubscriberPreferences').mockResolvedValueOnce({
      full_name: 'Reader One',
      email: 'reader@example.com',
      categoryIds: ['technology'],
      delivery_frequency: 'daily',
      preferred_delivery_time: '06:30',
      timezone: 'Asia/Kolkata',
    });

    renderRoute('/preferences', {
      id: 10,
      full_name: 'Reader One',
      email: 'reader@example.com',
      is_verified: true,
      is_active: true,
      is_admin: false,
    });

    expect(
      await screen.findByRole('button', { name: /Delete my account/i })
    ).toBeInTheDocument();
  });

  it('shows summary fallback and truncates long source names with gap on NewsFeed cards', async () => {
    vi.spyOn(newsService, 'getNewsCategories').mockResolvedValueOnce([]);
    vi.spyOn(newsService, 'listNews').mockResolvedValueOnce({
      items: [
        {
          id: 999,
          title: 'Missing Summary Story',
          url: 'https://www.bbc.co.uk/news/science-1',
          canonical_url: 'https://www.bbc.co.uk/news/science-1',
          source: 'BBC Science & Environment',
          summary: null,
          published_at: '2026-12-24T12:00:00Z',
          fetched_at: '2026-12-24T12:00:00Z',
          extraction_status: 'rss_only',
          categories: ['Science'],
        },
      ],
      total: 1,
      page: 1,
      page_size: 9,
    });

    renderRoute('/news');
    expect(await screen.findByText('Missing Summary Story')).toBeInTheDocument();
    expect(
      screen.getByText('Open the original publisher link for full coverage.')
    ).toBeInTheDocument();
    const sourceBadge = screen.getByText('BBC Science & Environment');
    expect(sourceBadge).toHaveClass('truncate');
    expect(sourceBadge.parentElement).toHaveClass('gap-3');
  });

  it('syncs NewsFeed category, period, and page with URL query parameters and resets page on filter change', async () => {
    vi.spyOn(newsService, 'getNewsCategories').mockResolvedValue([
      { id: 5, category_name: 'Sports', article_count: 18 },
      { id: 1, category_name: 'Technology', article_count: 25 },
    ]);
    const listSpy = vi.spyOn(newsService, 'listNews').mockResolvedValue({
      items: [
        {
          id: 501,
          title: 'Page 2 Sports Story',
          url: 'https://www.bbc.co.uk/sport/1',
          canonical_url: 'https://www.bbc.co.uk/sport/1',
          source: 'BBC Sport',
          summary: 'Match report.',
          published_at: '2026-12-24T12:00:00Z',
          fetched_at: '2026-12-24T12:00:00Z',
          extraction_status: 'enriched',
          categories: ['Sports'],
        },
      ],
      total: 25,
      page: 2,
      page_size: 9,
    });

    const user = userEvent.setup();
    renderRoute('/news?category=Sports&page=2');

    await waitFor(() => {
      expect(listSpy).toHaveBeenCalledWith(
        expect.objectContaining({ category: 'Sports', page: 2, page_size: 9 })
      );
    });

    expect(await screen.findByText(/Page 2 of 3/i)).toBeInTheDocument();

    // Clicking Next advances page parameter to 3
    await user.click(screen.getByRole('button', { name: 'Next' }));
    await waitFor(() => {
      expect(listSpy).toHaveBeenCalledWith(
        expect.objectContaining({ category: 'Sports', page: 3, page_size: 9 })
      );
    });

    // Changing timeframe filter resets page back to 1
    await user.selectOptions(screen.getByLabelText('Filter by timeframe'), 'week');
    await waitFor(() => {
      expect(listSpy).toHaveBeenCalledWith(
        expect.objectContaining({ category: 'Sports', period: 'week', page: 1, page_size: 9 })
      );
    });
  });
});
