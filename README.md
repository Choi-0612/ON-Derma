<div align="center">
  <h1>💧 ON.Derma (온더마) :<br />내 피부 고민에서 시작하는 AI 맞춤형 메이크업 가이드</h1>
  <div align="center" style="margin: 18px 0 20px 0">
    <img src="on-derma-next/public/assets/on-derma-logo.png" width="380" alt="ON.Derma Logo">
  </div>
  <p><b>AI Personalized Makeup Guide &amp; Skincare Product Recommendation Service</b></p>
  <p>2D 실사 메이크업 직접 체험 · 얼굴 부위 맵 6문항 문진 · 보유 도구별 4단계 바르는 순서 · 스킨케어 성분 및 올리브영 제품 추천</p>
  <br />
  <p>
    <a href="https://on-derma.vercel.app">
      <img src="https://img.shields.io/badge/LIVE_DEMO-on--derma.vercel.app-1D5CE5?style=for-the-badge&logo=vercel&logoColor=white" alt="Live Demo">
    </a>
    <img src="https://img.shields.io/badge/Modal-Serverless_L4_GPU-00C853?style=for-the-badge&logo=nvidia&logoColor=white" alt="Modal L4 GPU">
    <img src="https://img.shields.io/badge/Gemma_4_12B-4--bit_Dual_Engine-4285F4?style=for-the-badge&logo=google&logoColor=white" alt="Gemma 4 12B">
    <img src="https://img.shields.io/badge/Tests-302+_Passed-10B981?style=for-the-badge&logo=pytest&logoColor=white" alt="Pytest">
  </p>
</div>

<br />

---

## 1. 개발자 소개 (1인 풀스택 팀)

<div align="center">
  <table>
    <colgroup>
      <col style="width: 24%;">
      <col style="width: 76%;">
    </colgroup>
    <tbody>
      <tr>
        <td align="center" rowspan="2">
          <img src="on-derma-next/public/assets/skincare-spirit.png" width="135" alt="ON.Derma Mascot"><br />
          <b>최경섭</b> (1인 팀)<br />
          <sub>AI 빅데이터학과</sub><br /><br />
          <a href="https://github.com/Choi-0612">
            <img src="https://img.shields.io/badge/Choi--0612-181717?style=for-the-badge&logo=github&logoColor=white" alt="GitHub - 최경섭">
          </a>
        </td>
        <td align="left">
          <b>[AI 백엔드 · RAG · Modal GPU 배포 · 데이터 엔지니어링]</b><br />
          • AI-Hub 공공 데이터 21,153건 전수 감사·정제 및 ChromaDB 벡터 인덱스(13,107건) 구축<br />
          • macOS(MLX) / Linux CUDA(bitsandbytes 4-bit) 듀얼 <code>Gemma 4 12B</code> 추론기 및 Modal Serverless L4 GPU 배포<br />
          • 스킨케어 성분 사전(24종) 정규화, 논문 출처 불일치 영구 격리, Antigravity CLI(<code>agy</code>) 보완 파이프라인 구축<br />
          • 올리브영 TOP 100 전성분 수집·기획세트 증정품(42건) 분리 필터 및 카카오·Google OAuth 2.0 전용 인증 구현
        </td>
      </tr>
      <tr>
        <td align="left">
          <b>[프론트엔드 · 실사 캔버스 체험 · Vercel 배포 · UX]</b><br />
          • Next.js 16(App Router) 기반 클린 블루 디자인 시스템 및 Vercel 프로덕션(<code>/api</code> 리버스 프록시) 배포<br />
          • 1024×1024 정합 실사 이미지 + HTML5 2D Canvas 픽셀 블러·마스킹 4단계 메이크업 직접 체험 히어로 구현<br />
          • 얼굴 부위 맵(<code>FaceZoneMap</code>) 6문항 문진, 바우만 4축(BSTI 16유형) 실시간 진단·캐릭터 해설 연동<br />
          • [바르는 순서 · 추천 성분 · 제품 비교] 3탭 리포트, 비교 모달, 일일 무료 쿼터·구독 요금제 모달 구현
        </td>
      </tr>
    </tbody>
  </table>
