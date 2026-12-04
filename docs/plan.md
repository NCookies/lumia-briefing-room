# 남은 작업

> **구현 예정·확인 필요만 둔다.** 끝난 것은 결론을 [spec/](spec/) 에 옮기고 여기서 지운다(경위는 커밋 메시지로). 확정 설계는 [SPEC.md](SPEC.md).
> 계획 문서는 이것 하나다. 큰 작업도 여기 한 절로 두고, 세션이 끊겨도 이어갈 수 있게 "남은 것"을 그 절 맨 위에 적는다. 마지막 정리 2026-10-04.

## 1. 우선순위

| 순위 | 작업 | 절 |
|---|---|---|
| P1 | 옛 화면 코드 제거(v0.2.x 피드백 확인 후) | §2-1 |
| P1 | 라벨링 재설계 — 편집 흔적 수집 | §4 첫 항목 |
| P1 | 릴리스 검증 자동화 — 실행기(R1) → 체크리스트 형식 전환(R5) → 가짜 환경·파이프라인 E2E·골든 셋(R2~R4) | §3 |
| P1 | 실측 대기 — 샌드박스, 다른 PC·해상도(기회가 올 때) | §5 |
| P2 | 과거 녹화 분석이 연습 모드 판을 만들던 것 | §2-3 |
| P2 | 정보 파일만 사라지고 영상이 남는 사고 — 원인 확정·휴지통 복구 | §2-8 |
| P2 | 저장 폴더 디스크가 꽉 찼을 때 — 앱 멈춤·찌꺼기 게임 폴더 | §2-10 |
| P2 | `clipUid` 서버 전송 | §2-5 |
| P2 | 서버 운영 보강(예약 IP·상태 백업·과금 알림) | §7 |
| P2 | 클립 공유 — 인프라 적용·디스코드 실측(사람) | §2-11 |
| P3 | 결과 화면 판독 남은 것(숫자 본보기·순위표·시간) | §2-4 |
| P3 | 검출 품질(라벨이 쌓이면) | §4 |
| P3 | 나머지 작은 기능·정리 | §2-6, §2-7 |

기준: ① 다른 작업을 막는가 ② 사용자에게 나가기 전에 필요한가 ③ 비용 대비 효과. 남은 미확인의 상당수는 친구 PC 등 다른 환경에서만 확인된다.

## 2. 기능

### 2-1. 옛 화면 코드 제거 (풀영상 전환의 마지막 단계)

풀영상 중심 전환([SPEC.md §1](SPEC.md))은 이것만 남았다.

- **옛 화면 제거**(v0.2.x 피드백 확인 후, **단독 커밋** — 되돌릴 수 있게): `ClipBrowser`·`GameSection`·`ClipCard`·`GamePlayer`·`ClipLibrary`·`LibraryFolderPicker`·`PlayerModal` 중 안 쓰게 된 것, `/api/games/reprocess`, 옛 클립 카드의 삭제 예정 배지·필터(키가 안 맞아 이미 비어 있다). [spec/ui.md](spec/ui.md) 의 "옛 화면은 코드로만 남아 있다" 문장도 같이 지운다.
  - **지우지 않는 것**: 이전 버전 데이터 이전 코드(library 이전·폴더 이름·옛 게임/영상 합치기) — 0.1.x 사용자 업그레이드에 필요하다.
  - `pipeline/reprocess.py` 의 `clear_saved_marks` 는 다른 곳이 쓰므로 옮긴 뒤 지운다.

### 2-3. 과거 녹화 분석이 연습 모드 판을 게임으로 만들 때 (2026-10-02 실측, 보류)

- **증상**: 설치판(0.2.0)의 과거 녹화 분석이 연습 모드 판을 게임으로 만들었다. 실시간 감시는 같은 판을 잘 건너뛰었다.
- **원인으로 본 것**: 실시간 감시는 `Player.log` 의 `"matchingMode":"Practice"`·`Invoked: Practice`(`pipeline/playerlog.py`)로 거르는데, 과거 녹화 분석은 선택 화면 `PRACTICE` 글자만 읽는다(`session_scan.py` 의 `span.practice`, `detect/select_screen.py`). 그 판은 화면 판독이 놓쳤고 로그에는 연습 표시가 분명히 있었다. 화면 판독이 왜 놓쳤는지는 녹화를 지워 확인하지 못했다.
- **할 일**: 과거 녹화 분석이 `Player.log`·`Player-prev.log` 의 연습 시간대와 겹치는 게임도 건너뛴다(`playerlog` 파서가 연습 구간을 따로 돌려주게). 로그가 없는 오래된 녹화는 지금처럼 화면 판독에만 기댄다.

### 2-4. 결과 화면 판독 — 남은 것

- **순위 숫자 본보기 추가**(낮음 — 본보기가 없는 숫자도 숫자만 자른 OCR 로 읽힌다): 지금 **1·3 만** 있다. 2·4~8 은 그 순위의 결과 화면 프레임이 생길 때 `tools/build_rank_templates.py` 에 `숫자=프레임.png` 를 더 줘서 다시 만든다(기존 숫자도 같이 넣어야 한다).
- **순위표 화면의 `N위` 보조 출처** — 순위표 탭이 녹화에 잡힌 프레임이 생기면 좌측 `N위` 를 읽어 본보기로 못 읽는 순위의 보조로 쓴다.
- **판독 시간**: 결과 판독이 게임당 12.5~17.6초(HEVC 1440p 소프트웨어 디코딩 ~7초 + OCR ~5초). 하드웨어 디코딩이 켜진 PC 에서 줄어드는지, 진행률 상수(결과 16%)를 다시 재야 하는지.
- **코발트 게임**은 소급 도구(`backfill_game_result.py`)가 건너뛴다. 필요하면 `find_result_in_video` 가 코발트 판독도 하게.

### 2-5. `clipUid` 서버 전송

