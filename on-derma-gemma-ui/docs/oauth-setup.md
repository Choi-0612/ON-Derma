# ON.Derma 간편 로그인 설정

카카오·네이버·Google의 서버 측 인가 코드 방식 로그인을 구현했습니다. 첫 로그인은 계정을 생성하고, 다음 로그인은 해당 제공자의 고유 회원 ID로 같은 계정을 찾습니다. 로그인 전 작성한 비회원 상담도 계정에 연결합니다.

앱 키가 없는 제공자는 로그인 화면에서 **준비 중**으로 표시됩니다. 아래 설정을 마치고 서버를 다시 실행하면 해당 버튼이 활성화됩니다. 키가 존재하는지 확인하는 상태이며, 개발자 콘솔의 설정·심사 완료 여부까지 검사하지는 않습니다.

## 1. 서비스 주소와 환경 설정

프로젝트의 기존 `.env` 파일에 다음 항목을 추가하세요. 기존 모델·데이터 설정은 유지합니다. `.env.example`은 설정 양식입니다.

```dotenv
OAUTH_BASE_URL=http://127.0.0.1:8000
KAKAO_CLIENT_ID=
KAKAO_CLIENT_SECRET=
NAVER_CLIENT_ID=
NAVER_CLIENT_SECRET=
GOOGLE_CLIENT_ID=
GOOGLE_CLIENT_SECRET=
```

`OAUTH_BASE_URL`은 브라우저에서 접속하는 정확한 주소로 설정하며 경로·쿼리를 붙이지 않습니다. `localhost`와 `127.0.0.1`은 서로 다른 주소입니다. 로컬 시험은 아래 주소로 통일합니다.

| 제공자 | 개발자 콘솔에 등록할 콜백 주소 |
|---|---|
| 카카오 | `http://127.0.0.1:8000/api/auth/oauth/kakao/callback` |
| 네이버 | `http://127.0.0.1:8000/api/auth/oauth/naver/callback` |
| Google | `http://127.0.0.1:8000/api/auth/oauth/google/callback` |

클라이언트 ID와 Secret은 서버의 `.env`에만 보관합니다. `VITE_` 변수·프론트 코드·Git에 넣지 않습니다. 이 구현은 세 제공자 모두 ID와 Secret을 요구합니다.

## 2. 카카오

