# M23.1 · 격리된 수신기와 게이트웨이 리허설

이 단계는 로컬에서만 실행한다. [기존 준비 절차](AGENT_INSTALL.md)를 따라
Linux, 일반 사용자 Docker 및 Compose v2, Python 3.12, uv, Node 24,
Chromium, OpenSSL을 준비한다. 저장소 루트에서 실행한다.

```bash
uv sync --locked
npm ci --prefix web
(cd web && npx playwright install chromium)
bash lab/check-staging.sh
```

관리형 빌드 프록시와 기존 Chromium을 쓰는 환경의 실행 예시다.

```bash
DIP_BUILD_CA=1 CHROMIUM_PATH=/usr/bin/chromium bash lab/check-staging.sh
```

기존 실습과 동시에 실행하지 않는다. 호스트 루프백 8444와 임시 DB 포트를
사용한다. 최초 실행에는 이미지와 패키지를 내려받을 네트워크가 필요하다.
실제 서버 주소나 계정은 입력하지 않는다.

## 연결 구조

```text
PostgreSQL 18 ← observer A → 송신망 A ┐
                                      ├→ ingest.test:9443 → receiver.test:9443 → store.test:5432
MySQL 8.4     ← observer B → 송신망 B ┘     게이트웨이          수신기            telemetry
```

- [Compose 구성](../deploy/staging/compose.yaml)은 실습에서 만든 네트워크와
  임시 인증서가 필요하다. 단독으로 운영 환경에서 실행하지 않는다.
- Agent는 게이트웨이 인증서를 검증한다. 게이트웨이는 별도 인증서로 수신기를
  검증한다. 수신기는 저장소에 verify-full을 적용한다. DB와 Agent 사이의
  자격 증명은 각 현장에 남는다. 두 신규 서비스 모두 호스트에 포트를 게시하지 않는다.
- 게이트웨이는 정확한 Host와 v2 heartbeat, samples POST만 허용한다.
  각각 2 KiB, 20 KiB까지 허용하고 출발지별 초당 10회와 순간 추가 20회,
  동시 요청 8개로 제한한다. 이 값은 실습용이다. t006의 조직별 제한은 별도로 적용된다.
- 수신기는 전용 receiver 계정으로 tenancy.remote_push만 호출한다.
  관리 화면, 마이그레이션, 초기화 및 토큰 발급은 이 경로에 포함되지 않는다.

## 판정과 정리

정상 인증서에서 토큰 없는 요청이 401이어야 한다. 게이트웨이에서 수신기 신뢰
인증서를 교체하면 502가 되고 올바른 인증서를 복원하면 401로 돌아와야 한다.
이후 정상 Agent가 두 엔진의 관측값을 실제로 저장하는지, 할당량 초과와
토큰 폐기 시 각각 429와 401을 받는지 확인한다. 최종 성공은
`Resume tests passed`와 종료 코드 0으로 확인한다.

종료 시 실습 전용 Compose 프로젝트와 임시 컨테이너, 네트워크, 키를 정리한다.
강제 종료로 정리가 중단되면 해당 실행의 무작위 프로젝트 이름을 확인한 뒤
해당 리소스만 정리한다. 로그, 토큰, 키, 환경변수는 공유하지 않는다.

## 다음 승인 범위

M23.2는 [독립 네트워크 시험](M22_NETWORK_KO.md)을 실제 두 현장에서 수행한다.
합성 데이터만 허용하고 시험 수신기 위치, 비용과 수명, TLS 인증서, 송신 정책,
중단 시 회수 방법을 먼저 확정한다. 현재 Docker의 .test 호스트명은 외부에서
사용할 수 없다. 이 실습은 M22 장시간 장애 시험과 별개다.

M23.3은 별도 승인 후 독립 Railway 프로젝트에서 검토한다. 실제 플랫폼의
TLS 종료 위치, 원본 Host, 출발지 제한, 키 교체, 사설 저장소 격리를 다시
검증한다. 기존 DIP 운영 프로젝트, 자동 배포와 볼륨은 건드리지 않는다.