로컬 부여는 끝났다([spec/pipeline.md §8](spec/pipeline.md)). **서버가 먼저 받아야** 한다 — 앱이 먼저 보내면 계약(`additionalProperties: false`) 위반으로 라벨이 버려진다.
1. 서버(`server/receiver`): 라벨 키를 `(installId, clipUid)` 로, `legacyClipId` 가 오면 `(installId, legacyClipId)` 행을 찾아 `clipUid` 로 승격(upsert).
2. 계약 `receiver.schema.json` 과 분류표(`clipUid` `excluded` → `sent`) 갱신.
3. 앱 전송 형식 변경(살아 있는 클립·보관소 항목 모두 `legacyClipId` = 옛 파일 ID 동봉), 이미 보낸 항목 기록(digest)을 `clipUid` 기준으로 재작성.
4. `tools/pull_labels.py` 가 새 키를 이해하게.

### 2-6. 작은 기능

- **게임 패치 대비 데이터만 받는 업데이트**: HUD 가 바뀌면 검출이 조용히 깨진다. 프로필·본보기만 빠르게 배포하는 경로(낮음). 판독 실패 통계(`readFailStats`)가 조기 경보다.
- **옛 클립 초상화 소급**, 게임 기록만 남은 행의 초상화(요약에 경로 저장).
- **영상 파일**: 원본을 지운 뒤 판독 캐시(`.states.jsonl.gz`)도 지울지, 클립을 다 지운 영상에 "원본이 없어 다시 뽑을 수 없다" 안내를 넣을지.
- **`pvpSignalValues`**: 검출기가 신호별 수치를 결과에 담게 하고 전송에 싣는다(가중치 튜닝 재료).
- **외장 드라이브를 뽑았을 때 — 남은 것**(안내와 자동 경로의 안전은 끝났다, [spec/pipeline.md §12](spec/pipeline.md)): ① 게임 기록만 앱 경로에 캐시해 드라이브 없이도 목록을 보일지(안내로 부족하다는 피드백이 오면). ② 클립 탭: 드라이브가 없으면 `GET /api/categories` 가 기본 폴더를 만들다 500(`WinError 3`)으로 오류 배너를 띄운다 — 안내로 바꿀 것. ③ 드라이브가 없는 동안 클립 탭에서 클립을 지우면 `delete_clip` 이 영상을 못 찾아 정보 파일만 지우고, 다시 꽂으면 영상이 앱 밖 영상(`x_<지문>`)으로 남는다(§2-8 의 "정보만 사라진" 모양과 같다) — 막을지(삭제 원칙 1 "보이면 지울 수 있다"와 맞춰) 정한다.

### 2-7. 정리

- 코발트 1920x1080 전용 하드코딩 ROI(`cobalt_tk/k/a_value`)·`COBALT_COUNTER_MIN_MARGIN` 을 카운터 자동 보정으로 대체하고 지운다.
- 미사용 설정 키([spec/config.md](spec/config.md) "미사용") — 쓸 기능이 없으면 스키마에서 지운다(저장된 설정 호환 확인).
- **코드·테스트 주석의 옛 plan 링크**(`plan.md §10-13`, `plan-ui.md §0`, `plan-fullvideo.md §3.9` 등 약 150곳)가 없어진 문서·절을 가리킨다. `docs/spec/<영역>.md` 로 바꾸거나 링크를 뺀다.

### 2-8. 정보 파일만 사라지고 영상이 남는 사고 (2026-10-05 실측)

**남은 것**: ① 원인 확정 ② 휴지통에 남은 정보 파일 되살리기(도구가 필요한지 사용자와 정한다) ③ 삭제가 영상을 못 찾았을 때의 동작. **주의**: 자동 정리는 이제 `자동 보관` 의 정보 없는 영상도 한도에 세고 오래된 것(파일 수정 시각)부터 지운다 — 되살릴 정보가 있는 영상이 먼저 지워지지 않게, 되살릴 거면 새 규칙을 확인하기 전에 한다.

- 실측: `library\steam`·`library\vod` 의 클립 정보(json)가 2026-10-04 이전 것은 전부 없는데 영상은 `자동 보관` 에 그대로 있다(정보 없는 영상 427개 = 스팀 139 + 영상 파일 288, 그중 태그가 붙은 것 294). 앱 밖 영상처럼 `x_<지문>` 으로 보인다.
- 휴지통(Windows)에서 확인한 것: `vod_3df9b3313b4e` 클립의 json 42 + 썸네일 42 가 2026-10-01 저녁 `library\vod` 에서 지워졌는데 **영상은 안 지워졌다**(클립 폴더에 42개 그대로). 같은 모양이 스팀 클립에도 있다. 즉 "정보 파일(+썸네일)만 지우고 영상은 남기는" 삭제가 있었다 — 되살릴 수 있는 정보가 휴지통에 있다(복구하면 제목·메모·라벨·게임 정보가 돌아온다).
- 의심: `delete_clip(video=...)` 는 영상을 못 찾으면 `ClipSummary.video` 의 대체 경로(정보 파일 옆, 없는 파일)로 지워서 json 만 사라진다(`pipeline/delete_helper.py::clip_files`). 영상 자리와 정보 자리를 나눈 직후(2026-09-30 21:17)·저장 폴더를 옮기기 전후에 영상을 못 찾는 순간이 있었을 수 있다. 어떤 요청이 언제 어떤 설정에서 그랬는지는 로그가 없어 확정 못 했다.
- 이미 막은 것: 게임 기록의 `savedClipId` 가 가리키는 클립이 정보만 잃어도 영상 이름(`<ID>.mp4`)으로 찾아 재생한다(`clip_files.find_unknown`, 2026-10-08 — 10월 2일자 게임 9개·클립 85개가 404 였다). 정보를 잃은 영상에 메모를 넣어도 재생되게 했고(지문 이음), 영상 파일 탭 색인은 게임 기록으로 되살린다(spec/vod.md). 스팀 클립의 정보 복원은 아직 없다.

### 2-9. 삭제 원칙 — 아직 표에 없는 칸 (2026-10-08)

