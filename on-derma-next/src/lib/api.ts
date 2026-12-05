import type { Job, Profile, Result, Session, ProductPreferences, SkinTypeResult, SkinTypeSubmission, User } from './types';
export type Mode = 'demo' | 'live';
export type SavedBsti = { result: SkinTypeResult; submission: SkinTypeSubmission; date: string };
export function readSavedBsti(): SavedBsti | null { try { return JSON.parse(localStorage.getItem('on-derma-next:v1:bsti') || 'null'); } catch { return null; } }
export function saveBsti(data: SavedBsti) { try { localStorage.setItem('on-derma-next:v1:bsti', JSON.stringify(data)); } catch {} }
export const USER_CACHE_KEY = 'on-derma-next:v1:user';
export const AUTH_EVENT = 'on-derma:auth-change';
export function readCachedUser(): User | null { try { return JSON.parse(localStorage.getItem(USER_CACHE_KEY) || 'null'); } catch { return null; } }
export function writeCachedUser(user: User | null) {
  try {
    if (user) localStorage.setItem(USER_CACHE_KEY, JSON.stringify(user));
    else localStorage.removeItem(USER_CACHE_KEY);
    window.dispatchEvent(new CustomEvent(AUTH_EVENT, { detail: user }));
  } catch {}
}
export const emptyProfile: Profile = {concerns:[],primary_concern:'',makeup_discomfort:'',skin_type:'',makeup_purpose:'',tools:[],excluded_ingredients:[],product_category:null,budget:null};
export class JobFailedError extends Error {}
export class ApiError extends Error { constructor(public status:number,message:string){super(message);} }
export async function api<T>(path:string, method='GET', data?:unknown, signal?:AbortSignal, extraHeaders?:Record<string,string>):Promise<T>{
  const timeout=AbortSignal.timeout(60000);let r:Response;
  const headers:Record<string,string>={...(data===undefined?{}:{'Content-Type':'application/json'}),...(extraHeaders||{})};
  try{r=await fetch(`/api${path}`,{method,credentials:'same-origin',cache:'no-store',signal:signal?AbortSignal.any([signal,timeout]):timeout,headers,body:data===undefined?undefined:JSON.stringify(data)});}
  catch(e){if(timeout.aborted&&!signal?.aborted)throw new Error('응답이 늦어지고 있어요. 잠시 후 다시 시도해 주세요.');throw e;}
  if(r.status===204)return null as T;
  const body=await r.json().catch(()=>null);
  if(!r.ok)throw new ApiError(r.status,typeof body?.detail==='string'?body.detail:'서버에 연결하지 못했어요. 연결 상태를 확인해 주세요.');
  return body as T;
}
export async function waitJob(job:Job, signal:AbortSignal, update?:(status:string)=>void):Promise<Job>{
  const start=Date.now(); let current=job; let failures=0;
  while(!signal.aborted){
    if(current.status==='completed')return current;
    if(current.status==='failed')throw new JobFailedError(current.error || '가이드 생성에 실패했어요.');
    if(Date.now()-start>240000)throw new Error('생성이 오래 걸리고 있어요. 결과 페이지에서 다시 연결하면 같은 작업을 확인합니다.');
    update?.(current.status);
    await new Promise<void>((resolve,reject)=>{const t=setTimeout(()=>{signal.removeEventListener('abort',cancel);resolve();},600);function cancel(){clearTimeout(t);reject(new DOMException('Aborted','AbortError'));}signal.addEventListener('abort',cancel,{once:true});});
    signal.throwIfAborted();
    try{current=await api<Job>(`/analyses/${encodeURIComponent(job.id)}`,'GET',undefined,AbortSignal.any([signal,AbortSignal.timeout(15000)]));failures=0;}
    catch(e){if(signal.aborted)throw e;if(e instanceof ApiError && [401,403,404].includes(e.status))throw e;if(++failures>=3)throw new Error('결과 조회 연결이 끊겼어요. 다시 연결해 주세요.');}
  }
  throw new DOMException('Aborted','AbortError');
}
export async function restoreResult(id:string,signal:AbortSignal,update?:(status:string)=>void):Promise<Result>{
 const s=await api<Session>(`/sessions/${encodeURIComponent(id)}`,'GET',undefined,signal);
 const matching=s.analyses.filter(j=>j.profile_version===s.profile_version);
 const job=matching.filter(j=>j.kind==='analysis' && j.status==='completed').at(-1);
 const active=matching.filter(j=>['queued','running'].includes(j.status)).at(-1);
 if(active){await waitJob(active,signal,update);return restoreResult(id,signal,update);}
 if(!job)throw new Error('완료된 가이드가 없어요. 문진을 확인하고 생성을 시작해 주세요.');
 return job.result as Result;
}
export function storageKey(mode:Mode,name:string){return `on-derma-next:v1:${mode}:${name}`;}
export function readStore<T>(key:string,fallback:T):T{try{return JSON.parse(sessionStorage.getItem(key)||'null')??fallback;}catch{return fallback;}}
export function writeStore(key:string,value:unknown){try{sessionStorage.setItem(key,JSON.stringify(value));}catch{/* 브라우저 저장 제한 시 다운로드로 보관 */}}
export type SavedView={tab:string;selection:string[];sort:'ingredients'|'oliveyoung';prefs:ProductPreferences};
export type SavedGuide={id:string;date:string;result:Result;mode:Mode;view?:SavedView};
export function readSaved():SavedGuide[]{try{return JSON.parse(localStorage.getItem('on-derma-next:v1:saved')||'[]');}catch{return [];}}
export const SAVE_LIMIT=7;
export class SaveFullError extends Error {}
export function saveGuide(item:SavedGuide){const current=readSaved();const exists=current.some(x=>x.id===item.id&&x.mode===item.mode);if(!exists&&current.filter(x=>x.mode===item.mode).length>=SAVE_LIMIT)throw new SaveFullError('full');const all=current.filter(x=>!(x.id===item.id&&x.mode===item.mode));localStorage.setItem('on-derma-next:v1:saved',JSON.stringify([item,...all]));}
export function downloadGuide(r:Result,selected:string[]){
 const text=['# ON.Derma 나의 가이드',r.guide.profile_summary,'## 메이크업',...r.guide.makeup_steps.map((s,i)=>`### ${i+1}. ${s.title}\n${s.method}`),'## 스킨케어 성분',...r.guide.ingredient_candidates.map(c=>`- ${c.name}: ${c.reason}`),...(()=>{const picked=r.products.filter(p=>selected.includes(p.id));return picked.length?['## 선택한 제품',...picked.map(p=>`- ${p.name}: ${p.reason}${p.oliveyoung_url?`\n${p.oliveyoung_url}`:''}`)]:[];})(),...(r.external_supplement?.findings.length?['## 구글 검색 보완 자료 (검토 전)',...r.external_supplement.findings.map(f=>[f.ingredient,f.topic,f.summary,`연구 대상: ${f.study_population}`,`시험 제형: ${f.studied_formulation}`,...f.limitations,...f.sources.map(s=>`${s.title}: ${s.url}`)].filter(Boolean).join('\n'))]:[]),'## 참고 사항',...r.guide.limitations,r.product_notice].join('\n\n');
 const url=URL.createObjectURL(new Blob([text],{type:'text/markdown;charset=utf-8'}));const a=document.createElement('a');a.href=url;a.download='ON-Derma-guide.md';a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
}
export type {ProductPreferences};