1. [Kakao Developers](https://developers.kakao.com/)에서 ON.Derma 앱을 만듭니다.
2. 카카오 로그인 사용 상태를 ON으로 설정합니다.
3. REST API 키의 리다이렉트 URI에 위의 카카오 콜백을 등록합니다.
4. REST API 키를 `KAKAO_CLIENT_ID`, 해당 키의 Client Secret을 `KAKAO_CLIENT_SECRET`에 넣습니다. Secret 기능은 활성화 상태로 사용합니다. JavaScript 키나 Admin 키를 입력하지 않습니다.
5. 닉네임은 화면 표시용 동의항목으로 설정합니다. 이메일을 제공받을 수 있는 앱이라면 선택 동의로 설정할 수 있습니다. 닉네임·이메일을 제공받지 못해도 고유 회원 ID로 로그인할 수 있습니다.

설정 위치와 요구사항은 [카카오 로그인 설정](https://developers.kakao.com/docs/ko/kakaologin/prerequisite), 요청 형식은 [REST API](https://developers.kakao.com/docs/ko/kakaologin/rest-api)를 따릅니다. 현재 구현은 사용자 정보 API를 사용하므로 카카오 OpenID Connect 활성화는 필요하지 않습니다.

## 3. 네이버

1. [NAVER Developers](https://developers.naver.com/)에서 애플리케이션을 등록하고 사용 API로 네이버 로그인을 선택합니다.
2. 로그인 오픈 API 서비스 환경에 PC 웹을 설정합니다.
3. 서비스 URL에 `http://127.0.0.1:8000`, Callback URL에 위의 네이버 콜백을 등록합니다.
4. Client ID와 Client Secret을 `NAVER_CLIENT_ID`, `NAVER_CLIENT_SECRET`에 넣습니다.
5. 이름·별명·이메일은 표시용입니다. 허용받은 최소 항목만 설정하며, 정보가 없으면 기본 닉네임으로 이용할 수 있습니다.
6. 개발 중에는 콘솔에서 허용한 개발·테스트 계정으로 확인합니다. 일반 사용자 공개 전 콘솔의 검수 절차를 완료합니다.

서비스 환경·테스트·검수 절차는 [네이버 로그인 개발가이드](https://developers.naver.com/docs/login/devguide/devguide.md), 요청 형식은 [API 명세](https://developers.naver.com/docs/login/api/api.md)를 참고하세요.

## 4. Google

1. [Google Cloud Console](https://console.cloud.google.com/)에서 프로젝트를 만들고 Google Auth Platform의 앱 브랜드·대상 사용자·동의 화면을 설정합니다.
2. 개발 중 외부 앱을 테스트 상태로 두면 로그인할 Google 계정을 테스트 사용자로 등록합니다.
3. OAuth 클라이언트를 **웹 애플리케이션** 유형으로 생성합니다.
4. 승인된 리디렉션 URI에 위의 Google 콜백을 정확히 등록합니다.
5. Client ID와 Client Secret을 `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`에 넣습니다.

범위는 `openid email profile`입니다. 백엔드가 코드를 교환하는 방식이므로 프론트엔드 JavaScript SDK 설정은 필요하지 않습니다. 발급 절차·주소 규칙은 [Google 웹 서버 OAuth 안내](https://developers.google.com/identity/protocols/oauth2/web-server), ID 토큰 검증은 [공식 검증 안내](https://developers.google.com/identity/sign-in/web/backend-auth)를 따릅니다.

## 5. 실행과 확인

현재 서버가 실행 중이라면 종료한 뒤 프로젝트 폴더에서 실행하세요.

```bash
bash scripts/start_local.sh
```

브라우저에서 `http://127.0.0.1:8000/?view=login`을 열고 설정한 제공자의 버튼이 활성화되는지 확인합니다. `GET /api/auth/providers`는 공개해도 되는 활성 상태만 반환하며 키를 노출하지 않습니다.

실제 계정으로 다음 흐름을 확인하세요.

1. 비회원으로 문진을 끝내고 로그인 화면으로 이동합니다.
2. 제공자의 로그인·동의를 완료하고 ON.Derma로 돌아옵니다.
3. 닉네임과 기존 문진이 표시되는지, 새로고침해도 유지되는지 확인합니다.
4. 로그아웃 후 같은 제공자로 다시 로그인해 문진을 복구합니다. 상담 생성 후 24시간 이내에 확인합니다.
5. 동의를 취소하거나 만료된 요청으로 돌아오면 로그인 화면에 안내가 나타나는지 확인합니다.

주소 불일치는 `OAUTH_BASE_URL`과 브라우저 접속 주소를 먼저 대조합니다. 제공자 화면의 redirect URI 오류는 콘솔의 콜백 주소를 확인하세요. 키 변경·등록 변경 후 서버를 다시 실행합니다.

### 외부 HTTPS / Vite 개발 화면

외부 주소에서는 `OAUTH_BASE_URL=https://실제호스트`로 바꾸고 세 콘솔의 콜백도 동일한 호스트로 등록합니다. Cloudflare Quick Tunnel을 다시 실행하여 주소가 바뀌면 콘솔·`.env` 모두 변경해야 합니다. 로컬 주소로 등록한 콜백은 외부 이용자의 맥북으로 연결됩니다.

Vite의 `5173` 포트로 접속하면서 간편 로그인을 시험하려면 `OAUTH_BASE_URL=http://127.0.0.1:5173`으로 설정하고 콘솔의 콜백도 `5173` 포트로 등록해야 합니다. `/api`는 기존 Vite 프록시가 FastAPI로 전달합니다. 먼저 빌드 화면과 API를 같은 `8000` 주소에서 확인하는 것을 권장합니다.

## 계정과 보안 동작

- `(제공자, 회원 ID)`가 계정 식별자입니다. 같은 이메일을 쓰더라도 이메일·카카오·네이버·Google 계정은 각각 구분됩니다. 계정 간 연결 기능은 구현하지 않았습니다.
- 이메일은 표시용이며 없을 수 있습니다. 간편 로그인 계정에는 임의의 이메일이나 비밀번호를 만들지 않습니다.
- 기존 이메일 가입자의 ID·비밀번호 해시는 DB 스키마 변경 시 보존합니다.
- 인가 요청은 10분 동안 유효하며 브라우저 쿠키와 일회성 `state`를 함께 검증합니다. 다른 브라우저·만료·재사용 요청은 차단합니다.
- Google ID 토큰은 공식 `google-auth`로 서명·발급자·앱 ID·만료를 검증하고, 요청의 `nonce`도 대조합니다.
- 제공자의 access/refresh/ID 토큰은 DB·브라우저 저장소에 저장하지 않습니다. 로그인 완료 후 ON.Derma의 7일 HttpOnly 세션 쿠키를 사용합니다. HTTPS에서는 Secure 속성을 적용합니다.

`tests/test_oauth.py`는 외부 HTTP와 서명 인증서를 격리한 시험입니다. `tests/test_browser.py`의 OAuth 시험도 시험용 동의 페이지를 사용합니다. **자동 시험 통과는 실제 제공자 계정으로 로그인한 결과가 아닙니다.** 실제 앱 키를 설정한 뒤 위의 계정 시험을 별도로 완료해야 합니다.

버튼 자산 출처: [카카오](https://developers.kakao.com/docs/ko/kakaologin/design-guide), [네이버](https://developers.naver.com/docs/login/bi/bi.md), [Google](https://developers.google.com/identity/branding-guidelines). 원본 브랜드 심볼을 사용하며 Google Sans의 OFL 파일은 `frontend/public/oauth/Google-Sans-OFL.txt`에 보관합니다.