원칙·표는 [spec/pipeline.md §9](spec/pipeline.md), `tests/test_delete_matrix.py`. **남은 것**: 자동 정리의 풀영상 삭제·`다시 분석`이 지우는 것도 표에 넣어 "앱을 다시 켜도 안 돌아오는지"를 확인한다(클립 탭 삭제·일괄 정리·남은 정보 삭제와 "지운 스팀 게임의 마지막 보관 클립"은 표에 넣었다).

### 2-10. 저장 폴더 디스크가 꽉 찼을 때 (2026-11-17 실측)

**남은 것**(`자동 보관` 이 한도 없이 쌓이던 것은 자동 정리의 용량 한도에, 0바이트 파일은 쓰기 실패 때 임시 파일을 지우게 해 끝났다 — [spec/pipeline.md §9·§12](spec/pipeline.md)): ① 앱이 프로세스만 살아 응답하지 않던 것의 **방아쇠 확정**(아래) ② `game.json` 없이 찌꺼기만 남은 게임 폴더를 원본이 남았으면 앱 안에서 다시 만들기(지금은 `process_match` CLI 로 손으로 — [DEVELOPMENT.md](DEVELOPMENT.md)).

- 실측: H:(301GB) 사용 100%. `clips\자동 보관` 이 170GB(클립 1142개)로 대부분이었다. `paths.minFreeGb 20` 도 막지 못했다.
- 그 상태에서 11/17 럼블 아웃 4판은 풀영상 없이 기록됐고 `result.jpg` 가 0바이트였다. 다음 판은 `game.json` 은 없이 `game.json.tmp`·이미지가 전부 0바이트라 목록에서 사라졌다. 앱은 `cut_clip` 의 ffmpeg 실패(로그 `CalledProcessError`) 뒤 서버 포트가 닫힌 채 떠 있었다.
- ① 조사(2026-12-04, 코드·주입 테스트로만 — 실제 로그는 보지 않았다): "프로세스는 살아 있고 포트만 닫힌" 모양을 그대로 만드는 경로를 하나 찾아 막았다 — 윈도우 asyncio 가 accept 의 `OSError` 한 번에 듣던 소켓을 닫는다([spec/pipeline.md §10](spec/pipeline.md) "열람 서버 되살리기", 이제 15초 안에 같은 포트로 다시 뜬다). 그 오류는 `asyncio` 로거로만 나가 당시 `app.log` 에 남을 수 없었으므로 **그날의 방아쇠였는지는 미확정**이다(디스크가 꽉 찬 것과 accept 실패가 어떻게 이어지는지도 모른다). 아닌 것으로 본 것: 감시 스레드 예외(처리 예외는 잡고, 기록 쓰기 실패도 이제 잡음 — 둘 다 서버와 무관), 서버 시작 실패(포트 결정·`build_app` 은 꽉 찬 H: 에 쓰지 않음), 로그·outbox 쓰기(앱 데이터 C: 이고 핸들러가 예외를 삼킴), uvicorn 스레드 종료(그러면 `threading.excepthook` 이 CRITICAL 을 남긴다 — 단 `SystemExit` 는 조용하다). **다시 일어나면** `app.log` 에서 `Accept failed on a socket`·`열람 서버가 연결을 받지 않는다 - 같은 포트로 다시 띄운다` 를 찾고, 없으면 다른 원인이다.
- 복구: 공간을 비운 뒤 원본이 남은 12판은 `다시 분석` 과 같은 함수로, 기록이 없는 판은 `Player.log` 경계로 `process_match` 를 돌려 되살렸다.

### 2-11. 클립 공유 — 짧은 링크로 디스코드에서 바로 재생 (설계 2026-12-04)

**남은 것**(서버·앱 백엔드는 구현 — [spec/deploy.md §9·§11](spec/deploy.md)): ① 앱 화면(재생 화면 `공유` 버튼·확인 창·진행률·링크 복사, 내가 공유한 링크) ② infra 저장소 `work/clip-share` 브랜치의 Terraform·compose·Caddy 를 사람이 적용 ③ 디스코드 실측(아래 "사람이 할 일") ④ 실측 결과로 `SHARE_VIDEO_KBPS`·`SHARE_MAX_BYTES` 조정 ⑤ 배포본 빌드에 `LUMIA_SHARE_ENABLED=1` 을 넣어 켜기.

**원칙 변경(소유자 결정)**: "영상은 밖으로 보내지 않는다" → "**사용자가 공유를 누르고 확인한 그 클립 하나만** 올린다. 그 밖의 영상·이미지는 어떤 경우에도 보내지 않는다". SPEC §2("사용자가 누른 동작에만")와 맞고, 진단 정보 보내기처럼 **누를 때마다 확인 창**이 동의다 → 동의 버전(`consent.version`)은 올리지 않는다(백그라운드로 보내는 항목이 늘지 않음). SPEC §3·README·privacy.md·spec/deploy.md 는 업로드를 처음 가능하게 하는 앱 커밋에서 같이 고친다.

**범위(1판)**: 클립 탭 재생 화면(`ClipViewer`)의 **스팀 녹화 클립**만(영상 파일 탭 클립 = 남의 방송, 앱 밖 영상 제외). 풀영상 화면 후보 패널은 다음에. 제목·메모·게임 정보·닉네임은 올리지 않는다(페이지 제목은 고정 문구).

**구조** — VM(1GB)은 영상 바이트를 만지지 않는다.

