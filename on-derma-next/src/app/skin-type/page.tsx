import {Suspense} from 'react';
import SkinTest from '@/features/SkinTest';
export const metadata={title:'피부유형 테스트'};
export default function Page(){return <Suspense fallback={<div className="loading-state">피부유형 설문을 준비해요.</div>}><SkinTest/></Suspense>;}