</div>

<br />

---

## 2. 프로젝트 개요 및 아키텍처

### 2.1. 기획 배경 — 내 피부에 맞는 메이크업 가이드에서 제품 추천까지
- 여드름·붉은기(홍조)·민감성·모공 고민이 있는 사용자는 화장할 때마다 **코 옆 들뜸·볼 각질 부각·오후 유분 무너짐**을 겪지만, 기존 뷰티 앱은 성분 조회나 후기 위주라 **내 피부 타입과 보유 도구(퍼프·브러시·손)에 맞춘 구체적인 바르는 순서와 밀착 방법**을 제공하지 못합니다.
- **ON.Derma**는 2D 실사 메이크업 체험과 6문항 문진·BSTI 16유형 진단을 바탕으로 **맞춤형 4단계 메이크업 가이드(바르는 순서·양 조절·도구 사용법)**를 핵심으로 생성하고, 이어서 함께 쓰면 좋은 근거 성분과 **올리브영 스킨케어 제품 추천·비교**까지 한 흐름으로 연결하는 웹서비스입니다.

### 2.2. 전체 서비스 파이프라인

```mermaid
graph LR
    A["🎨 2D 실사 메이크업 체험<br/>6문항 문진 · BSTI"] --> B["⚡ Vercel<br/>Next.js 16 (/api 프록시)"]
    B --> C["🔐 카카오 · Google<br/>OAuth 2.0 인증"]
    B --> D["🔍 ChromaDB RAG<br/>전문가 지식 13,107건"]
    D --> E["🧠 Modal L4 GPU<br/>Gemma 4 12B 메이크업 가이드"]
    E --> F["🛠️ Antigravity CLI<br/>4단계 루틴·성분 보완"]
    F --> G["🧴 올리브영 제품 추천<br/>예산·기피성분 매칭"]
    G --> H["📋 3탭 리포트<br/>바르는 순서 · 성분 · 제품"]
```

> ⚠️ 본 서비스는 의학적 진단이나 치료가 아닌 **맞춤형 메이크업 가이드 및 스킨케어 제품 추천** 목적입니다.

<br />

---

## 3. 핵심 기능 및 에셋 쇼케이스

### 3.1. 2D 실사 캔버스 4단계 메이크업 직접 체험 도구

<div align="center">
  <table>
    <thead>
      <tr>
        <th align="center">01. 바르기 (보습)</th>
        <th align="center">02. 두드리기 (베이스)</th>
        <th align="center">03. 커버 (잡티)</th>
        <th align="center">04. 마무리 (파우더)</th>
      </tr>
    </thead>
    <tbody>
      <tr>
        <td align="center"><img src="on-derma-next/public/assets/tools/dropper.webp" width="90" alt="스포이트"></td>
        <td align="center"><img src="on-derma-next/public/assets/tools/puff.webp" width="90" alt="쿠션 퍼프"></td>
        <td align="center"><img src="on-derma-next/public/assets/tools/concealer.webp" width="90" alt="컨실러 팁"></td>
        <td align="center"><img src="on-derma-next/public/assets/tools/brush.webp" width="90" alt="파우더 브러시"></td>
      </tr>
      <tr>
        <td align="center"><sub>스포이트 드래그로<br/>기초 수분 도포율 측정</sub></td>
        <td align="center"><sub>쿠션 퍼프로 양 볼<br/>붉은기·피부톤 정돈</sub></td>
        <td align="center"><sub>컨실러 팁으로 코 옆<br/>잡티 4곳 정밀 커버</sub></td>
        <td align="center"><sub>오프스크린 박스 블러로<br/>유분광 보송 마무리</sub></td>
      </tr>
    </tbody>
  </table>
