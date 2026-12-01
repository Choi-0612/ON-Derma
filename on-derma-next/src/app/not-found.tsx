import Link from 'next/link';
export default function NotFound(){return <div className="container empty-page not-found"><span className="eyebrow">페이지를 찾을 수 없어요</span><h1>조금 다른 길로 오셨네요.</h1><p>홈에서 다시 시작해 주세요.</p><Link className="button" href="/">홈으로 돌아가기 →</Link></div>;}
