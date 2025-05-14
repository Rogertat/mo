import React from 'react';
import { useForm } from '@tanstack/react-form';
import { useMutation } from '@tanstack/react-query';
import { changePassword } from '../../api/projectsApi';
import { passwordChangeSchema } from '../../schemas/validationSchemas';

const ChangePassword = () => {
  const changePasswordMutation = useMutation({
    mutationFn: changePassword,
    onSuccess: () => {
      alert('Password successfully changed!');
      form.reset();
    },
  });

  const form = useForm({
    defaultValues: {
      currentPassword: '',
      newPassword: '',
      confirmPassword: '',
    },
    onSubmit: async ({ value }) => {
      try {
        // Validate passwords match
        if (value.newPassword !== value.confirmPassword) {
          return { error: new Error("Passwords don't match") };
        }
        
        // Validate with Zod
        passwordChangeSchema.parse(value);
        
        // Submit to API
        changePasswordMutation.mutate(value);
        
        return { status: 'success' };
      } catch (error) {
        console.error('Validation error:', error);
        return { error };
      }
    },
  });

  return (
    <div className="p-6">
      <h1 className="text-2xl font-bold mb-6">Change Password</h1>
      
      <div className="bg-white rounded-md shadow-sm p-6 max-w-md mx-auto">
        {changePasswordMutation.isSuccess && (
          <div className="mb-4 p-3 bg-green-100 text-green-800 rounded">
            Password changed successfully!
          </div>
        )}
        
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
                  Current Password
                </label>
                <form.Field
                  name="currentPassword"
                  validators={{
                    onChange: ({ value }) => {
                      try {
                        passwordChangeSchema.shape.currentPassword.parse(value);
                      } catch (error) {
                        return error.message;
                      }
                    },
                  }}
                  children={(field) => (
                    <div>
                      <input
                        type="password"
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
                  New Password
                </label>
                <form.Field
                  name="newPassword"
                  validators={{
                    onChange: ({ value }) => {
                      try {
                        passwordChangeSchema.shape.newPassword.parse(value);
                      } catch (error) {
                        return error.message;
                      }
                    },
                  }}
                  children={(field) => (
                    <div>
                      <input
                        type="password"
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
                  Confirm New Password
                </label>
                <form.Field
                  name="confirmPassword"
                  validators={{
                    onChange: ({ value }) => {
                      if (value !== form.getFieldValue('newPassword')) {
                        return "Passwords do not match";
                      }
                      
                      try {
                        passwordChangeSchema.shape.confirmPassword.parse(value);
                      } catch (error) {
                        return error.message;
                      }
                    },
                  }}
                  children={(field) => (
                    <div>
                      <input
                        type="password"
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
            </div>
            
            <div className="mt-6">
              <button
                type="submit"
                disabled={changePasswordMutation.isPending}
                className="w-full px-4 py-2 bg-indigo-700 text-white rounded-md hover:bg-indigo-800 disabled:opacity-50"
              >
                {changePasswordMutation.isPending ? 'Changing Password...' : 'Change Password'}
              </button>
            </div>
          </form>
        </form.Provider>
      </div>
    </div>
  );
};

export default ChangePassword;