import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router-dom';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import Navbar from '../components/Navbar';
import { AuthProvider } from '../context/AuthContext';
import { UnsavedChangesProvider } from '../context/UnsavedChangesContext';
import Preferences from '../pages/Preferences';
import * as subscriptionService from '../services/subscriptionService';

const AUTH_USER = {
  id: 1,
  full_name: 'Ananya Sharma',
  email: 'ananya.sharma@example.com',
  is_verified: true,
  is_active: true,
  is_admin: false,
};

function renderPreferences(initialUser = AUTH_USER) {
  return render(
    <MemoryRouter initialEntries={['/preferences']}>
      <AuthProvider initialUser={initialUser}>
        <UnsavedChangesProvider>
          <Navbar />
          <Preferences />
        </UnsavedChangesProvider>
      </AuthProvider>
    </MemoryRouter>
  );
}

describe('Manage Preferences Page (Backend Integrated)', () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    vi.spyOn(subscriptionService, 'getCurrentUser').mockResolvedValue(AUTH_USER);
  });

  it('loads subscriber preferences, tracks unsaved changes, saves via backend, and resets edits', async () => {
    const user = userEvent.setup();
    vi.spyOn(subscriptionService, 'getSubscriberPreferences').mockResolvedValue({
      full_name: 'Ananya Sharma',
      email: 'ananya.sharma@example.com',
      is_verified: true,
      is_active: true,
      categories: ['Technology', 'Artificial Intelligence', 'Indian News'],
      categoryIds: ['technology', 'artificial-intelligence', 'indian-news'],
      delivery_frequency: 'daily',
      preferred_delivery_time: '06:30',
      timezone: 'Asia/Kolkata',
    });

    let resolveSave;
    const updateSpy = vi
      .spyOn(subscriptionService, 'updateSubscriberPreferences')
      .mockImplementation(
        () =>
          new Promise((resolve) => {
            resolveSave = () =>
              resolve({
                full_name: 'Ananya Sharma',
                email: 'ananya.sharma@example.com',
                is_verified: true,
                is_active: true,
                categories: [
                  'Technology',
                  'Artificial Intelligence',
                  'Indian News',
                  'Business',
                ],
                categoryIds: [
                  'technology',
                  'artificial-intelligence',
                  'indian-news',
                  'business',
                ],
                delivery_frequency: 'weekly',
                preferred_delivery_time: '06:30',
                timezone: 'Asia/Kolkata',
              });
          })
      );

    renderPreferences();

    await waitFor(() => {
      expect(screen.getByText('Ananya Sharma')).toBeInTheDocument();
    });
    expect(screen.getByText('ananya.sharma@example.com')).toBeInTheDocument();
    expect(screen.getByText('3 categories selected')).toBeInTheDocument();

    const saveBtn = screen.getByRole('button', { name: /Save Updated Preferences/i });
    expect(saveBtn).toBeDisabled();

    await user.click(screen.getByRole('button', { name: /Business/i }));
    await user.click(screen.getByRole('radio', { name: /Weekly/i }));

    expect(screen.getByText('Unsaved changes')).toBeInTheDocument();
    expect(saveBtn).toBeEnabled();

    await user.click(screen.getByRole('button', { name: /Reset Unsaved Changes/i }));
    expect(screen.queryByText('Unsaved changes')).not.toBeInTheDocument();
    expect(screen.getByText('3 categories selected')).toBeInTheDocument();

    await user.click(screen.getByRole('button', { name: /Business/i }));
    await user.click(screen.getByRole('radio', { name: /Weekly/i }));
    await user.click(saveBtn);

    const savingBtn = screen.getByRole('button', { name: /Saving Preferences/i });
    expect(savingBtn).toBeDisabled();
    await user.click(savingBtn);
    expect(updateSpy).toHaveBeenCalledTimes(1);

    resolveSave();

    await waitFor(() => {
      expect(screen.getByText('Preferences Updated')).toBeInTheDocument();
    });
    expect(screen.queryByText('Unsaved changes')).not.toBeInTheDocument();
  });

  it('prevents saving when all categories are deselected', async () => {
    const user = userEvent.setup();
    vi.spyOn(subscriptionService, 'getSubscriberPreferences').mockResolvedValue({
      full_name: 'Ananya Sharma',
      email: 'ananya.sharma@example.com',
      is_verified: true,
      is_active: true,
      categories: ['Technology'],
      categoryIds: ['technology'],
      delivery_frequency: 'daily',
      preferred_delivery_time: '06:30',
      timezone: 'Asia/Kolkata',
    });

    renderPreferences();

    await waitFor(() => {
      expect(screen.getByText('Ananya Sharma')).toBeInTheDocument();
    });

    await user.click(screen.getByRole('button', { name: /Technology/i }));
    expect(screen.getByText('0 categories selected')).toBeInTheDocument();
    expect(
      screen.getByText('Please select at least one news category.')
    ).toBeInTheDocument();

    await user.click(
      screen.getByRole('button', { name: /Save Updated Preferences/i })
    );
    expect(screen.getByText('Unable to Save Preferences')).toBeInTheDocument();
  });

  it('shows sign-in prompt when subscriber is unauthenticated', () => {
    renderPreferences(null);

    expect(
      screen.getByRole('heading', { name: /Sign In to Manage Preferences/i })
    ).toBeInTheDocument();
  });

  it('prompts before navigating away when there are unsaved changes', async () => {
    const user = userEvent.setup();
    vi.spyOn(subscriptionService, 'getSubscriberPreferences').mockResolvedValue({
      full_name: 'Ananya Sharma',
      email: 'ananya.sharma@example.com',
      is_verified: true,
      is_active: true,
      categories: ['Technology'],
      categoryIds: ['technology'],
      delivery_frequency: 'daily',
      preferred_delivery_time: '06:30',
      timezone: 'Asia/Kolkata',
    });

    renderPreferences();

    await waitFor(() => {
      expect(screen.getByText('Ananya Sharma')).toBeInTheDocument();
    });

    await user.click(screen.getByRole('button', { name: /Science/i }));
    expect(screen.getByText('Unsaved changes')).toBeInTheDocument();

    const nav = screen.getByRole('navigation', { name: /Primary navigation/i });
    await user.click(nav.querySelector('a[href="/about"]'));

    expect(screen.getByRole('dialog')).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: /Stay on Page/i }));
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
  });
});
