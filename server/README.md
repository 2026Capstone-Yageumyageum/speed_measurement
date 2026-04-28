# Speed Measurement Server

이 서버는 후방 투구 영상에서 릴리즈 프레임과 도착 프레임을 기준으로 공의 비행시간을 계산하고, 실제 거리 기반 구속을 산출하는 Flask 서버입니다.

## 실행 흐름

1. 사용자가 영상을 업로드합니다.
2. 서버가 `result/expN` 폴더를 자동 생성하고 원본 영상을 저장합니다.
3. `ffprobe`로 영상 메타데이터를 읽어 `summary.json`에 저장합니다.
4. 실험 상세 페이지에서 릴리즈/도착 프레임, 실제 거리, 릴리즈 보정, FPS를 조정합니다.
5. 필요하면 프레임 자동 탐지를 실행합니다.
6. TOF(Time Of Flight) 방식으로 구속을 계산하고 `summary.json`에 기록합니다.

## 시스템 의존성

Python 패키지는 루트의 `requirements.txt`로 설치합니다.

```bash
pip install -r requirements.txt
```

영상 메타데이터 확인과 프레임 추출에는 Python 패키지가 아닌 시스템 도구가 필요합니다.

- `ffmpeg`
- `ffprobe`

Python은 `pathlib`, 타입 힌트 문법 사용을 고려해 3.10 이상을 권장합니다. Flask 세션 키는 기본값으로 로컬 개발용 값을 사용하며, 필요하면 `SPEED_SECRET_KEY` 환경 변수로 바꿀 수 있습니다.

## 주요 함수 요약

### 초기화와 검증

| 함수 | 역할 | 존재 이유 |
| --- | --- | --- |
| `ensure_directories()` | `result`, `uploads` 폴더를 생성합니다. | 실험 저장 경로가 없어도 서버가 안전하게 동작하도록 합니다. |
| `ensure_video_tools()` | `ffmpeg`, `ffprobe` 실행 파일 존재 여부를 확인합니다. | 영상 처리 도구가 없을 때 원인을 명확히 알리기 위해 필요합니다. |
| `is_allowed_video(filename)` | 업로드 가능한 영상 확장자인지 검사합니다. | 지원하지 않는 파일 업로드를 방지합니다. |
| `build_safe_upload_name(filename)` | 업로드 파일명을 안전한 이름과 랜덤 suffix로 변환합니다. | 파일명 충돌과 특수문자 문제를 줄입니다. |

### 실험 폴더와 summary 관리

| 함수 | 역할 | 존재 이유 |
| --- | --- | --- |
| `create_next_experiment_dir()` | 다음 `expN` 폴더를 자동 생성합니다. | 실험마다 결과를 독립적으로 보관하기 위해 필요합니다. |
| `resolve_experiment_dir(exp_name)` | 요청한 실험명이 `expN` 형식인지 확인하고 폴더 존재 여부를 검사합니다. | 잘못된 실험 접근과 경로 조작을 404로 처리하기 위한 기준입니다. |
| `load_summary(exp_dir)` | 실험의 `summary.json`을 읽습니다. | 실험 상태, 영상 메타데이터, 측정 기록을 재사용합니다. |
| `write_summary(exp_dir, payload)` | `summary.json`을 저장합니다. | 설정 변경, 자동 탐지, 구속 측정 결과를 영구 기록합니다. |
| `create_experiment(...)` | 업로드 파일 저장, 메타데이터 분석, 초기 summary 생성을 수행합니다. | 새 실험 생성의 핵심 진입점입니다. |
| `list_experiments(limit)` | 최근 실험 목록을 만듭니다. | 홈과 아카이브 화면에서 실험 목록을 보여주기 위해 필요합니다. |
| `build_experiment_view_model(exp_dir)` | 템플릿 렌더링에 필요한 값들을 정리합니다. | `summary.json` 원본을 화면 친화적인 구조로 바꿉니다. |

### 숫자 파싱과 영상 처리

| 함수 | 역할 | 존재 이유 |
| --- | --- | --- |
| `parse_fraction_to_float(raw_value)` | `30000/1001` 같은 FPS fraction을 float로 변환합니다. | `ffprobe`가 FPS를 분수로 반환하기 때문입니다. |
| `parse_positive_float(raw_value, fallback)` | 양수 float 값을 안전하게 파싱합니다. | 잘못된 입력값 때문에 계산이 중단되지 않도록 합니다. |
| `parse_nonnegative_float(raw_value, fallback)` | 0 이상 float 값을 안전하게 파싱합니다. | 릴리즈 보정값은 0도 허용해야 하기 때문입니다. |
| `parse_required_float(payload, key)` | 필수 float 입력값을 검증합니다. | API 요청에서 누락/비정상 값을 명확한 오류로 반환합니다. |
| `parse_required_int(payload, key)` | 필수 int 입력값을 검증합니다. | 프레임 번호 입력 오류를 방지합니다. |
| `run_video_command(command)` | `ffmpeg/ffprobe` 명령을 실행하고 실패를 예외로 변환합니다. | 영상 처리 명령 실행 방식을 한 곳에 모읍니다. |
| `inspect_video(video_path)` | 영상 FPS, 프레임 수, 해상도, 길이를 읽습니다. | 구속 계산과 프레임 범위 검증의 기초 데이터입니다. |
| `load_video_path(exp_dir, summary)` | summary에 기록된 실제 영상 파일 경로를 찾습니다. | 영상 제공, 프레임 추출, 자동 탐지에서 같은 파일을 사용합니다. |
| `build_frame_cache_path(exp_dir, frame_index)` | 프레임 이미지 캐시 경로를 생성합니다. | 같은 프레임을 반복 추출하지 않게 합니다. |
| `extract_frame_bytes(video_path, frame_index)` | 특정 프레임을 JPEG bytes로 추출합니다. | 릴리즈/도착 프레임 미리보기를 제공하기 위해 필요합니다. |
| `humanize_name(name)` | 파일명을 화면 표시용 이름으로 바꿉니다. | 업로드 파일명을 사용자에게 읽기 쉽게 보여줍니다. |

