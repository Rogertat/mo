import React, { useState } from 'react';
import {
  createColumnHelper,
  flexRender,
  getCoreRowModel,
  getPaginationRowModel,
  useReactTable,
  getSortedRowModel
} from '@tanstack/react-table';
import { useNavigate } from '@tanstack/react-router';
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { deleteProject, fetchProjectCompleteDetails } from '../../api/projectsApi';

const SortArrow = ({ isSorted, isSortedDesc }) => (
  <svg
    xmlns="http://www.w3.org/2000/svg"
    className={`h-4 w-4 ml-1 transition-transform duration-200 ${isSorted ? (isSortedDesc ? '' : 'rotate-180') : 'opacity-30'}`}
    viewBox="0 0 20 20"
    fill="currentColor"
  >
    <path
      fillRule="evenodd"
      d="M5.293 7.293a1 1 0 011.414 0L10 10.586l3.293-3.293a1 1 0 111.414 1.414l-4 4a1 1 0 01-1.414 0l-4-4a1 1 0 010-1.414z"
      clipRule="evenodd"
    />
  </svg>
);

const ProjectsTable = ({ projects }) => {
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const [loadingProjectId, setLoadingProjectId] = useState(null);

  const deleteProjectMutation = useMutation({
    mutationFn: deleteProject,
    onSuccess: () => {
      queryClient.invalidateQueries(['projects']);
    },
  });

  const handleDeleteProject = (id) => {
    if (window.confirm('Are you sure you want to delete this project?')) {
      deleteProjectMutation.mutate(id);
    }
  };

  const handleSelectProject = async (project) => {
    // Check if project has saved data (is_active = true)
    
    // if (JSON.parse(sessionStorage.getItem('lastSavedProjectIds') || '[]').includes(project.id.toString())) {
    if (project.has_details) {
      setLoadingProjectId(project.id);
      try {
        // Fetch complete project details
        const completeDetails = await fetchProjectCompleteDetails(project.id);
        
        // Navigate to project details with pre-loaded data
        navigate({ 
          to: `/projects/${project.id}/details`,
          state: {
            showSummary: true,
            completeDetails: completeDetails,
            preloadedData: true
          }
        });
      } catch (error) {
        console.error('Error fetching project complete details:', error);
        alert('Failed to load project details. Please try again.');
      } finally {
        setLoadingProjectId(null);
      }
    } else {
      // Use the existing navigation for projects without saved data
      navigate({ to: `/projects/${project.id}/details` });
    }
  };

  const columnHelper = createColumnHelper();

  const columns = [
    columnHelper.accessor('title', {
      header: ({ column }) => (
        <div className="flex items-center">
          Project Name
          <SortArrow
            isSorted={column.getIsSorted() !== false}
            isSortedDesc={column.getIsSorted() === 'desc'}
          />
        </div>
      ),
      cell: info => info.getValue(),
    }),
    columnHelper.accessor('project_analytics_tool', {
      header: ({ column }) => (
        <div className="flex items-center">
          Analytics Tool
          <SortArrow
            isSorted={column.getIsSorted() !== false}
            isSortedDesc={column.getIsSorted() === 'desc'}
          />
        </div>
      ),
      cell: info => {
        const value = info.getValue();
        const maxLength = 40;
        return value && value.length > maxLength
          ? value.slice(0, maxLength) + '...'
          : value;
      },
    }),
    columnHelper.accessor('project_platform', {
      header: ({ column }) => (
        <div className="flex items-center">
          Platform
          <SortArrow
            isSorted={column.getIsSorted() !== false}
            isSortedDesc={column.getIsSorted() === 'desc'}
          />
        </div>
      ),
      cell: info => info.getValue(),
    }),
    columnHelper.accessor('project_industry', {
      header: ({ column }) => (
        <div className="flex items-center">
          Industry
          <SortArrow
            isSorted={column.getIsSorted() !== false}
            isSortedDesc={column.getIsSorted() === 'desc'}
          />
        </div>
      ),
      cell: info => info.getValue(),
    }),
    columnHelper.accessor('created_date', {
      header: ({ column }) => (
        <div className="flex items-center">
          Created Date
          <SortArrow
            isSorted={column.getIsSorted() !== false}
            isSortedDesc={column.getIsSorted() === 'desc'}
          />
        </div>
      ),
      cell: info => {
        const value = info.getValue();
        const date = new Date(value);
        const formatted = date.toLocaleDateString('en-US', {
          year: 'numeric',
          month: 'long',
          day: 'numeric'
        });
        return formatted;
      }
    }),
    columnHelper.display({
      id: 'actions',
      header: 'View',
      cell: props => {
        const project = props.row.original;
        const isLoading = loadingProjectId === project.id;
        
        return (
          <div className="flex items-center space-x-2">
            {/* Show flag/indicator if project has saved data */}
            {project.is_active && (
              <div className="relative group">
                <svg 
                  xmlns="http://www.w3.org/2000/svg" 
                  className="h-5 w-5 text-green-500" 
                  viewBox="0 0 20 20" 
                  fill="currentColor"
                >
                  <path 
                    fillRule="evenodd" 
                    d="M10 18a8 8 0 100-16 8 8 0 000 16zm3.707-9.293a1 1 0 00-1.414-1.414L9 10.586 7.707 9.293a1 1 0 00-1.414 1.414l2 2a1 1 0 001.414 0l4-4z" 
                    clipRule="evenodd" 
                  />
                </svg>
                {/* Tooltip */}
                <div className="absolute bottom-full left-1/2 transform -translate-x-1/2 mb-2 px-2 py-1 text-xs text-white bg-gray-800 rounded opacity-0 group-hover:opacity-100 transition-opacity duration-200 whitespace-nowrap">
                  Has saved configuration
                </div>
              </div>
            )}
            
            <button
              className={`
                ${project.is_active 
                  ? 'bg-green-600 text-white border-green-600 hover:bg-green-700' 
                  : 'bg-transparent text-[#292c89] border-[#292c89] hover:text-white hover:bg-[#292c89]'
                } 
                border text-xs px-2 py-2 rounded-md flex items-center transition-colors duration-200
                ${isLoading ? 'opacity-50 cursor-not-allowed' : ''}
              `}
              onClick={() => handleSelectProject(project)}
              disabled={isLoading}
            >
              {isLoading ? (
                <>
                  <svg className="animate-spin -ml-1 mr-1 h-3 w-3" xmlns="http://www.w3.org/2000/svg" fill="none" viewBox="0 0 24 24">
                    <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4"></circle>
                    <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4zm2 5.291A7.962 7.962 0 014 12H0c0 3.042 1.135 5.824 3 7.938l3-2.647z"></path>
                  </svg>
                  Loading...
                </>
              ) : (
                project.is_active ? 'View Summary' : 'Select'
              )}
            </button>
          </div>
        );
      },
    }),
  ];

  const table = useReactTable({
    data: projects,
    columns,
    getCoreRowModel: getCoreRowModel(),
    getPaginationRowModel: getPaginationRowModel(),
    getSortedRowModel: getSortedRowModel(),
    initialState: {
      pagination: {
        pageSize: 5,
      },
    },
  });

  return (
    <div>
      <div className="overflow-x-auto">
        <table className="w-full border-collapse">
          <thead>
            {table.getHeaderGroups().map(headerGroup => (
              <tr key={headerGroup.id} className="border-b">
                {headerGroup.headers.map(header => (
                  <th
                    key={header.id}
                    className="text-left py-2 px-2 text-sm"
                    onClick={header.column.getToggleSortingHandler()}
                    style={{ cursor: header.column.getCanSort() ? 'pointer' : 'default' }}
                  >
                    {flexRender(header.column.columnDef.header, header.getContext())}
                  </th>
                ))}
              </tr>
            ))}
          </thead>
          <tbody>
            {projects.length === 0 ? (
              <tr>
                <td colSpan={columns.length} className="text-center py-8 text-gray-500 italic">
                  No search results available
                </td>
              </tr>
            ) : (
              table.getRowModel().rows.map(row => (
                <tr key={row.id} className="border-b hover:bg-gray-50">
                  {row.getVisibleCells().map(cell => (
                    <td key={cell.id} className="py-2 px-2 text-sm">
                      {flexRender(cell.column.columnDef.cell, cell.getContext())}
                    </td>
                  ))}
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>

      <div className="flex items-center justify-between mt-4">
        <div className="flex items-center space-x-2">
          <select
            value={table.getState().pagination.pageSize}
            onChange={e => {
              table.setPageSize(Number(e.target.value));
            }}
            className="px-2 py-1 border rounded"
          >
            {[3, 5, 10].map(pageSize => (
              <option key={pageSize} value={pageSize}>
                {pageSize} per page
              </option>
            ))}
          </select>
          <span className="text-sm text-gray-600">
            Showing {table.getState().pagination.pageIndex * table.getState().pagination.pageSize + 1}-
            {Math.min(
              (table.getState().pagination.pageIndex + 1) * table.getState().pagination.pageSize,
              projects.length
            )} of {projects.length}
          </span>
        </div>

        <div className="flex items-center space-x-2">
          <button
            className="p-2 rounded border disabled:opacity-50"
            onClick={() => table.previousPage()}
            disabled={!table.getCanPreviousPage()}
          >
            <svg xmlns="http://www.w3.org/2000/svg" className="h-4 w-4" fill="none" viewBox="0 0 24 24" stroke="currentColor">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M15 19l-7-7 7-7" />
            </svg>
          </button>
          <span className="text-sm">
            Page {table.getState().pagination.pageIndex + 1} of {table.getPageCount()}
          </span>
          <button
            className="p-2 rounded border disabled:opacity-50"
            onClick={() => table.nextPage()}
            disabled={!table.getCanNextPage()}
          >
            <svg xmlns="http://www.w3.org/2000/svg" className="h-4 w-4" fill="none" viewBox="0 0 24 24" stroke="currentColor">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M9 5l7 7-7 7" />
            </svg>
          </button>
        </div>
      </div>
    </div>
  );
};

export default ProjectsTable;