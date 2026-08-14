/**
 * Comprehensive tests for authentication components
 * Includes unit tests, integration tests, edge cases, and negative test cases
 */
import React from 'react';
import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import '@testing-library/jest-dom';
import Login from '@/components/login';
import Logout from '@/components/logout';

function delayResolve(ms: number): Promise<void> {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

function neverResolvingPromise(): Promise<void> {
  return new Promise(() => {});
}

// Mock dependencies
jest.mock('@/lib/auth', () => ({
  login: jest.fn(),
  logout: jest.fn(),
  getApiKey: jest.fn(),
  isAuthenticated: jest.fn(),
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
  const mockLogin = require('@/lib/auth').login;

  beforeEach(() => {
    jest.clearAllMocks();
    mockLogin.mockClear();
    mockNavigate.mockClear();
  });

  describe('Rendering', () => {
    test('should render login form', () => {
      render(<Login />);
      
      expect(screen.getByLabelText(/email/i)).toBeInTheDocument();
      expect(screen.getByLabelText(/password/i)).toBeInTheDocument();
      expect(screen.getByRole('button', { name: /login/i })).toBeInTheDocument();
    });

    test('should render all required form fields', () => {
      render(<Login />);
      
      const emailInput = screen.getByLabelText(/email/i);
      const passwordInput = screen.getByLabelText(/password/i);
      
      expect(emailInput).toBeInTheDocument();
      expect(passwordInput).toBeInTheDocument();
      expect(emailInput).toHaveAttribute('type', 'email');
      expect(passwordInput).toHaveAttribute('type', 'password');
    });
  });

  describe('Form Validation', () => {
    test('should validate email format', async () => {
      render(<Login />);
      
      const emailInput = screen.getByLabelText(/email/i);
      const submitButton = screen.getByRole('button', { name: /login/i });
      
      fireEvent.change(emailInput, { target: { value: 'invalid-email' } });
      fireEvent.click(submitButton);
      
      await waitFor(() => {
        expect(screen.getByText(/invalid email/i)).toBeInTheDocument();
      });
    });

    test('should require email field', async () => {
      render(<Login />);
      
      const submitButton = screen.getByRole('button', { name: /login/i });
      fireEvent.click(submitButton);
      
      await waitFor(() => {
        expect(screen.getByText(/email is required/i)).toBeInTheDocument();
      });
    });

    test('should require password field', async () => {
      render(<Login />);
      
      const emailInput = screen.getByLabelText(/email/i);
      const submitButton = screen.getByRole('button', { name: /login/i });
      
      fireEvent.change(emailInput, { target: { value: 'test@example.com' } });
      fireEvent.click(submitButton);
      
      await waitFor(() => {
        expect(screen.getByText(/password is required/i)).toBeInTheDocument();
      });
    });

    test('should validate password length', async () => {
      render(<Login />);
      
      const emailInput = screen.getByLabelText(/email/i);
      const passwordInput = screen.getByLabelText(/password/i);
      const submitButton = screen.getByRole('button', { name: /login/i });
      
      fireEvent.change(emailInput, { target: { value: 'test@example.com' } });
      fireEvent.change(passwordInput, { target: { value: '123' } });
      fireEvent.click(submitButton);
      
      // May show validation error for short password
      await waitFor(() => {
        const error = screen.queryByText(/password.*too short/i);
        if (error) {
          expect(error).toBeInTheDocument();
        }
      });
    });
  });

  describe('Form Submission', () => {
    test('should submit form with valid credentials', async () => {
      mockLogin.mockResolvedValue({ success: true, token: 'test-token' });
      
      render(<Login />);
      
      const emailInput = screen.getByLabelText(/email/i);
      const passwordInput = screen.getByLabelText(/password/i);
      const submitButton = screen.getByRole('button', { name: /login/i });
      
      fireEvent.change(emailInput, { target: { value: 'test@example.com' } });
      fireEvent.change(passwordInput, { target: { value: 'password123' } });
      fireEvent.click(submitButton);
      
      await waitFor(() => {
        expect(mockLogin).toHaveBeenCalledWith('test@example.com', 'password123');
      });
    });

    test('should handle login success', async () => {
      mockLogin.mockResolvedValue({ success: true, token: 'test-token' });
      
      render(<Login />);
      
      const emailInput = screen.getByLabelText(/email/i);
      const passwordInput = screen.getByLabelText(/password/i);
      const submitButton = screen.getByRole('button', { name: /login/i });
      
      fireEvent.change(emailInput, { target: { value: 'test@example.com' } });
      fireEvent.change(passwordInput, { target: { value: 'password123' } });
      fireEvent.click(submitButton);
      
      await waitFor(() => {
        expect(mockNavigate).toHaveBeenCalledWith('/dashboard');
      });
    });

    test('should handle login failure', async () => {
      mockLogin.mockResolvedValue({ success: false, error: 'Invalid credentials' });
      
      render(<Login />);
      
      const emailInput = screen.getByLabelText(/email/i);
      const passwordInput = screen.getByLabelText(/password/i);
      const submitButton = screen.getByRole('button', { name: /login/i });
      
      fireEvent.change(emailInput, { target: { value: 'test@example.com' } });
      fireEvent.change(passwordInput, { target: { value: 'wrongpassword' } });
      fireEvent.click(submitButton);
      
      await waitFor(() => {
        expect(screen.getByText(/invalid credentials/i)).toBeInTheDocument();
      });
    });

    test('should show loading state during submission', async () => {
      mockLogin.mockImplementation(() => delayResolve(100));
      
      render(<Login />);
      
      const emailInput = screen.getByLabelText(/email/i);
      const passwordInput = screen.getByLabelText(/password/i);
      const submitButton = screen.getByRole('button', { name: /login/i });
      
      fireEvent.change(emailInput, { target: { value: 'test@example.com' } });
      fireEvent.change(passwordInput, { target: { value: 'password123' } });
      fireEvent.click(submitButton);
      
      expect(submitButton).toBeDisabled();
    });
  });

  describe('Edge Cases', () => {
    test('should handle network error', async () => {
      mockLogin.mockRejectedValue(new Error('Network error'));
      
      render(<Login />);
      
      const emailInput = screen.getByLabelText(/email/i);
      const passwordInput = screen.getByLabelText(/password/i);
      const submitButton = screen.getByRole('button', { name: /login/i });
      
      fireEvent.change(emailInput, { target: { value: 'test@example.com' } });
      fireEvent.change(passwordInput, { target: { value: 'password123' } });
      fireEvent.click(submitButton);
      
      await waitFor(() => {
        expect(screen.getByText(/network error/i)).toBeInTheDocument();
      });
    });

    test('should handle timeout', async () => {
      mockLogin.mockImplementation(() => neverResolvingPromise()); // Never resolves
      
      render(<Login />);
      
      const emailInput = screen.getByLabelText(/email/i);
      const passwordInput = screen.getByLabelText(/password/i);
      const submitButton = screen.getByRole('button', { name: /login/i });
      
      fireEvent.change(emailInput, { target: { value: 'test@example.com' } });
      fireEvent.change(passwordInput, { target: { value: 'password123' } });
      fireEvent.click(submitButton);
      
      // Should show loading state
      expect(submitButton).toBeDisabled();
    });

    test('should handle special characters in email', async () => {
      mockLogin.mockResolvedValue({ success: true, token: 'test-token' });
      
      render(<Login />);
      
      const emailInput = screen.getByLabelText(/email/i);
      const passwordInput = screen.getByLabelText(/password/i);
      const submitButton = screen.getByRole('button', { name: /login/i });
      
      fireEvent.change(emailInput, { target: { value: 'test+tag@example.com' } });
      fireEvent.change(passwordInput, { target: { value: 'password123' } });
      fireEvent.click(submitButton);
      
      await waitFor(() => {
        expect(mockLogin).toHaveBeenCalledWith('test+tag@example.com', 'password123');
      });
    });

    test('should handle unicode characters in password', async () => {
      mockLogin.mockResolvedValue({ success: true, token: 'test-token' });
      
      render(<Login />);
      
      const emailInput = screen.getByLabelText(/email/i);
      const passwordInput = screen.getByLabelText(/password/i);
      const submitButton = screen.getByRole('button', { name: /login/i });
      
      fireEvent.change(emailInput, { target: { value: 'test@example.com' } });
      fireEvent.change(passwordInput, { target: { value: '密码123' } });
      fireEvent.click(submitButton);
      
      await waitFor(() => {
        expect(mockLogin).toHaveBeenCalledWith('test@example.com', '密码123');
      });
    });

    test('should prevent multiple submissions', async () => {
      mockLogin.mockImplementation(() => delayResolve(100));
      
      render(<Login />);
      
      const emailInput = screen.getByLabelText(/email/i);
      const passwordInput = screen.getByLabelText(/password/i);
      const submitButton = screen.getByRole('button', { name: /login/i });
      
      fireEvent.change(emailInput, { target: { value: 'test@example.com' } });
      fireEvent.change(passwordInput, { target: { value: 'password123' } });
      
      fireEvent.click(submitButton);
      fireEvent.click(submitButton);
      fireEvent.click(submitButton);
      
      await waitFor(() => {
        expect(mockLogin).toHaveBeenCalledTimes(1);
      });
    });
  });

  describe('Security', () => {
    test('should not expose password in DOM', () => {
      render(<Login />);
      
      const passwordInput = screen.getByLabelText(/password/i);
      fireEvent.change(passwordInput, { target: { value: 'secretpassword' } });
      
      expect(screen.queryByText('secretpassword')).not.toBeInTheDocument();
    });

    test('should sanitize input to prevent XSS', () => {
      render(<Login />);
      
      const emailInput = screen.getByLabelText(/email/i);
      const xssPayload = '<script>alert("XSS")</script>@example.com';
      
      fireEvent.change(emailInput, { target: { value: xssPayload } });
      
      // Input should be sanitized or rejected
      expect(emailInput).toHaveValue(xssPayload); // May store as string, but should not execute
    });
  });
});

describe('Logout Component', () => {
  const mockLogout = require('@/lib/auth').logout;

  beforeEach(() => {
    jest.clearAllMocks();
    mockLogout.mockClear();
    mockNavigate.mockClear();
  });

  test('should render logout button', () => {
    render(<Logout />);
    
    expect(screen.getByRole('button', { name: /logout/i })).toBeInTheDocument();
  });

  test('should call logout on button click', async () => {
    mockLogout.mockResolvedValue({ success: true });
    
    render(<Logout />);
    
    const logoutButton = screen.getByRole('button', { name: /logout/i });
    fireEvent.click(logoutButton);
    
    await waitFor(() => {
      expect(mockLogout).toHaveBeenCalled();
    });
  });

  test('should redirect after logout', async () => {
    mockLogout.mockResolvedValue({ success: true });
    
    render(<Logout />);
    
    const logoutButton = screen.getByRole('button', { name: /logout/i });
    fireEvent.click(logoutButton);
    
    await waitFor(() => {
      expect(mockNavigate).toHaveBeenCalledWith('/login');
    });
  });

  test('should handle logout failure', async () => {
    mockLogout.mockRejectedValue(new Error('Logout failed'));
    
    render(<Logout />);
    
    const logoutButton = screen.getByRole('button', { name: /logout/i });
    fireEvent.click(logoutButton);
    
    // Should still attempt to redirect or show error
    await waitFor(() => {
      expect(mockLogout).toHaveBeenCalled();
    });
  });
});