### 자동 프레임 탐지

| 함수 | 역할 | 존재 이유 |
| --- | --- | --- |
| `smooth_signal(values, radius)` | 프레임별 변화량 신호를 이동평균으로 부드럽게 만듭니다. | 한두 프레임의 노이즈에 탐지가 흔들리지 않도록 합니다. |
| `robust_z_scores(values)` | 중앙값과 MAD 기반 z-score를 계산합니다. | 영상마다 밝기/움직임 크기가 달라도 비교 가능한 신호로 바꿉니다. |
| `extract_gray_motion_signals(video_path, summary)` | 저해상도 grayscale 프레임에서 pitcher/target/full 영역의 변화량을 추출합니다. | 공 자체를 직접 검출하지 않고도 릴리즈/도착 후보를 찾기 위한 입력 신호입니다. |
| `detect_tof_frames(payload, summary, video_path)` | 변화량 신호와 예상 비행 프레임 범위를 이용해 릴리즈/도착 프레임을 추정합니다. | 수동 프레임 지정 부담을 줄이고, 사용자는 후보만 확인하게 하기 위함입니다. |

### 구속 계산과 설정

| 함수 | 역할 | 존재 이유 |
| --- | --- | --- |
| `compute_tof_measurement(payload, summary)` | 실제 거리, 릴리즈 보정, FPS, 프레임 차이로 구속을 계산합니다. | 후방 영상 기반 TOF 구속 측정의 핵심 계산입니다. |
| `parse_experiment_settings(payload)` | 실험 기준값인 FPS, 실제 거리, 릴리즈 보정값을 검증합니다. | 잘못된 기준값이 `summary.json`에 저장되는 것을 막습니다. |

## 엔드포인트 Flow

### `GET /`

1. `list_experiments(limit=10)`으로 최근 실험 목록을 조회합니다.
2. 기본 FPS, 기본 거리, 카메라 시점 옵션을 템플릿에 전달합니다.
3. `index.html`을 렌더링합니다.

### `POST /upload`

1. 업로드 파일 존재 여부와 확장자를 확인합니다.
2. 입력 FPS, 실제 거리, 릴리즈 보정, 촬영 시점을 파싱합니다.
3. `create_experiment()`로 `result/expN` 폴더와 `summary.json`을 만듭니다.
4. 생성된 실험 상세 페이지로 redirect합니다.

### `GET /experiments/<exp_name>`

1. `resolve_experiment_dir()`로 실험 폴더를 찾습니다.
2. `build_experiment_view_model()`로 화면에 필요한 값을 구성합니다.
3. `experiment.html`을 렌더링합니다.

### `GET /experiments/<exp_name>/video.mp4`

1. 실험 summary를 읽고 원본 영상 파일을 찾습니다.
2. `send_file()`로 브라우저에 영상 스트림을 제공합니다.

### `GET /experiments/<exp_name>/frame/<frame_index>.jpg`

1. 요청 프레임이 영상 범위 안인지 확인합니다.
2. 캐시된 JPEG가 있으면 바로 반환합니다.
3. 없으면 `extract_frame_bytes()`로 추출 후 캐시에 저장하고 반환합니다.

### `POST /experiments/<exp_name>/settings`

1. 요청 payload에서 FPS, 실제 거리, 릴리즈 보정값을 읽습니다.
2. `parse_experiment_settings()`로 값의 유효성을 검증합니다.
3. `summary.json`의 기준값을 업데이트합니다.
4. 저장된 기준값과 업데이트 시간을 JSON으로 반환합니다.

### `POST /experiments/<exp_name>/auto-frames`

1. 실험 영상과 summary를 읽습니다.
2. `detect_tof_frames()`로 릴리즈/도착 프레임 후보를 계산합니다.
3. 탐지 결과를 `frame_detections`, `latest_frame_detection`에 저장합니다.
4. 탐지 결과 JSON을 반환합니다.

### `POST /experiments/<exp_name>/tof-measurements`

1. 릴리즈 프레임, 도착 프레임, 거리, FPS를 payload에서 읽습니다.
2. `compute_tof_measurement()`로 구속과 오차 범위를 계산합니다.
3. 결과를 `tof_runs`, `latest_tof_run`에 저장합니다.
4. 저장된 측정 결과 JSON을 반환합니다.

### `GET /archive`

1. `list_experiments()`로 전체 실험 목록을 조회합니다.
2. `archive.html`을 렌더링합니다.