</div>

### 3.2. 주요 구현 기능 요약

<table>
  <colgroup>
    <col style="width: 24%;">
    <col style="width: 48%;">
    <col style="width: 28%;">
  </colgroup>
  <thead>
    <tr>
      <th align="center">기능</th>
      <th align="left">구현 내용</th>
      <th align="left">적용 기술</th>
    </tr>
  </thead>
  <tbody>
    <tr>
      <td align="center">🎨 실사 캔버스 체험</td>
      <td align="left">1024×1024 정합 실사 얼굴 위에 4종 도구를 직접 문질러 전후 피부 변화를 체험</td>
      <td align="left">HTML5 2D Canvas · 오프스크린 박스 블러</td>
    </tr>
    <tr>
      <td align="center">🗺️ 얼굴 부위 맵 문진</td>
      <td align="left">이마·눈가·코·볼·턱 부위를 직접 클릭해 고민·불편함·도구·기피성분 6문항 수집</td>
      <td align="left">SVG FaceZoneMap · 세션 자동 저장</td>
    </tr>
    <tr>
      <td align="center">🧬 BSTI 16유형 진단</td>
      <td align="left">유수분(D/O)·민감도(R/S)·색소(N/P)·탄력(T/W) 4축 16문항 실시간 게이지 및 16종 캐릭터 해설</td>
      <td align="left">FastAPI 채점 엔진 · LocalStorage 연동</td>
    </tr>
    <tr>
      <td align="center">🧠 3탭 AI 리포트 &amp; Q&amp;A</td>
      <td align="left">바르는 순서(4단계) · 추천 근거 성분(24종) · 제품 비교 3탭 통합 및 토글형 추가 질문</td>
      <td align="left">ChromaDB RAG · Gemma 4 12B · Antigravity CLI</td>
    </tr>
    <tr>
      <td align="center">🧴 올리브영 제품 추천</td>
      <td align="left">기획세트 증정품 오염(42건)을 제외한 순수 본품 전성분·예산·제형 매칭 및 1초 미만 즉시 재탐색</td>
      <td align="left">SQLite · 결정론적 Python 매칭 엔진</td>
    </tr>
    <tr>
      <td align="center">🔐 OAuth 2.0 &amp; 요금제</td>
      <td align="left">자체 비밀번호 미저장 카카오·Google 전용 간편 로그인·회원탈퇴 및 Free/Plus(월 1,900원) 모달</td>
      <td align="left">OAuth 2.0 · HttpOnly 쿠키 · Modal Volume 커밋</td>
    </tr>
  </tbody>
</table>

### 3.3. BSTI 16유형 피부 캐릭터 에셋 갤러리

