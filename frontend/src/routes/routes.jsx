// src/routes/routes.jsx
import { 
  createRootRoute, 
  createRoute, 
  createRouter,
  Outlet 
} from '@tanstack/react-router';

// Import components directly
import RootLayout from '../components/layout/RootLayout';
import Dashboard from '../components/dashboard/Dashboard';
import Login from '../components/auth/Login';

// Define a simple root route
const rootRoute = createRootRoute({
  component: () => <Outlet />
});

// Login route (public)
const loginRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: '/login',
  component: Login,
});

// Dashboard route
const indexRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: '/',
  component: RootLayout,
});

// Simple route tree without auth protection for debugging
const routeTree = rootRoute.addChildren([
  loginRoute,
  indexRoute
]);

// Create router
export const router = createRouter({ routeTree });