# M23.2 F · Railway 비공개 수신기 준비

현재 승인 범위는 로컬 이미지, 모의 배포와 합성 검증까지다. 서비스 생성, 비용, 백업 반출, 실제 업로드, 공개 접근은 별도 승인이 필요하다. 이 단계에서 노트북은 Railway 내부 주소에 직접 연결할 수 없다. [ADR 0018](adr/0018-private-receiver.md)과 [게이트웨이 계획](M23_STAGING_KO.md)을 참고한다.

## 오프라인 배포 미리보기와 합성 실습

저장소 루트의 검토된 커밋에서 실행한다. Docker와 uv가 필요하다. 이미지를 빌드할 때 의존성을 다운로드할 수 있다.

```sh
uv sync --locked
python -m deploy.receiver
bash lab/build-receiver.sh
DIP_RECEIVER_TEST=1 PG_MAJOR=18 bash lab/check-managed.sh
```

첫 번째 Python 명령은 Git HEAD에서 허용된 파일만 임시 디렉터리에 준비하고 삭제한다. 로컬 프록시 CA가 필요한 경우 빌드 명령에만 DIP_BUILD_CA=1을 지정한다. 내부 Docker 네트워크에서 임시 DB 별칭과 인증서를 사용한다. 무인증 401, 전달 헤더 403, 정상 하트비트 201, DB 세션 종료 후 재연결, 폐기된 토큰 401을 확인한다. 실제 Supabase 세션 풀러의 사용자 매핑과 Railway 라우팅은 검증 대상에 포함되지 않는다.

## 로컬 Codex에 전달할 사전 점검 지시

> 검토된 DIP 커밋에서 python -m deploy.receiver 미리보기를 실행한다. 별도 외부 점검 승인을 받으면 dip-staging 전용 DPAPI 보관소에서 receiver 비밀번호 하나만 복호화해 독립 자식 프로세스 환경에 전달한다. M23_SUPABASE_KO.md의 supabase-session 프로필과 검증된 CA를 사용해 uv run python -m deploy.receiver --check-store 를 실행한다. 호스트는 프로젝트 콘솔의 Session pooler, 포트는 5432다. 비밀번호를 출력하거나 파일에 쓰지 않는다. SQL 권한 오류나 TLS 실패가 있으면 중단한다. 실행 후 자식 환경을 폐기하고 결과만 보고한다. Railway 배포와 DB 변경은 하지 않는다.

이 검사는 읽기 전용으로 로그인, 권한, 필수 함수 존재 여부를 검증한다. t007 리비전 자체는 별도 관리 세션에서 확인한다. 풀러 시작 옵션 대신 각 트랜잭션에서 statement_timeout과 search_path를 설정한다. 실제 데이터 전달은 다음 승인 단계에서 확인한다.

## 백업과 복구 기준

1. 합성 실습은 임시 PostgreSQL에서 tenancy를 pg_dump -Fc -n tenancy로 추출하고 같은 클러스터의 별도 빈 DB에 pg_restore --exit-on-error --single-transaction으로 복구한다. 버전, 남은 관측값과 receiver ACL을 확인한다. 역할은 클러스터 안에서 공유된다.
2. 실제 시험은 승인된 백업 위치와 별도 복원 대상부터 확보한다. 수신과 Workspace 쓰기를 멈추고 기준 시각, t007, 조직별 행 수와 최신 관측 시각을 기록한다. 제공자 백업 지원 여부를 확인한다. 논리 백업을 사용하면 승인된 관리자 세션에서 TLS 호스트 검증을 유지하고 암호화된 전용 저장소로만 내보낸다. Git, 채팅, CI 아티팩트에는 보관하지 않는다.
3. 별도 격리 클러스터에 기존 역할 이름을 NOLOGIN으로 준비한다. 덤프에 포함된 스키마는 미리 생성하지 않는다. 소유권과 ACL을 유지해 복원하고 기준값, 함수 실행 권한, 직접 테이블 접근 거부를 대조한다. 복원 대상에 외부 수신을 허용하지 않는다. 복구 검증이 끝나기 전에는 배포를 보류한다.

## 승인 후에만 사용할 배포 절차

- 운영 프로젝트와 분리된 기존 시험 프로젝트에서 환경 이름 staging, 서비스 이름 dip-receiver, 단일 복제본을 사용한다. Git 소스, 커스텀 시작 명령, cron, 공개 도메인, TCP 프록시, 운영 공유 변수, 자동 배포와 HTTP 헬스 체크를 사용하지 않는다. 수신기는 HTTPS POST 두 경로만 허용한다.
- [관리형 저장소 설정](M23_SUPABASE_KO.md)의 DIP_CLOUD, DIP_STORE_PROFILE, DIP_SUPABASE_REF, STORE_HOST, STORE_PORT, DIP_CA_PEM, RECEIVER_PASSWORD를 서비스 전용으로 주입한다. TARGET_HOST, 관리자, migrator, workspace, 유지보수 암호와 Agent 토큰은 전달하지 않는다.
- PORT=9443, DIP_RECEIVER_ORIGIN은 https://서비스의-실제-내부-DNS:9443 형식이다. RAILWAY_PRIVATE_DOMAIN과 정확히 일치해야 한다. 전용 CA로 그 DNS SAN을 포함하는 서버 인증서를 발급한다. DIP_RECEIVER_CERT_PEM에는 인증서 체인, DIP_RECEIVER_KEY_PEM에는 해당 개인 키를 비밀 변수로 넣는다. CA 서명 키는 서비스 밖에 둔다. 게이트웨이에는 검증용 공개 CA만 주입한다.
- 변경 승인 후 배포용 셸에서만 해당 환경 전용 RAILWAY_TOKEN을 사용한다. RAILWAY_API_TOKEN을 제거한다. 프로젝트와 환경 UUID, 검토된 전체 커밋 해시를 독립 확인한다. Railway CLI의 status --json 응답 구조가 다르면 업로드하지 않는다.

```sh
python -m deploy.receiver --apply --commit "$REVIEWED_SHA" \
  --project "$STAGING_PROJECT_ID" --environment "$STAGING_ENVIRONMENT_ID"
```

배포 도구는 서비스나 변수를 만들지 않는다. 업로드 후 내부 시험 클라이언트에서 인증서와 DNS 이름을 검증하고 위 응답 코드와 실제 하트비트 저장을 확인한다. 조직 간 격리, 잘못된 CA 거부, 공개 노출 부재도 확인한다. 외부 게이트웨이는 별도 승인이 필요하다.

## 롤백

TLS 오류, 권한 확대, 지속적인 5xx 또는 저장 실패가 있으면 시험 전송을 중지한다. 해당 staging 서비스만 중지하거나 직전 검증된 이미지와 호환되는 변수로 복귀한다. 최초 배포라면 중지 상태를 유지한다. 테스트 토큰을 폐기하고 노출 의심 인증정보를 교체한다. t007과 기존 자료는 유지한다. 데이터 복구는 승인된 별도 복원 대상으로 제한한다. 복귀 후 동일한 인증 및 저장 검증을 반복한다.
