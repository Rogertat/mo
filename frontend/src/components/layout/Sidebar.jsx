import React, { useEffect, useState } from 'react';
import { Link, useMatchRoute, useRouter } from '@tanstack/react-router';
import Logout from '../auth/Logout';

const Sidebar = () => {
  const [user, setUser] = useState({ name: 'Admin', role: 'Employee' });
  const [collapsed, setCollapsed] = useState(false);
  const matchRoute = useMatchRoute();
  const router = useRouter();

  // Check if current path is a project details page
  const isProjectDetailsPage = () => {
    const pathname = router.state.location.pathname;
    return pathname.includes('/projects/') && pathname.includes('/details');
  };

  useEffect(() => {
    // Get user from sessionStorage first, fallback to localStorage
    let userStr = sessionStorage.getItem('user');
    if (!userStr) {
      userStr = localStorage.getItem('user');
    }
    if (userStr) {
      try {
        const userData = JSON.parse(userStr);
        setUser(userData);
      } catch (error) {
        console.error('Error parsing user data', error);
      }
    }
    
    // Auto-collapse when on project details pages
    if (isProjectDetailsPage() && !collapsed) {
      setCollapsed(true);
      
      // Notify RootLayout about the auto-collapse
      window.dispatchEvent(new CustomEvent('sidebar-toggle', {
        detail: { collapsed: true }
      }));
    }
  }, [router.state.location.pathname, collapsed]);

  const toggleCollapse = () => {
    const newCollapsedState = !collapsed;
    setCollapsed(newCollapsedState);
    
    // Dispatch custom event to notify RootLayout
    window.dispatchEvent(new CustomEvent('sidebar-toggle', {
      detail: { collapsed: newCollapsedState }
    }));
  };

  return (
    <div className={`bg-white text-white fixed h-screen border-r border-[#d3d3d3] overflow-hidden transition-all duration-300 ${collapsed ? 'w-16' : 'w-64'}`}>
      <div className="flex flex-col h-full">
        <div className={`font-bold mb-4 p-2 pb-4 text-center text-black border-b flex items-center justify-between ${collapsed ? 'text-lg' : 'text-xl'}`}>
          {!collapsed && <span>Xelera</span>}
          {collapsed && <span className="mx-auto">X</span>}
          <button 
            onClick={toggleCollapse} 
            className="text-gray-600 hover:text-gray-800 focus:outline-none"
          >
            {collapsed ? (
              <svg xmlns="http://www.w3.org/2000/svg" className="h-5 w-5" viewBox="0 0 20 20" fill="currentColor">
                <path fillRule="evenodd" d="M7.293 14.707a1 1 0 010-1.414L10.586 10 7.293 6.707a1 1 0 011.414-1.414l4 4a1 1 0 010 1.414l-4 4a1 1 0 01-1.414 0z" clipRule="evenodd" />
              </svg>
            ) : (
              <svg xmlns="http://www.w3.org/2000/svg" className="h-5 w-5" viewBox="0 0 20 20" fill="currentColor">
                <path fillRule="evenodd" d="M12.707 5.293a1 1 0 010 1.414L9.414 10l3.293 3.293a1 1 0 01-1.414 1.414l-4-4a1 1 0 010-1.414l4-4a1 1 0 011.414 0z" clipRule="evenodd" />
              </svg>
            )}
          </button>
        </div>

        <div className={`flex-1 space-y-2 ${collapsed ? 'px-2' : 'p-4'}`}>
          <Link
            to="/"
            className={`py-2 ${collapsed ? 'px-2 justify-center' : 'px-4'} text-gray-600 hover:text-white rounded hover:bg-[#249e5e] transition-colors flex items-center`}
            activeProps={{ className: `block py-2 ${collapsed ? 'px-2 justify-center' : 'px-4'} text-white rounded bg-[#249e5e] transition-colors flex items-center` }}
          >
            <svg xmlns="http://www.w3.org/2000/svg" className={`h-5 w-5 ${collapsed ? '' : 'mr-2'}`} viewBox="0 0 20 20" fill="currentColor">
              <path d="M10.707 2.293a1 1 0 00-1.414 0l-7 7a1 1 0 001.414 1.414L4 10.414V17a1 1 0 001 1h2a1 1 0 001-1v-2a1 1 0 011-1h2a1 1 0 011 1v2a1 1 0 001 1h2a1 1 0 001-1v-6.586l.293.293a1 1 0 001.414-1.414l-7-7z" />
            </svg>
            {!collapsed && "All Projects"}
          </Link>

          <Link
            to="/projects"
            className={`py-2 ${collapsed ? 'px-2 justify-center' : 'px-4'} rounded text-gray-700 hover:text-white hover:bg-[#249e5e] transition-colors flex items-center`}
            activeProps={{ className: `block py-2 ${collapsed ? 'px-2 justify-center' : 'px-4'} rounded bg-[#249e5e] text-white transition-colors flex items-center` }}
          >
            <svg xmlns="http://www.w3.org/2000/svg" className={`h-5 w-5 ${collapsed ? '' : 'mr-2'}`} viewBox="0 0 20 20" fill="currentColor">
              <path fillRule="evenodd" d="M6 2a1 1 0 00-1 1v1H4a2 2 0 00-2 2v10a2 2 0 002 2h12a2 2 0 002-2V6a2 2 0 00-2-2h-1V3a1 1 0 10-2 0v1H7V3a1 1 0 00-1-1zm0 5a1 1 0 000 2h8a1 1 0 100-2H6z" clipRule="evenodd" />
            </svg>
            {!collapsed && "XDR"}
          </Link>

          {user?.role === 'admin' && (
            <a
              href="http://10.100.21.159:8000/admin/login"
              target="_blank"
              rel="noopener noreferrer"
              className={`py-2 ${collapsed ? 'px-2 justify-center' : 'px-4'} rounded text-gray-700 hover:text-white hover:bg-[#249e5e] transition-colors flex items-center`}
            >
              <svg xmlns="http://www.w3.org/2000/svg" className={`h-5 w-5 ${collapsed ? '' : 'mr-2'}`} viewBox="0 0 20 20" fill="currentColor">
                <path fillRule="evenodd" d="M11.49 3.17c-.38-1.56-2.6-1.56-2.98 0a1.532 1.532 0 01-2.286.948c-1.372-.836-2.942.734-2.106 2.106.54.886.061 2.042-.947 2.287-1.561.379-1.561 2.6 0 2.978a1.532 1.532 0 01.947 2.287c-.836 1.372.734 2.942 2.106 2.106a1.532 1.532 0 012.287.947c.379 1.561 2.6 1.561 2.978 0a1.533 1.533 0 012.287-.947c1.372.836 2.942-.734 2.106-2.106a1.533 1.533 0 01.947-2.287c1.561-.379 1.561-2.6 0-2.978a1.532 1.532 0 01-.947-2.287c.836-1.372-.734-2.942-2.106-2.106a1.532 1.532 0 01-2.287-.947zM10 13a3 3 0 100-6 3 3 0 000 6z" clipRule="evenodd" />
              </svg>
              {!collapsed && "Admin Dashboard"}
            </a>
          )}
        </div>

        {/* <div className="mt-auto px-4 py-3 border-t border-[#d3d3d3]">
          <div className={`flex items-center ${collapsed ? 'justify-center px-0' : 'space-x-3 p-2'}`}>
            <div className="w-10 h-10 rounded-full bg-gray-200 flex items-center justify-center">
              <span className="text-gray-600 font-semibold">{user?.name ? user.name.charAt(0) : 'A'}</span>
            </div>
            {!collapsed && (
              <>
                <div className="flex-1">
                  <div className="text-sm font-medium text-gray-700">{user?.name || 'Admin'}</div>
                  <div className="text-xs text-gray-500">{user?.role || 'Employee'}</div>
                </div>
                <div>
                  <Logout />
                </div>
              </>
            )}
          </div>
        </div> */}

<div className={`mt-auto py-3 border-t border-[#d3d3d3] ${collapsed ? 'px-2' : 'px-4'}`}>
  <div className={`flex items-center ${collapsed ? 'justify-center' : 'space-x-3 p-2'}`}>
    <div className="w-10 h-10 rounded-full bg-gray-200 flex items-center justify-center flex-shrink-0">
      <span className="text-gray-600 font-semibold text-sm">
        {user?.name ? user.name.charAt(0).toUpperCase() : 'A'}
      </span>
    </div>
    {!collapsed && (
      <>
        <div className="flex-1 min-w-0">
          <div className="text-sm font-medium text-gray-700 truncate">
            {user?.name || 'Admin'}
          </div>
          <div className="text-xs text-gray-500 truncate">
            {user?.role || 'Employee'}
          </div>
        </div>
        <div className="flex-shrink-0">
          <Logout />
        </div>
      </>
    )}
  </div>
</div>
      </div>
    </div>
  );
};

export default Sidebar;