1. 앱이 원본(HEVC 1440p)을 **H.264 1080p·AAC·`faststart` MP4** 로 다시 인코딩(`pipeline/proxy.py` 의 인코더 선택을 비트레이트 지정으로 재사용, 기본 6Mbps — 90초 ≈ 70MB). 디스코드는 HEVC 를 못 튼다. 길이·크기 상한을 넘으면 확인 창에서 막는다.
2. `POST /v1/shares` → 서버가 할당·쿼터 확인 뒤 **쓰기 전용 PAR**(객체 하나, 30분 만료)를 영상·썸네일용으로 만들어 준다.
3. 앱이 PAR 주소로 **오브젝트 스토리지에 직접 PUT**(`Content-Type: video/mp4`, 단일 PUT — 50GiB 까지).
4. `POST /v1/shares/{id}/complete` → 서버가 객체 크기를 확인(넘으면 지우고 거부), 쓰기 PAR 삭제, **읽기 PAR**(그 객체 하나, 만료 = 공유 만료)을 만들어 공유를 활성화.
5. 보는 사람: `https://<도메인>/c/<id>` = receiver 가 그리는 작은 HTML(Open Graph `og:video`·`og:video:secure_url`·`og:video:type=video/mp4`·`og:video:width/height`·`og:image`, `twitter:card=player`, 본문 `<video>`). 영상·썸네일은 **읽기 PAR 로 오브젝트 스토리지에서 바로** 받는다.

**계약**(`contract/receiver.schema.json` 에 추가, 서버 먼저 배포 — §2-5 와 같은 순서·`additionalProperties: false`). 모두 `X-Api-Token`, 기존 IP 요청 제한 그대로.

| 요청 | 본문 → 응답 |
|---|---|
| `GET /v1/share/config` | → `ShareConfig {enabled, lifetimes:[30,90], maxBytes, maxDurationSec, videoKbps, maxHeight}`. 꺼져 있으면 `{enabled:false}` 만 |
| `POST /v1/shares` | `ShareCreate {installId, schemaVersion, mode, lifetimeDays, sizeBytes, durationSec, width, height, thumbnailBytes}` → `ShareTicket {shareId, uploadUrl, thumbnailUploadUrl, uploadExpiresAt}` |
| `POST /v1/shares/{shareId}/complete` | `{installId}` → `ShareInfo {shareId, pageUrl, lifetimeDays, sizeBytes, durationSec, createdAt, expiresAt}` |
| `GET /v1/installs/{installId}/shares` | → `{shares:[ShareInfo]}`(살아 있는 것만) |
| `DELETE /v1/installs/{installId}/shares/{shareId}` | → `{deleted}` — 객체·PAR 즉시 삭제, 페이지 410 |
| `DELETE /v1/installs/{installId}` | 기존 "보낸 데이터 삭제"가 공유도 모두 지운다 |
| `GET /v1/admin/shares`, `DELETE /v1/admin/shares/{shareId}` | 관리자 목록·**신고 대응 내리기**(페이지 410 "운영자가 내렸습니다") |
| `GET·HEAD /c/{shareId}` | 토큰 없음. 모르는 ID 404, 만료·삭제·내림 410 |

거절 코드: 공유 꺼짐 404, 상한 초과 413, 쿼터 409(`detail.code` = `active-count`·`active-bytes`·`daily`·`server-full`), 업로드 안 됨 409 `not-uploaded`. 공유 ID 는 10자 무작위(혼동 글자 뺀 영숫자). 서버 기록은 파일(`data/shares/<shareId>.json`) — 설치 ID·크기·길이·시각·객체 이름·PAR ID 만, **IP·제목·닉네임 없음**.

**객체 배치·수명**: 전용 버킷 `lumia-clips`(비공개, 별볼일과 같은 테넌시지만 버킷은 따로 — 수명 규칙·공개 설정이 버킷 단위). 이름 `d30/<shareId>.mp4`·`d30/<shareId>.jpg`, `d90/…`. 수명 규칙을 접두어별로(`d30/` 31일, `d90/` 91일 뒤 DELETE — 규칙은 일 단위·하루 한 번 최선 노력이라 하루 여유), 실패한 멀티파트도 정리. 정확한 만료는 서버가 지킨다: 페이지는 `expiresAt` 이 지나면 410, 읽기 PAR 도 같은 시각에 만료, 서버가 하루 한 번 만료 공유의 객체를 지우고 기록은 30일 뒤 지운다. 30분 안에 `complete` 가 안 온 공유는 객체·PAR 을 지운다.

**쿼터·남용**(서버 환경변수, 기본값): 클립 하나 `SHARE_MAX_BYTES` 200MB·`SHARE_MAX_DURATION_SEC` 180초, 설치당 활성 `SHARE_INSTALL_MAX_ACTIVE` 20개·`SHARE_INSTALL_MAX_BYTES` 1.5GB, 설치당 하루 생성 `SHARE_INSTALL_DAILY` 10회, 버킷 전체 `SHARE_TOTAL_MAX_BYTES` 15GB(무료 20GB 아래). 설치 ID 는 토큰처럼 추측하기 어려운 UUID 라 "내 공유 목록·삭제" 권한으로 쓴다(삭제 요청과 같은 규칙). 신고는 README 연락처 → 관리자 내리기. VPN 우회는 기존 한계와 같다.

**인증(서버 → OCI)**: **인스턴스 주체** — 디스크에 API 키를 두지 않는다. 동적 그룹(`ALL {instance.id = '<VM OCID>'}`) + 정책 `manage objects … where target.bucket.name='lumia-clips'` 와 PAR 생성용 `PAR_MANAGE`(버킷 권한, `manage buckets` 에만 있다) — 버킷 이름과 권한으로 좁힌다. 수명 규칙에는 `Allow service objectstorage-ap-chuncheon-1 to manage object-family …` 가 필요하다. 쓰기 PAR 을 만드는 주체는 PAR 이 주는 권한(`OBJECT_CREATE`·`OBJECT_OVERWRITE`)도 가져야 하고, 사용할 때마다 다시 검사된다. 서버는 `oci` 파이썬 SDK(`InstancePrincipalsSecurityTokenSigner`)를 쓴다 — 테스트는 저장소 인터페이스의 가짜로, 실제 OCI 호출 없음.

**앱 쪽 게이트**: 번들 `telemetry_endpoint.json` 의 `"share": true`(빌드 환경변수 `LUMIA_SHARE_ENABLED=1`) 또는 개발용 환경변수가 있을 때만 앱이 `GET /v1/share/config` 를 묻는다 — 그것도 **사용자가 스팀 클립 재생 화면을 열 때 한 번**(앱 실행당, 식별자 없이 토큰만). 서버가 `enabled:true` 를 줄 때만 `공유` 버튼이 보인다. 둘 중 하나라도 꺼져 있으면 지금과 네트워크 사용이 같다.

