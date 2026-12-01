import type { Metadata } from 'next';
import './globals.css';
import { Header, Footer } from '@/components/Shell';
export const metadata:Metadata={title:{default:'ON.Derma — 내 피부에서 시작하는 메이크업',template:'%s | ON.Derma'},description:'피부 고민과 화장 습관을 연결하는 개인 뷰티 가이드. 메이크업 방법부터 스킨케어 성분과 제품 후보까지.',robots:{index:false,follow:false}};
export default function Layout({children}:{children:React.ReactNode}){return <html lang="ko"><body><a className="skip" href="#main">본문으로 바로가기</a><Header/><main id="main">{children}</main><Footer/></body></html>;}
