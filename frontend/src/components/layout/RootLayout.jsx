import React, { useEffect, useState } from 'react';
import { Outlet, useNavigate, useRouter } from '@tanstack/react-router';
import Sidebar from './Sidebar';

const RootLayout = () => {
  const navigate = useNavigate();
  const router = useRouter();
  const [sidebarCollapsed, setSidebarCollapsed] = useState(false);

  // Check if current path is a project details page
  const isProjectDetailsPage = () => {
    const pathname = router.state.location.pathname;
    return pathname.includes('/projects/') && pathname.includes('/details');
  };

  // Check authentication on mount
  useEffect(() => {
    const authToken = localStorage.getItem('authToken');
    if (!authToken) {
      // Redirect to login if not authenticated
      navigate({ to: '/login' });
    }
    
    // Check if on project details page
    setSidebarCollapsed(isProjectDetailsPage());
  }, [navigate, router.state.location.pathname]);

  // Listen for custom event from Sidebar component
  useEffect(() => {
    const handleSidebarToggle = (e) => {
      setSidebarCollapsed(e.detail.collapsed);
    };
    
    window.addEventListener('sidebar-toggle', handleSidebarToggle);
    
    return () => {
      window.removeEventListener('sidebar-toggle', handleSidebarToggle);
    };
  }, []);

  return (
    <div className="flex min-h-screen bg-gray-100">
      <Sidebar />
      <div className={`flex-1 transition-all duration-300 ${sidebarCollapsed ? 'ml-16' : 'ml-64'} w-full`}>
        <Outlet />
      </div>
    </div>
  );
};

export default RootLayout;