**비용 메모**: Always Free = 오브젝트 스토리지 20GB·API 요청 월 5만·아웃바운드 월 10TB. 15GB 상한이면 저장은 무료 안, 90초 클립(≈70MB)을 월 14만 번 봐야 10TB. **요청 수**(PAR 생성·HEAD·보는 사람의 GET)가 먼저 찰 수 있다 — 테넌시가 유료 전환돼 있으면 과금, 아니면 제한. 과금 알림은 §7.

**확인하지 못한 것(실측·문서 미확인)**: ① 디스코드가 임베드하는 최대 크기(문서 없음, 커뮤니티 글 50~100MB 설) ② PUT 때 준 `Content-Type` 이 PAR GET 에 그대로 돌아오는지(안 되면 PAR GET 의 `httpResponseContentType` 쿼리 덮어쓰기를 시험) ③ 아직 없는 이름에 대한 객체 PAR 로 새 객체를 PUT 할 수 있는지(문서 예시는 그렇게 읽힘) ④ PAR GET 의 Range 응답·CORS 머리 ⑤ 새 테넌시(아이덴티티 도메인)에서 `oci_identity_dynamic_group` 이 그대로 되는지, 아니면 `oci_identity_domains_dynamic_resource_group` 이 필요한지 ⑥ 1GB VM 에서 `oci` SDK 를 불러온 receiver 의 메모리 ⑦ PAR 로 받는 GET 이 무료 요청 5만 건에 세어지는지.

**근거 문서**(2026-12-04 확인):
- 수명 규칙(접두어·패턴 필터, 일 단위, 하루 한 번 최선 노력, 서비스 정책 필요): https://docs.oracle.com/en-us/iaas/Content/Object/Tasks/usinglifecyclepolicies.htm , Terraform https://registry.terraform.io/providers/oracle/oci/latest/docs/resources/objectstorage_object_lifecycle_policy
- PAR(접근 종류, 만료 필수·상한 없음, 삭제 = 즉시 취소, 단일 PUT 50GiB·멀티파트, URL 은 만들 때만 보임, 크기 제한 필드 없음): https://docs.oracle.com/en-us/iaas/Content/Object/Tasks/usingpreauthenticatedrequests.htm , https://docs.oracle.com/en-us/iaas/Content/Object/Concepts/objectstorageoverview.htm
- 권한(`PAR_MANAGE` 는 `manage buckets`, PAR 생성자는 PAR 권한도 필요, `target.bucket.name`): https://docs.oracle.com/en-us/iaas/Content/Identity/Reference/objectstoragepolicyreference.htm
- 인스턴스 주체·동적 그룹: https://docs.oracle.com/en-us/iaas/Content/Identity/Tasks/callingservicesfrominstances.htm
- Always Free 한도: https://docs.oracle.com/en-us/iaas/Content/FreeTier/resourceref.htm
- 파이썬 SDK(`create_preauthenticated_request`·`delete_preauthenticated_request`·`delete_object`·`head_object`): https://docs.oracle.com/en-us/iaas/tools/python/latest/api/object_storage/client/oci.object_storage.ObjectStorageClient.html
- 디스코드 링크 미리보기(`og:video` 는 영상 파일 직접 주소, mp4/webm/mov): https://docs.discord.com/developers/link-previews/overview

**사람이 할 일(순서대로)**

1. infra 저장소 `work/clip-share` 를 검토하고 `terraform.tfvars` 에 `tenancy_ocid` 를 넣는다(동적 그룹·서비스 정책은 루트 구획에 만든다, 버킷 이름은 기본 `lumia-clips`) → `terraform plan` 에서 **VM 이 바뀌지 않는지**(버킷·수명 규칙·동적 그룹·정책 4종만 추가) 확인 → `terraform apply`. 출력의 `share_namespace` 를 적어 둔다.
2. 서버 `/opt/infra/.env` 에 `SHARE_BUCKET=lumia-clips`, `SHARE_NAMESPACE=<출력값>`, `SHARE_REGION=ap-chuncheon-1`, `SHARE_PUBLIC_URL=https://lumia.ncookie.site` 를 넣고, 바뀐 `docker-compose.yml`·`Caddyfile`(`/c/*` 를 receiver 로)을 올린다 → `caddy validate` → `docker compose pull receiver && docker compose up -d`. `curl -H "X-Api-Token: …" https://lumia.ncookie.site/v1/share/config` 가 `enabled:true` 인지, `docker stats` 로 receiver 메모리를 적는다.
3. **디스코드 실측**: 개발 모드 앱을 `LUMIA_SHARE_ENABLED=1` 로 띄워 스팀 클립 하나를 공유한다(먼저 30~60초짜리). 링크를 디스코드 **데스크톱**과 **모바일**(iOS/Android 중 가진 것)에 붙여 바로 재생되는지 본다. 그다음 같은 클립을 길이·비트레이트를 바꿔(서버 `SHARE_VIDEO_KBPS` 를 올리거나 긴 클립) 약 25·50·75·100·150MB 로 올려 **임베드가 사라지는 크기**를 찾는다. 기록: 파일 크기, 길이, 비트레이트, 데스크톱/모바일 각각 재생·썸네일만·링크만, 첫 재생까지 걸린 시간, `curl -I <영상 주소>` 의 `Content-Type`·`Accept-Ranges`. 결과로 `SHARE_MAX_BYTES`·`SHARE_VIDEO_KBPS` 를 정하고 이 절과 spec 에 적는다.
4. 공유 삭제 → 링크가 410 이고 영상 주소도 404 인지, 31일 뒤 버킷에서 `d30/` 객체가 사라지는지(수명 규칙).
5. 문제가 없으면 GitHub 변수 `LUMIA_SHARE_ENABLED=1` 로 배포본을 빌드한다.