<div align="center">
  <table>
    <tr>
      <td align="center"><img src="on-derma-next/public/assets/skin-types/barrier_guard_bear.png" width="110" alt="장벽 수호 곰"><br /><sub><b>DSPT</b> 장벽 수호 곰</sub></td>
      <td align="center"><img src="on-derma-next/public/assets/skin-types/calm_down_cat.png" width="110" alt="진정 고양이"><br /><sub><b>OSNT</b> 진정 고양이</sub></td>
      <td align="center"><img src="on-derma-next/public/assets/skin-types/dewy_serum_bunny.png" width="110" alt="수분 세럼 토끼"><br /><sub><b>DRNT</b> 수분 세럼 토끼</sub></td>
      <td align="center"><img src="on-derma-next/public/assets/skin-types/fresh_penguin.png" width="110" alt="산뜻 펭귄"><br /><sub><b>ORNT</b> 산뜻 펭귄</sub></td>
    </tr>
    <tr>
      <td align="center"><img src="on-derma-next/public/assets/skin-types/moisture_otter.png" width="110" alt="보습 수달"><br /><sub><b>DSNT</b> 보습 수달</sub></td>
      <td align="center"><img src="on-derma-next/public/assets/skin-types/routine_swan.png" width="110" alt="루틴 백조"><br /><sub><b>DRPT</b> 루틴 백조</sub></td>
      <td align="center"><img src="on-derma-next/public/assets/skin-types/sunny_deer.png" width="110" alt="선케어 사슴"><br /><sub><b>ORPT</b> 선케어 사슴</sub></td>
      <td align="center"><img src="on-derma-next/public/assets/skin-types/careful_raccoon.png" width="110" alt="꼼꼼 라쿤"><br /><sub><b>OSPT</b> 꼼꼼 라쿤</sub></td>
    </tr>
  </table>

  <details>
    <summary><b>나머지 8종 BSTI 캐릭터 보기 (총 16종)</b></summary>
    <br />
    <table>
      <tr>
        <td align="center"><img src="on-derma-next/public/assets/skin-types/barrier_panda.png" width="105" alt="판다"><br /><sub>장벽 판다</sub></td>
        <td align="center"><img src="on-derma-next/public/assets/skin-types/comfort_lamb.png" width="105" alt="양"><br /><sub>포근 양</sub></td>
        <td align="center"><img src="on-derma-next/public/assets/skin-types/cozy_soft_dog.png" width="105" alt="강아지"><br /><sub>보들 강아지</sub></td>
        <td align="center"><img src="on-derma-next/public/assets/skin-types/gentle_koala.png" width="105" alt="코알라"><br /><sub>순한 코알라</sub></td>
      </tr>
      <tr>
        <td align="center"><img src="on-derma-next/public/assets/skin-types/ingredient_explorer_squirrel.png" width="105" alt="다람쥐"><br /><sub>성분 탐험 다람쥐</sub></td>
        <td align="center"><img src="on-derma-next/public/assets/skin-types/passionate_hamster.png" width="105" alt="햄스터"><br /><sub>열정 햄스터</sub></td>
        <td align="center"><img src="on-derma-next/public/assets/skin-types/quick_fix_fox.png" width="105" alt="여우"><br /><sub>스피드 여우</sub></td>
        <td align="center"><img src="on-derma-next/public/assets/skin-types/sun_guard_hedgehog.png" width="105" alt="고슴도치"><br /><sub>선가드 고슴도치</sub></td>
      </tr>
    </table>
  </details>
</div>

<br />

---

## 4. 기존 서비스 대비 차별성

<table>
  <colgroup>
    <col style="width: 16%;">
    <col style="width: 24%;">
    <col style="width: 20%;">
    <col style="width: 20%;">
    <col style="width: 20%;">
  </colgroup>
  <thead>
    <tr>
      <th align="center">비교 항목</th>
      <th align="center">ON.Derma (온더마)</th>
      <th align="center"><a href="https://www.hwahae.co.kr/">화해</a></th>
      <th align="center"><a href="https://www.glowpick.com/">글로우픽</a></th>
      <th align="center"><a href="https://m.oliveyoung.co.kr/m/mtn/skinscan">올리브영 스킨스캔</a></th>
    </tr>
  </thead>
  <tbody>
    <tr>
      <td align="center"><b>핵심 초점</b></td>
      <td align="left"><b>피부 고민·도구별 맞춤형 메이크업 가이드 + 성분·올리브영 제품 추천</b></td>
      <td align="left">전성분 주의성분·EWG 조회 및 랭킹</td>
      <td align="left">소비자 실사용 리뷰·평점 기반 랭킹</td>
      <td align="left">매장 기기·앱 카메라 피부 점수 측정</td>
    </tr>
    <tr>
      <td align="center"><b>도구별 바르는 법</b></td>
      <td align="left"><b>퍼프·브러시·손 보유 도구별 4단계 루틴 및 2D 체험</b></td>
      <td align="left">미제공 (별도 검색 필요)</td>
      <td align="left">리뷰 텍스트 위주</td>
      <td align="left">피부 측정·상품 추천 중심</td>
    </tr>
    <tr>
      <td align="center"><b>기획세트 오염 차단</b></td>
      <td align="left"><b>타 제형 증정품 혼입 기획세트 42건 분리·제외</b></td>
      <td align="left">단품 전성분 개별 조회</td>
      <td align="left">자동 분리 미지원</td>
      <td align="left">판매 옵션 단위 노출</td>
    </tr>
    <tr>
      <td align="center"><b>조건 재탐색 속도</b></td>
      <td align="left"><b>예산·제형 변경 시 LLM 재호출 없이 1초 미만 갱신</b></td>
      <td align="left">필터 즉시 조회</td>
      <td align="left">필터 즉시 조회</td>
      <td align="left">측정 결과 연동</td>
    </tr>
  </tbody>
