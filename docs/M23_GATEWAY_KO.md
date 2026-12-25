# M23.2 · 합성 Agent 라이브 데모 리허설

실제 공개와 배포는 승인 대기 중이다. 기존 공개 데모와 운영 앱은 그대로 유지한다.
[수신기 준비](M23_RECEIVER_KO.md)와 [설계 결정](adr/0019-live-gateway.md)을 먼저 확인한다.

## 로컬 검증

저장소 루트에서 Docker와 uv로 다음을 실행한다. 프록시 CA가 필요하면 이미지 빌드에만 DIP_BUILD_CA=1을 사용한다.

```sh
uv sync --locked
python -m deploy.receiver --preview-gateway
bash lab/build-receiver.sh
bash lab/build-receiver.sh gateway
DIP_GATEWAY_TEST=1 DIP_RECEIVER_TEST=1 PG_MAJOR=18 bash lab/check-managed.sh
```

미리보기는 HEAD의 게이트웨이 전용 파일만 준비하고 종료한다. --apply와 함께 사용할 수 없다. 테스트는 외부 공개 포트 없이 격리된 세 네트워크를 사용한다. 임시 DB 관리자용 포트는 루프백에만 연결한다.

- 실습 클라이언트 → HTTPS → NGINX 모의 엣지 → HTTP → 게이트웨이 → 검증된 HTTPS → 수신기 → TLS PostgreSQL
- 클라이언트는 엣지에만 접근한다. 게이트웨이에는 DB 네트워크가 없다.
- 최초 저장 201, 중복 200, 인증서 오류, 폐기 401, 연결 회복과 공개 필드 제한을 점검한다.
- npm ci --prefix web 후 Chromium이 설치된 환경에서 node web/check-live.cjs로 360px와 1280px 화면을 검사한다. 시스템 Chromium은 CHROMIUM_PATH로 지정한다.

## 공개 준비 체크리스트

1. Supabase의 tenancy 독립 복원과 비공개 수신기 실증을 마친다. 별도 staging에서만 전용 합성 Agent를 등록한다. 기존 조직이나 실제 사용자 토큰을 사용하지 않는다. Agent에는 원본 토큰을 두고 게이트웨이에는 토큰의 SHA-256 소문자 16진수 지문만 DIP_DEMO_SHA256으로 넣는다.
2. 승인된 경우에만 별도 dip-gateway 서비스에서 Dockerfile.gateway를 사용한다. 단일 복제본, 환경 이름 staging, Railway 제공 PORT 및 RAILWAY_PUBLIC_DOMAIN 하나만 허용한다. DIP_RECEIVER_CA_PEM에는 dip-receiver.railway.internal의 인증서를 검증할 전용 공개 CA를 넣는다. 개인 키, 비밀번호, DB URL, 운영 공유 변수와 TCP 프록시를 금지한다.
3. 게이트웨이는 Railway 엣지가 외부 HTTPS를 종료하고 정확한 Host 및 단일 X-Forwarded-Proto=https를 제공한다고 가정한다. 외부 HTTP로 토큰을 보내지 않는다. 외부 HTTP 차단, 헤더 덮어쓰기, 비인가 내부 접근 차단, 요청 크기 및 출발지별 제한, 플랫폼 로그의 민감 정보 제거를 독립 확인하기 전까지 공개하지 않는다. 게이트웨이 자체 한도는 전체 초당 읽기 40건, 쓰기 12건, 동시 전송 8건이다.
4. 도메인 생성과 비용을 별도 승인받는다. 기존 추정 월 총액 $6.41~8.91 기준으로 $10 목표까지 여유는 $1.09~3.59다. 게이트웨이 실행 비용, 전송량, 백업 비용과 세금은 별도 확인한다. 짧은 시험 후 누적 사용량과 월 예상액을 확인하고 초과 예상 시 시험 서비스를 중지한다. 자동 상한은 설정되지 않는다.
5. 승인 후 합성 Agent에 공개 HTTPS 원점을 설정한다. 수신기는 내부 9443으로 유지한다. /에서 새 관측값을 확인하고 /live.json에 식별자나 원본 데이터가 없는지 확인한다. 실제 두 현장의 통신과 복구 시험은 별도로 진행한다.

브라우저는 보이는 동안 5초마다 갱신한다. 45초 이상 지난 값은 현재값에서 제외한다. 10분 이내 최대 40개 표본만 보여주며 연결 실패는 별도 표시한다. 관측 권한이 제한되면 빈 값으로 유지한다. 재시작 시 이력은 사라진다. 중단 시 먼저 게이트웨이를 정지하고 시험 토큰을 폐기한다. 공개 경로를 회수하고 DB와 운영 서비스는 보존한다.