## 3. 릴리스 검증 자동화

> 실측 체크리스트가 릴리스마다 50개를 넘어 사람이 다 눌러 볼 수 없게 됐다(2026-10-01). **눌러 보면 아는 것은 기계가 누르게 하고, 사람은 기계가 원리상 못 보는 것만 본다.** 사람 항목의 기준(H1~H4 고정 + 조건부 C1~C4)은 이미 쓰고 있다([DEVELOPMENT.md §13](DEVELOPMENT.md)). 화면 E2E 기반과 시나리오는 있다([e2e-scenarios.md](e2e-scenarios.md)).

**남은 것 (순서대로)**: R1 → R5 → R2~R4. R1 이 끝나면 R5 의 규칙 전환을 바로 해서, 그 뒤 새로 생기는 확인 항목은 처음부터 테스트로 쓴다.

- **R1 — 검증 묶음 실행기 `tools/release_check.py`**: 한 명령으로 ① `pytest`(문서 검사 포함) ② `npm test`·`npm run lint` ③ `npm run build` 뒤 `git diff --exit-code frontend/dist`(dist 최신 확인) ④ 화면 E2E ⑤ 파이프라인 E2E(R3) ⑥ 골든 셋(R4 — 데이터 폴더가 없으면 "건너뜀"이고 `--no-golden` 을 명시해야 통과) ⑦ 마지막 태그 이후 바뀐 경로로 조건부 사람 항목 제안(`installer/`·`build.bat` → C2, `updater` → C3). 결과는 `build/release-report/` 에 `report.json`(커밋 해시·단계별 결과)·`index.html`(결과 + 스크린샷 모음). `--only e2e` 처럼 골라 돌리기. 같이 할 것: 시드 `edge`(스팀 녹화 오류 게임, 풀영상만 지운 게임, 편집 저장 대기 후보, 앱 밖 OBS mp4), 시드를 앱의 저장 함수로 만들기(지금은 `game.json` 을 직접 쓴다).
- **R5 — 체크리스트 형식·규칙 전환**: "다음 릴리스" 절을 `새로 구현된 기능 / 고친 버그`(패치노트 재료) · `자동 검증`(체크박스 없이 이번에 추가한 시나리오·골든 이름) · `사람 확인`(H1~H4 + 해당 C + 이번 릴리스 고유 항목, 왜 자동화가 안 되는지 한 마디)으로. CLAUDE.md "릴리스 체크리스트 관리"와 DEVELOPMENT §13 선행 조건(`report.json` 이 HEAD 로 전부 통과 + 사람 확인 미체크 0개)을 고치고, `tools/check_docs.py` 가 "자동 검증"에 적힌 이름이 실제로 있는지 검사하게.
- **R2 — 테스트 전용 가짜 환경**: `LUMIA_E2E_FAKES=<json>` 일 때만 `cli.serve` 가 읽는다(배포본 `sys.frozen` 에서는 무시, 테스트로 고정). 경로별 여유 공간, 경로 → 물리 디스크 번호, 스팀 녹화 중 여부, 폴더 선택 창 응답, 실패 주입(클립 추출 실패·ffmpeg stderr), 트레이 알림 기록. 기존 함수 주입·monkeypatch 지점을 쓰고 가짜를 위한 제품 코드 경로를 새로 만들지 않는다. 이걸로 감시 실패 배너·디스크 부족(노란 배너·트레이 알림 한 번·풀영상만 건너뜀)·같은 물리 디스크 경고·저장 폴더 옮기기 화면을 시나리오로 쓴다.
- **R3 — 파이프라인 E2E**: 합성 스팀 세션(`tests/conftest.py` `build_synthetic_session`)에 가짜 검출기(정해진 경계·후보·사망·결과)를 끼워 감시/과거 녹화 분석/다시 분석/풀영상 만들기를 실제 ffmpeg 로 끝까지. `pytest -m e2e`. 확인: `full.mp4` 길이, `game.json`, `clip.saveMode`, 디스크 부족 대체 동작, 다시 분석 때 보관 클립·고정·직접 추가 구간 유지, 실패 시 이전 풀영상 유지, 원본 삭제 조건, `.staging` 이 비는지, 진행률 단조 증가. 검출 정확도는 보지 않는다.
- **R4 — 실녹화 골든 셋(개발 PC 전용)**: 미디어는 `LUMIA_GOLDEN_DIR` 에, 기대값만 `tests/golden/*.json` 으로 커밋, `pytest -m golden`(폴더가 없으면 skip). 표본: 2560x1440 일반·랭크, 연습 모드, 흰 머리 팀원, 코발트.mp4(1080p), 방송 오버레이 1080p 영상 파일, 녹화 오류로 끊긴 세션. 비교: 게임 시작·끝(±10초), 연습/닷지 제외, 일반/랭크, 순위, 초상화 수, 코발트 게임별 클립 수, 사망 시각(±3초). `--update-expected` 로 갱신하고 diff 를 보고 커밋. `tools/eval_detect.py` 와 합칠지는 이때 정한다.
- **업그레이드 도우미(H2 보조)**: 실행기가 백업 사본에 새 버전 이전을 돌려 이전 전·후 게임 수·클립 수·제목/메모 붙은 클립 수·용량을 표로 내고 차이를 빨갛게.

**확인 필요(사용자)**: 골든 셋 위치·용량(예: `H:\lumia_golden`)과 넣을 녹화, 태그 단계에서 `release_tools check-tag` 가 `report.json` 을 확인해 막을지, 화면 E2E 를 GitHub Actions 윈도우 러너에서도 돌릴지, H2 를 매 릴리스 볼지 저장 구조를 건드린 릴리스만 볼지.

## 4. 검출 품질 — 라벨·표본이 있어야 진행

