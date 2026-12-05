'use client';
import {useEffect,useState} from 'react';
import {useSearchParams} from 'next/navigation';
import Link from 'next/link';
import {ArrowRight,ArrowUpRight,Leaf,LoaderCircle} from 'lucide-react';
import {api,readStore,writeStore,storageKey} from '@/lib/api';
import {ErrorBox} from '@/components/Shell';
import type {AuthResponse,OAuthProvider,SocialProvider,User} from '@/lib/types';

// 기존 백엔드(on-derma-frontend-handoff)의 인증 API 계약에 맞춘 화면입니다.
// 사용 엔드포인트: GET/PATCH /auth/me, POST /auth/login, POST /auth/register,
// POST /auth/logout, GET /auth/providers, POST /auth/oauth/{provider}/start
const socialOptions:{id:SocialProvider;name:string}[]=[{id:'kakao',name:'카카오'},{id:'naver',name:'네이버'},{id:'google',name:'Google'}];
const oauthErrors:Record<string,string>={
 unavailable:'간편 로그인을 준비 중입니다. 이메일 로그인으로 이용해 주세요.',
 origin:'로그인 주소가 변경되었습니다. 설정된 서비스 주소에서 다시 시도해 주세요.',
 state:'로그인 요청이 만료되었거나 확인되지 않았습니다. 다시 시도해 주세요.',
 cancelled:'간편 로그인이 취소되었습니다. 원할 때 다시 시작할 수 있어요.',
 provider:'로그인 서비스에 연결하지 못했습니다. 잠시 후 다시 시도해 주세요.',
};
const sessionKey=storageKey('live','session');

function SocialIcon({id}:{id:SocialProvider}){
 if(id==='kakao')return(
  <svg width="18" height="18" viewBox="0 0 18 18" fill="none" aria-hidden="true">
   <path fill="#191919" d="M9 1.8C4.58 1.8 1 4.6 1 8.05c0 2.23 1.49 4.19 3.74 5.29l-.95 3.49c-.08.3.26.54.52.36l4.16-2.76c.17.01.35.02.53.02 4.42 0 8-2.8 8-6.4S13.42 1.8 9 1.8Z"/>
  </svg>
 );
 if(id==='naver')return(
  <svg width="16" height="16" viewBox="0 0 16 16" fill="none" aria-hidden="true">
   <path fill="#FFFFFF" d="M10.85 8.56 4.91 0H0v16h5.15V7.44L11.09 16H16V0h-5.15v8.56Z"/>
  </svg>
 );
 return(
  <svg width="18" height="18" viewBox="0 0 18 18" fill="none" aria-hidden="true">
   <path fill="#4285F4" d="M17.64 9.2c0-.64-.06-1.25-.16-1.84H9v3.48h4.84a4.14 4.14 0 0 1-1.8 2.72v2.26h2.92c1.7-1.57 2.68-3.88 2.68-6.62Z"/>
   <path fill="#34A853" d="M9 18c2.43 0 4.47-.8 5.96-2.18l-2.92-2.26c-.8.54-1.83.86-3.04.86-2.34 0-4.33-1.58-5.04-3.71H.96v2.33A9 9 0 0 0 9 18Z"/>
   <path fill="#FBBC05" d="M3.96 10.71A5.41 5.41 0 0 1 3.68 9c0-.59.1-1.17.28-1.71V4.96H.96A9 9 0 0 0 0 9c0 1.45.35 2.82.96 4.04l3-2.33Z"/>
   <path fill="#EA4335" d="M9 3.58c1.32 0 2.5.45 3.44 1.35l2.58-2.58C13.46.89 11.43 0 9 0A9 9 0 0 0 .96 4.96l3 2.33C4.67 5.16 6.66 3.58 9 3.58Z"/>
  </svg>
 );
}

