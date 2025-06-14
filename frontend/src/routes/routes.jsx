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
import Register from '../components/auth/Register';
import AuthPage from '../components/auth/AuthPage';
import ProjectsListing from '../components/dashboard/ProjectsListing';
import ProjectDetailsScreen from '../components/dashboard/ProjectDetailsScreen';


// Define root route (empty shell)
const rootRoute = createRootRoute({
  component: () => <Outlet />
});

// App layout route (protected routes with sidebar)
const appLayoutRoute = createRoute({
  getParentRoute: () => rootRoute,
  id: 'appLayout',
  component: RootLayout
});

// Login route (public) directly under root
const loginRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: '/login',
  component: AuthPage, // Use AuthPage for combined login/register
});

// Register route (public) directly under root
const registerRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: '/register',
  component: Register,
});

// Dashboard route under appLayout
const dashboardRoute = createRoute({
  getParentRoute: () => appLayoutRoute,
  path: '/',
  component: ProjectsListing,
});

const projectsRoute = createRoute({
  getParentRoute: () => appLayoutRoute,
  path: '/projects',
  component: Dashboard,
});

// Project details route
const projectDetailsRoute = createRoute({
  getParentRoute: () => appLayoutRoute,
  path: '/projects/$projectId/details',
  component: ProjectDetailsScreen,
});

// Route tree with proper nesting
const routeTree = rootRoute.addChildren([
  loginRoute,
  registerRoute,
  appLayoutRoute.addChildren([
    dashboardRoute,
    projectsRoute,
    projectDetailsRoute
  ])
]);

// Create router
export const router = createRouter({ routeTree });
export { projectDetailsRoute };