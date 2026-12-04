# 배포·업데이트·데이터 전송·수신 서버

> 목표: 파이썬·node·ffmpeg 가 없는 PC 에서 설치 파일 하나로 동작, 공개 배포는 GitHub Releases(`NCookies/lumia-briefing-room`, 공개 저장소). 빌드·릴리스 절차는 [DEVELOPMENT.md](../DEVELOPMENT.md), 릴리스 전 실측은 [release-checklist.md](../release-checklist.md), 개인정보 안내는 [privacy.md](../privacy.md).

## 1. 원칙

- **핵심 기능(검출·클립·열람)은 네트워크 없이 동작한다.** 네트워크는 **사용자가 동의한 부가 기능**(업데이트 확인, 라벨·오류 로그 전송)과 **사용자가 직접 누른 동작**(수동 업데이트 확인·설치, 진단 정보 보내기, 클립 공유)에만 쓰고, 꺼져 있거나 실패해도 핵심 기능은 영향이 없다.
- **영상·썸네일·결과표 이미지·화면 조각·닉네임·팀원 정보·경로 원문은 보내지 않는다.** 예외는 사용자가 누르고 확인한 클립 공유 하나(§11) — 그 클립의 다시 인코딩한 영상과 한 장면만 오브젝트 스토리지로 간다.
- 안티치트 안전: 게임 프로세스(메모리·입력·패킷)를 건드리지 않고 스팀이 저장한 파일과 `Player.log` 만 읽는다.

## 2. 패키징

### 리소스·버전·경로

