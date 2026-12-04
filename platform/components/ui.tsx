import type {ReactNode} from 'react';
import {clsx} from 'clsx';
import {twMerge} from 'tailwind-merge';
export const cn=(...x:Parameters<typeof clsx>)=>twMerge(clsx(...x));
export function Card({title,subtitle,children,className}:{title?:string;subtitle?:string;children:ReactNode;className?:string}){return <section className={cn('panel',className)}>{title&&<div className="panel-head"><h2>{title}</h2>{subtitle&&<p>{subtitle}</p>}</div>}{children}</section>}
export function Badge({children,tone='neutral'}:{children:ReactNode;tone?:string}){return <span className={`pill ${tone}`}>{children}</span>}
export function Empty({children='No observations available.'}:{children?:ReactNode}){return <div className="empty">{children}</div>}
export function Table({headers,rows}:{headers:string[];rows:ReactNode[][]}){return rows.length?<div className="table-wrap"><table><thead><tr>{headers.map((h,i)=><th key={i}>{h}</th>)}</tr></thead><tbody>{rows.map((r,i)=><tr key={i}>{r.map((c,j)=><td key={j}>{c}</td>)}</tr>)}</tbody></table></div>:<Empty/>}
