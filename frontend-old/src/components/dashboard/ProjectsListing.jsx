import React, { useState, useEffect } from 'react';
import { useNavigate } from '@tanstack/react-router';
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { fetchProjects, deleteProject } from '../../api/projectsApi';
import NewProjectModal from './NewProjectModal';
import EditProjectModal from './EditProjectModal';

const ProjectsListing = () => {
    const navigate = useNavigate();
    const queryClient = useQueryClient();
    const [viewMode, setViewMode] = useState('grid'); // 'grid' or 'list'
    const [activeDropdown, setActiveDropdown] = useState(null);
    const [isModalOpen, setIsModalOpen] = useState(false);
    const [isEditModalOpen, setIsEditModalOpen] = useState(false);
    const [projectToEdit, setProjectToEdit] = useState(null);
    const [showDeleteConfirmation, setShowDeleteConfirmation] = useState(false);
    const [projectToDelete, setProjectToDelete] = useState(null);
    const [currentPage, setCurrentPage] = useState(1);
    const pageSize = 9; // Fixed 9 per page

    // Fetch projects data
   const { data: projects = [], isLoading, refetch } = useQuery({
        queryKey: ['projects'],
        queryFn: fetchProjects,
        // Add these options to ensure fresh data
        staleTime: 0, // Data is considered stale immediately
        cacheTime: 5 * 60 * 1000, // Keep in cache for 5 minutes
    });

    // Delete project mutation
    const deleteProjectMutation = useMutation({
        mutationFn: deleteProject,
        onSuccess: () => {
            queryClient.invalidateQueries(['projects']);
        },
    });

    const handleDeleteProject = (id) => {
        setProjectToDelete(id);
        setShowDeleteConfirmation(true);
        setActiveDropdown(null);
    };

    const handleConfirmDelete = () => {
        if (projectToDelete) {
            deleteProjectMutation.mutate(projectToDelete);
            setShowDeleteConfirmation(false);
            setProjectToDelete(null);
        }
    };

    const handleCancelDelete = () => {
        setShowDeleteConfirmation(false);
        setProjectToDelete(null);
    };

    const toggleDropdown = (id) => {
        if (activeDropdown === id) {
            setActiveDropdown(null);
        } else {
            setActiveDropdown(id);
        }
    };

    // Add click handler to close dropdown when clicking outside
    const handleClickOutside = (e) => {
        if (!e.target.closest('.dropdown-container')) {
            setActiveDropdown(null);
        }
    };

    // Add event listener when component mounts
    useEffect(() => {
        document.addEventListener('click', handleClickOutside);
        return () => {
            document.removeEventListener('click', handleClickOutside);
        };
    }, []);

    // Calculate progress value (for demo purposes)
    const getRandomProgress = () => {
        // return Math.floor(Math.random() * 70) + 30; // Returns a random number between 30 and 100
        return 60;
    };

    const openModal = () => {
        setIsModalOpen(true);
    };

    const closeModal = () => {
        setIsModalOpen(false);
        // Refetch projects after modal closes
        refetch();
    };

    const openEditModal = (project) => {
        setProjectToEdit(project);
        setIsEditModalOpen(true);
        setActiveDropdown(null);
    };

    const closeEditModal = () => {
        setIsEditModalOpen(false);
        setProjectToEdit(null);
    };

    const handleProjectUpdated = async (updatedProject) => {
        console.log('Handling project update:', updatedProject);
        
        // Multiple approaches to ensure data refresh
        try {
            // 1. Invalidate the query cache
            await queryClient.invalidateQueries(['projects']);
            
            // 2. Force refetch the data
            await refetch();
            
            // 3. Optionally update the cache directly (optimistic update)
            queryClient.setQueryData(['projects'], (oldData) => {
                if (!oldData) return oldData;
                
                return oldData.map(project => 
                    project.id === updatedProject.id 
                        ? { ...project, ...updatedProject }
                        : project
                );
            });
            
            console.log('Projects data refreshed successfully');
        } catch (error) {
            console.error('Error refreshing projects data:', error);
            // Fallback: force a hard refetch
            window.location.reload();
        }
    };

    const handleProjectCreated = async (newProject) => {
        console.log('Handling new project creation:', newProject);
        
        try {
            // Invalidate and refetch for new projects too
            await queryClient.invalidateQueries(['projects']);
            await refetch();
        } catch (error) {
            console.error('Error refreshing projects after creation:', error);
        }
    };

    // Calculate pagination
    const totalPages = Math.ceil(projects.length / pageSize);
    const paginatedProjects = projects.slice((currentPage - 1) * pageSize, currentPage * pageSize);

    // Reset to first page if projects or pageSize changes and currentPage is out of range
    useEffect(() => {
        if (currentPage > totalPages) {
            setCurrentPage(1);
        }
    }, [projects.length]);

    return (
        <div className="p-6">
            <div className="flex justify-between items-center mb-6">
                <div>
                    <h1 className="text-2xl font-bold">All Projects ({projects.length})</h1>
                    <p className="text-gray-600">List of all projects created</p>
                </div>

                <div className="flex items-center space-x-4">
                    <button
                        onClick={openModal}
                        className="bg-[#292c89] text-white px-4 py-2 rounded-md flex items-center"
                    >
                        <svg xmlns="http://www.w3.org/2000/svg" className="h-5 w-5 mr-2" viewBox="0 0 20 20" fill="currentColor">
                            <path fillRule="evenodd" d="M10 3a1 1 0 011 1v5h5a1 1 0 110 2h-5v5a1 1 0 11-2 0v-5H4a1 1 0 110-2h5V4a1 1 0 011-1z" clipRule="evenodd" />
                        </svg>
                        Create New Project
                    </button>

                    <div className="flex border border-gray-300 rounded overflow-hidden">
                        <button
                            className={`px-3 py-2 rounded ${viewMode === 'grid'
                                ? 'text-white'
                                : 'bg-white text-gray-700'
                                }`}
                            style={
                                viewMode === 'grid'
                                    ? {
                                        backgroundImage: 'linear-gradient(97.04deg, #2C3C89 0%, #2CDD85 100%)'
                                    }
                                    : {}
                            }
                            onClick={() => setViewMode('grid')}
                        >
                            <svg
                                xmlns="http://www.w3.org/2000/svg"
                                className="h-5 w-5"
                                fill="none"
                                viewBox="0 0 24 24"
                                stroke="currentColor"
                            >
                                <path
                                    strokeLinecap="round"
                                    strokeLinejoin="round"
                                    strokeWidth={2}
                                    d="M4 6a2 2 0 012-2h2a2 2 0 012 2v2a2 2 0 01-2 2H6a2 2 0 01-2-2V6zM14 6a2 2 0 012-2h2a2 2 0 012 2v2a2 2 0 01-2 2h-2a2 2 0 01-2-2V6zM4 16a2 2 0 012-2h2a2 2 0 012 2v2a2 2 0 01-2 2H6a2 2 0 01-2-2v-2zM14 16a2 2 0 012-2h2a2 2 0 012 2v2a2 2 0 01-2 2h-2a2 2 0 01-2-2v-2z"
                                />
                            </svg>
                        </button>

                        <button
                            className={`px-3 py-2 rounded ${viewMode === 'list'
                                ? 'text-white'
                                : 'bg-white text-gray-700'
                                }`}
                            style={
                                viewMode === 'list'
                                    ? {
                                        backgroundImage: 'linear-gradient(97.04deg, #2C3C89 0%, #2CDD85 100%)'
                                    }
                                    : {}
                            }
                            onClick={() => setViewMode('list')}
                        >
                            <svg
                                xmlns="http://www.w3.org/2000/svg"
                                className="h-5 w-5"
                                fill="none"
                                viewBox="0 0 24 24"
                                stroke="currentColor"
                            >
                                <path
                                    strokeLinecap="round"
                                    strokeLinejoin="round"
                                    strokeWidth={2}
                                    d="M4 6h16M4 12h16M4 18h16"
                                />
                            </svg>
                        </button>

                    </div>

                </div>
            </div>

            {isLoading ? (
                <div className="flex justify-center items-center h-64">
                    <div className="animate-spin rounded-full h-12 w-12 border-t-2 border-b-2 border-green-600"></div>
                </div>
            ) : (
                viewMode === 'grid' ? (
                    <>
                    <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
                        {paginatedProjects.map(project => (
                            <div key={project.id} className="bg-white rounded-md shadow-sm overflow-hidden border border-gray-200">
                                <div className="bg-white relative">
                                    <div className="flex justify-between items-start p-2">
                                        <h3 className="text-lg font-semibold"></h3>

                                        {/* Three dots menu */}
                                        <div className="relative flex items-center gap-x-2 dropdown-container">
                                            <button
                                                onClick={(e) => {
                                                    e.stopPropagation();
                                                    toggleDropdown(project.id);
                                                }}
                                                className="text-gray-500 hover:text-gray-700"
                                            >
                                                <svg xmlns="http://www.w3.org/2000/svg" className="h-5 w-5" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                                                    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M12 5v.01M12 12v.01M12 19v.01M12 6a1 1 0 110-2 1 1 0 010 2zm0 7a1 1 0 110-2 1 1 0 010 2zm0 7a1 1 0 110-2 1 1 0 010 2z" />
                                                </svg>
                                            </button>

                                            {/* Dropdown menu */}
                                            {activeDropdown === project.id && (
                                                <div 
                                                    className="absolute right-0 top-[97%] mt-2 w-48 bg-white rounded-md shadow-lg z-10 border border-gray-200"
                                                    onClick={(e) => e.stopPropagation()}
                                                >
                                                    <div className="py-1 flex flex-col">
                                                        <button
                                                            onClick={() => openEditModal(project)}
                                                            className="flex items-center px-4 py-2 text-sm text-gray-700 hover:bg-gray-100"
                                                        >
                                                            <svg xmlns="http://www.w3.org/2000/svg" className="h-4 w-4 mr-2" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                                                                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M15.232 5.232l3.536 3.536m-2.036-5.036a2.5 2.5 0 113.536 3.536L6.5 21.036H3v-3.572L16.732 3.732z" />
                                                            </svg>
                                                            Edit
                                                        </button>
                                                        <button
                                                            onClick={() => handleDeleteProject(project.id)}
                                                            className="flex items-center px-4 py-2 text-sm text-red-600 hover:bg-gray-100"
                                                        >
                                                            <svg xmlns="http://www.w3.org/2000/svg" className="h-4 w-4 mr-2" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                                                                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M19 7l-.867 12.142A2 2 0 0116.138 21H7.862a2 2 0 01-1.995-1.858L5 7m5 4v6m4-6v6m1-10V4a1 1 0 00-1-1h-4a1 1 0 00-1 1v3M4 7h16" />
                                                            </svg>
                                                            Delete
                                                        </button>
                                                    </div>
                                                </div>
                                            )}
                                        </div>
                                    </div>

                                    {/* Project Banner Image */}
                                    <div
                                        className="h-36 bg-cover bg-no-repeat flex items-center justify-center"
                                        style={{
                                            backgroundImage: 'linear-gradient(97.04deg, rgb(44, 60, 137) 0%, rgb(44, 221, 133) 100%)'
                                        }}
                                    >
                                        <div className="text-center p-4 text-white">
                                            <p className="text-xl font-bold">{project.title || 'xerago.com'}</p>
                                        </div>
                                    </div>

                                    <div className='p-4'>
                                        <div className="text-xs text-center text-gray-600">
                                            <p>Owner: <span className="font-medium">{project.owner}</span> | Created Date: {project.created_date}
                                            </p>
                                        </div>

                                        <div className="mt-2 pt-2 border-t">
                                            <div className="group relative">
                                                <h4 className="font-medium line-clamp-2 cursor-help">
                                                    {project.project_description ? project.project_description : 
                                                        <span className="text-gray-500 text-md italic">No Description</span>
                                                    }
                                                </h4>
                                                <div className="invisible group-hover:visible absolute z-10 p-2 bg-gray-300 text-black text-sm rounded shadow-lg max-w-md -top-2 left-0 transform -translate-y-full  z-5">
                                                    {project.project_description || "No Description"}
                                                    <div className="absolute bottom-0 left-4 transform translate-y-full">
                                                        <div className="border-8 border-transparent border-t-gray-300 z-5"></div>
                                                    </div>
                                                </div>
                                            </div>
                                        </div>
                                    </div>
                                </div>
                            </div>
                        ))}
                        {paginatedProjects.length === 0 && (
                            <div className="col-span-full text-center text-gray-500 italic py-8">No projects found.</div>
                        )}
                    </div>
                    {/* Pagination Controls */}
                    <div className="flex justify-end items-center mt-4">
                        <div className="flex items-center space-x-2">
                            <button
                                onClick={() => setCurrentPage(p => Math.max(1, p - 1))}
                                disabled={currentPage === 1}
                                className="p-2 rounded border disabled:opacity-50"
                            >
                                Prev
                            </button>
                            <span className="text-sm">
                                Page {totalPages === 0 ? 0 : currentPage} of {totalPages}
                            </span>
                            <button
                                onClick={() => setCurrentPage(p => Math.min(totalPages, p + 1))}
                                disabled={currentPage === totalPages || totalPages === 0}
                                className="p-2 rounded border disabled:opacity-50"
                            >
                                Next
                            </button>
                        </div>
                    </div>
                    </>
                ) : (
                    <div className="bg-white rounded-md shadow-sm overflow-hidden">
                        <table className="min-w-full divide-y divide-gray-200">
                            <thead className="bg-gray-50">
                                <tr>
                                    <th scope="col" className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">
                                        Project Name
                                    </th>
                                    <th scope="col" className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">
                                        Platform
                                    </th>
                                    <th scope="col" className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">
                                        Industry
                                    </th>
                                    <th scope="col" className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">
                                        Created Date
                                    </th>
                                    <th scope="col" className="px-6 py-3 text-right text-xs font-medium text-gray-500 uppercase tracking-wider">
                                        Actions
                                    </th>
                                </tr>
                            </thead>
                            <tbody className="bg-white divide-y divide-gray-200">
                                {projects.map(project => (
                                    <tr key={project.id} className="hover:bg-gray-50">
                                        <td className="px-6 py-4 whitespace-nowrap">
                                            <div className="font-medium text-gray-900">{project.title}</div>
                                        </td>
                                        <td className="px-6 py-4 whitespace-nowrap">
                                            <div className="text-sm text-gray-500">{project.project_platform}</div>
                                        </td>
                                        <td className="px-6 py-4 whitespace-nowrap">
                                            <span className="px-2 inline-flex text-xs leading-5 font-semibold rounded-full bg-green-100 text-green-800">
                                                {project.project_industry}
                                            </span>
                                        </td>
                                        <td className="px-6 py-4 whitespace-nowrap text-sm text-gray-500">
                                            {project.created_date}
                                        </td>

                                        <td className="px-6 py-4 whitespace-nowrap text-right text-sm font-medium">
                                            <div className="flex justify-end space-x-2">
                                                <button
                                                    onClick={() => openEditModal(project)}
                                                    className="text-indigo-600 hover:text-indigo-900"
                                                    title="Edit Project"
                                                >
                                                    <svg xmlns="http://www.w3.org/2000/svg" className="h-4 w-4" viewBox="0 0 20 20" fill="currentColor">
                                                        <path d="M13.586 3.586a2 2 0 112.828 2.828l-.793.793-2.828-2.828.793-.793zM11.379 5.793L3 14.172V17h2.828l8.38-8.379-2.83-2.828z" />
                                                    </svg>
                                                </button>
                                                <button
                                                    onClick={() => handleDeleteProject(project.id)}
                                                    className="text-red-600 hover:text-red-900"
                                                    title="Delete Project"
                                                >
                                                    <svg xmlns="http://www.w3.org/2000/svg" className="h-4 w-4" viewBox="0 0 20 20" fill="currentColor">
                                                        <path fillRule="evenodd" d="M9 2a1 1 0 00-.894.553L7.382 4H4a1 1 0 000 2v10a2 2 0 002 2h8a2 2 0 002-2V6a1 1 0 100-2h-3.382l-.724-1.447A1 1 0 0011 2H9zM7 8a1 1 0 012 0v6a1 1 0 11-2 0V8zm5-1a1 1 0 00-1 1v6a1 1 0 102 0V8a1 1 0 00-1-1z" clipRule="evenodd" />
                                                    </svg>
                                                </button>
                                            </div>
                                        </td>
                                    </tr>
                                ))}
                            </tbody>
                        </table>
                    </div>
                )
            )}

            {/* Delete Confirmation Modal */}
            {showDeleteConfirmation && (
                <div className="fixed inset-0 bg-black bg-opacity-50 flex items-center justify-center z-50">
                    <div className="bg-white rounded-lg p-4 max-w-sm w-full mx-4">
                        <h3 className="text-lg font-medium mb-2">Confirm Deletion</h3>
                        <p className="text-sm text-gray-600 mb-4">
                            Are you sure you want to delete this project? This action cannot be undone.
                        </p>
                        <div className="flex justify-end space-x-2">
                            <button
                                onClick={handleCancelDelete}
                                className="px-3 py-1 text-sm border border-gray-300 rounded hover:bg-gray-100"
                            >
                                Cancel
                            </button>
                            <button
                                onClick={handleConfirmDelete}
                                className="px-3 py-1 text-sm bg-red-500 text-white rounded hover:bg-red-600"
                            >
                                Delete
                            </button>
                        </div>
                    </div>
                </div>
            )}

            <NewProjectModal isOpen={isModalOpen} onClose={closeModal} />
            <EditProjectModal 
                isOpen={isEditModalOpen} 
                onClose={closeEditModal} 
                project={projectToEdit}
                onProjectUpdated={handleProjectUpdated}
            />
        </div>
    );
};

export default ProjectsListing;