</table>

<br />

---

## 5. 데이터 정제 및 신뢰성 감사

<table>
  <colgroup>
    <col style="width: 26%;">
    <col style="width: 34%;">
    <col style="width: 40%;">
  </colgroup>
  <thead>
    <tr>
      <th align="left">데이터 소스</th>
      <th align="left">원천 → 정제 결과</th>
      <th align="left">품질 검증 처리</th>
    </tr>
  </thead>
  <tbody>
    <tr>
      <td align="left"><a href="https://www.aihub.or.kr/aihubdata/data/view.do?dataSetSn=71961">AI-Hub 문제성 피부 메이크업 추천</a></td>
      <td align="left">10,043쌍 → 유효 Q&amp;A <b>9,031건</b></td>
      <td align="left">피부 고민·도구·제형 태그 정규화 및 중복 제거</td>
    </tr>
    <tr>
      <td align="left"><a href="https://www.aihub.or.kr/aihubdata/data/view.do?dataSetSn=71886">AI-Hub 스킨케어 성분-효능 추천</a></td>
      <td align="left">10,000건 → 중복 제외 <b>8,898건</b></td>
      <td align="left">성분 사전 24종 확장 · 논문 출처 불일치 기록 영구 격리</td>
    </tr>
    <tr>
      <td align="left"><b>ChromaDB 벡터 인덱스</b></td>
      <td align="left">정제 통합 지식 <b>13,107건</b> 색인</td>
      <td align="left"><code>jhgan/ko-sroberta-multitask</code> 한국어 임베딩 검색</td>
    </tr>
    <tr>
      <td align="left"><b>올리브영 스킨케어 TOP 100</b></td>
      <td align="left">누적 2,707건 · TOP 100 중 순수 본품 <b>58건</b></td>
      <td align="left">클렌징폼·팩 등 타 제형 사은품 혼입 기획세트 <b>42건</b> 제외 → 조건 위반 0건</td>
    </tr>
  </tbody>
</table>

<br />

---

## 6. 기술 스택

