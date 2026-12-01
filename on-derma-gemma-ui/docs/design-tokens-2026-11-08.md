# 디자인 토큰 적용 (on-derma-gemma-ui 복사본)

2026-11-08. 원본 `on-derma-gemma`는 변경하지 않음. 원본의 CSS가 적용 전 상태(백업) 역할을 함.

## 토큰
- `frontend/src/tokens.css` — 색 18개, 글자 크기 8단계(최소 12px), 굵기 4, 간격 10단계(4px 단위), 모서리 4단계, 그림자 2.
- 브랜드 색: 파인(#315b46). 올리브 대안 값은 tokens.css 주석에 있음.
- `base.css` 맨 위에서 `@import './tokens.css'`로 불러옴.

## 치환 (`scripts/apply_design_tokens.py`)
- 대상: App.module.css, AuthPage.module.css, SkinTypeTest.module.css, base.css
- 색 620곳, 글자 크기 540곳, 모서리 151곳, 굵기 71곳을 var(--…)로 교체. 색은 속성(글자/배경/선)과 명도로 토큰을 고름.
- 기존 변수 --ink, --secondary, --pine, --line, --sage는 토큰을 가리키도록 연결.
- 그대로 둔 값(61곳): 반투명 색(그림자·딤), 카카오·네이버 색, 30px 이상 제목 크기, 3px·28px·30px 모서리.
- 간격(padding/margin/gap)은 레이아웃 변화 위험이 커서 이번에 치환하지 않음. 새 코드부터 --space-* 사용.

## 눈에 띄는 변화
- 11px 이하 글자 → 12px, 14px → 15px.
- 보조 글자색이 더 진해짐(대비 3.0~3.5 → 6.1).
- 올리브 계열로 남아 있던 버튼·칩·선이 파인 계열로 통일.

## 확인
- 실행 중인 복사본(백엔드 8010 + Vite 5174)에서 문진→가이드 생성→제품 탭 진행 후 1280×800, 390×844 화면 확인.
- 390px에서 가로 넘침 없음, 12px 미만 글자 0개, 브라우저 콘솔 오류 없음.
- 타입 검사·프로덕션 빌드(`npm run build`)는 아직 실행하지 않음.
