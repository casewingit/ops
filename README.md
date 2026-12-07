# Wingcraft Ops (`ops.wingcraft.co`)

홈서버에 운영 중인 **모든 프로젝트(`TripWiki`, `MealWiki`, `Urban Prep OS`, 향후 신규 프로젝트)**의 **서비스 상태 · 트래픽 · 제휴 수익 · 비용 · 순이익 · 도메인 분리 기준(Stage-Gate) · 추정 엑싯 밸류**를 한눈에 관리하는 초경량 통합 운영 대시보드입니다.

> **보안 원칙**: 공개 서비스(`trip`, `mealwiki`)와 완전히 분리된 독립 컨테이너(`127.0.0.1:9005`)로 실행하며, 앞단에 **Cloudflare Zero Trust Access (`Couple Only`)** 를 필수로 적용합니다.

---

## 주요 기능

1. **전체 프로젝트 한눈에 보기 (Portfolio Grid)**
   - 등록된 모든 프로젝트의 실시간 헬스체크(`200 OK · ms`), 이번 달 매출/비용/순이익, 30일 방문자(MAU), CTR, RPM, 도메인 분리 기준 진행률을 카드로 비교
   - 카드 클릭 시 해당 프로젝트 단독 드릴다운, 새 프로젝트 추가/보류 전환 및 목표치 커스터마이징 지원
2. **Stage-Gate 목표 & 엑싯 밸류 트래커**
   - **1단계 단기 목표** → **도메인 분리 Gate (MAU 1만 / 월 순이익 50만)** → **2단계 장기 목표(엑싯)** 진행률 게이지
   - 최근 3개월 평균 순이익 기반 추정 엑싯 밸류 (`24×` / `30×` / `36×`)
3. **수익 효율 분석 (Unit Economics)**
   - 채널별(Travelpayouts, 쿠팡, AdSense, 보험, eSIM 등) 수익 비중 · EPC · 전환율
   - Sub-ID(도시/슬롯)별 수익 랭킹 및 GA4 인기 페이지/도시 조회수
4. **수익 · 비용 원장 & 엑싯용 P&L 내보내기**
   - 단건 수익(KRW/USD/EUR 환율 환산) 및 고정비/변동비 등록
   - **쿠팡 파트너스 CSV 업로더** (UTF-8/CP949 자동 감지, 중복 행 자동 병합)
   - 프로젝트별 단독 매각 실사(Due Diligence)에 바로 쓸 수 있는 **12개월 월별 P&L CSV 내보내기**
5. **매일 오전 07:00 KST 자동 동기화** (`trip` 06:30 동기화 직후)
   - 서비스 `/api/health` 점검 · Travelpayouts 통계 API · GA4 Data API v1 · Google Search Console API (미설정 커넥터는 자동 스킵)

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

### 4. `home-deployer` 자동 배포 합류 (GitHub 푸시 후)

`/etc/home-deployer/hyojin.conf`에 아래 한 줄(탭 구분) 추가:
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
