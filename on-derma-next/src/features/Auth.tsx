'use client';
import {useEffect,useState} from 'react';
import {useSearchParams} from 'next/navigation';
import Link from 'next/link';
import {ArrowRight} from 'lucide-react';
import {api,readStore,writeStore,storageKey,AUTH_EVENT,readCachedUser,writeCachedUser} from '@/lib/api';
import {ErrorBox} from '@/components/Shell';
import type {AuthResponse,OAuthProvider,SocialProvider,User} from '@/lib/types';

// 보안 정책에 따라 자체 이메일·비밀번호 회원가입은 비활성화하고 카카오·Google OAuth 2.0 간편 로그인만 사용합니다.
const socialOptions:{id:SocialProvider;name:string}[]=[{id:'kakao',name:'카카오'},{id:'google',name:'Google'}];
const oauthErrors:Record<string,string>={
 unavailable:'간편 로그인을 일시적으로 사용할 수 없습니다. 잠시 후 다시 시도해 주세요.',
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
 const[busy,setBusy]=useState(false);const[user,setUser]=useState<User|null>(null);
 const[error,setError]=useState('');const[note,setNote]=useState('');
 const[providers,setProviders]=useState<OAuthProvider[]>([]);const[providersLoading,setProvidersLoading]=useState(true);

 useEffect(()=>{const code=params.get('oauth_error');if(code)setError(oauthErrors[code]||oauthErrors.provider);},[params]);
 useEffect(()=>{
  setUser(readCachedUser());
  const onAuth=(e:Event)=>setUser((e as CustomEvent<User|null>).detail??readCachedUser());
  window.addEventListener(AUTH_EVENT,onAuth);
  const c=new AbortController();
  api<AuthResponse>('/auth/me','GET',undefined,c.signal).then(r=>{
   const next=r?.user??null;
   setUser(next);
   writeCachedUser(next);
   if(r?.session_id)writeStore(sessionKey,r.session_id);
  }).catch(()=>{});
  api<{providers:OAuthProvider[]}>('/auth/providers','GET',undefined,c.signal).then(r=>setProviders(Array.isArray(r?.providers)?r.providers:[])).catch(()=>setProviders([])).finally(()=>{if(!c.signal.aborted)setProvidersLoading(false);});
  return()=>{c.abort();window.removeEventListener(AUTH_EVENT,onAuth);};
 },[]);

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
  try{await api('/auth/logout','POST');setUser(null);writeCachedUser(null);writeStore(sessionKey,null);setNote('로그아웃했어요.');}
  catch(e){setError((e as Error).message);}finally{setBusy(false);}
 }

 async function withdraw(){
  if(busy)return;
  if(!window.confirm('정말 회원탈퇴 하시겠어요?\n계정 정보와 서버에 연결된 상담 기록이 즉시 삭제되며 복구할 수 없습니다.'))return;
  setBusy(true);setError('');
  try{
   await api('/auth/me','DELETE');
   setUser(null);writeCachedUser(null);writeStore(sessionKey,null);
   try{localStorage.removeItem('on-derma-next:v1:saved');localStorage.removeItem('on-derma-next:v1:bsti');}catch{}
   setNote('회원탈퇴가 완료되었어요.');
  }catch(e){setError((e as Error).message);}finally{setBusy(false);}
 }

 const enabled=(id:SocialProvider)=>{
  if(providersLoading||providers.length===0)return true;
  const found=providers.find(p=>p.id===id);
  return found?found.enabled:true;
 };
 const visibleSocial=socialOptions.filter(o=>enabled(o.id));
 return <div className="auth-layout container">
 <section className="auth-form">{user?<><h2>{user.name||'사용자'}님, 반가워요.</h2>{user.email&&<p>{user.email}</p>}<span className="badge">{({kakao:'카카오',naver:'네이버',google:'Google',email:'이메일'} as Record<string,string>)[user.provider]||user.provider} 계정</span><div className="auth-done"><Link className="button" href="/saved">나의 가이드 보기</Link><Link className="text-link" href="/consultation">새 가이드 만들기 <ArrowRight size={16}/></Link></div><p className="auth-local">저장한 가이드는 현재 브라우저에서만 볼 수 있어요.</p><div className="auth-account-footer"><button type="button" className="text-link auth-logout" onClick={()=>void logout()} disabled={busy}>로그아웃</button><span className="auth-dot" aria-hidden="true">·</span><button type="button" className="text-link auth-withdraw" onClick={()=>void withdraw()} disabled={busy}>회원탈퇴</button></div></>
 :<><h1>내 가이드 이어보기</h1><p className="auth-sub">비밀번호를 따로 저장하지 않고 카카오 또는 Google 계정으로 안전하게 로그인해요.</p>
 <div className="social-stack">{visibleSocial.map(o=><button type="button" className={`social-login ${o.id}`} key={o.id} disabled={busy} onClick={()=>void social(o.id)}><SocialIcon id={o.id}/><span>{o.name}로 계속하기</span></button>)}</div>
 <Link className="auth-skip" href="/consultation">로그인 없이 새 가이드 만들기</Link></>}
 {note&&<p className="success-note" role="status">{note}</p>}{error&&<ErrorBox message={error}/>}</section></div>;
}
