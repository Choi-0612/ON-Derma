import {Suspense} from 'react';
import Intake from '@/features/Intake';
export const metadata={title:'피부 문진'};
export default function Page(){return <Suspense fallback={<div className="loading-state">문진을 준비하고 있어요.</div>}><Intake/></Suspense>;}
