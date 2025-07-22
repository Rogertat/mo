import ClientLayout from "../client-layout"
 
interface XdrLayoutProps {
  readonly children: React.ReactNode;
}

export default function XdrLayout({ children }: XdrLayoutProps) {
  return <ClientLayout>{children}</ClientLayout>
} 