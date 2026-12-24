import { render, screen } from '@testing-library/react';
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
  it('renders accurate Privacy, Terms, and Contact pages without placeholder falsehoods', () => {
    const { unmount } = renderRoute('/privacy');
    expect(screen.getByRole('heading', { name: /How Auvyrix Handles Your Data/i })).toBeInTheDocument();
    expect(screen.getAllByText(/Neon PostgreSQL/i).length).toBeGreaterThanOrEqual(1);
    expect(screen.getByText(/Gmail SMTP/i)).toBeInTheDocument();
    expect(screen.getByText(/Google Fonts/i)).toBeInTheDocument();
    expect(screen.queryByText(/no personal information is transmitted/i)).not.toBeInTheDocument();
    expect(screen.queryByText(/Placeholder/i)).not.toBeInTheDocument();
    expect(screen.queryByText(/frontend phase/i)).not.toBeInTheDocument();
    unmount();

    const termsView = renderRoute('/terms');
    expect(screen.getByRole('heading', { name: /Auvyrix Terms of Service/i })).toBeInTheDocument();
    expect(screen.queryByText(/No real newsletter subscriptions/i)).not.toBeInTheDocument();
    expect(screen.queryByText(/Placeholder/i)).not.toBeInTheDocument();
    termsView.unmount();

    renderRoute('/contact');
    expect(screen.getByRole('heading', { name: /Contact Auvyrix/i })).toBeInTheDocument();
    expect(screen.getByText('selibomlayor@gmail.com')).toBeInTheDocument();
    expect(screen.getByText(/operated by Surya Boganadhula in India/i)).toBeInTheDocument();
    expect(screen.queryByText(/^India$/i)).not.toBeInTheDocument();
    expect(screen.queryByText(/Placeholder/i)).not.toBeInTheDocument();
  });

  it('renders Forgot Password and Reset Password routes and links from Sign In', () => {
    const signInView = renderRoute('/sign-in');
    const forgotLink = screen.getByRole('link', { name: /Forgot password\?/i });
    expect(forgotLink).toHaveAttribute('href', '/forgot-password');
    signInView.unmount();

    const forgotView = renderRoute('/forgot-password');
    expect(screen.getByRole('heading', { name: /Forgot Your Password\?/i })).toBeInTheDocument();
    forgotView.unmount();

    renderRoute('/reset-password?token=test-reset-token-123');
    expect(screen.getByRole('heading', { name: /Choose a New Password/i })).toBeInTheDocument();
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
});
