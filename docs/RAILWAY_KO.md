# Railway의 기존 PostgreSQL 18 두 대에 DIP 연결하기

이미 lab, telemetry와 세 역할을 생성했다면 [중간부터 자동 설정](RESUME_KO.md)을 따른다. 아래 신규 설치 명령은 실행하지 않는다.

서비스 이름과 PostgreSQL 내부 DB 이름은 별개다. 볼륨 이름, 마운트 경로, 이미지, PGDATA, POSTGRES_DB는 변경하지 않는다. 이 문서는 관리자용 절차이며 GitHub 병합으로 DB 초기화가 실행되지는 않는다.

| Railway 서비스 | 내부 DB | 계정 | 용도 |
|---|---|---|---|
| dip-target | lab | observer | 읽기 전용 관측 |
| dip-telemetry | telemetry | runtime | 수집 이력 저장 |
| dip-telemetry | telemetry | migrator | 일회성 스키마 변경 |

## 1. 실행 전 확인

- 비용과 보안 승인을 받고, 두 서비스 모두 DIP 전용으로 비어 있는지 확인한다. 백업과 복원 경로를 준비한다. 외부 TCP 프록시나 공개 도메인은 필요 없다.
- 두 서버가 제공하는 인증서의 SAN에 각각의 사설 호스트명이 포함되고 신뢰할 수 있는 CA 체인이 있어야 한다. 사설망만으로 인증서 검증이 보장되지는 않는다. 일치하지 않으면 중단하고 인증서부터 구성한다. TLS 검증을 끄지 않는다.
- 같은 사설망의 신뢰할 수 있는 관리 환경에 승인된 커밋의 deploy 디렉터리와 psql 18을 준비한다. DIP 앱 이미지에는 관리 스크립트가 없다. Railway 웹 SQL 편집기는 psql의 역슬래시 명령을 지원하지 않을 수 있다.
- 각 서버의 관리자 연결을 별도의 libpq 서비스 프로필 dip_target_admin, dip_store_admin으로 설정한다. dbname은 postgres, sslmode는 verify-full, sslrootcert는 신뢰하는 CA 파일 경로를 사용한다. 비밀번호는 보호된 passfile 또는 대화형 입력을 사용한다. 각 프로필로 psql에 접속해 `\conninfo`, `SHOW server_version`, `\l`, `\du`로 대상과 권한을 확인한다.

## 2. 전용 DB와 역할 생성

두 명령은 서로 다른 클러스터에서 실행해야 한다. 저장소 루트에서 하나씩 실행한다. 각 암호 입력 프롬프트에 해당 계정용 고유한 난수 암호를 입력하고 암호 관리 도구에 보관한다.

```sh
psql -X "service=dip_target_admin" -f deploy/target.sql
psql -X "service=dip_store_admin" -f deploy/store.sql
```

첫 명령은 observer 암호를 요청한다. workload는 로그인할 수 없는 역할로 남긴다. 두 번째 명령은 migrator, runtime 순으로 암호를 요청한다. 서버의 postgres와 template1에서 PUBLIC의 CONNECT 및 TEMPORARY 권한도 회수하므로 다른 앱 또는 관리 도구가 해당 권한에 의존하면 실행하지 않는다. 기존 사용자 DB나 DIP 역할이 있으면 사전 검사가 중단한다. CREATE DATABASE는 트랜잭션 밖에서 실행된다. 중간 실패 시 DB가 남을 수 있으므로 자동 삭제나 재실행 대신 관리자가 상태를 점검한다.

선택 사항으로 dip-target에서 pg_stat_statements가 미리 로드되어 있고 설치 권한이 있는 경우에만 lab에 연결해 `psql -X "service=dip_target_admin dbname=lab" -f deploy/statements.sql`을 실행한다. 기본 관측에는 필요하지 않다. pg_read_all_stats는 부여하지 않는다.

## 3. Railway Variables

두 PostgreSQL 서비스의 실제 Private Networking 호스트명을 확인한다. 아래 참조는 서비스 이름이 정확히 일치할 때 사용한다. 암호는 해당 역할에 설정한 값으로 각각 등록한다. Railway API 토큰이나 기본 관리자 암호를 넣지 않는다.

| 변수 | DIP 서비스 | 별도 마이그레이션 작업 |
|---|---|---|
| DIP_CLOUD | 1 | 1 |
| TARGET_HOST | ${{dip-target.RAILWAY_PRIVATE_DOMAIN}} | 제외 |
| STORE_HOST | ${{dip-telemetry.RAILWAY_PRIVATE_DOMAIN}} | 동일 |
| DIP_CA_FILE | 컨테이너 내부의 신뢰 CA 번들 경로 | 동일 |
| OBSERVER_PASSWORD | observer 암호 | 제외 |
| RUNTIME_PASSWORD | runtime 암호 | 제외 |
| MIGRATOR_PASSWORD | 제외 | migrator 암호 |

기본 포트는 5432다. 다르면 TARGET_PORT, STORE_PORT를 설정한다. 두 인증서가 시스템 CA 번들로 검증되는 경우에만 /etc/ssl/certs/ca-certificates.crt를 사용한다. 자체 CA는 검증된 공개 CA 인증서 번들을 두 실행 환경에 읽기 전용으로 제공해야 한다. 개인 키는 넣지 않는다.

## 4. 마이그레이션과 확인

같은 Railway 이미지로 사설망에서 일회성 작업을 실행한다. API의 HTTP 헬스체크와 자동 재시작 정책을 이 작업에 적용하지 않는다.

```sh
alembic upgrade head
alembic check
alembic current
```

현재 head는 0003이다. 성공 후 DIP만 배포한다. 컨테이너 내부에서 다음 명령으로 확인한다.

```sh
python -c 'import os,urllib.request as u; print(u.urlopen("http://127.0.0.1:"+os.environ["PORT"]+"/api/v1/health").read().decode())'
```

ready=true와 두 DB의 available 상태를 확인한다. 30초 뒤 다시 조회해 transactions의 last_success가 전진하는지 확인한다. statements가 absent 또는 restricted여도 기본 관측은 가능하다. 이후 [배포 계획](DEPLOYMENT.md)에 따라 복구와 연속 운영을 확인한다.
