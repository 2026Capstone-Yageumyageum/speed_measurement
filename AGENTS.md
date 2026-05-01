# AGENTS.md

## 프로젝트 목적

이 저장소는 야구 투구 영상에서 공의 평균 구속을 실험적으로 측정하기 위한 로컬 웹 도구입니다. 현재 목표는 사용자가 업로드한 후방 투구 영상에서 릴리즈 프레임과 포수/네트 도착 프레임을 지정하고, 실제 거리 기반 TOF(Time Of Flight) 방식으로 구속을 계산하는 것입니다.

이 저장소는 투구 자세 유사도 측정 프로젝트와 분리된 `speed_measurement` 기능입니다.

## 현재 측정 방식

현재는 공을 직접 객체 탐지해서 추적하는 방식이 아니라, 사용자가 확인한 프레임 차이와 실제 거리 값을 이용합니다.

계산식은 다음과 같습니다.

```text
effective_distance_m = target_distance_m - release_extension_m
time_sec = (arrival_frame - release_frame) / input_fps
speed_kmh = effective_distance_m / time_sec * 3.6
```

핵심 입력값은 다음과 같습니다.

- `release_frame`: 공이 손에서 떠나는 프레임
- `arrival_frame`: 공이 포수/네트에 도착하는 프레임
- `target_distance_m`: 촬영 환경에서 측정한 후방 실제 거리(m)
- `release_extension_m`: 투수가 실제 측정 시작점보다 앞에서 릴리즈하는 거리 보정값(m)
- `input_fps`: 계산에 사용할 FPS

## 주요 기능

- 영상 업로드 시 `result/expN` 폴더를 자동 생성합니다.
- 원본 영상, `summary.json`, 프레임 캐시를 실험 폴더에 저장합니다.
- 상세 화면에서 릴리즈 프레임과 도착 프레임을 슬라이더로 조정합니다.
- 감지 FPS가 존재하면 상세 화면에서 감지 FPS를 적용할 수 있습니다.
- motion 기반 릴리즈/도착 자동 탐지는 후보 프레임 제안용입니다. 최종 측정 전 사용자가 반드시 확인해야 합니다.
- 저장한 TOF 결과는 `summary.json`의 `tof_runs`, `latest_tof_run`에 기록됩니다.

## 폴더 구조

```text
speed/
  README.md                  # 팀 기여 가이드라인
  AGENTS.md                  # AI 도구용 프로젝트 요약
  requirements.txt           # Python 실행 의존성
  .gitignore                 # 런타임 산출물 제외 규칙
  server/
    app.py                   # Flask 서버와 구속 측정 API
    README.md                # 서버 함수와 엔드포인트 설명
    requirements_web.txt     # 서버 의존성 참고 파일
  web/
    README.md                # 웹 UI 설명
    templates/               # Flask HTML 템플릿
    static/                  # CSS와 브라우저 JS
  result/                    # 실험 결과. Git에 올리지 않음
  uploads/                   # 임시 업로드 경로. Git에 올리지 않음
  .venv/                     # 로컬 가상환경. Git에 올리지 않음
```

## 실행 방법

`speed` 저장소 루트에서 실행합니다.

```bash
pip install -r requirements.txt
python3 server/app.py
```

기본 주소는 다음과 같습니다.

```text
http://127.0.0.1:5010
```

## 시스템 의존성

Python 패키지 외에 영상 처리를 위해 아래 시스템 도구가 필요합니다.

- `ffmpeg`
- `ffprobe`

서버는 `shutil.which()`로 도구를 찾고, macOS Homebrew 기본 경로인 `/opt/homebrew/bin`도 fallback으로 사용합니다.

## 서버 엔드포인트 요약

- `GET /`: 새 실험 생성 화면과 최근 실험 목록을 보여줍니다.
- `POST /upload`: 영상을 업로드하고 다음 `expN` 실험 폴더를 생성합니다.
- `GET /experiments/<exp_name>`: 단일 실험 상세 화면을 보여줍니다.
- `GET /experiments/<exp_name>/video.mp4`: 실험 원본 영상을 제공합니다.
- `GET /experiments/<exp_name>/frame/<frame_index>.jpg`: 특정 프레임 미리보기 이미지를 제공합니다.
- `POST /experiments/<exp_name>/settings`: FPS, 거리, 릴리즈 보정값을 저장합니다.
- `POST /experiments/<exp_name>/auto-frames`: motion 기반 릴리즈/도착 후보 프레임을 계산합니다.
- `POST /experiments/<exp_name>/tof-measurements`: TOF 구속 측정 결과를 저장합니다.
- `GET /archive`: 전체 실험 보관함을 보여줍니다.

## 코드 작업 시 주의사항

- `result/`, `uploads/`, `.venv/`, `.env` 파일은 커밋하지 않습니다.
- 실제 측정 결과 데이터보다 실행 가능한 코드와 문서를 우선 커밋합니다.
- 구속 계산은 현재 실제 거리 기반 TOF 방식만 유지합니다.
- 자동 탐지는 보조 기능이므로 UI와 문서에서 최종 확인이 필요하다는 표현을 유지합니다.
- 대용량 영상 파일은 저장소에 포함하지 않습니다.
- 사용자가 커밋 전 확인을 요청한 상태라면, 커밋 메시지와 파일 범위를 먼저 확인받은 뒤 커밋합니다.

## 검증 방법

기본 문법 검증은 다음 명령으로 수행합니다.

```bash
python3 -m py_compile server/app.py
```

로컬 실행 검증은 서버를 켠 뒤 브라우저에서 `http://127.0.0.1:5010`에 접속해 확인합니다.

## 현재 한계

- 자동 프레임 탐지는 공을 직접 검출하는 모델이 아니라 프레임 간 motion 신호 기반 휴리스틱입니다.
- 후방 영상에서 정확한 구속을 얻으려면 실제 거리와 FPS가 정확해야 합니다.
- 60fps 영상에서도 1프레임 차이가 구속에 큰 영향을 줄 수 있으므로 `±1프레임 범위`를 함께 확인해야 합니다.
- 촬영 각도, 네트 위치, 릴리즈 보정값이 부정확하면 계산 결과가 크게 달라질 수 있습니다.
