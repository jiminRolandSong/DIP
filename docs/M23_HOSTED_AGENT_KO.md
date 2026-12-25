# M23.4 · 상시 클라우드 Agent

현재 승인 범위는 구현과 로컬 합성 시험까지다. Railway, Cloudflare, Supabase에 만들거나 바꾼 것은 없다.
설계 근거는 [ADR 0022](adr/0022-hosted-agent-workload.md), 워크로드는 [워크로드 가이드](M23_WORKLOAD_KO.md), 비용은 [비용 모델](M23_COST_MODEL.md)에 있다.

```
Railway staging 프로젝트 (공개 주소 없음)
  dip-workload ─ TLS, workload 계정 ─▶ dip-demo-target (PostgreSQL 18)
  dip-agent ──── TLS, observer 계정 ─▶        │
      │
      └─ HTTPS ▶ Cloudflare Worker ▶ dip-ingress ▶ dip-receiver ▶ Supabase
```

개인 PC는 경로에 없다. 기존 production 프로젝트와 그 안의 PostgreSQL은 쓰지 않는다. Railway 사설망은 프로젝트를 넘지 못하므로, 재사용하려면 DB 포트를 공개해야 하기 때문이다.

## 로컬 검증

Docker, uv, Node 24가 필요하다. 외부 계정은 쓰지 않는다.

```sh
uv sync --locked
uv run pytest -q tests/test_hosted.py tests/test_schedule.py workload lab/test_hosted_release.py
python -m deploy.hosted
npm ci --prefix web && npm ci --prefix worker && npm run build --prefix worker
for image in receiver ingress target workload hosted; do bash lab/build-receiver.sh $image; done
DIP_HOSTED_TEST=1 DIP_INGRESS_TEST=1 DIP_RECEIVER_TEST=1 PG_MAJOR=18 bash lab/check-managed.sh
```

마지막 명령은 pgbench부터 저장소까지 전체 경로를 약 15분 동안 시험한다. Cloudflare 터널 자리에는 대역 프로그램이 들어간다. `DIP_HOSTED_TRIAL=1`을 더하면 기본 일정 한 주기와 자원 측정이 추가되어 약 1시간이 걸린다.

`python -m deploy.hosted`는 세 이미지에 들어갈 파일과 환경 변수 이름만 보여 준다. 업로드 기능은 없다.

## 보안 경계

| 서비스 | 가진 비밀 | 가지지 않는 것 |
|---|---|---|
| dip-demo-target | 인증서 개인 키, SCRAM 검증값 두 개 | 실제 비밀번호, Agent 토큰 |
| dip-workload | workload 비밀번호 | observer 비밀번호, Agent 토큰, 저장소 접속 정보 |
| dip-agent | observer 비밀번호, Agent 토큰 | workload 비밀번호, 저장소 접속 정보 |

- 세 서비스 모두 이름과 환경이 정확히 staging용이어야 시작한다. DATABASE_URL, Railway 토큰, 공개 도메인, TCP 프록시나 다른 서비스의 비밀이 보이면 거부한다.
- Agent는 외부로 나가는 연결만 만든다. DB 인증서와 Worker 인증서를 각각 검증하며, 검증을 끄는 설정은 없다.
- Railway는 볼륨을 root 소유로 연결한다. `RAILWAY_RUN_UID=0`으로 시작해 볼륨 소유권만 정리한 뒤, 연결을 만들기 전에 UID 10001로 권한을 내려놓는다.
- Worker가 직접 보낸 응답에만 `X-DIP-Ingress` 표식이 있다. 표식이 없는 Cloudflare 오류 화면은 일시 장애로 보고 표본을 보관한다.

### 통계 읽기 권한

observer에게는 기본적으로 `pg_read_all_stats`가 없다. 이때는 초당 트랜잭션만 나오고 세션, 대기, 쿼리 통계는 알 수 없음으로 표시된다. Jimin이 승인한 예외는 이 합성 클러스터에만 해당한다. 클러스터를 처음 만들 때 `DIP_OBSERVER_STATS=1`을 넣어야만 부여된다. production, Supabase, 고객 DB, 개인 프로젝트 DB에는 적용하지 않는다. 철회할 때는 이 값을 지우고 대상 DB를 재배포하면 된다.

