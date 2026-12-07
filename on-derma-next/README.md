# ON.Derma Frontend (`on-derma-next`)

**ON.Derma (온더마)** 의 Next.js 16 (App Router) + React 19 + TypeScript 프로덕션 웹 프론트엔드입니다.  
현재 **Vercel**에 배포되어 있으며, `/api/:path*` 리버스 프록시를 통해 **Modal Serverless L4 GPU** 백엔드와 단일 오리진 쿠키로 통신합니다.

- **실서비스 URL**: https://on-derma.vercel.app
- **디자인 시스템**: 클린 블루(Clean Blue) 기반 반응형 웹 UI

---

## 주요 라우트 구성

| 경로 | 기능 설명 |
| :--- | :--- |
| `/` | 2D 실사 캔버스 4단계 메이크업 직접 체험 히어로 (`PhotoFaceScene`) 및 서비스 안내 |
| `/consultation` | 얼굴 부위 맵(`FaceZoneMap`) 기반 6문항 피부·화장 습관 맞춤 문진 |
| `/skin-type` | 바우만 4축(유수분·민감도·색소·탄력) 16문항 실시간 진단 및 BSTI 16유형 캐릭터 해설 |
| `/guide/[id]` | 3탭 AI 리포트([바르는 순서 · 추천 성분 · 제품 비교]), 추가 Q&A 패널, 최대 3개 본품 비교 |
| `/guide/demo` | AI 모델 호출 없이 화면 흐름을 즉시 확인할 수 있는 예시 리포트 |
| `/saved` | 브라우저에 저장된 가이드(최대 7건) 및 BSTI 진단 이력 관리 |
| `/login` | 카카오·Google OAuth 2.0 전용 간편 로그인, 내 계정 관리 및 회원탈퇴 |

---

## 환경 변수 및 리버스 프록시

`next.config.ts`의 `rewrites()`는 빌드 시 `API_ORIGIN`을 읽어 모든 `/api/:path*` 요청을 백엔드로 중계합니다.

- **프로덕션 (`Vercel`)**: `API_ORIGIN=https://<your-modal-endpoint>.modal.run`
- **API 타임아웃**: 서버리스 GPU 콜드 스타트를 고려해 단일 요청 `60초`, 가이드 생성 작업 폴링 `240초`로 설정 (`src/lib/api.ts`)

---

## 프로덕션 배포 (Vercel)

```bash
cd on-derma-next
npm install
vercel deploy --prod --build-env API_ORIGIN=https://<your-modal-endpoint>.modal.run
```

<details>
  <summary><b>개발용 서버 단독 실행 (선택)</b></summary>

  ```bash
  cd on-derma-next
  npm install
  API_ORIGIN=https://<your-modal-endpoint>.modal.run npm run dev
  ```
</details>
