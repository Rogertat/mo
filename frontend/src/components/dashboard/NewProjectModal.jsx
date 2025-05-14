import React, { useState } from 'react';
import { z } from 'zod';
import { createProject } from '../../api/projectsApi';

const NewProjectModal = ({ isOpen, onClose, onProjectCreated }) => {
    const [formData, setFormData] = useState({
        projectName: '',
        description: '',
        industry: '',
        platform: '',
        domainUrl: '',
        environment: '',
        analyticsTool: ''
    });

    const [errors, setErrors] = useState({});
    const [isSubmitting, setIsSubmitting] = useState(false);
    const [submitSuccess, setSubmitSuccess] = useState(false);
    const [apiError, setApiError] = useState(null);

    // Define validation schema based on provided requirements
    const projectSchema = z.object({
        projectName: z.string()
            .min(3, 'Project name must be at least 3 characters')
            .max(100, 'Project name must be at most 100 characters'),
        description: z.string()
            .max(500, 'Description must be at most 500 characters'),
        industry: z.enum(['Banking', 'Retail', 'Travel', 'Healthcare', 'Technology', 'Other'], {
            errorMap: () => ({ message: 'Please select an industry' })
        }),
        platform: z.enum(['Web', 'iOS', 'Android', 'Multiple'], {
            errorMap: () => ({ message: 'Please select a platform' })
        }),
        domainUrl: z.string()
            .url('Please enter a valid URL')
            .startsWith('https://', 'URL must start with https://'),
        environment: z.enum(['Dev', 'QA', 'Prod'], {
            errorMap: () => ({ message: 'Please select an environment' })
        }),
        analyticsTool: z.enum(['Google Analytics', 'Adobe Analytics', 'AEP', 'Matomo', 'Other'], {
            errorMap: () => ({ message: 'Please select an analytics tool' })
        })
    });

    const handleChange = (e) => {
        const { name, value } = e.target;
        setFormData(prev => ({
            ...prev,
            [name]: value
        }));

        // Clear error for this field when user types
        if (errors[name]) {
            setErrors(prev => ({
                ...prev,
                [name]: ''
            }));
        }
        
        // Clear API error when user makes changes
        if (apiError) {
            setApiError(null);
        }
    };

    const handleSubmit = async (e) => {
        e.preventDefault();
        setIsSubmitting(true);
        setErrors({});
        setApiError(null);

        try {
            // Validate form data
            projectSchema.parse(formData);

            // Call the API to create the project
            const createdProject = await createProject(formData);
            
            console.log('Project created successfully:', createdProject);

            // Show success message
            setSubmitSuccess(true);

            // Notify parent component about the new project
            if (onProjectCreated) {
                onProjectCreated(createdProject);
            }

            // Close modal after delay
            setTimeout(() => {
                setSubmitSuccess(false);
                onClose();
                // Reset form
                setFormData({
                    projectName: '',
                    description: '',
                    industry: '',
                    platform: '',
                    domainUrl: '',
                    environment: '',
                    analyticsTool: ''
                });
            }, 1500);

        } catch (error) {
            // Handle validation errors
            if (error.errors) {
                const newErrors = {};
                error.errors.forEach(err => {
                    const field = err.path[0];
                    newErrors[field] = err.message;
                });
                setErrors(newErrors);
            } else {
                // Handle API errors
                setApiError(error.message || 'An error occurred while creating the project');
                console.error('API Error:', error);
            }
        } finally {
            setIsSubmitting(false);
        }
    };

    if (!isOpen) return null;

    return (
        <div className="fixed inset-0 bg-black bg-opacity-50 flex items-center justify-center z-50">
            <div className="bg-white rounded-lg w-full max-w-3xl max-h-[90vh] overflow-y-auto">
                <div className="sticky top-0 bg-white p-4 border-b flex justify-between items-center">
                    <h2 className="text-xl font-bold">Create New Project</h2>
                    <button
                        onClick={onClose}
                        className="text-gray-500 hover:text-gray-700"
                    >
                        <svg xmlns="http://www.w3.org/2000/svg" className="h-6 w-6" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M6 18L18 6M6 6l12 12" />
                        </svg>
                    </button>
                </div>

                {submitSuccess ? (
                    <div className="p-8 text-center">
                        <div className="inline-flex items-center justify-center w-16 h-16 rounded-full bg-green-100 mb-4">
                            <svg xmlns="http://www.w3.org/2000/svg" className="h-8 w-8 text-green-500" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M5 13l4 4L19 7" />
                            </svg>
                        </div>
                        <h3 className="text-lg font-medium text-gray-900">Project Created Successfully!</h3>
                        <p className="mt-2 text-gray-500">Your new project has been created.</p>
                    </div>
                ) : (
                    <form onSubmit={handleSubmit} className="p-6 space-y-6">
                        {/* API Error Message */}
                        {apiError && (
                            <div className="bg-red-50 border border-red-200 text-red-800 rounded-md p-4">
                                <div className="flex">
                                    <svg xmlns="http://www.w3.org/2000/svg" className="h-5 w-5 text-red-500 mr-2" viewBox="0 0 20 20" fill="currentColor">
                                        <path fillRule="evenodd" d="M10 18a8 8 0 100-16 8 8 0 000 16zM8.707 7.293a1 1 0 00-1.414 1.414L8.586 10l-1.293 1.293a1 1 0 101.414 1.414L10 11.414l1.293 1.293a1 1 0 001.414-1.414L11.414 10l1.293-1.293a1 1 0 00-1.414-1.414L10 8.586 8.707 7.293z" clipRule="evenodd" />
                                    </svg>
                                    <span>{apiError}</span>
                                </div>
                            </div>
                        )}

                        {/* Project Name */}
                        <div>
                            <label className="block text-sm font-medium text-gray-700 mb-1">
                                Project Name <span className="text-red-500">*</span>
                            </label>
                            <input
                                type="text"
                                name="projectName"
                                value={formData.projectName}
                                onChange={handleChange}
                                className={`w-full px-3 py-2 border rounded-md ${errors.projectName ? 'border-red-500' : 'border-gray-300'}`}
                                placeholder="Enter project name"
                            />
                            {errors.projectName && (
                                <p className="mt-1 text-sm text-red-500">{errors.projectName}</p>
                            )}
                            <p className="mt-1 text-xs text-gray-500">3-100 characters, unique within organization</p>
                        </div>

                        {/* Description */}
                        <div>
                            <label className="block text-sm font-medium text-gray-700 mb-1">
                                Description <span className="text-red-500">*</span>
                            </label>
                            <textarea
                                name="description"
                                value={formData.description}
                                onChange={handleChange}
                                rows={1}
                                className={`w-full px-3 py-2 border rounded-md ${errors.description ? 'border-red-500' : 'border-gray-300'}`}
                                placeholder="Enter project description"
                            />
                            {errors.description && (
                                <p className="mt-1 text-sm text-red-500">{errors.description}</p>
                            )}
                            <p className="mt-1 text-xs text-gray-500">Max 500 characters</p>
                        </div>

                        <div className="flex gap-4">
                            {/* Industry */}
                            <div className="w-full md:w-1/2">
                                <label className="block text-sm font-medium text-gray-700 mb-1">
                                    Industry <span className="text-red-500">*</span>
                                </label>
                                <select
                                    name="industry"
                                    value={formData.industry}
                                    onChange={handleChange}
                                    className={`w-full px-3 py-2 border rounded-md ${errors.industry ? 'border-red-500' : 'border-gray-300'
                                        }`}
                                >
                                    <option value="">Select Industry</option>
                                    <option value="Banking">Banking</option>
                                    <option value="Retail">Retail</option>
                                    <option value="Travel">Travel</option>
                                    <option value="Healthcare">Healthcare</option>
                                    <option value="Technology">Technology</option>
                                    <option value="Other">Other</option>
                                </select>
                                {errors.industry && (
                                    <p className="mt-1 text-sm text-red-500">{errors.industry}</p>
                                )}
                            </div>

                            {/* Platform */}
                            <div className="w-full md:w-1/2">
                                <label className="block text-sm font-medium text-gray-700 mb-1">
                                    Platform <span className="text-red-500">*</span>
                                </label>
                                <select
                                    name="platform"
                                    value={formData.platform}
                                    onChange={handleChange}
                                    className={`w-full px-3 py-2 border rounded-md ${errors.platform ? 'border-red-500' : 'border-gray-300'
                                        }`}
                                >
                                    <option value="">Select Platform</option>
                                    <option value="Web">Web</option>
                                    <option value="iOS">iOS</option>
                                    <option value="Android">Android</option>
                                    <option value="Multiple">Multiple</option>
                                </select>
                                {errors.platform && (
                                    <p className="mt-1 text-sm text-red-500">{errors.platform}</p>
                                )}
                            </div>
                        </div>


                        {/* Domain URL */}
                        <div>
                            <label className="block text-sm font-medium text-gray-700 mb-1">
                                Domain URL <span className="text-red-500">*</span>
                            </label>
                            <input
                                type="text"
                                name="domainUrl"
                                value={formData.domainUrl}
                                onChange={handleChange}
                                className={`w-full px-3 py-2 border rounded-md ${errors.domainUrl ? 'border-red-500' : 'border-gray-300'}`}
                                placeholder="https://www.example.com"
                            />
                            {errors.domainUrl && (
                                <p className="mt-1 text-sm text-red-500">{errors.domainUrl}</p>
                            )}
                            <p className="mt-1 text-xs text-gray-500">HTTPS URLs only</p>
                        </div>

                        <div className="flex gap-4">
                            {/* Environment */}
                            <div className="w-1/2">
                                <label className="block text-sm font-medium text-gray-700 mb-1">
                                    Environment <span className="text-red-500">*</span>
                                </label>
                                <select
                                    name="environment"
                                    value={formData.environment}
                                    onChange={handleChange}
                                    className={`w-full px-3 py-2 border rounded-md ${errors.environment ? 'border-red-500' : 'border-gray-300'}`}
                                >
                                    <option value="">Select Environment</option>
                                    <option value="Dev">Dev</option>
                                    <option value="QA">QA</option>
                                    <option value="Prod">Prod</option>
                                </select>
                                {errors.environment && (
                                    <p className="mt-1 text-sm text-red-500">{errors.environment}</p>
                                )}
                            </div>

                            {/* Analytics Tool */}
                            <div className="w-1/2">
                                <label className="block text-sm font-medium text-gray-700 mb-1">
                                    Analytics Tool <span className="text-red-500">*</span>
                                </label>
                                <select
                                    name="analyticsTool"
                                    value={formData.analyticsTool}
                                    onChange={handleChange}
                                    className={`w-full px-3 py-2 border rounded-md ${errors.analyticsTool ? 'border-red-500' : 'border-gray-300'}`}
                                >
                                    <option value="">Select Analytics Tool</option>
                                    <option value="Google Analytics">Google Analytics</option>
                                    <option value="Adobe Analytics">Adobe Analytics</option>
                                    <option value="AEP">AEP</option>
                                    <option value="Matomo">Matomo</option>
                                    <option value="Other">Other</option>
                                </select>
                                {errors.analyticsTool && (
                                    <p className="mt-1 text-sm text-red-500">{errors.analyticsTool}</p>
                                )}
                            </div>
                        </div>


                        {/* Form Actions */}
                        <div className="flex justify-end space-x-3 pt-4 border-t">
                            <button
                                type="button"
                                onClick={onClose}
                                className="px-4 py-2 border border-gray-300 rounded-md shadow-sm text-sm font-medium text-gray-700 bg-white hover:bg-gray-50"
                            >
                                Cancel
                            </button>
                            <button
                                type="submit"
                                disabled={isSubmitting}
                                className="px-4 py-2 border border-transparent rounded-md shadow-sm text-sm font-medium text-white bg-[#249e5e] hover:bg-[#1e8a4f] focus:outline-none focus:ring-2 focus:ring-offset-2 focus:ring-green-500 disabled:opacity-50"
                            >
                                {isSubmitting ? 'Creating...' : 'Create Project'}
                            </button>
                        </div>
                    </form>
                )}
            </div>
        </div>
    );
};

export default NewProjectModal;