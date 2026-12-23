import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router-dom';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { NEWS_CATEGORIES } from '../data/categories';
import Subscribe from '../pages/Subscribe';
import * as subscriptionService from '../services/subscriptionService';

function renderSubscribe(initialEntry = '/subscribe') {
  return render(
    <MemoryRouter initialEntries={[initialEntry]}>
      <Subscribe />
    </MemoryRouter>
  );
}

describe('Subscription / Registration Flow', () => {
  beforeEach(() => {
    window.sessionStorage.clear();
    vi.restoreAllMocks();
  });

  it('supports selecting single, multiple, and all categories as well as deselecting and keyboard interaction', async () => {
    const user = userEvent.setup();
    renderSubscribe();

    expect(screen.getByText('0 categories selected')).toBeInTheDocument();

    const techBtn = screen.getByRole('button', { name: /Technology/i });
    const aiBtn = screen.getByRole('button', { name: /Artificial Intelligence/i });

    await user.click(techBtn);
    expect(techBtn).toHaveAttribute('aria-pressed', 'true');
    expect(screen.getByText('1 category selected')).toBeInTheDocument();

    aiBtn.focus();
    await user.keyboard('{Enter}');
    expect(aiBtn).toHaveAttribute('aria-pressed', 'true');
    expect(screen.getByText('2 categories selected')).toBeInTheDocument();

    await user.click(techBtn);
    expect(techBtn).toHaveAttribute('aria-pressed', 'false');
    expect(screen.getByText('1 category selected')).toBeInTheDocument();

    for (const cat of NEWS_CATEGORIES) {
      const btn = screen.getByRole('button', { name: new RegExp(cat.title, 'i') });
      if (btn.getAttribute('aria-pressed') === 'false') {
        await user.click(btn);
      }
    }
    expect(screen.getByText('9 categories selected')).toBeInTheDocument();
  });

  it('selects Daily frequency by default and switches between frequencies with click and arrow keys', async () => {
    const user = userEvent.setup();
    renderSubscribe();

    const dailyRadio = screen.getByRole('radio', { name: /Daily/i });
    const weeklyRadio = screen.getByRole('radio', { name: /Weekly/i });
    const monthlyRadio = screen.getByRole('radio', { name: /Monthly/i });

    expect(dailyRadio).toHaveAttribute('aria-checked', 'true');
    expect(weeklyRadio).toHaveAttribute('aria-checked', 'false');

    await user.click(weeklyRadio);
    expect(weeklyRadio).toHaveAttribute('aria-checked', 'true');
    expect(dailyRadio).toHaveAttribute('aria-checked', 'false');

    weeklyRadio.focus();
    await user.keyboard('{ArrowRight}');
    expect(monthlyRadio).toHaveAttribute('aria-checked', 'true');
    expect(weeklyRadio).toHaveAttribute('aria-checked', 'false');
  });

  it('validates name, email, password, password confirmation, category, and consent while preserving values', async () => {
    const user = userEvent.setup();
    renderSubscribe();

    const nameInput = screen.getByLabelText(/Full Name/i);
    const emailInput = screen.getByLabelText(/Email Address/i);
    const passwordInput = screen.getByLabelText(/^Password/i);
    const confirmInput = screen.getByLabelText(/^Confirm Password/i);

    await user.type(nameInput, '   ');
    await user.type(emailInput, 'not-an-email');
    await user.type(passwordInput, 'weak');
    await user.type(confirmInput, 'mismatch');
    await user.click(screen.getByRole('button', { name: /Submit Subscription/i }));

    expect(screen.getByText('Full name is required.')).toBeInTheDocument();
    expect(screen.getByText('Please enter a valid email address.')).toBeInTheDocument();
    expect(
      screen.getByText('Password must be at least 8 characters long.')
    ).toBeInTheDocument();
    expect(
      screen.getByText('Password confirmation does not match.')
    ).toBeInTheDocument();
    expect(screen.getByText('Please select at least one news category.')).toBeInTheDocument();
    expect(
      screen.getByText('You must agree to receive personalized news updates to continue.')
    ).toBeInTheDocument();

    expect(emailInput).toHaveValue('not-an-email');
  });

  it('submits valid registration to backend API, prevents double submission, and displays verification instructions', async () => {
    const user = userEvent.setup();
    let resolveRegistration;
    const registerSpy = vi
      .spyOn(subscriptionService, 'registerSubscriber')
      .mockImplementation(
        (values) =>
          new Promise((resolve) => {
            resolveRegistration = () =>
              resolve({
                message: 'Registration received.',
                subscriber_id: 42,
                email: values.email.trim().toLowerCase(),
                full_name: values.fullName.trim(),
                categories: ['Technology', 'Science'],
                categoryIds: ['technology', 'science'],
                delivery_frequency: values.frequency,
                verification_email_sent: true,
                verification_note:
                  'A verification link has been sent to your email address.',
              });
          })
      );

    renderSubscribe();

    await user.type(screen.getByLabelText(/Full Name/i), '  Rohan Kulkarni  ');
    await user.type(screen.getByLabelText(/Email Address/i), '  rohan@example.com  ');
    await user.type(screen.getByLabelText(/^Password/i), 'Password123');
    await user.type(screen.getByLabelText(/^Confirm Password/i), 'Password123');
    await user.click(screen.getByRole('button', { name: /Technology/i }));
    await user.click(screen.getByRole('button', { name: /Science/i }));
    await user.click(screen.getByRole('radio', { name: /Weekly/i }));
    await user.click(
      screen.getByRole('checkbox', {
        name: /I agree to receive personalized news updates through email/i,
      })
    );

    const submitButton = screen.getByRole('button', { name: /Submit Subscription/i });
    await user.click(submitButton);

    const loadingButton = screen.getByRole('button', { name: /Creating Subscription/i });
    expect(loadingButton).toBeDisabled();
    await user.click(loadingButton);
    expect(registerSpy).toHaveBeenCalledTimes(1);

    resolveRegistration();

    await waitFor(() => {
      expect(
        screen.getByRole('heading', {
          name: /Verify Your Email to Activate Subscription/i,
        })
      ).toBeInTheDocument();
    });

    expect(screen.getAllByText('Rohan Kulkarni').length).toBeGreaterThanOrEqual(1);
    expect(screen.getByText('rohan@example.com')).toBeInTheDocument();
    expect(screen.getByText(/Weekly/i)).toBeInTheDocument();
    expect(
      screen.getByText(/A verification link has been sent to your email address/i)
    ).toBeInTheDocument();
  });

  it('preserves non-sensitive draft values across simulated browser refresh without storing passwords', async () => {
    const user = userEvent.setup();
    const { unmount } = renderSubscribe();

    await user.type(screen.getByLabelText(/Full Name/i), 'Meera Patel');
    await user.type(screen.getByLabelText(/Email Address/i), 'meera@example.com');
    await user.type(screen.getByLabelText(/^Password/i), 'Secret123');
    await user.click(screen.getByRole('button', { name: /Indian News/i }));

    unmount();

    renderSubscribe();
    expect(screen.getByLabelText(/Full Name/i)).toHaveValue('Meera Patel');
    expect(screen.getByLabelText(/Email Address/i)).toHaveValue('meera@example.com');
    expect(screen.getByLabelText(/^Password/i)).toHaveValue('');
    expect(screen.getByRole('button', { name: /Indian News/i })).toHaveAttribute(
      'aria-pressed',
      'true'
    );
  });
});
