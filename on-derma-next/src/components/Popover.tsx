'use client';
import {useEffect,type RefObject} from 'react';
/** Closes a small popover on outside click or Escape; Escape returns focus to the trigger. */
export function useDismiss(open:boolean,close:()=>void,root:RefObject<HTMLElement|null>,trigger?:RefObject<HTMLElement|null>){
 useEffect(()=>{if(!open)return;
  const onDown=(e:PointerEvent)=>{if(root.current&&!root.current.contains(e.target as Node))close();};
  const onKey=(e:KeyboardEvent)=>{if(e.key==='Escape'){close();trigger?.current?.focus();}};
  document.addEventListener('pointerdown',onDown);document.addEventListener('keydown',onKey);
  return()=>{document.removeEventListener('pointerdown',onDown);document.removeEventListener('keydown',onKey);};
 },[open,close,root,trigger]);
}
