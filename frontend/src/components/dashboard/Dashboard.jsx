import React, { useState } from 'react';
import { Link } from '@tanstack/react-router';
import { useQuery } from '@tanstack/react-query';
import { fetchProjects } from '../../api/projectsApi';
import ProjectsTable from './ProjectsTable';

const Dashboard = () => {
  const [searchTerm, setSearchTerm] = useState('');
  const [platform, setPlatform] = useState('All Platform');
  const [sortOrder, setSortOrder] = useState('Newest First');
  
  const { data: projects = [], isLoading } = useQuery({
    queryKey: ['projects'],
    queryFn: fetchProjects,
  });
  
  // Filter projects based on search term and platform
  const filteredProjects = projects.filter(project => {
    const title = project.title?.toLowerCase() || '';
    const description = project.project_description?.toLowerCase() || '';
    const matchesSearch = title.includes(searchTerm.toLowerCase()) || description.includes(searchTerm.toLowerCase());
    const matchesPlatform = platform === 'All Platform' || project.project_platform === platform;
    return matchesSearch && matchesPlatform;
  });
  
  
  // Sort projects based on sort order
  const sortedProjects = [...filteredProjects].sort((a, b) => {
    if (sortOrder === 'Newest First') {
      return new Date(b.created_date) - new Date(a.created_date);
    } else if (sortOrder === 'Oldest First') {
      return new Date(a.created_date) - new Date(b.created_date);
    } else if (sortOrder === 'Name (A-Z)') {
      return a.title.localeCompare(b.title);
    } else if (sortOrder === 'Name (Z-A)') {
      return b.title.localeCompare(a.title);
    }
    return 0;
  });

  return (
    <div className="p-6">
      <div className="flex justify-between items-center mb-6">
        <div>
          <h1 className="text-2xl font-bold">XDR</h1>
          <p className="text-gray-600">Manage and SDR Project Modules</p>
        </div>
      </div>

      <div className="bg-white rounded-md shadow-sm p-6">
        <h2 className="text-xl font-bold mb-4">Recently Projects</h2>
        
        <div className="flex justify-between mb-4">
          <input 
            type="text" 
            placeholder="Search projects" 
            className="px-4 py-2 border rounded-md w-1/3"
            value={searchTerm}
            onChange={(e) => setSearchTerm(e.target.value)}
          />
          <div className="flex space-x-2">
            <select 
              className="px-4 py-2 border rounded-md"
              value={platform}
              onChange={(e) => setPlatform(e.target.value)}
            >
              <option>All Platform</option>
              <option>Web</option>
              <option>iOS</option>
              <option>Android</option>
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