# M23.3 · Cloudflare 인증 인그레스

현재 승인 범위는 구현과 로컬 합성 시험까지다. Cloudflare와 Railway에 만든 자원은 없다.
설계 근거와 위협 모델은 [ADR 0021](adr/0021-cloudflare-ingress.md)에 있다.
플랫폼 정보는 2026-12-25에 공식 문서로 확인했으며, 배포 직전에 다시 확인한다.

```
외부 Agent·브라우저 → HTTPS → Worker(workers.dev) → Workers VPC Service
  → Cloudflare Tunnel → 127.0.0.1 게이트웨이 → HTTPS → 비공개 수신기 → TLS → Supabase
```

기존 [Railway 직접 인그레스](M23_GATEWAY_KO.md)는 그대로 있고 여전히 공개 차단 상태다.
두 프로필은 이미지, 서비스 이름, 설정이 다르며 서로의 설정으로는 시작되지 않는다.

## 로컬 검증

Docker, uv, Node 22.19 이상과 Chromium이 필요하다. 외부 계정은 쓰지 않는다.

```sh
uv sync --locked
uv run pytest -q lab/test_ingress.py tests/test_gateway.py
npm ci --prefix web && npm ci --prefix worker
npm test --prefix worker
npm ci --prefix web
npm run test:live --prefix worker
python -m deploy.receiver --preview-ingress
bash lab/build-receiver.sh
bash lab/build-receiver.sh ingress
DIP_INGRESS_TEST=1 DIP_RECEIVER_TEST=1 PG_MAJOR=18 bash lab/check-managed.sh
```

- 시스템 Chromium은 CHROMIUM_PATH로 지정한다. 프록시 CA가 필요하면 이미지 빌드에만 DIP_BUILD_CA=1을 쓴다.
- 마지막 명령은 Worker부터 PostgreSQL까지 전체 경로를 시험한다. cloudflared 자리에는 대역 프로그램이 들어간다. 실제 cloudflared는 실행 옵션, 연결 실패 시 종료, 로그 내용만 확인한다.
- `wrangler dev`는 실제 VPC Service를 호출하므로 로컬 시험에 쓰지 않는다.

## 배포 전 승인과 확인

하나라도 확인하지 못하면 배포하지 않는다.

1. PR의 독립 보안 검토와 병합
2. Cloudflare·Railway 자원 생성, 공개 주소, 비용에 대한 각각의 승인
3. Railway에서 외부로 나가는 UDP 7844 허용 여부. 공식 문서에서 확인하지 못했다. 막혀 있으면 서비스가 60초 뒤 종료된다
4. Workers VPC의 베타 상태, 요금, 127.0.0.1 대상 지원 여부
5. Cloudflare 계정의 2단계 인증과 구성원 권한. 터널 편집 권한이 있으면 실시간 로그를 볼 수 있다
6. 계정 전체에 Access 보호를 강제하는 설정이 꺼져 있는지 여부. 켜져 있으면 Worker보다 먼저 403이 반환되어 Agent가 토큰을 버린다

## 환경 변수

Railway `dip-ingress` 서비스에만 넣는다. 공유 변수는 쓰지 않는다.

| 이름 | 비밀 | 내용 |
|---|---|---|
| DIP_PUBLIC_HOST | 아니요 | Worker 주소. `<이름>.<계정>.workers.dev` |
| DIP_INGRESS_KEY | 예 | 서명 키. `이름.비밀값` 형식 |
| DIP_INGRESS_KEY_NEXT | 예 | 교체 기간에만 쓰는 다음 키 |
| TUNNEL_TOKEN | 예 | Cloudflare Tunnel 토큰 |
| DIP_DEMO_SHA256 | 아니요 | 합성 Agent 토큰의 SHA-256 지문 |
| DIP_RECEIVER_CA_PEM | 아니요 | 수신기 인증서를 검증할 공개 CA |
| RAILWAY_ENVIRONMENT_NAME, RAILWAY_SERVICE_NAME | 아니요 | Railway가 제공. `staging`과 `dip-ingress`여야 한다 |

