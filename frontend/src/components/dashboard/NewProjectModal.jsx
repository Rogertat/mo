import React, { useState, useEffect } from 'react';
import { z } from 'zod';
import { 
  createProject, 
  fetchAnalyticsTools, 
  fetchEnvironments, 
  fetchPlatforms, 
  fetchIndustries 
} from '../../api/projectsApi';

const NewProjectModal = ({ isOpen, onClose, onProjectCreated }) => {
    const [formData, setFormData] = useState({
        projectName: '',
        description: '',
        industry: '',
        industryId: '', // Add this line
        platform: '',
        domainUrl: '',
        environment: '',
        analyticsTool: ''
    });

    // State for dropdown options from API
    const [analyticsTools, setAnalyticsTools] = useState([]);
    const [environments, setEnvironments] = useState([]);
    const [platforms, setPlatforms] = useState([]);
    const [industries, setIndustries] = useState([]);
    
    // Loading states for dropdowns
    const [isLoadingDropdowns, setIsLoadingDropdowns] = useState({
        analyticsTools: false,
        environments: false,
        platforms: false,
        industries: false
    });
    
    // Error states for dropdowns
    const [dropdownErrors, setDropdownErrors] = useState({
        analyticsTools: null,
        environments: null,
        platforms: null,
        industries: null
    });

    const [errors, setErrors] = useState({});
    const [isSubmitting, setIsSubmitting] = useState(false);
    const [submitSuccess, setSubmitSuccess] = useState(false);
    const [apiError, setApiError] = useState(null);

    // Define dynamic validation schema based on available options
    const createProjectSchema = () => {
        return z.object({
            projectName: z.string()
                .min(3, 'Project name must be at least 3 characters')
                .max(100, 'Project name must be at most 100 characters'),
            description: z.string()
                .max(500, 'Description must be at most 500 characters'),
            industry: industries.length > 0 
                ? z.string().refine(val => industries.some(i => i.name === val || i.id === val), { 
                    message: 'Please select a valid industry' 
                })
                : z.string().min(1, 'Please select an industry'),
            platform: platforms.length > 0
                ? z.string().refine(val => platforms.some(p => p.name === val || p.id === val), {
                    message: 'Please select a valid platform'
                })
                : z.string().min(1, 'Please select a platform'),
            // domainUrl: z.string()
            //     .url('Please enter a valid URL')
            //     .startsWith('https://', 'URL must start with https://'),

            domainUrl: z.string()
            .url('Please enter a valid URL')
            .startsWith('https://', 'URL must start with https://')
            .refine(
                (url) => isValidDomain(url),
                { message: 'Please enter a valid domain URL with a real domain extension' }
            ),
            environment: environments.length > 0
                ? z.string().refine(val => environments.some(e => e.name === val || e.id === val), {
                    message: 'Please select a valid environment'
                })
                : z.string().min(1, 'Please select an environment'),
            analyticsTool: analyticsTools.length > 0
                ? z.string().refine(val => analyticsTools.some(t => t.name === val || t.id === val), {
                    message: 'Please select a valid analytics tool'
                })
                : z.string().min(1, 'Please select an analytics tool')
        });
    };

    const VALID_TLDS = [
        'com', 'org', 'net', 'edu', 'gov', 'mil', 'info', 'biz', 'io', 'co',
        'app', 'dev', 'tech', 'online', 'store', 'website', 'blog', 'news', 'sbi',
        // Country codes
        'us', 'uk', 'ca', 'au', 'de', 'fr', 'jp', 'in', 'br', 'mx', 'nl',
        // Add more as needed...
    ];

    const validateDomainTLD = (domain) => {
        const parts = domain.split('.');
        if (parts.length < 2) return false;
        
        const tld = parts[parts.length - 1].toLowerCase();
        return VALID_TLDS.includes(tld);
    };

    const isValidDomain = (url) => {
        try {
            const urlObj = new URL(url);
            const domain = urlObj.hostname;
            
            // Allow localhost for development
            // if (domain === 'localhost' || domain === '127.0.0.1') {
            //     return true;
            // }
            
            // Check if domain has valid TLD
            return validateDomainTLD(domain);
        } catch (error) {
            return false;
        }
    };

    // Fetch dropdown options when modal opens
    useEffect(() => {
        if (isOpen) {
            fetchDropdownOptions();
        }
    }, [isOpen]);

    // Function to fetch all dropdown options
    const fetchDropdownOptions = async () => {
        await Promise.all([
            fetchAnalyticsToolsOptions(),
            fetchEnvironmentsOptions(),
            fetchPlatformsOptions(),
            fetchIndustriesOptions()
        ]);
    };

    // Fetch analytics tools
    const fetchAnalyticsToolsOptions = async () => {
        try {
            setIsLoadingDropdowns(prev => ({ ...prev, analyticsTools: true }));
            const tools = await fetchAnalyticsTools();
            setAnalyticsTools(tools);
            setDropdownErrors(prev => ({ ...prev, analyticsTools: null }));
        } catch (error) {
            console.error('Failed to fetch analytics tools:', error);
            setDropdownErrors(prev => ({ 
                ...prev, 
                analyticsTools: 'Failed to load analytics tools. Please try again.' 
            }));
        } finally {
            setIsLoadingDropdowns(prev => ({ ...prev, analyticsTools: false }));
        }
    };

    // Fetch environments
    const fetchEnvironmentsOptions = async () => {
        try {
            setIsLoadingDropdowns(prev => ({ ...prev, environments: true }));
            const envs = await fetchEnvironments();
            setEnvironments(envs);
            setDropdownErrors(prev => ({ ...prev, environments: null }));
        } catch (error) {
            console.error('Failed to fetch environments:', error);
            setDropdownErrors(prev => ({ 
                ...prev, 
                environments: 'Failed to load environments. Please try again.' 
            }));
        } finally {
            setIsLoadingDropdowns(prev => ({ ...prev, environments: false }));
        }
    };

    // Fetch platforms
    const fetchPlatformsOptions = async () => {
        try {
            setIsLoadingDropdowns(prev => ({ ...prev, platforms: true }));
            const plats = await fetchPlatforms();
            setPlatforms(plats);
            setDropdownErrors(prev => ({ ...prev, platforms: null }));
        } catch (error) {
            console.error('Failed to fetch platforms:', error);
            setDropdownErrors(prev => ({ 
                ...prev, 
                platforms: 'Failed to load platforms. Please try again.' 
            }));
        } finally {
            setIsLoadingDropdowns(prev => ({ ...prev, platforms: false }));
        }
    };

    // Fetch industries
    const fetchIndustriesOptions = async () => {
        try {
            setIsLoadingDropdowns(prev => ({ ...prev, industries: true }));
            const inds = await fetchIndustries();
            setIndustries(inds);
            setDropdownErrors(prev => ({ ...prev, industries: null }));
        } catch (error) {
            console.error('Failed to fetch industries:', error);
            setDropdownErrors(prev => ({ 
                ...prev, 
                industries: 'Failed to load industries. Please try again.' 
            }));
        } finally {
            setIsLoadingDropdowns(prev => ({ ...prev, industries: false }));
        }
    };

    const handleChange = (e) => {
        const { name, value } = e.target;
        
        if (name === 'industry') {
            const selectedIndustry = industries.find(i => i.name === value);
            setFormData(prev => ({
                ...prev,
                industry: value,
                industryId: selectedIndustry ? selectedIndustry.id : ''
            }));
        } else {
            setFormData(prev => ({
                ...prev,
                [name]: value
            }));
        }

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
            // Validate form data with dynamic schema
            const projectSchema = createProjectSchema();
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
                    industryId: '',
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

    // Function to retry loading a specific dropdown
    const handleRetryDropdown = (dropdown) => {
        switch (dropdown) {
            case 'analyticsTools':
                fetchAnalyticsToolsOptions();
                break;
            case 'environments':
                fetchEnvironmentsOptions();
                break;
            case 'platforms':
                fetchPlatformsOptions();
                break;
            case 'industries':
                fetchIndustriesOptions();
                break;
            default:
                fetchDropdownOptions();
        }
    };

    // Helper function to render loading spinner
    const renderLoadingSpinner = () => (
        <svg className="animate-spin -ml-1 mr-2 h-4 w-4 text-gray-500" xmlns="http://www.w3.org/2000/svg" fill="none" viewBox="0 0 24 24">
            <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4"></circle>
            <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4zm2 5.291A7.962 7.962 0 014 12H0c0 3.042 1.135 5.824 3 7.938l3-2.647z"></path>
        </svg>
    );

    // Helper function to render dropdown error with retry button
    const renderDropdownError = (dropdown, errorMessage) => (
        <div className="flex items-center text-sm text-red-500 mt-1">
            <span>{errorMessage}</span>
            <button 
                type="button" 
                onClick={() => handleRetryDropdown(dropdown)}
                className="ml-2 text-blue-500 hover:text-blue-700 underline text-xs"
            >
                Retry
            </button>
        </div>
    );

    if (!isOpen) return null;

    return (
        <div className="fixed inset-0 bg-black bg-opacity-50 flex items-center justify-center z-50">
            <div className="bg-white rounded-lg w-full max-w-3xl max-h-[90vh] overflow-y-auto">
                <div className="sticky top-0 bg-white p-4 border-b flex justify-between items-center">
                    <h2 className="text-xl text-blue font-bold">Create New Project</h2>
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
                                maxLength={100}
                                onChange={handleChange}
                                className={`w-full px-3 py-2 border rounded-md ${errors.projectName ? 'border-red-500' : 'border-gray-300'}`}
                                placeholder="Enter project name"
                            />
                            {errors.projectName && (
                                <p className="mt-1 text-sm text-red-500">{errors.projectName}</p>
                            )}
                            {/* <p className="mt-1 text-xs text-gray-500">3-100 characters, unique within organization</p> */}
                            <div className="flex justify-between items-center mt-1">
                                <p className="text-xs text-gray-500">3-100 characters, unique within organization</p>
                                <p className="text-xs text-gray-500">{formData.projectName.length}/100</p>
                            </div>
                        </div>

                        {/* Description */}
                        <div>
                            <label className="block text-sm font-medium text-gray-700 mb-1">
                                Description
                            </label>
                            <textarea
                                name="description"
                                value={formData.description}
                                onChange={handleChange}
                                maxLength={500}
                                rows={3}
                                className={`w-full px-3 py-2 border rounded-md ${errors.description ? 'border-red-500' : 'border-gray-300'}`}
                                placeholder="Enter project description"
                            />
                            {errors.description && (
                                <p className="mt-1 text-sm text-red-500">{errors.description}</p>
                            )}
                            <div className="flex justify-between items-center mt-1">
                                <p className="text-xs text-gray-500">Max 500 characters</p>
                                <p className="text-xs text-gray-500">{formData.description.length}/500</p>
                            </div>
                        </div>

                        <div className="flex gap-4">
                            {/* Industry */}
                            <div className="w-full md:w-1/2">
                                <label className="block text-sm font-medium text-gray-700 mb-1">
                                    Industry <span className="text-red-500">*</span>
                                </label>
                                <div className="relative">
                                    <select
                                        name="industry"
                                        value={formData.industry}
                                        onChange={handleChange}
                                        className={`w-full px-3 py-2 border rounded-md ${errors.industry ? 'border-red-500' : 'border-gray-300'}`}
                                        disabled={isLoadingDropdowns.industries}
                                    >
                                        <option value="">Select Industry</option>
                                        {industries.map(industry => (
                                            <option 
                                                key={industry.id} 
                                                value={industry.name}
                                                data-id={industry.id}
                                            >
                                                {industry.name}
                                            </option>
                                        ))}
                                    </select>
                                    <input 
                                        type="hidden"
                                        name="industryId"
                                        value={industries.find(i => i.name === formData.industry)?.id || ''}
                                    />
                                    {isLoadingDropdowns.industries && (
                                        <div className="absolute right-2 top-2">
                                            {renderLoadingSpinner()}
                                        </div>
                                    )}
                                </div>
                                {errors.industry && (
                                    <p className="mt-1 text-sm text-red-500">{errors.industry}</p>
                                )}
                                {dropdownErrors.industries && (
                                    renderDropdownError('industries', dropdownErrors.industries)
                                )}
                            </div>

                            {/* Platform */}
                            <div className="w-full md:w-1/2">
                                <label className="block text-sm font-medium text-gray-700 mb-1">
                                    Platform <span className="text-red-500">*</span>
                                </label>
                                <div className="relative">
                                    <select
                                        name="platform"
                                        value={formData.platform}
                                        onChange={handleChange}
                                        className={`w-full px-3 py-2 border rounded-md ${errors.platform ? 'border-red-500' : 'border-gray-300'}`}
                                        disabled={isLoadingDropdowns.platforms}
                                    >
                                        <option value="">Select Platform</option>
                                        {platforms.map(platform => (
                                            <option key={platform.id} value={platform.name}>
                                                {platform.name}
                                            </option>
                                        ))}
                                    </select>
                                    {isLoadingDropdowns.platforms && (
                                        <div className="absolute right-2 top-2">
                                            {renderLoadingSpinner()}
                                        </div>
                                    )}
                                </div>
                                {errors.platform && (
                                    <p className="mt-1 text-sm text-red-500">{errors.platform}</p>
                                )}
                                {dropdownErrors.platforms && (
                                    renderDropdownError('platforms', dropdownErrors.platforms)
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
                                <div className="relative">
                                    <select
                                        name="environment"
                                        value={formData.environment}
                                        onChange={handleChange}
                                        className={`w-full px-3 py-2 border rounded-md ${errors.environment ? 'border-red-500' : 'border-gray-300'}`}
                                        disabled={isLoadingDropdowns.environments}
                                    >
                                        <option value="">Select Environment</option>
                                        {environments.map(environment => (
                                            <option key={environment.id} value={environment.name}>
                                                {environment.name}
                                            </option>
                                        ))}
                                    </select>
                                    {isLoadingDropdowns.environments && (
                                        <div className="absolute right-2 top-2">
                                            {renderLoadingSpinner()}
                                        </div>
                                    )}
                                </div>
                                {errors.environment && (
                                    <p className="mt-1 text-sm text-red-500">{errors.environment}</p>
                                )}
                                {dropdownErrors.environments && (
                                    renderDropdownError('environments', dropdownErrors.environments)
                                )}
                            </div>

                            {/* Analytics Tool */}
                            <div className="w-1/2">
                                <label className="block text-sm font-medium text-gray-700 mb-1">
                                    Analytics Tool <span className="text-red-500">*</span>
                                </label>
                                <div className="relative">
                                    <select
                                        name="analyticsTool"
                                        value={formData.analyticsTool}
                                        onChange={handleChange}
                                        className={`w-full px-3 py-2 border rounded-md ${errors.analyticsTool ? 'border-red-500' : 'border-gray-300'}`}
                                        disabled={isLoadingDropdowns.analyticsTools}
                                    >
                                        <option value="">Select Analytics Tool</option>
                                        {analyticsTools.map(tool => (
                                            <option key={tool.id} value={tool.name}>
                                                {tool.name}
                                            </option>
                                        ))}
                                    </select>
                                    {isLoadingDropdowns.analyticsTools && (
                                        <div className="absolute right-2 top-2">
                                            {renderLoadingSpinner()}
                                        </div>
                                    )}
                                </div>
                                {errors.analyticsTool && (
                                    <p className="mt-1 text-sm text-red-500">{errors.analyticsTool}</p>
                                )}
                                {dropdownErrors.analyticsTools && (
                                    renderDropdownError('analyticsTools', dropdownErrors.analyticsTools)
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
                                disabled={isSubmitting || 
                                    isLoadingDropdowns.analyticsTools || 
                                    isLoadingDropdowns.environments || 
                                    isLoadingDropdowns.platforms || 
                                    isLoadingDropdowns.industries}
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