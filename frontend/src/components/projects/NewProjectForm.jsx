import React from 'react';
import { useNavigate } from '@tanstack/react-router';
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { useForm } from '@tanstack/react-form';
import { createProject } from '../../api/projectsApi';
import { projectSchema } from '../../schemas/validationSchemas';

const NewProjectForm = () => {
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  
  const createProjectMutation = useMutation({
    mutationFn: createProject,
    onSuccess: () => {
      queryClient.invalidateQueries(['projects']);
      navigate({ to: '/projects' });
    },
  });

  const form = useForm({
    defaultValues: {
      name: '',
      description: '',
      industry: '',
    },
    onSubmit: async ({ value }) => {
      try {
        // Validate with Zod
        projectSchema.parse(value);
        createProjectMutation.mutate(value);
      } catch (error) {
        console.error('Validation error:', error);
        return { error };
      }
    },
  });

  return (
    <div className="p-6">
      <div className="flex items-center mb-6">
        <button 
          onClick={() => navigate({ to: '/projects' })}
          className="mr-4 text-gray-500 hover:text-gray-700"
        >
          <svg xmlns="http://www.w3.org/2000/svg" className="h-5 w-5" viewBox="0 0 20 20" fill="currentColor">
            <path fillRule="evenodd" d="M9.707 16.707a1 1 0 01-1.414 0l-6-6a1 1 0 010-1.414l6-6a1 1 0 011.414 1.414L5.414 9H17a1 1 0 110 2H5.414l4.293 4.293a1 1 0 010 1.414z" clipRule="evenodd" />
          </svg>
        </button>
        <h1 className="text-2xl font-bold">Create New Project</h1>
      </div>
      
      <div className="bg-white rounded-md shadow-sm p-6">
        <form.Provider>
          <form 
            onSubmit={(e) => {
              e.preventDefault();
              e.stopPropagation();
              form.handleSubmit();
            }}
          >
            <div className="space-y-4">
              <div>
                <label className="block text-sm font-medium text-gray-700 mb-1">
                  Project Name
                </label>
                <form.Field
                  name="name"
                  validators={{
                    onChange: ({ value }) => {
                      try {
                        projectSchema.shape.name.parse(value);
                      } catch (error) {
                        return error.message;
                      }
                    },
                  }}
                  children={(field) => (
                    <div>
                      <input
                        type="text"
                        className="w-full px-3 py-2 border rounded-md focus:outline-none focus:ring-2 focus:ring-indigo-500"
                        value={field.state.value}
                        onChange={(e) => field.handleChange(e.target.value)}
                      />
                      {field.state.meta.errors && (
                        <div className="text-red-500 text-sm mt-1">
                          {field.state.meta.errors.join(', ')}
                        </div>
                      )}
                    </div>
                  )}
                />
              </div>
              
              <div>
                <label className="block text-sm font-medium text-gray-700 mb-1">
                  Description
                </label>
                <form.Field
                  name="description"
                  validators={{
                    onChange: ({ value }) => {
                      try {
                        projectSchema.shape.description.parse(value);
                      } catch (error) {
                        return error.message;
                      }
                    },
                  }}
                  children={(field) => (
                    <div>
                      <textarea
                        className="w-full px-3 py-2 border rounded-md focus:outline-none focus:ring-2 focus:ring-indigo-500"
                        rows="3"
                        value={field.state.value}
                        onChange={(e) => field.handleChange(e.target.value)}
                      />
                      {field.state.meta.errors && (
                        <div className="text-red-500 text-sm mt-1">
                          {field.state.meta.errors.join(', ')}
                        </div>
                      )}
                    </div>
                  )}
                />
              </div>
              
              <div>
                <label className="block text-sm font-medium text-gray-700 mb-1">
                  Industry
                </label>
                <form.Field
                  name="industry"
                  validators={{
                    onChange: ({ value }) => {
                      try {
                        projectSchema.shape.industry.parse(value);
                      } catch (error) {
                        return error.message;
                      }
                    },
                  }}
                  children={(field) => (
                    <div>
                      <select
                        className="w-full px-3 py-2 border rounded-md focus:outline-none focus:ring-2 focus:ring-indigo-500"
                        value={field.state.value}
                        onChange={(e) => field.handleChange(e.target.value)}
                      >
                        <option value="">Select Industry</option>
                        <option value="Banking">Banking</option>
                        <option value="Retail">Retail</option>
                        <option value="Healthcare">Healthcare</option>
                        <option value="Manufacturing">Manufacturing</option>
                        <option value="Technology">Technology</option>
                        <option value="Hospitality">Hospitality</option>
                      </select>
                      {field.state.meta.errors && (
                        <div className="text-red-500 text-sm mt-1">
                          {field.state.meta.errors.join(', ')}
                        </div>
                      )}
                    </div>
                  )}
                />
              </div>
            </div>
            
            <div className="mt-6 flex justify-end space-x-3">
              <button
                type="button"
                onClick={() => navigate({ to: '/projects' })}
                className="px-4 py-2 border rounded-md text-gray-700 hover:bg-gray-50"
              >
                Cancel
              </button>
              <button
                type="submit"
                disabled={createProjectMutation.isPending}
                className="px-4 py-2 bg-indigo-700 text-white rounded-md hover:bg-indigo-800 disabled:opacity-50"
              >
                {createProjectMutation.isPending ? 'Creating...' : 'Create Project'}
              </button>
            </div>
          </form>
        </form.Provider>
      </div>
    </div>
  );
};

export default NewProjectForm;