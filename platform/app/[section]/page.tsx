import Dashboard from '@/components/dashboard';
import {notFound} from 'next/navigation';
export default async function Page({params}:{params:Promise<{section:string}>}){const {section}=await params;if(!['overview','infrastructure','autoscaling','models','pipelines','benchmarks','architecture'].includes(section))notFound();return <Dashboard section={section}/>;}
