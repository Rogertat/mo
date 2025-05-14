import React, { useState } from 'react';
import { Link } from '@tanstack/react-router';
import { useQuery } from '@tanstack/react-query';
import { fetchProjects } from '../../api/projectsApi';
import ProjectsTable from './ProjectsTable';

const Dashboard = () => {
  const [searchTerm, setSearchTerm] = useState('');
  const [industry, setIndustry] = useState('All Industry');
  const [sortOrder, setSortOrder] = useState('Newest First');
  
  const { data: projects = [], isLoading } = useQuery({
    queryKey: ['projects'],
    queryFn: fetchProjects,
  });
  
  // Filter projects based on search term and industry
  const filteredProjects = projects.filter(project => {
    const matchesSearch = project.name.toLowerCase().includes(searchTerm.toLowerCase()) ||
                          project.description.toLowerCase().includes(searchTerm.toLowerCase());
    
    const matchesIndustry = industry === 'All Industry' || 
                              project.industry === industry;
    
    return matchesSearch && matchesIndustry;
  });
  
  // Sort projects based on sort order
  const sortedProjects = [...filteredProjects].sort((a, b) => {
    if (sortOrder === 'Newest First') {
      return new Date(b.createdAt) - new Date(a.createdAt);
    } else if (sortOrder === 'Oldest First') {
      return new Date(a.createdAt) - new Date(b.createdAt);
    } else if (sortOrder === 'Name (A-Z)') {
      return a.name.localeCompare(b.name);
    } else if (sortOrder === 'Name (Z-A)') {
      return b.name.localeCompare(a.name);
    }
    return 0;
  });

  return (
    <div className="p-6">
      <div className="flex justify-between items-center mb-6">
        <div>
          <h1 className="text-2xl font-bold">Dashboard</h1>
          <p className="text-gray-600">Manage and SDR Project Modules</p>
        </div>
        <Link to="/projects/new" className="bg-[#292c89] text-white px-4 py-2 rounded-md flex items-center">
          <svg xmlns="http://www.w3.org/2000/svg" className="h-5 w-5 mr-2" viewBox="0 0 20 20" fill="currentColor">
            <path fillRule="evenodd" d="M10 3a1 1 0 011 1v5h5a1 1 0 110 2h-5v5a1 1 0 11-2 0v-5H4a1 1 0 110-2h5V4a1 1 0 011-1z" clipRule="evenodd" />
          </svg>
          Create New Project
        </Link>
      </div>

      <div className="bg-white rounded-md shadow-sm p-6">
        <h2 className="text-xl font-bold mb-4">Recently Projects</h2>
        
        <div className="flex justify-between mb-4">
          <input 
            type="text" 
            placeholder="Search by title, industry, or level" 
            className="px-4 py-2 border rounded-md w-1/3"
            value={searchTerm}
            onChange={(e) => setSearchTerm(e.target.value)}
          />
          <div className="flex space-x-2">
            <select 
              className="px-4 py-2 border rounded-md"
              value={industry}
              onChange={(e) => setIndustry(e.target.value)}
            >
              <option>All Industry</option>
              <option>Telecom</option>
              <option>Emergency Services</option>
              <option>Logistics</option>
              <option>Aviation</option>
              <option>Meteorology</option>
            </select>
            <select 
              className="px-4 py-2 border rounded-md"
              value={sortOrder}
              onChange={(e) => setSortOrder(e.target.value)}
            >
              <option>Newest First</option>
              <option>Oldest First</option>
              <option>Name (A-Z)</option>
              <option>Name (Z-A)</option>
            </select>
          </div>
        </div>
        
        {isLoading ? (
          <div className="text-center py-10">Loading projects...</div>
        ) : (
          <ProjectsTable projects={sortedProjects} />
        )}
      </div>
    </div>
  );
};

export default Dashboard;