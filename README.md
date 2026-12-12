# Wingcraft Ops (`ops.wingcraft.co`)

홈서버에 운영 중인 **프로젝트(`TripWiki`, `MealWiki`, `LocalsEat`, 향후 신규 프로젝트)**의 **서비스 상태 · 트래픽 · 제휴 수익 · 비용 · 순이익 · 도메인 분리 기준(Stage-Gate) · 추정 엑싯 밸류**를 한눈에 관리하는 초경량 통합 운영 대시보드입니다.

> **보안 원칙**: 공개 서비스(`trip`, `mealwiki`)와 완전히 분리된 독립 컨테이너(`127.0.0.1:9005`)로 실행하며, 앞단에 **Cloudflare Zero Trust Access (`Couple Only`)** 를 필수로 적용합니다.

---

## 화면에 나오는 것 (2026-12 기준)

1. **프로젝트 현황** — 프로젝트마다 카드 1장
   - 서비스 헬스체크(`정상 · ms`)와 서비스가 스스로 보고하는 값(트립위키 데이터 수집 시각, LocalsEat 실행 커밋)
   - 30일 방문자(GA4 순방문자 `activeUsers`), 구글 검색 클릭(GSC), 제휴 클릭(방문자 대비)
   - 이번 달 매출 · 비용 · 순이익, 다음 목표(단기 → 도메인 분리 → 장기)까지 진행률
   - 최근 배포 커밋 · 시각 · 열린 배포 실패 이슈 수(`home-deployer`가 남기는 `deploy:success` / `deploy:failed` 이슈 기준), 저장소 링크
   - `보류` 프로젝트도 실제 서비스 응답 여부를 함께 표시
   - 설정에서 상태를 `제외(archived)`로 두면 현황·동기화에서 빠지고 기록은 남습니다(2026-12-12 Urban Prep OS 제외)
2. **월별 추이** — 월별 방문자(GA4 월간 순방문자) · 매출 · 비용 · 순이익, 12개월 P&L CSV 내보내기
3. **수익 · 비용** — 수익(KRW/USD/EUR 환산), 고정비/변동비, 투입 시간 입력, 쿠팡 파트너스 정산 CSV 업로드(UTF-8/CP949, 중복 병합)
4. **설정** — 커넥터 상태와 수동 실행, 프로젝트별 GA4·GSC·Travelpayouts·GitHub 저장소·배포 방식·목표치 편집, 동기화 로그

### 자동 동기화 (매일 07:00 KST, `trip` 06:30 수집 직후)

| 커넥터 | 출처 | 가져오는 것 |
|---|---|---|
| `health` | 각 서비스 `/api/health` | 응답 코드 · 지연시간 · 응답 본문의 `status/version/db/last_sync/last_status` |
| `deploys` | GitHub REST `GET /repos/{repo}/issues` (공개 저장소는 토큰 없이, 비공개는 선택 `OPS_GITHUB_TOKEN`) | 최근 `deploy:success` 이슈의 커밋 · 시각, 열린 `deploy:failed` 수 |
| `travelpayouts` | Travelpayouts Statistics API v1 | 예약 커미션, 제휴 리디렉트 클릭 |
| `ga4` | GA4 Data API `runReport` | 일별 사용자·세션·PV, 30일/월별 순방문자, 제휴 클릭 이벤트(`affiliate_outbound_click`, `click_coupang_link`), 상위 페이지 |
| `gsc` | Search Console API | 도메인별 검색 노출 · 클릭 · 평균 순위 |

미설정 커넥터는 자동으로 건너뜁니다. 쿠팡 파트너스는 스크래핑하지 않고 CSV 업로드·수동 입력만 받습니다.

> 방문자 수: GA4 `activeUsers`는 기간 안의 중복 제거 사용자 수라서, 일별 값을 더하면 여러 날 들어온 사람이 여러 번 셉니다. 그래서 30일·월별 방문자는 기간 전체로 따로 조회한 값을 씁니다. 그 값이 아직 없으면 일별 합계로 대신하고 화면에 `(일별 합계)` / `*`로 표시합니다.

> API는 화면에 없는 항목(인사이트, 노선도, 엑싯 밸류 추정, 채널별 수익)도 계속 반환합니다.

---

## 홈서버 배포 절차 (`127.0.0.1:9005` → `ops.wingcraft.co`)

### 1. 서버 준비 및 실행

```bash
cd /srv/users/hyojin/ops
mkdir -p data secrets
cp .env.example .env
nano .env
chmod 600 .env
```

`.env` 핵심 항목:
```dotenv
OPS_ALLOW_EMAILS=hyojin@example.com,dahun@example.com
TRAVELPAYOUTS_API_TOKEN=발급받은토큰
```

실행 및 확인:
```bash
docker compose up -d --build
curl -s http://127.0.0.1:9005/api/health
```

### 2. Cloudflare Tunnel + Zero Trust Access (필수)

1. **Cloudflare Tunnel (`home-server`)** → Public Hostname 추가:
   - Subdomain: `ops` · Domain: `wingcraft.co`
   - Service: `HTTP` → `127.0.0.1:9005`
2. **Zero Trust → Access → Applications → Add an application → Self-hosted**:
   - Domain: `ops.wingcraft.co`
   - Policy: `Couple Only` (허용 이메일 2개만 등록)
3. `.env`의 `OPS_ALLOW_EMAILS`에 동일한 이메일 2개를 넣어 앱 레벨에서도 2중 검증합니다.

### 3. GA4 · Google Search Console 자동 연동 (선택)

1. Google Cloud Console에서 프로젝트 생성 → **Google Analytics Data API** 및 **Google Search Console API** 활성화
2. 서비스 계정(Service Account) 생성 → JSON 키 발급 → 서버 `/srv/users/hyojin/ops/secrets/google-sa.json` 저장 (`chmod 600`)
3. 발급된 서비스 계정 이메일(`...@...iam.gserviceaccount.com`)을:
   - 각 GA4 속성의 **속성 액세스 관리 → 뷰어(Viewer)** 로 추가
   - Google Search Console (`wingcraft.co` 도메인 속성)의 **사용자 및 권한 → 제한됨(Restricted)** 으로 추가
4. `ops.wingcraft.co`의 **[연동 · 목표 설정]** 탭에서 각 프로젝트의 GA4 속성 ID(숫자)를 입력하고 저장 → **전체 동기화** 클릭

### 4. 배포 (`home-deployer` 자동 배포)

`main`에 머지하면 CI가 테스트 후 `ghcr.io/wingcraft-co/ops:sha-<커밋>` 이미지를 올리고, 홈서버 `home-deployer`가 5분 안에 받아 교체합니다(서버에서 빌드하지 않음, `.env`·`data/` 유지). 결과는 이 저장소의 `deploy:success` / `deploy:failed` 이슈로 남습니다. 등록 줄(`/etc/home-deployer/hyojin.conf`, 탭 구분):
```text
ops	wingcraft-co/ops	/srv/users/hyojin/ops	hyojin-ops	sqlite	-
```

---

## 로컬 개발 & 테스트

```bash
# 백엔드 테스트
python3 -m venv .venv
.venv/bin/pip install -r backend/requirements.txt pytest
.venv/bin/pytest -v backend/tests

# 프런트엔드 빌드 검증
cd frontend
npm install --no-audit --no-fund
npm run build
```