<table>
  <colgroup>
    <col style="width: 20%;">
    <col style="width: 80%;">
  </colgroup>
  <tbody>
    <tr>
      <td align="center"><b>Frontend</b></td>
      <td align="left">
        <img src="https://img.shields.io/badge/Next.js_16-000000?style=for-the-badge&logo=nextdotjs&logoColor=white" alt="Next.js">
        <img src="https://img.shields.io/badge/React_19-61DAFB?style=for-the-badge&logo=react&logoColor=black" alt="React">
        <img src="https://img.shields.io/badge/TypeScript-3178C6?style=for-the-badge&logo=typescript&logoColor=white" alt="TypeScript">
        <img src="https://img.shields.io/badge/HTML5_2D_Canvas-E34F26?style=for-the-badge&logo=html5&logoColor=white" alt="Canvas">
      </td>
    </tr>
    <tr>
      <td align="center"><b>Backend &amp; AI</b></td>
      <td align="left">
        <img src="https://img.shields.io/badge/Python_3.11-3776AB?style=for-the-badge&logo=python&logoColor=white" alt="Python">
        <img src="https://img.shields.io/badge/FastAPI-009688?style=for-the-badge&logo=fastapi&logoColor=white" alt="FastAPI">
        <img src="https://img.shields.io/badge/PyTorch-EE4C2C?style=for-the-badge&logo=pytorch&logoColor=white" alt="PyTorch">
        <img src="https://img.shields.io/badge/Apple_MLX-000000?style=for-the-badge&logo=apple&logoColor=white" alt="MLX">
        <img src="https://img.shields.io/badge/HuggingFace-FFD21E?style=for-the-badge&logo=huggingface&logoColor=black" alt="HuggingFace">
        <img src="https://img.shields.io/badge/ChromaDB-FF6F00?style=for-the-badge&logo=databricks&logoColor=white" alt="ChromaDB">
        <img src="https://img.shields.io/badge/SQLite-003B57?style=for-the-badge&logo=sqlite&logoColor=white" alt="SQLite">
      </td>
    </tr>
    <tr>
      <td align="center"><b>Deploy &amp; Auth</b></td>
      <td align="left">
        <img src="https://img.shields.io/badge/Vercel-000000?style=for-the-badge&logo=vercel&logoColor=white" alt="Vercel">
        <img src="https://img.shields.io/badge/Modal_L4_GPU-00C853?style=for-the-badge&logo=nvidia&logoColor=white" alt="Modal">
        <img src="https://img.shields.io/badge/Kakao_OAuth-FEE500?style=for-the-badge&logo=kakao&logoColor=191919" alt="Kakao">
        <img src="https://img.shields.io/badge/Google_OAuth-4285F4?style=for-the-badge&logo=google&logoColor=white" alt="Google">
      </td>
    </tr>
    <tr>
      <td align="center"><b>Data &amp; QA</b></td>
      <td align="left">
        <img src="https://img.shields.io/badge/Playwright-2EAD33?style=for-the-badge&logo=playwright&logoColor=white" alt="Playwright">
        <img src="https://img.shields.io/badge/Pytest-0A9EDC?style=for-the-badge&logo=pytest&logoColor=white" alt="Pytest">
        <img src="https://img.shields.io/badge/SQLAlchemy_2.0-D71F00?style=for-the-badge&logo=sqlalchemy&logoColor=white" alt="SQLAlchemy">
      </td>
    </tr>
  </tbody>
</table>

<br />

---

## 7. 시연 화면

<div align="center">
  <p><b>01. 2D 실사 캔버스 4단계 메이크업 체험 메인 (Vercel 실서버)</b></p>
  <img src="docs/assets/readme/01_home_hero.png" width="90%" alt="ON.Derma 메인 히어로" />

  <br /><br />

  <details open>
    <summary><b>전체 핵심 구현 화면 보기 (클릭하여 접기/펼치기)</b></summary>
    <br />
    <p><b>02. 얼굴 부위 맵(FaceZoneMap) 기반 6문항 맞춤 문진</b></p>
    <img src="docs/assets/readme/02_consultation_map.png" width="88%" alt="얼굴 부위 맵 문진" />
    <br /><br />
    <p><b>03. 바우만 4축 밸런스(BSTI 16유형) 실시간 피부유형 테스트</b></p>
    <img src="docs/assets/readme/03_skin_type_bsti.png" width="88%" alt="BSTI 4축 피부유형 테스트" />
    <br /><br />
    <p><b>04. 3탭 AI 리포트 ① 맞춤 바르는 순서 &amp; 추가 Q&amp;A 패널</b></p>
    <img src="docs/assets/readme/04_guide_makeup.png" width="88%" alt="맞춤 바르는 순서" />
    <br /><br />
    <p><b>05. 3탭 AI 리포트 ② 문헌 근거 기반 추천 스킨케어 성분</b></p>
    <img src="docs/assets/readme/05_guide_ingredients.png" width="88%" alt="추천 스킨케어 성분" />
    <br /><br />
    <p><b>06. 3탭 AI 리포트 ③ 올리브영 TOP 100 제품 추천·비교</b></p>
    <img src="docs/assets/readme/06_guide_products.png" width="88%" alt="올리브영 본품 추천 비교" />
    <br /><br />
    <p><b>07. Free(0원) / ON.Derma Plus(월 1,900원) 구독 요금제 모달</b></p>
    <img src="docs/assets/readme/07_subscription_modal.png" width="88%" alt="구독 요금제 모달" />
  </details>
