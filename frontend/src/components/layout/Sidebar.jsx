import React, { useEffect, useState } from 'react';
import { Link } from '@tanstack/react-router';
import Logout from '../auth/Logout';

const Sidebar = () => {
  const [user, setUser] = useState({ name: 'Admin', role: 'Employee' });

  useEffect(() => {
    // Get user from localStorage
    const userStr = localStorage.getItem('user');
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
    <div className="w-64 bg-white text-white fixed h-screen border-r border-[#d3d3d3] overflow-hidden">
      <div className="flex flex-col h-full">
        <div className="text-xl font-bold mb-4 p-2 pb-4 text-center text-black border-b">Xelera</div>

        <div className="flex-1 space-y-2 p-4">
          <Link
            to="/"
            className="py-2 px-4 text-gray-600 hover:text-white rounded hover:bg-[#249e5e] transition-colors flex items-center"
            activeProps={{ className: "block py-2 px-4 text-white rounded bg-[#249e5e] transition-colors flex items-center" }}
          >
            <svg xmlns="http://www.w3.org/2000/svg" className="h-5 w-5 mr-2" viewBox="0 0 20 20" fill="currentColor">
              <path d="M10.707 2.293a1 1 0 00-1.414 0l-7 7a1 1 0 001.414 1.414L4 10.414V17a1 1 0 001 1h2a1 1 0 001-1v-2a1 1 0 011-1h2a1 1 0 011 1v2a1 1 0 001 1h2a1 1 0 001-1v-6.586l.293.293a1 1 0 001.414-1.414l-7-7z" />
            </svg>
            All Projects
          </Link>

          <Link
            to="/projects"
            className="py-2 px-4 rounded text-gray-700 hover:text-white hover:bg-[#249e5e] transition-colors flex items-center"
            activeProps={{ className: "block py-2 px-4 rounded bg-[#249e5e] text-white transition-colors flex items-center" }}
          >
            <svg xmlns="http://www.w3.org/2000/svg" className="h-5 w-5 mr-2" viewBox="0 0 20 20" fill="currentColor">
              <path fillRule="evenodd" d="M6 2a1 1 0 00-1 1v1H4a2 2 0 00-2 2v10a2 2 0 002 2h12a2 2 0 002-2V6a2 2 0 00-2-2h-1V3a1 1 0 10-2 0v1H7V3a1 1 0 00-1-1zm0 5a1 1 0 000 2h8a1 1 0 100-2H6z" clipRule="evenodd" />
            </svg>
            XDR
          </Link>
{/* 
          <Link
            to="/#"
            className="py-2 px-4 rounded text-gray-700 hover:text-white hover:bg-[#249e5e] transition-colors flex items-center"
            activeProps={{ className: "block py-2 px-4 rounded bg-[#249e5e] transition-colors flex items-center" }}
          >
            <svg xmlns="http://www.w3.org/2000/svg" className="h-5 w-5 mr-2" viewBox="0 0 20 20" fill="currentColor">
              <path d="M17.707 10.293l-7-7A1 1 0 009.586 3H4a1 1 0 00-1 1v5.586a1 1 0 00.293.707l7 7a1 1 0 001.414 0l6-6a1 1 0 000-1.414zM6.5 7a1.5 1.5 0 110-3 1.5 1.5 0 010 3z" />
            </svg>
            TagXpert
          </Link>

          <Link
            to="/#"
            className="py-2 px-4 rounded text-gray-700 hover:text-white hover:bg-[#249e5e] transition-colors flex items-center"
            activeProps={{ className: "block py-2 px-4 rounded bg-[#249e5e] transition-colors flex items-center" }}
          >
            <svg xmlns="http://www.w3.org/2000/svg" className="h-5 w-5 mr-2" viewBox="0 0 20 20" fill="currentColor">
              <path d="M4 3a2 2 0 012-2h8a2 2 0 012 2v2H4V3zM4 7h12v2H4V7zm0 4h12v2H4v-2zm0 4h12v2H4v-2z" />
            </svg>
            Xrapper
          </Link>

          <Link
            to="/#"
            className="py-2 px-4 rounded text-gray-700 hover:text-white hover:bg-[#249e5e] transition-colors flex items-center"
            activeProps={{ className: "block py-2 px-4 rounded bg-[#249e5e] transition-colors flex items-center" }}
          >
            <svg xmlns="http://www.w3.org/2000/svg" className="h-5 w-5 mr-2" viewBox="0 0 20 20" fill="currentColor">
              <path fillRule="evenodd" d="M10 18a8 8 0 100-16 8 8 0 000 16zm2.707-11.707a1 1 0 00-1.414 0L8 9.586 6.707 8.293a1 1 0 00-1.414 1.414l2 2a1 1 0 001.414 0l4-4a1 1 0 000-1.414z" clipRule="evenodd" />
            </svg>
            Xplore
          </Link>

          <Link
            to="/#"
            className="py-2 px-4 rounded text-gray-700 hover:text-white hover:bg-[#249e5e] transition-colors flex items-center"
            activeProps={{ className: "block py-2 px-4 rounded bg-[#249e5e] transition-colors flex items-center" }}
          >
            <svg xmlns="http://www.w3.org/2000/svg" className="h-5 w-5 mr-2" viewBox="0 0 20 20" fill="currentColor">
              <path d="M13 7a3 3 0 11-6 0 3 3 0 016 0zm-7.53 1.06A5.97 5.97 0 004 10a6 6 0 0012 0 5.97 5.97 0 00-1.47-1.94 1.5 1.5 0 10-2.06 2.06A3.99 3.99 0 0110 14a3.99 3.99 0 01-2.47-.88 1.5 1.5 0 10-2.06-2.06z" />
            </svg>
            Xyndicate
          </Link> */}
        </div>

        <div className="mt-auto px-4 py-3 border-t border-[#d3d3d3]">
          <div className="flex items-center space-x-3 p-2">
            <div className="w-10 h-10 rounded-full bg-gray-200 flex items-center justify-center">
              <span className="text-gray-600 font-semibold">{user?.name ? user.name.charAt(0) : 'A'}</span>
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
    </div>
  );
};

export default Sidebar;