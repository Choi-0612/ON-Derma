import {Suspense} from 'react';
import Auth from '@/features/Auth';
export const metadata={title:'로그인'};
export default function Page(){return <Suspense fallback={<div className="loading-state">로그인 화면을 준비해요.</div>}><Auth/></Suspense>;}
