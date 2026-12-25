# M23.5 공개 전 인그레스 코드 검토

검토자는 Codex Cloud다. #33 병합 이후 #36 변경까지 포함한
[main 0456fe7](https://github.com/jiminRolandSong/DIP/tree/0456fe7a46f81499e535c75178ebfea6b3dfb4e7)
기준으로 [ADR 0021](adr/0021-cloudflare-ingress.md)의 공개 경계를 재검토했다.
[병합 CI](https://github.com/jiminRolandSong/DIP/actions/runs/51763640901) 성공도 확인했다.
이 세션은 #37의 Agent 설정 제한과 #38의 외부 검사 도구 작성에 참여했다.
그 두 변경의 독립 승인이나 GitHub의 사람 리뷰로 간주하지 않는다.

## 코드 판정

검토한 인그레스 경로에서 공개를 차단할 코드 결함을 발견하지 못했다.
실제 계정 설정과 네트워크는 검증 대상에서 제외했다.

- worker/src/index.ts에서 HTTPS와 호스트, 동적 경로와 메서드, 요청 크기를 제한한다.
  전달 헤더를 복사하지 않고 Cloudflare가 설정한 출발지로 개별 및 전체 제한을 적용한다.
  이 제한은 지점별 근삿값이다. 고정 VPC 대상으로만 보내고 리디렉션을 따라가지 않는다.
- dip/ingress.py에서 루프백만 수신하고 프록시 헤더 해석을 끈다.
  서명에 호스트, 메서드, 경로, 인증값, 출발지, 본문 해시와 시각 및 nonce가 포함된다.
  재시작 이전 요청과 중복 nonce를 거부한다. 본문 일치는 전달 전 검사한다.
- dip/gateway.py에서 합성 설치 토큰 지문과 요청 모델을 확인한 뒤 전용 TLS 수신기로 전달한다.
  수신기가 201을 반환한 이벤트만 화면에 반영한다. 공개 응답에는 상대 시각과 수치,
  상태 및 일정이 포함된다. 이 응답만으로 저장 성공이나 보존 정책 적용을 판정할 수 없다.

## 재실행 증거

저장소 루트에서 격리된 테스트 입력으로 실행했다.

```sh
python -m pytest -q lab/test_ingress.py tests/test_gateway.py tests/test_hosted.py lab/test_check_live.py lab/test_hosted_release.py workload
npm ci --prefix web && npm ci --prefix worker
npm test --prefix worker
```

Python 171개와 Worker 31개가 통과했다. 서명 호환성, 변조 및 재전송 거부,
키 교체, 토큰 폐기, 출발지 제한과 테스트 로그를 확인했다. Wrangler 빌드는 dry-run이다.

## 적용 범위

[배포 절차](M23_CLOUDFLARE_KO.md)의 실제 UDP 7844, VPC 루프백, 계정 권한,
플랫폼 로그, 비용 및 외부 동작 확인은 별도로 남는다. 합성 Agent 전용 정리 코드와
스케줄러는 이 커밋에 없으므로 검토하거나 승인하지 않았다. 운영 변경이나 데이터 삭제
권한을 부여하지 않는다. 인그레스 코드나 신뢰 경계가 달라지면 변경분을 재검토한다.
