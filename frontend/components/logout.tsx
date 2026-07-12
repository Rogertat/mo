"use client"

import React from 'react';
import { useNavigate } from 'react-router-dom';

import { clearAuthSession } from '@/lib/auth';
import { clearDeployCredentialsSession } from '@/lib/api/approvals-api';

const Logout: React.FC = () => {
  const navigate = useNavigate();

  const handleLogout = () => {
    // Approval gate (D4): drop the server-side session credentials with the
    // login. Fire-and-forget — the token is still valid at this instant.
    void clearDeployCredentialsSession();
    clearAuthSession();
    navigate('/login');
  };

  return (
    <button
      onClick={handleLogout}
      className="flex items-center text-black hover:text-gray-600 transition-colors"
      aria-label="Logout"
    >
      <svg 
        xmlns="http://www.w3.org/2000/svg" 
        width="24" 
        height="24" 
        viewBox="0 0 24 24" 
        fill="none" 
        stroke="currentColor" 
        strokeWidth="2" 
        strokeLinecap="round" 
        strokeLinejoin="round" 
        className="lucide lucide-log-out w-5 h-5"
      >
        <path d="M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4"></path>
        <polyline points="16 17 21 12 16 7"></polyline>
        <line x1="21" x2="9" y1="12" y2="12"></line>
      </svg>
    </button>
  );
};

export default Logout;