</div>

<br />

---

## 8. 주요 트러블슈팅

<details>
  <summary><b>① 4-bit 양자화 모델 제어 토큰 누락 및 추가 질문 지연 (50초 → 15초)</b></summary>
  <br />
  <ul>
    <li><b>문제</b>: Gemma 4 12B 4-bit 단독 추론 시 <code>&lt;|channel&gt;thought</code> 제어 토큰이 출력에 섞여 JSON 파싱이 깨지거나 4단계 루틴·성분 근거가 일부 누락되고, 추가 질문 시 컨텍스트 누적으로 50초 이상 소요됨.</li>
    <li><b>해결</b>: <code>final_response()</code> 제어 토큰 정제와 <code>coverage_gaps()</code> 감지 기반 Antigravity CLI 보완 파이프라인을 연결하고, 추가 질문 컨텍스트를 핵심 요약 위주로 90% 압축해 로컬 기준 약 15초 내외로 단축함.</li>
  </ul>
</details>

<details>
  <summary><b>② 올리브영 TOP 100 기획세트 증정품 전성분 오염 (42건 분리)</b></summary>
  <br />
  <ul>
    <li><b>문제</b>: TOP 100 중 42개 상품에 클렌징폼·마스크팩 등 타 제형 증정품 전성분이 합쳐져 본품에 없는 성분이 오매칭됨.</li>
    <li><b>해결</b>: 제공고시 API 분리 수집 + 구성품 라벨 파싱 및 검수표로 이종 기획세트 42건을 제외하고 순수 본품 동일 구성 58건만 매칭하도록 구현해 예산·제형·기피성분 조건 위반 0건을 달성함.</li>
  </ul>
</details>

<details>
  <summary><b>③ LoRA 미세조정 과적합 정량 대조 및 기각</b></summary>
  <br />
  <ul>
    <li><b>문제</b>: 초기 Qwen3-4B LoRA 미세조정 시 학습 손실(loss 0.021)은 낮아졌으나, 미학습 스킨케어 근거 입력 시 기본 모델(20/20 성공) 대비 어댑터(14~18/20)의 조건 반영률이 오히려 하락함.</li>
    <li><b>해결</b>: 동일 문진 대조 평가를 통해 과적합 어댑터를 과감히 기각하고, Gemma 4 12B 기본 모델 + Python 결정론적 사후 검증(회귀 테스트 302건+ 통과) 구조로 채택함.</li>
  </ul>
</details>

<details>
  <summary><b>④ macOS MLX → Modal L4 GPU 이식 및 Vercel 리버스 프록시 OAuth 세션 영속화</b></summary>
  <br />
  <ul>
    <li><b>문제</b>: macOS 전용 MLX 코드는 Linux GPU 서버에서 실행 불가하며, Vercel↔Modal 이종 도메인 리버스 프록시에서 Origin 불일치(409)와 컨테이너 교체 시 SQLite OAuth 세션 유실 위험이 발생함.</li>
    <li><b>해결</b>: <code>local_model.py</code> OS 기반 MLX/CUDA 자동 분기, <code>X-Client-Origin</code> 검증 + <code>prompt=select_account</code>, 인증 변경 직후 <code>storage_vol.commit()</code> 미들웨어로 실서버 E2E 안정화 완료.</li>
  </ul>
</details>

<br />

---

## 9. 디렉터리 구조 및 실행 방법

