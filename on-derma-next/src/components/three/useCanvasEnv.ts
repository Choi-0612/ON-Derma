'use client';
// 3D 캔버스 공통: WebGL 지원 여부, 화면 안에 있는지(밖이면 그리기 멈춤), 움직임 줄이기 설정.
import { useEffect, useState, type RefObject } from 'react';

function hasWebGL() {
  try {
    const c = document.createElement('canvas');
    return !!(c.getContext('webgl2') || c.getContext('webgl'));
  } catch {
    return false;
  }
}

export function useCanvasEnv(ref: RefObject<HTMLElement | null>) {
  const [gl, setGl] = useState<boolean | null>(null);
  const [inView, setInView] = useState(true);
  const [reduced, setReduced] = useState(false);

  useEffect(() => {
    setGl(hasWebGL());
    const mq = window.matchMedia('(prefers-reduced-motion: reduce)');
    const sync = () => setReduced(mq.matches);
    sync();
    mq.addEventListener('change', sync);
    return () => mq.removeEventListener('change', sync);
  }, []);

  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    const io = new IntersectionObserver(([e]) => setInView(e.isIntersecting), { rootMargin: '120px' });
    io.observe(el);
    return () => io.disconnect();
  }, [ref]);

  return { gl, inView, reduced };
}