- **라벨링 재설계(다음 버전, 2026-10-02 결정)**: 사용자에게 교전/그 외를 직접 고르게 하지 않는다 — 규칙 검출기라 라벨 수가 늘어도 임계값 몇 개만 바뀌고, 이진 라벨은 놓친 교전·경계를 알려 주지 못한다. 대신 ① 사용자 편집 흔적(직접 추가한 구간 = 놓친 교전, 고친 범위 = 경계, 후보 삭제 = 약한 "필요 없음")을 동의받고 수집(전송 계약·동의 버전 변경, 서버 먼저) ② 개발자가 직접 만든 정답 몇 판(골든 셋과 같이 관리)으로 값을 맞추고 흔적의 잡음 비율을 잰다. 풀영상 화면 후보 라벨 UI 는 만들지 않는다.
- **정식 라벨셋으로 파라미터 확정**(사람 작업): 교전 구간 라벨 5판 이상 → `tools/eval_detect.py` 로 `GAP_FILL`·`MIN_COMBAT`·카운터 `min_score/min_margin/nms_radius`·사망 임계를 정한다. 지금 값은 research 수치에서 역산한 출발점.
- **영상 파일 라벨** → `eval_pvp.py --source vod` 로 스팀 표본과 비교.
- `filter.minPvpScore` 를 올릴 시점 판단(라벨로 검증된 뒤).
- **결과 화면**: 탈출·일반 게임 화면 실측(샘플 없음, `matchType=unknown` 으로 버팀). 탈출 화면에 `N/M` 이 없으면 결과 화면으로 인식 못 한다.
- **코발트**: 2560x1440 **패배** 본보기, 2560x1440 두 자리 TK 간헐 `None`(`matchTeamKills`·끝 연장에 영향), 팀원 카드 숫자 OCR 오독.
- **1080p**: 네이티브 본보기(일차 20% 미판독), 지역명(본보기 불일치 의심).
- **새 신호 후보**(채택 절차: ROI 실측 → 라벨 대조 AUC → 채택/가중치 0):
  - 활성 효과 아이콘 개수 — 단순 밑줄 규칙 실패. "그 외" 라벨을 이동/전투로 나눠 분포를 봐야 한다.
  - 전멸 배너 — ROI 미측정, 내 팀 전과일 때만 뜨는지 미확인. 쓴다면 `배너 ∧ 내가 교전 중`.
  - 내 HP 급락, 팀원 HP 동시 급락.
  - 네임플레이트 — 색이 아니라 모양(눈금·레벨 상자)으로. 채택하면 **색약 설정 스크린샷 인식 옵션**도(설정 화면 미리보기 12행 → 역할별 대표 RGB → 사용자 확인 후 프로필 오버라이드).
  - 캐릭터별 발동 특성(자주 쓰는 캐릭터 한둘만).
  - 팀원 링 판정을 색 대신 모양으로(빨간 머리 캐릭터 대응).
  - R 쿨타임 값으로 궁 가중치 세분화(숫자 직접 판독은 실패 — 다른 접근 필요).
- 표본 재검증: `is_locked`(캐릭터 2명), `teammateDeathSplit`(표본 6개), 지역명 희소 이름(숲·창고 등), 일차 9 이상.

## 5. 실측 대기 — 다른 PC·환경이 필요

- **Windows 샌드박스**([DEVELOPMENT.md §15](DEVELOPMENT.md)): 깨끗한 윈도우에 `h264_mf` 가 있는지, HEVC 없는 환경의 프록시 자동 전환, `canPlayType` 은 "probably" 인데 검게 나오는 경로(`videoWidth === 0`).
- **친구 배포 2차**: 다른 해상도·16:9 아닌 비율(16:10·21:9), 탈출·일반 결과 화면, 게임 중 분석 부하(체감 프레임·분석 지연), Defender·백신, 전송·진단 보내기가 실제로 도는지·동의 재질문 화면. 피드백을 어디에 모을지(표·이슈)도 정한다.
- **과거 녹화 분석**: 로그에 없는 녹화 복구, 4시간(약 40GB) 버퍼 소요 시간·메모리, 다른 해상도 게임 분할 정확도, 게임 중 실행 부하, **앞부분이 잘린 경기를 부분 클립으로라도 만들지**(지금은 건너뜀 — 사용자 의견 필요), 진행률 상수(검출 45%·결과 16%) 재보정.
- **풀영상**: 25분 경기 `-c copy` 컷 시간과 게임 중 디스크 쓰기 부하, 링버퍼 여유가 적을 때 풀영상 컷과 클립 컷의 순서, 풀영상 폴더가 다른 드라이브일 때 복사 시간, 프록시(H.264) 폴백에서 풀영상 전체 변환 비용.
- **업데이트**: 포트가 바뀐 경우 탭 자동 새로고침, 앱이 받은 설치기에 SmartScreen 이 뜨는지.
- **영상 파일**: 다른 스트리머 방송, 방송 한 편의 경기 경계를 손으로 표시해 자동 분할과 비교, `.mkv` `.ts` `.webm` `.mov` 실제 분석(되면 도움말의 "확인된 형식"으로), 스팀 감시와 동시 실행 시 스팀 처리가 밀리지 않는지, 게임 풀영상 끝(결과 화면 첫 판독 + 15초)이 랭크 점수 화면이 긴 영상에서 잘리는지.

## 6. 확인 필요 — 추측으로 메우지 않은 것