### 9.1. 디렉터리 구조
```text
ON-Derma/
├── on-derma-next/                 # Next.js 16 프론트엔드 (Vercel 프로덕션)
│   ├── public/assets/             # 로고 · 4단계 도구 · BSTI 16유형 캐릭터 PNG
│   └── src/
│       ├── app/                   # /, /consultation, /skin-type, /guide, /saved, /login
│       ├── components/            # PhotoFaceScene(2D 실사 체험), FaceZoneMap, Shell, SubscriptionModal
│       └── features/              # Home, Intake, SkinTest, Guide, Auth(OAuth 전용)
├── on-derma-gemma-ui/             # FastAPI + RAG + 듀얼 AI 백엔드 (Modal L4 GPU)
│   ├── ai/                        # local_model.py(MLX/CUDA), retrieval.py, recommend.py, web_supplement.py
│   ├── backend/                   # main.py, auth.py, oauth.py, skin_type.py, db.py
│   ├── modal_app.py               # Modal Serverless L4 GPU & Volume 배포 정의
│   └── tests/                     # Pytest 단위·통합 회귀 테스트 (302건+)
├── oliveyoung_skincare_top100/    # 올리브영 스킨케어 TOP 100 수집 카탈로그
└── docs/assets/readme/            # 실서버 시연 스크린샷 에셋
```

### 9.2. 실서비스 이용 및 클라우드 배포 (Vercel + Modal)

별도의 로컬 모델 설치 없이 아래 배포 주소에서 바로 전체 기능(2D 체험 · 6문항 문진 · BSTI 진단 · AI 가이드 · 올리브영 제품 추천 · 카카오/Google 로그인)을 이용할 수 있습니다.

- **실서비스 바로가기**: https://on-derma.vercel.app

```bash
# 1. Modal GPU 백엔드 배포 (사전 Secret: on-derma-oauth, Volume: on-derma-storage / on-derma-models)
modal deploy on-derma-gemma-ui/modal_app.py

# 2. Vercel 프론트엔드 프로덕션 배포
cd on-derma-next
vercel deploy --prod --build-env API_ORIGIN=https://<your-modal-endpoint>.modal.run
```

<details>
  <summary><b>개발자용 로컬 실행 안내 (선택 · Apple Silicon macOS)</b></summary>

  GitHub 파일 용량 제한(100 MB)으로 인해 로컬에서 직접 모델을 구동할 경우에만 별도로 가중치와 벡터 인덱스를 준비합니다.

  ```bash
  # 1. 모델 다운로드 (mlx-community/gemma-4-12B-it-4bit, 약 6.3 GB)
  pip install -U huggingface_hub
  huggingface-cli download mlx-community/gemma-4-12B-it-4bit \
    --local-dir on-derma-gemma-ui/models/gemma-4-12B-it-4bit

  # 2. 백엔드 설정 및 ChromaDB 인덱스 재구축
  cd on-derma-gemma-ui
  cp .env.example .env
  bash scripts/setup.sh
  .venv/bin/python -m scripts.build_index --rebuild

  # 3. 프론트엔드 + 백엔드 개발 실행
  cd ../on-derma-next
  npm install
  npm run start:local
  ```
</details>

<br />

---

## 10. 개발 후기

- **최경섭**: 1인 풀스택 캡스톤 과제로 기획 피벗부터 데이터 감사, 로컬·서버리스 GPU 듀얼 추론, 인터랙티브 프론트엔드, OAuth 2.0 보안 배포까지 전 과정을 직접 끝내며 **생성형 AI 서비스의 신뢰도는 모델 크기보다 원천 데이터 정합성과 결정론적 사후 검증 구조에서 결정된다**는 점을 체감했습니다. 올리브영 기획세트 증정품 전성분 오염(42건)을 직접 찾아 분리하고, LoRA 과적합을 정량 대조로 걸러낸 뒤 실제 배포 URL(`https://on-derma.vercel.app`)에서 동작하는 서비스로 완성할 수 있어 값진 경험이었습니다.
