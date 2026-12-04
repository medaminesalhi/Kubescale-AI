import {NextResponse} from 'next/server';
import {snapshot,sectionNames} from '@/lib/server';
export const dynamic='force-dynamic';
export const runtime='nodejs';
export async function GET(_request:Request,{params}:{params:Promise<{section:string}>}){
 const {section}=await params;
 if(!sectionNames.includes(section))return NextResponse.json({error:'Unknown section'},{status:404});
 return NextResponse.json(await snapshot(section),{headers:{'Cache-Control':'no-store'}});
}