- 멀티킬 때 카운터가 `+2` 한 번인지 `+1` 두 번인지.
- 팀원이 살아 있을 때 내 사망 → 관전 화면의 **영상** 표본, 부활 순간 HUD 복귀 형태(사망 구간 끝 판정은 잠정), 리스폰 중 팀원 체력바 색, 체력이 낮은 주황+초록 혼합 바.
- 회색 화면이 팀 전멸에서만 뜨는가, 1일차 전멸(BREAK) 회색 화면 + 카운트다운.
- 평상시 배지 색(파랑/노랑/초록) 규칙, 낮/밤 판독의 배경 간섭 마진.
- 하드웨어·소프트웨어 디코딩의 픽셀 동일성.
- 다른 해상도에서 UI 가 비례 스케일되는가.
- 일본어·한자 닉네임 OCR.
- **게임 경계**: 닷지 표본 — "닷지 = 캐릭터 선택 뒤 `[LOADING][GAME]` 없이 `StartMatching` 이 다시 찍힘"이라는 가정으로 구현했다. 닷지 때 `Player.log` 에 어떤 줄이 남는지, 화면이 선택 화면에서 바로 로비로 가는지. 사용자 설정 게임의 로그 모양, 코발트의 선택 화면 흐름, 다시보기에서 선택 화면이 방송 전환으로 가려지는 경우.
- 일자 타임라인: 페이즈 길이가 일차별로 고정인가, 경과 시간 기준(`matchStartUtc` vs HUD 첫 판독), 1~3일차를 못 읽어 클립이 뒤로 밀린다는 제보(원인 미확인).
- 태그 필터·정렬이 "작동하지 않는다"는 제보(영상 파일 탭) — 재현 못 함. 가설: 태그가 OR 라 여러 개 켜면 늘어난다 / 정렬은 게임 순서에만 적용. 재현 후 버그인지 안내 부족인지 정한다.
- 경기 종료 직후 `session.mpd` 상태와 `.tmp` 확정 타이밍(`watch.delaySec` 로 완화 중).
- `20260920_131701_01`(구간 전체가 `브리핑 룸`)을 사용자가 교전으로 라벨했다 — 맞다면 대기방 제외를 "구간 전체가 대기방일 때만"으로 좁힌다.
- clipUid 백필 소요 시간(클립 수백 개), 라벨 보관소 사본과 Windows 휴지통에서 복원한 클립이 같은 `clipUid` 로 두 번 다뤄지지 않는지.
- 자동 정리 재계산 비용(클립 수천 개), `notify_clips_changed()` 를 안 거치는 클립 쓰기·삭제 경로가 없는지.
- 분할 조각이 많을 때 `-c copy` 프리롤로 총 용량이 원본보다 커지는 정도.
- **초상화 루트 선택 판정**(진행 막대 둘째 칸, [spec/game.md](spec/game.md))의 1920x1080·방송 다시보기 실측(막대가 오버레이·재인코딩·위쪽 잘림에 남는지 - 못 읽으면 캐릭터 선택 마지막 프레임으로 대신한다), 코발트 선택 화면에 같은 막대가 있는지(코발트는 초상화를 저장하지 않는다), 루트 선택의 `캐릭터 교체` 가 실제로 무엇을 바꾸는지(22판 중 쓴 판 없음).
- 공간 부족 경고 기준(여유 공간 < 예상 게임 용량 × 5)이 실사용에서 맞는지.
- **럼블 아웃**(2026-11 이벤트 대전, [spec/detection.md](spec/detection.md) 결과 화면): 교전 후보를 배틀로얄 규칙으로 뽑는데, 상시 부활·라운드 사이 브리핑 룸 대기가 있어 후보가 맞게 잡히는지(판당 5~9개, 라벨 없음). 결과 화면 없이 끝난 판은 `일반` 으로 남는다 — `Player.log` 의 `SetMatchingMode Invoked: RumbleOut` 을 스팀 경로의 보조 신호로 쓸지. 다시보기(1080p) 칩 판독은 표본 없음.

- **삭제 직후 목록 반영**: 사용자 보고("게임 전체 삭제를 눌러도 새로고침해야 사라진다")를 테스트 환경(스팀·영상 파일 탭, 행 `⋯`·풀영상 화면 `⋯`·다시 묻지 않기 켬)에서 재현하지 못했다. 어느 탭의 어느 버튼이었는지, 무엇이 남았는지(행·게임 수·용량 막대·`삭제 예정` 배지 — 배지는 10초 폴링)를 받아야 한다.

## 7. 서버·운영

- **공인 IP 를 예약 IP 로**(infra 저장소에 아직 없음 — VM 재생성 시 도메인이 끊긴다), Terraform 상태 파일 백업.
- 과금·트래픽 알림, 디스크 용량 감시(메모리 1GB 에 컨테이너 3개 — OOM 가능).
- 운영 최소 절차(재부팅·docker 재기동·인증서 갱신 실패·디스크 가득)를 infra README 에.
- 서버 코드 이관 뒷정리: GitHub 패키지 `receiver` 의 Actions access 에 이 저장소 추가, push 로 이미지 갱신 확인.
- 개인정보 약속 관측: 90일 자동 삭제의 실제 동작, 인터넷 스캐너 TLS 오류 기록에 IP 가 남는지.
- **파일 → DB**: 착수 기준 ① 라벨 파일이 수천 개를 넘어 조건 조회가 불편 ② 로그 검색·집계 요구. 그 전엔 `pull_labels.py` 로 내려받아 분석한다.
- Defender 오탐 대응: 릴리스마다 Microsoft 오탐 신고, SignPath Foundation(오픈소스 무료 서명) 신청, PyInstaller UPX·부트로더 점검. 코드 서명 인증서는 이용자가 늘면.
- 요청 제한은 IP 기준이라 VPN 으로 우회 가능(알려진 한계).

## 8. 보류 — 만들지 않기로 했거나 조건이 올 때

- **dak.gg 전적 조회로 캐릭터 채우기** — 닉네임 외부 전송(동의·개인정보 안내 추가 필요, "닉네임은 보내지 않는다" 약속과 충돌), HTML 구조 변경에 약함, 약관·반영 지연·닉네임 중복 미확인. 수동 보정으로 충분하면 안 한다.
- **님블 Open API(`open-api.bser.io`)** — 쓸지 정하지 않았다. 명세는 개발 PC 에만 둔다(`docs/eternal-return-openapi.json`, 키 발급자만 볼 수 있는 자료라 git 제외).
- 하이라이트 자동 선별(원래의 팟지 목표), 한글 킬피드 판독, 사망 시점 정밀 검출.
- 설치·사용자 수 신호 — 새 동의 항목을 만들지 않기로 결정(2026-09-27). 부족하다고 느낄 때 다시.