DB 비밀번호, Agent 토큰, 수신기 개인 키, CLOUDFLARE_* 또는 CF_* 변수, Railway 공개 도메인, TCP 프록시가 있으면 시작을 거부한다.

Worker에는 비밀 DIP_INGRESS_KEY와 일반 변수 PUBLIC_HOST 두 개만 둔다. PUBLIC_HOST는 DIP_PUBLIC_HOST와 같아야 한다.

서명 키는 신뢰할 수 있는 기기에서 만들고 비밀 보관소에 바로 넣는다. 저장소, 채팅, 명령 기록에 남기지 않는다.

```sh
python -c "import secrets; print('k1.' + secrets.token_urlsafe(32))"
```

## 배포 절차

승인 후 담당자가 실행할 순서다. 이 저장소의 도구는 미리보기까지만 하고 업로드하지 않는다.

1. **수신기 확인.** `dip-receiver`가 정상이고 공개 주소가 없는지 본다. 합성 Agent를 staging에 하나만 등록한다.
2. **터널 생성.** Cloudflare에서 원격 관리형 터널 `dip-staging`을 만들고 토큰을 보관한다. 공개 호스트 이름은 추가하지 않는다.
3. **VPC Service 생성.** Connectivity Directory Admin 권한이 필요하다. 반환된 ID를 기록한다.
   ```sh
   cd worker
   npx wrangler vpc service create dip-gateway --type http \
     --tunnel-id <터널 ID> --ipv4 127.0.0.1 --http-port 8080
   ```
4. **Railway 서비스 준비.** staging 프로젝트에 `dip-ingress`를 만들고 위 변수를 넣는다. 복제본은 1개, 배포 겹침은 0초, RAILWAY_DEPLOYMENT_DRAINING_SECONDS는 20으로 둔다. 기본값 0초에서는 정상 종료할 시간이 없다. 도메인, TCP 프록시, 헬스체크는 설정하지 않는다.
5. **이미지 배포.** 검토된 커밋의 `Dockerfile.ingress`와 `--preview-ingress`가 고른 파일만 쓴다. 로그에 `Tunnel connected`가 나와야 한다.
6. **Worker 설정.** `wrangler.template.jsonc`를 `wrangler.staging.jsonc`로 복사해 PUBLIC_HOST와 service_id를 바꾼다. 이 파일은 Git에서 제외된다.
   ```sh
   npm ci --prefix ../web && npm ci && npm run assets
   npx wrangler deploy --config wrangler.staging.jsonc --secrets-file <비공개 파일>
   ```
   비공개 파일에는 DIP_INGRESS_KEY만 넣고 배포 후 삭제한다.
7. **외부 확인.** `/`가 열리고 `/live.json`이 200, 서명 없는 다른 경로가 404인지 본다. HTTP 주소와 미리보기 주소로는 데이터가 나오지 않아야 한다.
8. **로그 확인.** 무해한 일회성 표식을 헤더와 쿼리에 넣어 요청한다. Cloudflare Workers Logs, 터널 로그, Railway 로그에 표식이 남으면 중단한다.
9. **Agent 연결.** 엔드포인트를 Worker의 HTTPS 주소로 바꾼다. 최초 저장, 중복 전송, 토큰 폐기를 차례로 확인한다.
10. **관찰.** 24시간 동안 Worker 요청 수와 Railway 사용량을 보고 월 비용을 다시 계산한다.

## 키 교체

1. 새 이름으로 키를 만들어 Railway의 DIP_INGRESS_KEY_NEXT에 넣고 재배포한다.
2. Worker의 DIP_INGRESS_KEY를 새 키로 바꾼다.
3. 정상 동작을 확인한 뒤 Railway의 DIP_INGRESS_KEY를 새 키로 바꾸고 DIP_INGRESS_KEY_NEXT를 지운다.

키가 유출됐다면 두 곳을 즉시 새 키로 바꾼다. 그동안 502가 나오지만 Agent는 데이터를 보관했다가 다시 보낸다. 터널 토큰은 Cloudflare에서 갱신한 뒤 TUNNEL_TOKEN을 바꾼다.

## 롤백

