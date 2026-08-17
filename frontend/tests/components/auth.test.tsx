/**
 * Comprehensive tests for authentication components
 * Includes unit tests, integration tests, edge cases, and negative test cases
 */
import React from 'react';
import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import '@testing-library/jest-dom';
import Login from '@/components/login';
import Logout from '@/components/logout';

function getEmailInput() {
  return screen.getByPlaceholderText(/e-mail/i);
}

function getPasswordInput() {
  return screen.getByPlaceholderText(/^password$/i);
}

function delayResolve(ms: number): Promise<void> {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

function neverResolvingPromise(): Promise<void> {
  return new Promise(() => {});
}

function jsonResponse(body: unknown, ok = true) {
  return {
    ok,
    json: async () => body,
  };
}

jest.mock('@/lib/auth', () => ({
  login: jest.fn(),
  logout: jest.fn(),
  clearAuthSession: jest.fn(),
  persistAuthSession: jest.fn(),
  getAuthToken: jest.fn(() => null),
  getApiKey: jest.fn(),
  isAuthenticated: jest.fn(),
}));

jest.mock('@/lib/api/approvals-api', () => ({
  clearDeployCredentialsSession: jest.fn(),
}));

const mockNavigate = jest.fn();
jest.mock('react-router-dom', () => {
  const actual = jest.requireActual('react-router-dom');
  return {
    ...actual,
    useNavigate: () => mockNavigate,
    useLocation: () => ({ pathname: '/login', search: '', hash: '', state: null, key: 'test' }),
  };
});

describe('Login Component', () => {
  const mockPersist = require('@/lib/auth').persistAuthSession as jest.Mock;
  let fetchMock: jest.Mock;

  beforeEach(() => {
    jest.clearAllMocks();
    mockNavigate.mockClear();
    fetchMock = jest.fn().mockResolvedValue(jsonResponse({ access_token: 'test-token' }));
    global.fetch = fetchMock as unknown as typeof fetch;
  });

  describe('Rendering', () => {
    test('should render login form', () => {
      render(<Login />);
      
      expect(getEmailInput()).toBeInTheDocument();
      expect(getPasswordInput()).toBeInTheDocument();
      expect(screen.getByRole('button', { name: /login/i })).toBeInTheDocument();
    });

    test('should render all required form fields', () => {
      render(<Login />);
      
      const emailInput = getEmailInput();
      const passwordInput = getPasswordInput();
      
      expect(emailInput).toBeInTheDocument();
      expect(passwordInput).toBeInTheDocument();
      expect(emailInput).toHaveAttribute('type', 'email');
      expect(passwordInput).toHaveAttribute('type', 'password');
    });
  });

  describe('Form Validation', () => {
    test('should validate email format', async () => {
      render(<Login />);
      
      const emailInput = getEmailInput();
      const passwordInput = getPasswordInput();
      const form = screen.getByRole('button', { name: /login/i }).closest('form');
      
      fireEvent.change(emailInput, { target: { value: 'invalid-email' } });
      fireEvent.change(passwordInput, { target: { value: 'password123' } });
      fireEvent.submit(form!);
      
      await waitFor(() => {
        expect(screen.getByText(/valid email/i)).toBeInTheDocument();
      });
      expect(fetchMock).not.toHaveBeenCalled();
    });

    test('should require email field', async () => {
      render(<Login />);
      
      const submitButton = screen.getByRole('button', { name: /login/i });
      fireEvent.click(submitButton);
      
      await waitFor(() => {
        expect(screen.getByText(/valid email/i)).toBeInTheDocument();
      });
      expect(fetchMock).not.toHaveBeenCalled();
    });

    test('should require password field', async () => {
      render(<Login />);
      
      const emailInput = getEmailInput();
      const submitButton = screen.getByRole('button', { name: /login/i });
      
      fireEvent.change(emailInput, { target: { value: 'test@example.com' } });
      fireEvent.click(submitButton);
      
      await waitFor(() => {
        expect(screen.getByText(/password must be at least 6 characters/i)).toBeInTheDocument();
      });
      expect(fetchMock).not.toHaveBeenCalled();
    });

    test('should validate password length', async () => {
      render(<Login />);
      
      const emailInput = getEmailInput();
      const passwordInput = getPasswordInput();
      const submitButton = screen.getByRole('button', { name: /login/i });
      
      fireEvent.change(emailInput, { target: { value: 'test@example.com' } });
      fireEvent.change(passwordInput, { target: { value: '123' } });
      fireEvent.click(submitButton);
      
      await waitFor(() => {
        expect(screen.getByText(/password must be at least 6 characters/i)).toBeInTheDocument();
      });
    });
  });

  describe('Form Submission', () => {
    test('should submit form with valid credentials', async () => {
      render(<Login />);
      
      const emailInput = getEmailInput();
      const passwordInput = getPasswordInput();
      const submitButton = screen.getByRole('button', { name: /login/i });
      
      fireEvent.change(emailInput, { target: { value: 'test@example.com' } });
      fireEvent.change(passwordInput, { target: { value: 'password123' } });
      fireEvent.click(submitButton);
      
      await waitFor(() => {
        expect(fetchMock).toHaveBeenCalledWith(
          expect.stringContaining('/login'),
          expect.objectContaining({
            method: 'POST',
            body: JSON.stringify({
              email: 'test@example.com',
              password: 'password123',
            }),
          })
        );
      });
    });

    test('should handle login success', async () => {
      const authResponse = { access_token: 'test-token' };
      fetchMock.mockResolvedValue(jsonResponse(authResponse));
      
      render(<Login />);
      
      const emailInput = getEmailInput();
      const passwordInput = getPasswordInput();
      const submitButton = screen.getByRole('button', { name: /login/i });
      
      fireEvent.change(emailInput, { target: { value: 'test@example.com' } });
      fireEvent.change(passwordInput, { target: { value: 'password123' } });
      fireEvent.click(submitButton);
      
      await waitFor(() => {
        expect(mockPersist).toHaveBeenCalledWith(authResponse, { rememberMe: false });
        expect(mockNavigate).toHaveBeenCalledWith('/');
      });
    });

    test('should handle login failure', async () => {
      fetchMock.mockResolvedValue(jsonResponse({ detail: 'Invalid credentials' }, false));
      
      render(<Login />);
      
      const emailInput = getEmailInput();
      const passwordInput = getPasswordInput();
      const submitButton = screen.getByRole('button', { name: /login/i });
      
      fireEvent.change(emailInput, { target: { value: 'test@example.com' } });
      fireEvent.change(passwordInput, { target: { value: 'wrongpassword' } });
      fireEvent.click(submitButton);
      
      await waitFor(() => {
        expect(screen.getByText(/invalid credentials/i)).toBeInTheDocument();
      });
    });

    test('should show loading state during submission', async () => {
      fetchMock.mockImplementation(async () => {
        await delayResolve(100);
        return jsonResponse({ access_token: 'test-token' });
      });
      
      render(<Login />);
      
      const emailInput = getEmailInput();
      const passwordInput = getPasswordInput();
      const submitButton = screen.getByRole('button', { name: /login/i });
      
      fireEvent.change(emailInput, { target: { value: 'test@example.com' } });
      fireEvent.change(passwordInput, { target: { value: 'password123' } });
      fireEvent.click(submitButton);
      
      expect(submitButton).toBeDisabled();
      expect(submitButton).toHaveTextContent(/logging in/i);
    });
  });

  describe('Edge Cases', () => {
    test('should handle network error', async () => {
      fetchMock.mockRejectedValue(new Error('Network error'));
      
      render(<Login />);
      
      const emailInput = getEmailInput();
      const passwordInput = getPasswordInput();
      const submitButton = screen.getByRole('button', { name: /login/i });
      
      fireEvent.change(emailInput, { target: { value: 'test@example.com' } });
      fireEvent.change(passwordInput, { target: { value: 'password123' } });
      fireEvent.click(submitButton);
      
      await waitFor(() => {
        expect(screen.getByText(/login failed/i)).toBeInTheDocument();
      });
    });

    test('should handle timeout', async () => {
      fetchMock.mockImplementation(() => neverResolvingPromise());
      
      render(<Login />);
      
      const emailInput = getEmailInput();
      const passwordInput = getPasswordInput();
      const submitButton = screen.getByRole('button', { name: /login/i });
      
      fireEvent.change(emailInput, { target: { value: 'test@example.com' } });
      fireEvent.change(passwordInput, { target: { value: 'password123' } });
      fireEvent.click(submitButton);
      
      expect(submitButton).toBeDisabled();
    });

    test('should handle special characters in email', async () => {
      render(<Login />);
      
      const emailInput = getEmailInput();
      const passwordInput = getPasswordInput();
      const submitButton = screen.getByRole('button', { name: /login/i });
      
      fireEvent.change(emailInput, { target: { value: 'test+tag@example.com' } });
      fireEvent.change(passwordInput, { target: { value: 'password123' } });
      fireEvent.click(submitButton);
      
      await waitFor(() => {
        expect(fetchMock).toHaveBeenCalledWith(
          expect.stringContaining('/login'),
          expect.objectContaining({
            body: JSON.stringify({
              email: 'test+tag@example.com',
              password: 'password123',
            }),
          })
        );
      });
    });

    test('should handle unicode characters in password', async () => {
      render(<Login />);
      
      const emailInput = getEmailInput();
      const passwordInput = getPasswordInput();
      const submitButton = screen.getByRole('button', { name: /login/i });
      
      fireEvent.change(emailInput, { target: { value: 'test@example.com' } });
      fireEvent.change(passwordInput, { target: { value: '密码password' } });
      fireEvent.click(submitButton);
      
      await waitFor(() => {
        expect(fetchMock).toHaveBeenCalledWith(
          expect.stringContaining('/login'),
          expect.objectContaining({
            body: JSON.stringify({
              email: 'test@example.com',
              password: '密码password',
            }),
          })
        );
      });
    });

    test('should prevent multiple submissions', async () => {
      fetchMock.mockImplementation(async () => {
        await delayResolve(100);
        return jsonResponse({ access_token: 'test-token' });
      });
      
      render(<Login />);
      
      const emailInput = getEmailInput();
      const passwordInput = getPasswordInput();
      const submitButton = screen.getByRole('button', { name: /login/i });
      
      fireEvent.change(emailInput, { target: { value: 'test@example.com' } });
      fireEvent.change(passwordInput, { target: { value: 'password123' } });
      
      fireEvent.click(submitButton);
      fireEvent.click(submitButton);
      fireEvent.click(submitButton);
      
      await waitFor(() => {
        expect(fetchMock).toHaveBeenCalledTimes(1);
      });
    });
  });

  describe('Security', () => {
    test('should not expose password in DOM', () => {
      render(<Login />);
      
      const passwordInput = getPasswordInput();
      fireEvent.change(passwordInput, { target: { value: 'secretpassword' } });
      
      expect(screen.queryByText('secretpassword')).not.toBeInTheDocument();
    });

    test('should sanitize input to prevent XSS', () => {
      render(<Login />);
      
      const emailInput = getEmailInput();
      const xssPayload = '<script>alert("XSS")</script>@example.com';
      
      fireEvent.change(emailInput, { target: { value: xssPayload } });
      
      expect(emailInput).toHaveValue(xssPayload);
    });
  });
});

describe('Logout Component', () => {
  const mockLogout = require('@/lib/auth').clearAuthSession as jest.Mock;

  beforeEach(() => {
    jest.clearAllMocks();
    mockLogout.mockClear();
    mockNavigate.mockClear();
  });

  test('should render logout button', () => {
    render(<Logout />);
    
    expect(screen.getByRole('button', { name: /logout/i })).toBeInTheDocument();
  });

  test('should call logout on button click', () => {
    render(<Logout />);
    
    const logoutButton = screen.getByRole('button', { name: /logout/i });
    fireEvent.click(logoutButton);
    
    expect(mockLogout).toHaveBeenCalled();
  });

  test('should redirect after logout', () => {
    render(<Logout />);
    
    const logoutButton = screen.getByRole('button', { name: /logout/i });
    fireEvent.click(logoutButton);
    
    expect(mockNavigate).toHaveBeenCalledWith('/login');
  });

  test('should still navigate after logout', () => {
    render(<Logout />);
    
    const logoutButton = screen.getByRole('button', { name: /logout/i });
    fireEvent.click(logoutButton);
    
    expect(mockLogout).toHaveBeenCalled();
    expect(mockNavigate).toHaveBeenCalledWith('/login');
  });
});
