import NewLogin from '@/components/new-login';

export default function LoginPage() {
  // Preload is handled in login/layout.tsx to avoid duplicates
  // This reduces JavaScript execution on login page
  return <NewLogin />;
}
