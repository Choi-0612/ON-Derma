import type { NextConfig } from 'next';
const origin = (process.env.API_ORIGIN || 'http://127.0.0.1:8010').replace(/\/$/, '');
const config: NextConfig = {
  // 상위 폴더의 package-lock.json 때문에 작업 루트를 잘못 추정하지 않도록 이 폴더로 고정합니다.
  turbopack: { root: process.cwd() },
  allowedDevOrigins: ['127.0.0.1'],
  async rewrites() { return [{ source: '/api/:path*', destination: `${origin}/api/:path*` }]; },
};
export default config;
