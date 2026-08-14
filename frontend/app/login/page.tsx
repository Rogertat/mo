import React, { Suspense } from 'react';

const NewLogin = React.lazy(() => import('@/components/new-login'));

const LoginLoading = () => (
  <div className="min-h-screen flex items-center justify-center bg-white">
    <div className="text-center">
      <div className="animate-spin rounded-full h-12 w-12 border-b-2 border-green-600 mx-auto mb-4" />
      <p className="text-gray-600">Loading login page...</p>
    </div>
  </div>
);

export default function LoginPage() {
  return (
    <Suspense fallback={<LoginLoading />}>
      <NewLogin />
    </Suspense>
  );
}