- 리소스(프로필 JSON, `data/templates/*/*.npz`, 프론트 `dist`, ffmpeg, OCR 모델)는 `paths.resource_dir()` 한 곳에서 찾는다(개발 = 저장소 루트, 빌드본 = `sys._MEIPASS`). 본보기 누락은 경고.
- 버전은 `lumia_briefing_room.__version__` 한 곳(pyproject 동적 버전, 설치기, `GET /api/app-info`, 태그).
- 설정·로그·상태는 `%LOCALAPPDATA%\LumiaBriefingRoom\`(설정 파일은 `%APPDATA%\LumiaBriefingRoom\config.json`), 클립은 `%USERPROFILE%\Videos\LumiaBriefingRoom\`. 설치 폴더에 쓰지 않는다.

### ffmpeg (필수 번들)

- 탐색: `LUMIA_FFMPEG` → 번들 `vendor/ffmpeg` → `PATH`. ffprobe 도 같이.
- **LGPL 빌드만 번들**(BtbN `lgpl` shared, 149MB). 인코딩은 H.264 프록시뿐이라 LGPL 인코더 `h264_mf`(소프트웨어 MFT, 1080p 8Mbps 비트레이트 모드)를 쓰고, 없으면 `libx264`(개발 PC 의 GPL 빌드)로 넘어간다. 하드웨어 인코더(`amf`/`nvenc`/`qsv`)는 기기 의존이라 채택 안 함.
- 모든 subprocess 는 `procs.py`: `CREATE_NO_WINDOW`, BELOW_NORMAL, 작업 개체(앱 종료 시 자식 종료).

### 프록시 (`pipeline/proxy.py`)

- HEVC 를 못 트는 PC 에서 클립별로 **처음 재생하려 할 때** 만든다(1080p, 키프레임 1초). 위치는 영상 드라이브의 캐시 폴더(`resolve_paths().proxy_cache` — 옛 경로 모드는 `<스팀 클립 폴더>/.proxy`, 새 구조는 `<저장 폴더>/.cache/proxy`), VOD 클립도 같은 폴더. 자르기 뒤엔 mtime 으로 무효 판정, 고아 프록시는 삭제·자동 정리 때 쓸어 낸다. 90초 클립 ≈ 30초.

### PyInstaller `--onedir` + Inno Setup

- `--onefile` 은 느리고 오탐이 심해 `--onedir`. `--noconsole`: 파일 로그만 쓰고 `sys.excepthook`·`threading.excepthook` 으로 예외를 파일에 남긴다. 시작 실패는 메시지 상자.
- 번들에는 `templates/*/*.npz` 와 프로필만 넣는다. `verify_bundle` 이 `_samples`·`*_labels.jsonl` 이 들어가면 실패시킨다. rapidocr 는 실제로 여는 모델 4개만(안 쓰는 `PP-OCRv6_rec_small`·opencv videoio DLL 제외) → 약 400MB.
- pystray(LGPL v3)는 `tools/pyi_hooks/hook-pystray.py` 로 `_internal/pystray/*.py` 로 풀어 교체 가능하게 한다.
- `--selftest`: 번들 리소스·OCR·ffmpeg·프록시 인코더·전용 창(pywebview `edgechromium` 백엔드·pythonnet·WebView2 interop DLL을 실제로 불러 보고 런타임 버전을 적는다, 런타임이 없는 PC 는 브라우저로 열리므로 실패가 아님) 등 점검.
- 설치기(`installer/lumia.iss`): 사용자 영역(`%LOCALAPPDATA%\Programs\LumiaBriefingRoom`, 관리자 권한 없음), 설치 직후 `--open-ui` 로 앱을 띄우고 마침 화면에 안내, 트레이 알림. 제거 시 자동 시작 값 삭제·실행 중 앱 종료·설정 삭제 여부 질문(무인 제거는 묻지 않음)·**클립 폴더는 남김**. `THIRD_PARTY_NOTICES` 동봉. 조용한 설치일 때 진행 창을 최상위로 올린다(`ShowProgressOnTop`). `/RELAUNCH=1` 이면 설치 뒤 앱을 `--start-server` 로 다시 띄운다.
- 코드 서명 없음 → SmartScreen 경고(안내로 대응). Windows Defender 가 `Wacatac.C!ml`(머신러닝 추정)로 격리한 사례가 있어 README 에 허용 방법을 적었다.

### 함정 (빌드본에서만 드러나는 것)

- `--noconsole` 이면 `sys.stdout` 이 `None` → uvicorn 기본 로깅이 `isatty()` 에서 죽는다 → `uvicorn.Config(log_config=None)`. 트레이는 멀쩡하고 UI 만 안 열려 찾기 어렵다.
- 콘솔 없는 동작 재현은 `pythonw` 로 부족하고 `DETACHED_PROCESS` 가 필요하다.
- PyInstaller 가 `--add-data` 안의 `.dll` 을 바이너리로 한 벌 더 복사한다 → ffmpeg 는 빌드 뒤 직접 복사.
- `vendor/ffmpeg`(LGPL)가 있으면 테스트 픽스처(`libx264` 필요)가 깨진다 → `tests/conftest.py` 가 테스트에서만 PATH 의 전체 빌드를 지정.
- Inno Setup 을 winget 으로 넣으면 사용자 영역에 깔린다. 무인 제거의 `MsgBox` 는 멈춘다(`UninstallSilent` 확인).
- `dist` 안에 셸이 들어가 있으면 지울 수 없다. 앱이 실행 중이면 뮤텍스 때문에 빌드본을 못 띄운다.
- 셸 heredoc 로 백슬래시가 든 파일(`.iss`·`.wsb`·파이썬)을 쓰면 백슬래시가 줄어든다 — Write 도구로 쓰고 확인한다.
- pytest 는 모듈 이름 `setup`·변수 `setup_module` 을 nose 훅으로 취급한다(그래서 첫 실행 API 는 `api/onboarding.py`).

## 3. 첫 실행 화면과 동의

- `consent.version` 이 현재 버전(3)보다 낮으면 앱이 UI 를 자동으로 열어 첫 실행 화면을 띄운다. **설치기에서는 묻지 않는다**(한 곳에서만).
- 구성(2026-12-04 간소화, 상세 [ui.md](ui.md) 첫 실행 화면): 스팀 녹화 폴더 한 줄(못 찾았을 때만 안내·고르기를 펼침) → 저장 위치 한 줄 → 저장 공간 한 줄(자동 정리 한도, 바로 바꿀 수 있음) → 해상도는 조정·비율 다름일 때만 한 줄(진행은 막지 않음) → "과거 녹화도 분석하기" 체크 한 줄(녹화 폴더와 ffmpeg 가 있을 때만, 기본 선택) → 접힌 선택 기능 세 개. `시작하기` 를 막는 체크는 없다.
- 선택 기능 **업데이트 확인·라벨 전송·오류 로그 전송은 모두 기본 꺼짐**(사용자가 직접 켠다). 창을 그냥 닫으면 꺼진 채 두고 다음 실행에 다시 묻는다. 보내는 항목이 늘면 버전을 올려 **새 항목만** 다시 묻는다(1=setup, 2=update, 3=labels·logs).
- 화면 문구는 "모두 꺼진 채로 시작하고 켠 것만 동작한다, 켠 항목에 해당하는 데이터만 보낸다". 업데이트 확인(§4)·라벨·오류 로그 전송(§5)이 모두 구현돼 있다.
- 옵션 "정보·진단" 의 "선택 기능" 에서 언제든 바꾼다.
- **클립 공유는 동의 항목이 아니다**(2026-12-04): 백그라운드로 보내는 것이 늘지 않고, 진단 정보 보내기처럼 누를 때마다 무엇이 올라가는지 보여 주는 확인 창이 동의다. 그래서 동의 버전은 3 그대로다.

## 4. 자동 업데이트 (`updater.py`, `api/update_routes.py`)

- 확인: `GET https://api.github.com/repos/NCookies/lumia-briefing-room/releases/latest`(초안·사전 릴리스 제외), 태그 `vX.Y.Z` 숫자 비교. 설치기(`*-setup.exe`)와 같은 이름의 `.sha256` 이 없거나 주소가 이 저장소 릴리스가 아니면 제공하지 않는다.
- 자동: `update.check` 가 켜져 있을 때만 시작 후·하루 1회(`update_state.json` 에 마지막 확인, 실패 시 1시간 뒤). 꺼져 있으면 네트워크 0회(30초마다 설정만 읽어 켜면 곧 동작). 새 버전은 버전당 한 번 트레이 알림.
- 수동: 옵션 "업데이트 확인"(`POST /api/update/check`) → "업데이트". `update.check` 와 무관. 화면 위 배너와 제목 옆 "⬆ 새 버전" 은 어느 경로로든 새 버전을 알면 뜬다. 상태는 `UpdateProvider` 가 화면 전체에서 공유.
- 설치(`POST /api/update/install`): `%LOCALAPPDATA%\LumiaBriefingRoom\updates\` 에 `.part` 로 받으며 SHA-256 계산 → **`.sha256` 과 다르면 지우고 실행하지 않는다**(서명 없는 배포의 유일한 무결성 확인) → 앱을 **먼저 종료한 뒤** `/SILENT /SUPPRESSMSGBOXES /NORESTART /RELAUNCH=1` 로 설치기 실행(`cli/app.py::DeferredInstaller`). 개발 모드(비 exe)는 실행하지 않는다.
  - 설치기는 실행 중인 앱(`AppMutex`)을 보면 조용한 모드에서 바로 중단한다 — 앱이 살아 있을 때 띄우면 **겉으로 성공처럼 보이고 실제로는 설치되지 않는다**(0.1.4 실사고. 0.1.4 앱은 버튼으로 못 올라가 0.1.5 를 직접 설치해야 했다).
  - 앱의 작업 개체가 설치기까지 죽이지 않게 `BREAKAWAY_OK` + `CREATE_BREAKAWAY_FROM_JOB`.
  - 설치기가 앱을 `--start-server` 로 다시 띄워 열려 있던 브라우저 탭이 자동 새로고침된다. 8초 안에 탭 요청이 없으면 화면(전용 창)을 직접 연다 — 전용 창은 앱 종료 때 같이 닫히므로(설치기가 파일을 바꾸기 전) 창으로 쓰던 사용자는 8초 뒤 창이 다시 뜬다. `pendingUpdate` 를 남겨 새 버전이 뜨면 "업데이트가 완료되었습니다 vA → vB" 창을 한 번(`POST /api/update/ack`).
- 로컬 시험: `tools/fake_release_server.py` + `LUMIA_UPDATE_API_URL`·`LUMIA_UPDATE_DOWNLOAD_PREFIX`(둘 다 루프백일 때만 적용) — [DEVELOPMENT.md](../DEVELOPMENT.md).

## 5. 라벨·오류 로그 전송 (`telemetry/`)

| 파일 | 역할 |
|---|---|
| `payload.py` | 메타데이터 → 계약 `Label`(변환·길이 정리·키 해시·표시용 ID) |
| `collect.py` | 스팀·VOD 클립과 `.labels/` 보관소에서 라벨 수집 |
| `outbox.py`·`scrub.py` | ERROR 이상 로그를 구조화 핸들러로 outbox(`outbox\errors.jsonl`, 20MB)에, 개인정보 제거·오류 지문 |
| `environment.py`·`runtime_stats.py` | 환경 정보, 판독 실패 통계, 프록시 인코더·시간, 분석 시간 비율, hwaccel, HEVC 재생 여부, 브라우저·코덱 판정·WebGL 렌더러, 전체 GPU·드라이버 버전, 설치된 HEVC 확장 |
| `client.py`·`sender.py` | 전송·재시도 분류, 하루 1회·백오프·동의/모드 게이트·미리보기·삭제 요청 |
| `endpoint.py`·`state.py` | 서버 주소·토큰(설정 → 환경변수 → 번들), 진행 상태 |

- 종류별 하루 1회 묶음(각 200개). 실패하면 15분부터 2배씩 최대 6시간 백오프(Retry-After 가 길면 따름). **413·422 는 재시도해도 같아 그 묶음을 버리고**, 401·5xx·타임아웃은 미룬다. 앱은 절대 멈추지 않는다. 동의가 꺼져 있으면 네트워크 0회.
- **서버가 토큰을 거부(401)하면 알린다**: 정기 전송·진단 보내기·삭제 요청 어느 것이든 401 을 받으면 `telemetry_state.json` 의 `authRejectedAt` 에 시각을 적고 "서버 연결 정보가 바뀌었습니다. 업데이트해 주세요" 알림(`telemetry_auth_rejected`, 트레이 + 노란 배너)을 **상태가 바뀔 때 한 번만** 올린다 — 401 은 토큰·주소가 바뀐 빌드라 업데이트 전까지 계속 거부되는데, 백오프로 조용히 미루기만 해서 사용자는 안 보내지는 줄 몰랐다. 다시 401 이어도 알리지 않고, 다음 전송이 성공(2xx)하면 상태와 배너를 지운다. 403·5xx·연결 실패는 이 안내를 띄우지 않는다. 앱을 다시 켰을 때 아직 거부 상태면 배너만 되살린다(트레이 알림 없음, `restore_notice`). `GET /api/telemetry/status` 의 `authRejectedAt` 으로 옵션 "보낸 데이터" 에도 같은 안내가 보인다.
- 라벨: `userLabel` 있는 클립만, **전송 때만** `pvp→combat`, `pve→other`(로컬 값·보관소·평가 도구는 그대로). 클립 키는 설치 ID 를 소금으로 한 해시(`matchKey`·`clipKey`, 32자 hex) — 경로·시각 원문은 안 나간다. 내용 지문이 바뀔 때만 다시 보내 서버가 덮어쓴다. VOD 라벨도 보낸다(`source`, 스트리머·파일은 안 보냄). `labeledAt` 은 라벨 값이 바뀔 때만 기록. `pvpSignalValues` 는 아직 수집하지 않는다.
- 보내지 않는 메타 필드(`contract/app-metadata-fields.json` 의 `excluded`): `title`, `sessionDir`, 각종 UTC 시각·세그먼트 번호·`videoOffsetSec`, 경로들, `pinned`, `teamCharacters`, `matchResult`(닉네임·팀원 포함). 앱 테스트가 메타데이터의 **모든 필드**를 sent/변환/excluded 로 분류했는지 대조한다.
- 개발 모드는 기본 전송 안 함, `telemetry.allowDevSend` 일 때만 `mode=dev`(서버가 따로 저장).
- 서버 주소·토큰은 코드에 없다. 빌드 때 환경변수(GitHub Secrets `LUMIA_RECEIVER_URL`·`LUMIA_RECEIVER_TOKEN`)로 번들에 주입. 없으면 "서버 전송이 꺼진 빌드".
- **토큰은 공개 키 수준으로 본다**(설치기에서 꺼낼 수 있다). 실질 방어는 서버의 요청 제한·차단·알림이다. 서버는 여러 토큰을 동시에 허용한다.
- 옵션 "정보·진단": 전송 상태, **미리보기**(개인정보 제거 후, 네트워크 안 씀), **보낸 데이터 삭제 요청**(서버의 내 라벨·로그·진단을 지우고 전송을 끔).
- 개인정보 제거 회귀 테스트(`tests/test_telemetry_scrub.py`)는 실제 로그 구조를 본뜬 가짜 샘플로 닉네임·사용자 이름·절대/UNC/POSIX 경로를 검증한다.

## 6. 진단 정보 보내기

- 옵션 "진단 정보 보내기" → 미리보기(최근 오류 100건 — 정기 전송과 분리된 `errors_recent.jsonl` 1MB, 환경 정보, 판독 실패 통계) → 확인 → 접수 번호(`R-날짜-6자`) 표시·저장. `telemetry.sendLogs` 와 무관한 1회성, 자동 전송을 켜지 않는다.
- 표시용 ID `LUMIA-XXXX-XXXX`(설치 ID 에서 파생, 복사 버튼, "알리면 본인과 연결될 수 있다" 안내, 재설치하면 바뀜). **삭제 요청은 전체 설치 ID 로만**(짧은 ID 는 남이 알 수 있다).
- 실패하면(오프라인·서버 오류·서버 정보 없는 빌드) zip 으로 저장해 보내 달라고 안내. **zip 내보내기는 대안으로 유지**(닉네임·사용자 이름 제거, `info.json` 에 표시용 ID, 토큰 제외).

## 7. 릴리스 자동화 (`.github/workflows/release.yml`)

- `v*` 태그 푸시 → `check-tag`(태그 = `__version__`, CHANGELOG 절 존재 — **패치노트 없는 릴리스를 첫 단계에서 막는다**) → 빌드(ffmpeg·OCR 모델·배포본·설치기) → `.sha256` → `gh release create --draft` → VirusTotal 업로드(API 직접 호출, 실패해도 계속) → 본문에 검사 링크 → 공개. 초안으로 만들었다가 마지막에 공개하므로 반쯤 올라간 릴리스가 보이지 않는다. 약 4분.
- `workflow_dispatch` 는 빌드만 하고 아티팩트(3일).
- Secrets: `LUMIA_RECEIVER_URL`, `LUMIA_RECEIVER_TOKEN`, `VT_API_KEY`.
- 패치노트 원본은 루트 `CHANGELOG.md`(`## [x.y.z] - 날짜`, `새로 생겼어요`/`좋아졌어요`/`고쳤어요`, 화면에서 보이는 변화 위주 — 커밋 메시지 자동 생성은 쓰지 않는다). 앱 안(옵션 → 정보·진단)과 Release 본문 양쪽에 쓰인다.
- **태그를 만들기 전에 [release-checklist.md](../release-checklist.md) 의 미확인 실측 항목을 확인한다**(CLAUDE.md).

## 8. 설치·사용자 수 통계 — 만들지 않는다 (2026-09-27)

새 동의 항목·사용 신호(`POST /v1/ping`)는 만들지 않는다. 필요하면 GitHub Release `download_count`(업데이트도 세어짐, 직접 전달본은 안 세어짐)와 서버가 이미 받는 서로 다른 `installId` 수(동의자만, 하한)를 본다.

## 9. 수신 서버

- **코드는 이 저장소**: `server/receiver/`(FastAPI), 계약 `contract/receiver.schema.json` + `contract/fixtures/`(앱 `tests/test_contract.py` 와 서버 테스트가 같은 파일을 쓴다 — 한쪽만 고치면 깨진다), CI `.github/workflows/receiver.yml`. 운영·배포는 [server/README.md](../../server/README.md).
- **인프라는 별도 저장소 `infra`**(Terraform·compose·Caddy·watchtower·DNS). OCI `VM.Standard.E2.1.Micro`(A1 은 `LaunchInstance` 404 로 실패), 메모리 1GB, Terraform 상태는 로컬 파일, 도메인 → Caddy Let's Encrypt, 이미지 ghcr + watchtower(2시간).
- API: `POST /v1/labels`·`/v1/logs`·`/v1/diagnostics`(접수 번호), `DELETE /v1/installs/{installId}`, 인증 `X-Api-Token`, 본문 20MB 상한.
- 클립 공유 API(`app/shares.py`·`app/objectstore.py`, 목록은 [server/README.md](../../server/README.md)): `GET /v1/share/config`, `POST /v1/shares`·`…/complete`, `GET·DELETE /v1/installs/{installId}/shares…`, 관리자 목록·내리기, 공유 페이지 `/c/{id}`(Open Graph). `SHARE_*` 네 값이 없으면 꺼져 있다(`{enabled:false}`, 나머지 404). 서버는 PAR 주소만 만들고 영상은 앱 → 오브젝트 스토리지 → 보는 사람으로 직접 오간다. 저장소는 `ObjectStore` 인터페이스(운영 `OciObjectStore` = 인스턴스 주체, 테스트 `MemoryObjectStore`)라 테스트는 OCI 를 부르지 않는다. 함정: PAR 주소는 만들 때만 받을 수 있어 기록에 남겨 둔다. `PAR_MANAGE` 는 `manage buckets` 에만 있다.
- 관리자: `GET /v1/admin/labels`(증분 커서, dev/release 분리)·`status`·`diagnostics`·`logs`·`logs/groups`, `X-Admin-Token`(`ADMIN_TOKEN` 이 비면 404). 로컬로 가져오기 `tools/pull_labels.py`(→ `.labels/` 형태). 개발 모드 앱의 "관리자" 탭(`api/admin_routes.py`)이 관리자 토큰을 브라우저에 넘기지 않고 대신 호출한다(배포 모드 404).
- 남용 방어: IP 별 메모리 제한(기본 10분에 60회, 거부 15회 → 1시간 차단, 429), Discord 알림(IP 앞 두 자리, 시간당 10건), 올바른 관리자 토큰은 제한 제외. IP 는 디스크에 안 쓴다.
- 개인정보: 접근 로그 IP 비활성(Caddy 전역 `log { exclude http.log.access }` — 서버 IP 로 직접 접속한 요청도), 로그·진단 90일 자동 삭제, 라벨은 삭제 요청 전까지. 서버 오류 기록의 IP 는 "남을 수 있고 크기 기준으로 순환" 으로만 약속.
- 저장은 파일(라벨 건당 JSON, 로그 JSONL). DB 는 데이터가 쌓여 조건 조회가 불편해질 때 정한다.

## 10. 라이선스·게임사 지침 (2026-09-25 판단, 법률 검토 아님)

- 앱 **MIT**(소스에만, 게임 자산 제외 명시). pystray·ffmpeg 는 LGPL 고지(`THIRD_PARTY_NOTICES`). 시작 화면 글꼴 Saira 는 OFL 1.1 — `frontend/public/fonts/`(→ `frontend/dist/fonts/`)에 `OFL.txt` 와 함께 두고 `verify_bundle` 이 둘 다 있는지 본다. 시작 화면은 게임 로딩 화면 느낌을 CSS/SVG 로만 그린 것이고 게임 이미지·글꼴 파일은 쓰지 않는다.
- 게임사(님블뉴런) IP 정책·EULA·운영 정책에 도구에 대한 명시적 금지는 없다. 지키는 것: 게임 화면 이미지(`_samples`)를 저장소·이력·번들에서 제거(`git filter-repo` 로 이력 정리, 개인정보·경로·닉네임 치환 완료), "비공식 팬 제작 도구, 님블뉴런과 무관" 고지, 공식 로고·UI 이미지 파일 미사용. 앱 아이콘은 게임 속 단체 아글라이아의 문양(고리·별·가로 줄무늬)을 본떠 `icon.py` 가 다시 그린 2차 창작이다 — 원본 이미지를 넣지 않고, 글자(`BS PROJECT`) 자리에 재생 삼각형을 넣고 색을 앱 색으로 바꿔 공식 문양과 구분한다. IP 정책의 로고 조항 원문은 확인하지 못했다(자동 접근 차단). 사전 문의는 하지 않았고 요청이 오면 바로 응한다(README 연락처).
- 본보기 `.npz` 는 원본 화면이 아니고 실행에 필수라 포함한다. 문제 제기 시 제거하고 `tools/build_templates.py` 로 사용자가 만들게 한다.
- VirusTotal 에는 공개 저장소 릴리스만 올린다.

## 11. 클립 공유 (`share/`, `api/share_routes.py`, 2026-12-04)

설계·남은 것(인프라 적용·디스코드 실측)은 [plan §2-11](../plan.md). 서버 쪽은 §9.

- **켜지는 조건 두 개**: ① 앱 쪽 스위치 — 번들 `telemetry_endpoint.json` 의 `"share": true`(빌드 환경변수 `LUMIA_SHARE_ENABLED=1`, `tools/build_release.py`) 또는 실행 환경변수 `LUMIA_SHARE_ENABLED`(`0` 이면 번들보다 우선해 끔) ② 서버 `GET /v1/share/config` 의 `enabled:true`. ①이 꺼져 있거나 서버 주소·토큰이 없으면 `GET /api/share/status` 는 네트워크를 쓰지 않고 `available:false`. ②는 클립 재생 화면이 처음 물을 때 한 번 묻고 1시간(실패는 5분) 기억한다.
- **대상**: 스팀 녹화 라이브러리의 클립만(`share_eligibility` — 영상 파일 탭 `vod_*` 클립과 앱 밖 영상은 400). 길이는 서버의 `maxDurationSec`(기본 180초) 이하.
- **흐름**(`ShareManager._run`, 백그라운드 스레드, `GET /api/share/jobs/{id}` 로 단계·진행률): `encode_for_share` = `create_proxy(..., bitrate_kbps=서버 videoKbps, height=서버 maxHeight)`(H.264·AAC·`faststart`, 인코더 선택은 프록시와 같고 프록시 통계에는 안 셈) + `ffprobe` 로 해상도 + 영상 1/3 지점 썸네일(가로 최대 1280) → 크기가 `maxBytes` 를 넘으면 올리지 않고 실패 → `POST /v1/shares` → 받은 PAR 주소로 영상(`video/mp4`)·썸네일(`image/jpeg`)을 **수신 서버 토큰 없이** PUT(`Content-Length` 지정, 1MB 씩 읽으며 진행률) → `complete` → 링크를 `%LOCALAPPDATA%\LumiaBriefingRoom\share_links.json` 에 기억. 작업 폴더(`share_work\<작업>`)는 성공·실패와 관계없이 지운다.
- **보내는 것**: 영상·썸네일 파일, 그리고 서버에 크기·길이·해상도·보관 기간·설치 ID·모드. 제목·메모·게임 정보·닉네임·경로는 보내지 않는다(테스트로 고정). 공유 페이지 제목도 고정 문구다.
- **내 링크**(`GET /api/share/links`): 서버 목록이 기준이고 서버에 없는 로컬 기억은 지운다. 서버에 닿지 않으면 로컬 기억 중 만료 안 된 것(`source:"local"`). 삭제(`DELETE /api/share/links/{id}`)는 서버에서 지운 뒤 로컬에서도 지운다. "보낸 데이터 삭제 요청"(§5)은 서버의 공유도 지운다.
- **함정**: PAR 업로드에 수신 서버 토큰을 붙이면 토큰이 오브젝트 스토리지로 샌다 — 업로드는 별도 `httpx.Client`. 테스트는 `httpx.MockTransport` 가짜 수신 서버와 가짜 인코더(`tests/test_share_manager.py`), 실제 인코딩은 번들 ffmpeg(`h264_mf`)로 1440p → 1080p·`moov` 가 `mdat` 앞인지 본다.
