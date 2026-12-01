import {Suspense} from 'react';
import Guide from '@/features/Guide';
export const metadata={title:'뷰티 가이드'};
export default async function Page({params}:{params:Promise<{id:string}>}){const {id}=await params;return <Suspense fallback={<div className="loading-state">가이드를 불러오고 있어요.</div>}><Guide id={id}/></Suspense>;}