**잠시 멈추기.** Railway의 `dip-ingress`를 중지한다. Worker는 502를 돌려주고 Agent는 디스크 큐에 보관한다. 보관 시간은 최대 1시간이고 그보다 오래된 표본은 사라진다. 수신기와 DB는 그대로 둔다.

**이전 버전으로 되돌리기.** Railway에서 직전 배포를 다시 올린다. Worker는 `npx wrangler rollback --config wrangler.staging.jsonc`로 되돌린다. 비밀값과 VPC Service 설정이 함께 돌아오는지는 따로 확인한다.

**완전히 철거하기.** 순서가 중요하다.

1. Agent를 먼저 멈춘다. Worker 주소가 사라지면 404가 나오고, Agent는 404를 받은 표본을 버린다.
2. 합성 Agent 토큰을 폐기한다.
3. Worker, VPC Service, `dip-ingress`, 터널 순서로 삭제한다.
4. 서명 키와 터널 토큰을 보관소에서 지운다.

DB 스키마를 바꾸지 않으므로 데이터 롤백은 없다. Workers VPC를 오래 쓸 수 없을 때의 대안은 [ADR 0021](adr/0021-cloudflare-ingress.md#fallback)에 있다.

## 예상 월 비용

| 항목 | 예상 | 근거 |
|---|---|---|
| Workers Free, Tunnel, Workers VPC | $0 | VPC는 베타 기간 무료. 이후 요금은 미정 |
| `dip-ingress` 메모리 100~150MB | $1.0~1.5 | GB당 월 $10. 실제 연결 상태에서는 측정하지 못했다 |
| `dip-ingress` CPU 0.01~0.02 vCPU | $0.2~0.4 | vCPU당 월 $20. 가정값 |
| 전송량 | $0.1 미만 | 월 1~2GB 가정 |
| **추가 합계** | **$1.2~2.0** | |
| 기존 구성 추정 | $6.41~8.91 | [게이트웨이 가이드](M23_GATEWAY_KO.md) 기준 |
| **전체** | **$7.6~10.9** | 세금 제외 |

상한이 월 $10 목표를 넘을 수 있다. 짧은 시험으로 실제 메모리를 측정한 뒤 계속 운영할지 정한다. 직접 인그레스 게이트웨이는 함께 켜지 않는다. 자동 비용 상한은 설정되지 않는다.

Workers Free는 하루 요청 100,000건까지다. Agent 하나가 약 11,520건, 열어 둔 화면 하나가 약 5,760건을 쓴다. Agent 하나와 종일 열린 화면 15개가 한계다. 초과하면 UTC 자정까지 오류 1027이 나온다. 호스팅 Agent는 Worker의 표식이 없는 응답을 일시 장애로 보고 표본을 최대 1시간 보관한다. 상시 운영 비용은 [M23.4 비용 모델](M23_COST_MODEL.md)을 본다.

## 문제 해결

| 증상 | 먼저 볼 것 |
|---|---|
| 모든 요청이 502 | `dip-ingress` 실행 여부, 양쪽 키, PUBLIC_HOST와 DIP_PUBLIC_HOST 일치, service_id |
| 재시작 직후 5초 정도 503 | 정상. 이전 프로세스의 서명 재사용을 막는 시간 |
| `Tunnel did not connect` 후 종료 | 외부 UDP 7844, TUNNEL_TOKEN |
| 조회는 되고 전송만 502 | 수신기 상태, DIP_RECEIVER_CA_PEM |
| 401 | Agent 토큰 폐기 여부, DIP_DEMO_SHA256 |
| 429 | 출발지별 한도. 같은 공인 IP를 쓰는 사용자는 한도를 나눠 쓴다 |

## 남은 한계

- 실제 Workers VPC, 터널 전송, Railway의 UDP, 공급자 로그는 시험하지 않았다.
- Worker와 cloudflared는 Agent 토큰을 평문으로 볼 수 있다. Cloudflare 계정이 침해되면 토큰도 노출된다.
- Worker의 요청 한도는 지역별 근사치다. 정확한 한도는 게이트웨이가 적용한다.
- 화면 이력은 메모리에만 있어 재시작하면 사라진다.
