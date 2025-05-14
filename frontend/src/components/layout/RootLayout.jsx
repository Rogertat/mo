import React, { useEffect } from 'react';
import { Outlet, useNavigate } from '@tanstack/react-router';
import Sidebar from './Sidebar';
import Dashboard from '../dashboard/Dashboard';

const RootLayout = () => {
  const navigate = useNavigate();

  // Check authentication on mount
  useEffect(() => {
    const authToken = localStorage.getItem('authToken');
    if (!authToken) {
      // Redirect to login if not authenticated
      navigate({ to: '/login' });
    }
  }, [navigate]);

  return (
    <div className="flex min-h-screen bg-gray-100">
      <Sidebar />
      <div className="flex-1 test">
        <Dashboard />
      </div>
    </div>
  );
};

export default RootLayout;