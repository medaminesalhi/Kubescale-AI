import type { Metadata } from 'next';
import './globals.css';
export const metadata:Metadata={title:'KubeScale AI | Intelligent Autoscaling',description:'Kubernetes resource intelligence and MLOps observability'};
export default function Layout({children}:{children:React.ReactNode}){return <html lang="en" suppressHydrationWarning><body>{children}</body></html>}