## 환경 변수

공유 변수를 쓰지 않고 각 서비스에 따로 넣는다.

**dip-demo-target**

| 이름 | 비밀 | 내용 |
|---|---|---|
| DIP_DEMO_ID | 아니요 | `dipdemo-`와 소문자 16진수 16자리. 워크로드와 같은 값 |
| DIP_OBSERVER_VERIFIER, DIP_WORKLOAD_VERIFIER | 예 | 비밀번호 대신 저장하는 SCRAM 검증값 |
| DIP_TARGET_CERT_PEM | 아니요 | `dip-demo-target.railway.internal` 이름이 든 인증서 |
| DIP_TARGET_KEY_PEM | 예 | 위 인증서의 개인 키 |
| DIP_OBSERVER_STATS | 아니요 | 통계 권한 opt-in. 기본 0 |

**dip-agent**

| 이름 | 비밀 | 내용 |
|---|---|---|
| DIP_ENDPOINT | 아니요 | Worker의 HTTPS 주소 |
| DIP_AGENT_TOKEN | 예 | 합성 설치 전용 토큰 |
| TARGET_HOST | 아니요 | `dip-demo-target.railway.internal` 전용. 포트 5432와 DB 이름 `lab`도 고정 |
| OBSERVER_PASSWORD | 예 | observer 비밀번호 |
| DIP_TARGET_CA_PEM | 아니요 | 대상 DB 인증서 |
| RAILWAY_RUN_UID | 아니요 | `0` |