export default function Auth(){
 const params=useSearchParams();
 const[signup,setSignup]=useState(false);
 const[email,setEmail]=useState('');const[name,setName]=useState('');const[password,setPassword]=useState('');const[confirmation,setConfirmation]=useState('');
 const[busy,setBusy]=useState(false);const[user,setUser]=useState<User|null>(null);
 const[error,setError]=useState('');const[note,setNote]=useState('');
 const[providers,setProviders]=useState<OAuthProvider[]>([]);const[providersLoading,setProvidersLoading]=useState(true);

 useEffect(()=>{const code=params.get('oauth_error');if(code)setError(oauthErrors[code]||oauthErrors.provider);},[params]);
 useEffect(()=>{
  const c=new AbortController();
  api<AuthResponse>('/auth/me','GET',undefined,c.signal).then(r=>{setUser(r?.user??null);if(r?.session_id)writeStore(sessionKey,r.session_id);}).catch(()=>{});
  api<{providers:OAuthProvider[]}>('/auth/providers','GET',undefined,c.signal).then(r=>setProviders(Array.isArray(r?.providers)?r.providers:[])).catch(()=>setProviders([])).finally(()=>{if(!c.signal.aborted)setProvidersLoading(false);});
  return()=>c.abort();
 },[]);

 function changeMode(next:boolean){setSignup(next);setError('');setNote('');setPassword('');setConfirmation('');}

 async function submit(){
  if(busy)return;
  if(signup&&!name.trim()){setError('사용할 닉네임을 입력해 주세요.');return;}
  if(signup&&password!==confirmation){setError('비밀번호가 일치하지 않습니다. 다시 확인해 주세요.');return;}
  setBusy(true);setError('');setNote('');
  try{
   const r=await api<AuthResponse>(signup?'/auth/register':'/auth/login','POST',{email:email.trim(),password,...(signup?{name:name.trim()}:{})});
   setUser(r.user);if(r.session_id)writeStore(sessionKey,r.session_id);
   setNote(signup?'회원가입을 완료했어요.':'로그인했어요.');setPassword('');setConfirmation('');
  }catch(e){setError((e as Error).message);}finally{setBusy(false);}
 }

 async function social(provider:SocialProvider){
  if(busy)return;setBusy(true);setError('');
  try{
   // 진행 중인 문진이 있으면 로그인 전에 서버 세션에 저장해 계정과 연결되게 합니다.
   const sessionId=readStore<string|null>(sessionKey,null);const draft=readStore<unknown>(storageKey('live','draft'),null);
   if(sessionId&&draft)await api(`/sessions/${encodeURIComponent(sessionId)}/profile`,'PATCH',draft).catch(()=>{});
   const {url}=await api<{url:string}>(`/auth/oauth/${provider}/start`,'POST',undefined,undefined,{'X-Client-Origin':window.location.origin});
   window.location.assign(url);
  }catch(e){setError((e as Error).message);setBusy(false);}
 }

 async function logout(){
  setBusy(true);setError('');
  try{await api('/auth/logout','POST');setUser(null);writeStore(sessionKey,null);setNote('로그아웃했어요.');}
  catch(e){setError((e as Error).message);}finally{setBusy(false);}
 }

 const enabled=(id:SocialProvider)=>{
  if(providersLoading||providers.length===0)return true;
  const found=providers.find(p=>p.id===id);
  return found?found.enabled:true;
 };
 const visibleSocial=socialOptions.filter(o=>enabled(o.id));
 return <div className="auth-layout container">
 <section className="auth-form">{user?<><h2>{user.name||'사용자'}님, 반가워요.</h2>{user.email&&<p>{user.email}</p>}<span className="badge">{({kakao:'카카오',naver:'네이버',google:'Google',email:'이메일'} as Record<string,string>)[user.provider]||user.provider} 계정</span><div className="auth-done"><Link className="button" href="/saved">나의 가이드 보기</Link><Link className="text-link" href="/consultation">새 가이드 만들기 <ArrowRight size={16}/></Link></div><p className="auth-local">저장한 가이드는 현재 브라우저에서만 볼 수 있어요.</p><button className="text-link auth-logout" onClick={()=>void logout()} disabled={busy}>로그아웃</button></>
 :<><h1>{signup?'회원가입':'내 가이드 이어보기'}</h1><p className="auth-sub">로그인 없이도 새 가이드를 만들 수 있어요.</p>
 <form onSubmit={e=>{e.preventDefault();void submit();}}>
  {signup&&<label className="field-label">닉네임<input required maxLength={80} value={name} autoComplete="nickname" onChange={e=>setName(e.target.value)}/></label>}
  <label className="field-label">이메일<input required type="email" value={email} autoComplete="email" placeholder="hello@example.com" onChange={e=>setEmail(e.target.value)}/></label>
  <label className="field-label">비밀번호<input required minLength={signup?8:1} type="password" value={password} autoComplete={signup?'new-password':'current-password'} placeholder={signup?'8자 이상 입력해 주세요':'비밀번호를 입력해 주세요'} onChange={e=>setPassword(e.target.value)}/></label>
  {signup&&<label className="field-label">비밀번호 확인<input required minLength={8} type="password" value={confirmation} autoComplete="new-password" onChange={e=>setConfirmation(e.target.value)}/></label>}
  <button className="button" disabled={busy}>{busy?<LoaderCircle className="spin" size={17}/>:null}{signup?'회원가입':'로그인'}</button>
 </form>
 <p className="auth-switch">{signup?'이미 계정이 있나요? ':'처음이신가요? '}<button disabled={busy} onClick={()=>changeMode(!signup)}>{signup?'로그인':'회원가입'}</button></p>
 {visibleSocial.length>0&&<><div className="divider"><span>간편 로그인</span></div>{visibleSocial.map(o=><button type="button" className={`social-login ${o.id}`} key={o.id} disabled={busy} onClick={()=>void social(o.id)}><SocialIcon id={o.id}/><span>{o.name}로 계속하기</span></button>)}</>}
 <Link className="auth-skip" href="/consultation">로그인 없이 새 가이드 만들기</Link></>}
 {note&&<p className="success-note" role="status">{note}</p>}{error&&<ErrorBox message={error}/>}</section></div>;
}
