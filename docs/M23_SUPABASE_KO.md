# M23.2 A–C · 격리된 텔레메트리 저장소

현재 범위는 로컬 합성 검증이다. Supabase는 선택 사항이다. Agent는 기존처럼 HTTPS 수신기에만 전송한다. PostgreSQL과 MySQL 관측 대상 및 비밀번호는 각 현장에 둔다. 저장소를 바꿔도 수신기와 게이트웨이, 독립망 두 곳의 검증은 필요하다.

## 지금 실행할 수 있는 검증

저장소 루트에서 Docker와 uv를 사용한다.

```sh
uv sync --locked
uv run pytest -q tests/test_managed.py
PG_MAJOR=16 bash lab/check-managed.sh
PG_MAJOR=18 bash lab/check-managed.sh
```

임시 PostgreSQL을 루프백에만 바인딩한다. 16은 t006을 먼저 설치하고 18은 빈 상태에서 시작한다. 임시 인증서로 호스트명을 검증한다. 실제 Supabase 권한 체계나 풀러는 모사하지 않는다.

## A · 연결 프로필

아래 절차는 외부 시험 승인 후 별도 합성 프로젝트에서만 사용한다. 기존 운영 DB, Railway 운영 앱, 관측 대상에 적용하지 않는다. 각 프로세스에 전용 환경을 준비한다.

| 변수 | 값 |
|---|---|
| DIP_CLOUD | 1 |
| DIP_SUPABASE_REF | 프로젝트 참조 ID 20자 |
| DIP_STORE_PROFILE | 기본 권장 supabase-direct 또는 시험용 supabase-session |
| STORE_HOST | 직접 연결은 db.<ref>.supabase.co 형식, 세션 풀러는 콘솔의 aws-숫자-리전.pooler.supabase.com 호스트 |
| STORE_PORT | 5432 고정 |
| DIP_CA_FILE 또는 DIP_CA_PEM | 호스트 인증에 맞는 신뢰 CA 파일 또는 공개 인증서 묶음 중 하나 |

DB 이름은 postgres다. 직접 연결은 역할명, 세션 풀러는 역할명에 점과 참조 ID를 붙인다. 직접 연결 시 IPv6 경로를 확인한다. 풀러는 실제 사용자 매핑과 시작 옵션, TLS 호스트명, 연결 한도를 검증하기 전까지 실험용이다. 실패하면 중단한다. 트랜잭션 풀러 6543과 TLS 완화는 허용하지 않는다. Workspace의 브라우저 접근은 기존 로컬 제한을 유지한다. 수신기의 DIP_RECEIVER_ORIGIN과 인입 TLS는 별도로 구성한다.

## B · 권한과 이전

1. 신규 격리 프로젝트에서 백업·복원 경로, postgres 관리자 권한, public CREATE 제한, 기존 역할·스키마 충돌을 확인한다. tenancy를 Data API 노출 목록에 추가하지 않는다. 기존 클러스터용 resume이나 일반 Alembic 명령을 실행하지 않는다.
2. 관리자 세션에서 deploy/supabase.sql을 한 번만 실행한다. 네 역할은 NOLOGIN으로 생성된다. 오류 시 중단한다. 관리자에게 남는 역할 관리 권한과 PUBLIC 기본 권한도 확인한다.
3. 보안 psql에서 역할별로 독립적인 난수를 암호 관리자로 생성하고 `\password 역할명` 프롬프트로 설정한다. 필요한 역할만 `ALTER ROLE 역할명 LOGIN`으로 활성화한다. 관리자 비밀번호나 연결 문자열을 앱에 넣지 않는다.
4. 검토된 체크아웃에서 migrator 전용 환경으로 `uv run python -m deploy.supabase`를 실행한다. 빈 tenancy 또는 t006, t007만 허용한다. 미리보기는 DDL을 실행하지 않는다. 변경 승인과 수집 중지 후에만 같은 명령에 `--apply`를 붙인다. 한 트랜잭션에서 적용과 권한 확인을 수행한다. 적용 후 다시 조회하고 migrator 로그인을 닫는다. 복구 시 쓰기를 차단하고 검증한 백업을 격리 복원한다.
5. 각 실행 환경에는 아래 암호 하나만 제공한다. 관리자 키, DATABASE_URL, Agent 토큰, 관측 대상 설정을 함께 전달하지 않는다.

| 역할 | 유일한 암호 변수 | 권한 |
|---|---|---|
| migrator | MIGRATOR_PASSWORD | tenancy 소유와 이전 |
| workspace | WORKSPACE_PASSWORD | 기존 Workspace 함수 |
| receiver | RECEIVER_PASSWORD | remote_push만 |
| dip_maintenance | DIP_MAINTENANCE_PASSWORD | 용량 조회 및 prune만 |

## C · 용량과 보존

유지보수 전용 환경에서 `uv run python -m dip.maintenance`는 현재 DB 전체와 두 원시 테이블의 할당 바이트를 출력한다. 기본 계획 예산 500 MB의 80%부터 warning이 참이다. 예산은 `--budget-mb`로 조정한다. 실제 과금이나 잔여 용량은 제공자 콘솔에서 확인한다. 경고로 자동 삭제를 시작하지 않는다.

기본 보존은 7일이다. 별도 삭제 승인 후에만 `uv run python -m dip.maintenance --days 7 --apply`로 모든 조직의 만료 데이터 중 테이블당 최대 1,000건을 정리한다. v2는 수신 시각, v1은 slot 기준이다. 출력 크기는 삭제 전 값이며 삭제 후 공간은 재사용될 수 있다. 3~6일로 단축하면 7일 조회에 공백이 생긴다. 경보 이력과 분석 집계는 이 명령의 대상에서 제외된다.

수신기만 실행하면 주기 작업이 없다. 시험 중에는 매시간 용량과 증가율을 확인한다. 경고 시 수집량을 줄이거나 시험을 중지한다. 삭제가 승인된 경우 배치 결과와 잠금 상태를 확인하며 반복한다. 기존 Workspace 평가기의 7일 정리 동작은 유지한다.

[Supabase 연결 방식](https://supabase.com/docs/guides/database/connecting-to-postgres) · [요금 및 제한](https://supabase.com/pricing) · [설계 결정](adr/0017-managed-store.md)