dip-workload의 변수는 [워크로드 가이드](M23_WORKLOAD_KO.md#환경-변수)에 있다.

## 배포 절차

승인 후 담당자가 실행할 순서다. 서비스 생성, 볼륨 생성, 월 비용을 각각 승인받는다. [Cloudflare 인그레스](M23_CLOUDFLARE_KO.md)가 먼저 동작해야 한다.

1. **비밀 만들기.** 신뢰할 수 있는 기기에서 만들고 비밀 보관소에 바로 넣는다.
   ```sh
   openssl rand -hex 32                      # observer용, workload용 각각 한 번
   python -m deploy.hosted verifier          # 비밀번호를 입력하면 검증값이 나온다
   echo "dipdemo-$(openssl rand -hex 8)"     # DIP_DEMO_ID
   openssl req -new -x509 -nodes -days 180 -subj /CN=dip-demo-target.railway.internal \
     -addext subjectAltName=DNS:dip-demo-target.railway.internal -keyout target.key -out target.crt
   ```
   인증서 만료일을 달력에 적는다. 만료되면 Agent와 워크로드가 연결을 거부한다.
2. **dip-demo-target.** `Dockerfile.target`을 쓴다. 볼륨, 도메인, TCP 프록시를 만들지 않는다. 메모리 상한 512MB, 복제본 1개.
3. **dip-agent.** `Dockerfile.hosted`를 쓴다. `/var/lib/dip`에 볼륨을 연결하고 `RAILWAY_DEPLOYMENT_DRAINING_SECONDS=20`, 배포 겹침 0초, 복제본 1개, 메모리 상한 256MB로 둔다. 재시작 정책은 횟수 제한이 있는 ON_FAILURE로 둔다. 토큰이 폐기되면 종료 코드 1로 끝나므로, 무제한이면 계속 재시작한다.
4. **확인.** 라이브 화면에 Agent 상태와 초당 트랜잭션이 나오는지 본다.
5. **dip-workload.** 꺼진 상태로 먼저 배포해 `disabled` 로그를 확인한다. 켜는 것은 별도로 승인받는다.
6. **관찰.** 24시간 뒤 메모리, CPU, Worker 요청 수, 저장소 크기를 [비용 모델](M23_COST_MODEL.md)의 예상과 비교한다.

저장소 정리 작업도 필요하다. 지금은 자동으로 돌지 않으며, 상시 운영 전에 별도 승인으로 준비해야 한다. 자세한 양은 비용 모델에 있다.

## 상태 확인

```sh
python -m dip.hosted --check    # 설정만 검사. 연결하지 않음
python -m dip.hosted --health   # 마지막 수집과 전송 상태. 비밀 없음
```

`alive`는 최근 60초 안에 상태를 기록했는지, `delivered_seconds`는 마지막 성공 전송이 몇 초 전인지를 뜻한다. `queued`는 보관 중인 표본, `dropped`는 버린 표본 수다.

큐는 최대 240개, 1시간, 8MB다. 넘으면 오래된 표본부터 버리고 그 수를 화면에 보여 준다. 재시도 간격은 최대 300초까지 무작위로 늘어난다. 저장소는 15초마다 표본 하나만 받으므로, 같은 15초 안에 재시작하면 두 번째 표본이 거부되어 `dropped`가 1 늘 수 있다. 이때 그 구간의 첫 표본은 남아 있다.

## 토큰과 비밀번호 교체

**Agent 토큰.** 볼륨은 토큰과 대상 주소에 묶여 있어 다른 토큰으로는 시작하지 않는다.

1. dip-agent를 먼저 멈춘다. 순서를 바꾸면 401을 받고 종료한다.
2. 새 설치를 등록하고 dip-ingress의 DIP_DEMO_SHA256을 새 지문으로 바꾼다.
3. dip-agent에 새 토큰과 새 볼륨을 넣고 시작한다. 이전 큐는 버려진다.
4. 이전 토큰을 폐기하고 이전 볼륨을 삭제한다.

**DB 비밀번호와 인증서.** 새 값을 두 서비스에 넣고 dip-demo-target을 먼저 재배포한다. 데이터는 새로 만들어지고 화면에는 짧은 빈 구간이 남는다.

## 롤백

| 상황 | 조치 |
|---|---|
| 부하만 멈추기 | [비상 정지](M23_WORKLOAD_KO.md#비상-정지) |
| 새 버전 이상 | Railway에서 직전 배포를 다시 올린다. 볼륨 형식은 바뀌지 않는다 |
| 데모 전체 중지 | dip-workload, dip-agent, dip-ingress, dip-demo-target 순서로 멈춘다. 수신기와 Supabase는 그대로 둔다 |
| 완전 철거 | 위 순서로 멈춘 뒤 토큰을 폐기하고 서비스와 Agent 볼륨을 삭제한다 |

DB 스키마를 바꾸지 않으므로 되돌릴 마이그레이션은 없다.

## 문제 해결

| 증상 | 먼저 볼 것 |
|---|---|
| `Agent stopped. Check settings...` | 변수 이름, 금지된 변수, 볼륨 경로, 토큰 교체 때 볼륨을 바꿨는지 |
| `Agent delivery status 503` 반복 | Worker 주소, dip-ingress 상태, Cloudflare 하루 한도 |
| `Agent delivery status 401` 뒤 종료 | 토큰 폐기 또는 DIP_DEMO_SHA256 불일치. 재시작으로 해결되지 않는다 |
| 화면이 `Unavailable` | dip-demo-target 실행 여부, 인증서 이름과 만료일, observer 검증값 |
| 세션과 대기가 비어 있음 | 통계 권한이 없는 정상 상태. DIP_OBSERVER_STATS 확인 |
| 대상 DB가 `Expected an isolated staging demo target`으로 종료 | 서비스 이름, DIP_DEMO_ID와 검증값 형식 |

## 남은 한계

- Railway의 볼륨 권한, 사설망 TLS, 실제 메모리는 확인하지 못했다. 기반 PostgreSQL 이미지가 선언한 VOLUME을 Railway가 어떻게 다루는지도 확인해야 한다.
- Cloudflare 구간의 미확인 항목은 [인그레스 가이드](M23_CLOUDFLARE_KO.md#남은-한계)와 같다.
- Agent가 하나뿐이다. Agent와 대상이 같은 공급자에 있어 Railway 장애 때는 함께 멈춘다.
