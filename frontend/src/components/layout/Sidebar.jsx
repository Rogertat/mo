import React, { useEffect, useState } from 'react';
import { Link } from '@tanstack/react-router';
import Logout from '../auth/Logout';

const Sidebar = () => {
  const [user, setUser] = useState({ name: 'Admin', role: 'Employee' });

  useEffect(() => {
    // Get user from localStorage
    const userStr = localStorage.getItem('user');
    console.log(userStr)
    if (userStr) {
      try {
        const userData = JSON.parse(userStr);
        setUser(userData);
      } catch (error) {
        console.error('Error parsing user data', error);
      }
    }
  }, []);

  return (
    <div className="w-64 bg-white text-white p-4 flex flex-col h-screen">
      <div className="text-xl font-bold mb-8 p-2 pb-4 text-center text-black border-b">X-DR</div>
      
      <div className="flex-1 space-y-2">
        <Link 
          to="/" 
          className="block py-2 px-4 rounded hover:bg-[#249e5e] transition-colors flex items-center"
          activeProps={{ className: "block py-2 px-4 rounded bg-[#249e5e] transition-colors flex items-center" }}
        >
          <svg xmlns="http://www.w3.org/2000/svg" className="h-5 w-5 mr-2" viewBox="0 0 20 20" fill="currentColor">
            <path d="M10.707 2.293a1 1 0 00-1.414 0l-7 7a1 1 0 001.414 1.414L4 10.414V17a1 1 0 001 1h2a1 1 0 001-1v-2a1 1 0 011-1h2a1 1 0 011 1v2a1 1 0 001 1h2a1 1 0 001-1v-6.586l.293.293a1 1 0 001.414-1.414l-7-7z" />
          </svg>
          Dashboard
        </Link>
        
        <Link 
          to="/projects" 
          className="block py-2 px-4 rounded text-gray-700 hover:text-white hover:bg-[#249e5e] transition-colors flex items-center"
          activeProps={{ className: "block py-2 px-4 rounded bg-[#249e5e] transition-colors flex items-center" }}
        >
          <svg xmlns="http://www.w3.org/2000/svg" className="h-5 w-5 mr-2" viewBox="0 0 20 20" fill="currentColor">
            <path fillRule="evenodd" d="M6 2a1 1 0 00-1 1v1H4a2 2 0 00-2 2v10a2 2 0 002 2h12a2 2 0 002-2V6a2 2 0 00-2-2h-1V3a1 1 0 10-2 0v1H7V3a1 1 0 00-1-1zm0 5a1 1 0 000 2h8a1 1 0 100-2H6z" clipRule="evenodd" />
          </svg>
          Project Module
        </Link>
        
        <Link 
          to="/settings" 
          className="block py-2 px-4 rounded text-gray-700 hover:text-white hover:bg-[#249e5e] transition-colors flex items-center"
          activeProps={{ className: "block py-2 px-4 rounded bg-[#249e5e] transition-colors flex items-center" }}
        >
          <svg xmlns="http://www.w3.org/2000/svg" className="h-5 w-5 mr-2" viewBox="0 0 20 20" fill="currentColor">
            <path fillRule="evenodd" d="M11.49 3.17c-.38-1.56-2.6-1.56-2.98 0a1.532 1.532 0 01-2.286.948c-1.372-.836-2.942.734-2.106 2.106.54.886.061 2.042-.947 2.287-1.561.379-1.561 2.6 0 2.978a1.532 1.532 0 01.947 2.287c-.836 1.372.734 2.942 2.106 2.106a1.532 1.532 0 012.287.947c.379 1.561 2.6 1.561 2.978 0a1.533 1.533 0 012.287-.947c1.372.836 2.942-.734 2.106-2.106a1.533 1.533 0 01.947-2.287c1.561-.379 1.561-2.6 0-2.978a1.532 1.532 0 01-.947-2.287c.836-1.372-.734-2.942-2.106-2.106a1.532 1.532 0 01-2.287-.947zM10 13a3 3 0 100-6 3 3 0 000 6z" clipRule="evenodd" />
          </svg>
          Change Password
        </Link>
      </div>
      
      <div className="mt-auto pt-4 border-t border-indigo-800">
        <div className="flex items-center space-x-3 p-2">
          <div className="w-10 h-10 rounded-full bg-gray-200 flex items-center justify-center">
            <span className="text-gray-600 font-medium">{user?.name ? user.name.charAt(0) : 'A'}</span>
          </div>
          <div className="flex-1">
            <div className="text-sm font-medium text-gray-700">{user?.name || 'Admin'}</div>
            <div className="text-xs text-gray-500">{user?.role || 'Employee'}</div>
          </div>
          <div>
            <Logout />
          </div>
        </div>
      </div>
    </div>
  );
};

export default Sidebar;