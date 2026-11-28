import './globals.css';
import type { Metadata } from 'next';

export const metadata: Metadata = {
  title: 'ClientSphere — Enterprise CRM & Sales Intelligence',
  description: 'Multi-tenant CRM, Pipeline Kanban, and Workflow Automation Platform',
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
