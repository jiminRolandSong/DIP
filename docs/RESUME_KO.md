# Railway에서 이미 만든 계정으로 초기화 마치기

대상은 비어 있는 DIP 전용 서버 두 대다. dip-target에는 lab과 observer, dip-telemetry에는 telemetry와 runtime, migrator가 이미 있어야 한다. 두 서버에 postgres와 railway가 있어야 한다. 신규 설치 SQL을 다시 실행하지 않는다.

## 실행 전

- 백업과 복원을 확인하고 다른 앱과 수집기를 중지한다. 두 서버 모두 기본 제공 역할 외에는 postgres와 해당 DIP 역할만 허용한다. 기존 사용자 객체나 별도 권한이 없는 전용 환경에서만 실행한다. 도구가 모든 객체의 권한을 감사하지는 않는다.
- 적용 시 두 서버 모두 postgres, railway, template1의 PUBLIC CONNECT 및 TEMPORARY를 회수한다. 다른 서비스가 이 권한을 사용한다면 중단한다. DIP DB에서 PUBLIC 데이터베이스 권한과 public 스키마 CREATE를 회수한다.
- 사설 호스트명이 인증서 SAN과 일치하고 신뢰 체인이 있어야 한다. ssl=on만으로는 확인할 수 없다. 시스템 CA로 검증되지 않으면 관리자가 신뢰 경로로 확인한 공개 CA 인증서 번들을 DIP_CA_PEM에 여러 줄 그대로 넣고 DIP_CA_FILE을 제거한다. 개인 키나 임의로 내려받은 인증서를 사용하지 않는다. 호스트명이 맞지 않으면 인증서를 먼저 교체한다.
- 유료 리소스 생성은 별도 승인 후 진행한다. 기존의 신뢰할 수 있는 사설 작업 환경에서 실행해도 된다. 관리자 암호를 받는 작업에는 리뷰한 커밋만 사용한다. 공개 네트워크, 자동 재배포, 재시작, HTTP 헬스체크를 끈다.

## 일회성 작업

Railway의 dip-setup 빌더에서 Dockerfile Path를 `Dockerfile.setup`으로 직접 고정하고 자동 배포를 끈다. 기존 설정 파일을 지원하는 서비스에만 `/railway.setup.toml`을 사용한다. Dockerfile.setup을 사용하는지 확인한다. 기존 DIP 서비스의 설정 파일은 그대로 둔다. 관리자 참조를 추가하기 전에 이미지와 실행 명령을 확인한다.

암호 관리 도구로 24자 이상 무작위 암호 세 개를 각각 생성해 보관한다. observer와 runtime은 DIP와 작업에 동일한 값을 넣는다. 아래는 두 환경 공통 설정이다. 개별 변수로 암호를 추가하고 평문을 SQL, Git, 채팅에 붙여 넣지 않는다.

```dotenv
DIP_CLOUD=1
TARGET_HOST=${{dip-target.RAILWAY_PRIVATE_DOMAIN}}
STORE_HOST=${{dip-telemetry.RAILWAY_PRIVATE_DOMAIN}}
DIP_CA_FILE=/etc/ssl/certs/ca-certificates.crt
```

| 변수 | DIP | 일회성 작업 |
|---|---|---|
| OBSERVER_PASSWORD | observer 암호 | 동일 |
| RUNTIME_PASSWORD | runtime 암호 | 동일 |
| MIGRATOR_PASSWORD | 제외 | migrator 암호 |
| TARGET_ADMIN_PASSWORD | 제외 | `${{dip-target.POSTGRES_PASSWORD}}` |
| STORE_ADMIN_PASSWORD | 제외 | `${{dip-telemetry.POSTGRES_PASSWORD}}` |

기본 포트 5432가 다르면 TARGET_PORT와 STORE_PORT를 추가한다. 기본 실행은 권한 변경을 트랜잭션에서 시험하고 롤백한다. 인증서, 암호 또는 권한 오류가 나면 해당 설정을 점검한다. Preview passed가 나오면 같은 이미지에서 시작 명령을 한 번만 변경한다.

```sh
python -m resume --apply
```

기존 암호가 있으면 로그인을 확인하며 다른 값으로 덮어쓰지 않는다. 새 암호는 클라이언트에서 SCRAM 검증자로 변환한다. DB 로그 접근을 제한한다. 독립된 두 트랜잭션을 커밋하고 migrator 자격만 별도 프로세스에 전달해 Alembic upgrade head와 check를 실행한다. 실패 시 일부 변경이 남을 수 있다. 상태를 확인하고 같은 암호로 재실행한다. 볼륨 재생성, 자동 다운그레이드, 암호 초기화는 하지 않는다.

DIP setup complete를 확인하면 작업을 중지하고 관리자 참조와 작업용 변수를 제거한다. DIP에 관리자 또는 migrator 자격이 없는지 확인하고 배포한다. [상태 확인](RAILWAY_KO.md#4-마이그레이션과-확인) 절차로 ready와 수집 시각이 갱신되는지 검사한다. 작업 성공만으로 앱 배포가 검증되지는 않는다.
