import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import ErrorBoundary from '../components/ErrorBoundary';
import { AuthProvider } from '../context/AuthContext';
import About from '../pages/About';
import AdminDashboard from '../pages/AdminDashboard';
import SignIn from '../pages/SignIn';
import * as subscriptionService from '../services/subscriptionService';

describe('Sign-In Page, About Page, Admin Access, and ErrorBoundary', () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it('validates email/password, toggles password visibility, shows backend errors, and redirects on login', async () => {
    const user = userEvent.setup();
    const loginSpy = vi
      .spyOn(subscriptionService, 'loginUser')
      .mockRejectedValueOnce(new Error('Invalid email address or password.'))
      .mockResolvedValueOnce({
        id: 7,
        full_name: 'Reader One',
        email: 'reader@example.com',
        is_verified: true,
        is_active: true,
        is_admin: false,
      });

    render(
      <MemoryRouter initialEntries={['/sign-in']}>
        <AuthProvider initialUser={null}>
          <Routes>
            <Route path="/sign-in" element={<SignIn />} />
            <Route path="/preferences" element={<h1>Preferences Destination</h1>} />
          </Routes>
        </AuthProvider>
      </MemoryRouter>
    );

    await user.click(screen.getByRole('button', { name: /^Sign In$/i }));
    expect(screen.getByText('Email address is required.')).toBeInTheDocument();
    expect(screen.getByText('Password is required.')).toBeInTheDocument();

    const passwordInput = screen.getByLabelText(/^Password/i);
    expect(passwordInput).toHaveAttribute('type', 'password');
    await user.click(screen.getByRole('button', { name: /Show password/i }));
    expect(passwordInput).toHaveAttribute('type', 'text');

    await user.type(screen.getByLabelText(/Email Address/i), 'reader@example.com');
    await user.type(passwordInput, 'WrongPass1');
    await user.click(screen.getByRole('button', { name: /^Sign In$/i }));

    await waitFor(() => {
      expect(
        screen.getByText('Invalid email address or password.')
      ).toBeInTheDocument();
    });

    await user.clear(passwordInput);
    await user.type(passwordInput, 'Password123');
    await user.click(screen.getByRole('button', { name: /^Sign In$/i }));

    await waitFor(() => {
      expect(screen.getByText('Preferences Destination')).toBeInTheDocument();
    });
    expect(loginSpy).toHaveBeenCalledTimes(2);
  });

  it('renders About page without system architecture section and denies non-admin access on AdminDashboard', () => {
    render(
      <MemoryRouter>
        <About />
      </MemoryRouter>
    );

    expect(screen.getByText('What SmartNews Is')).toBeInTheDocument();
    expect(screen.getByText('Why Personalized News Matters')).toBeInTheDocument();
    expect(screen.getByText('How Readers Benefit')).toBeInTheDocument();
    expect(screen.queryByText('System Architecture')).not.toBeInTheDocument();
    expect(screen.queryByText('RSS Feeds Discover Articles')).not.toBeInTheDocument();

    render(
      <MemoryRouter>
        <AuthProvider initialUser={{ id: 2, is_admin: false }}>
          <AdminDashboard />
        </AuthProvider>
      </MemoryRouter>
    );
    expect(screen.getByText('Administrator Access Required')).toBeInTheDocument();
  });

  it('catches rendering errors in ErrorBoundary without exposing technical error details', () => {
    const consoleSpy = vi.spyOn(console, 'error').mockImplementation(() => {});

    function BrokenComponent() {
      throw new Error('Secret internal stack trace token 12345');
    }

    render(
      <ErrorBoundary>
        <BrokenComponent />
      </ErrorBoundary>
    );

    expect(screen.getByRole('alert')).toBeInTheDocument();
    expect(screen.getByText('Something went wrong')).toBeInTheDocument();
    expect(document.body.textContent).not.toContain('Secret internal stack trace');

    consoleSpy.mockRestore();
  });
});
