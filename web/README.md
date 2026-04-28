# Speed Measurement Web

구속 측정 실험을 위한 로컬 웹 UI입니다. 후방 투구 영상을 업로드하고, 실제 거리와 릴리즈/도착 프레임을 기준으로 TOF(Time Of Flight) 방식의 평균 구속을 계산합니다.

## 실행

`speed` 저장소 루트에서 실행합니다.

```bash
pip install -r requirements.txt
python3 server/app.py
```

기본 주소는 `http://127.0.0.1:5010`입니다.

## 시스템 의존성

Python 패키지는 루트의 `requirements.txt`로 설치합니다.

영상 메타데이터 확인과 프레임 추출에는 별도 시스템 도구가 필요합니다.

- `ffmpeg`
- `ffprobe`

## 화면 구성

- 홈 화면: 새 구속 실험 영상을 업로드하고 FPS, 후방 실제 거리, 릴리즈 보정값, 촬영 시점, 메모를 입력합니다.
- 실험 상세 화면: 원본 영상을 확인하면서 릴리즈 프레임과 도착 프레임을 조정하고 구속을 저장합니다.
- 보관함 화면: 생성된 전체 실험 목록과 최근 구속 기록을 다시 확인합니다.

## 주요 기능

- 업로드마다 `result/expN` 폴더를 자동 생성합니다.
- 원본 영상, `summary.json`, 프레임 캐시를 실험 폴더 안에 저장합니다.
- 감지 FPS가 있는 영상은 상세 화면에서 `감지 FPS 적용` 버튼으로 입력 FPS를 맞출 수 있습니다.
- `릴리즈/도착 자동 탐지` 버튼으로 motion 기반 후보 프레임을 추정할 수 있습니다.
- 사용자가 최종 확인한 TOF 측정 결과는 `tof_runs`와 `latest_tof_run`으로 `summary.json`에 기록됩니다.

## 측정 방식

현재 웹 UI는 후방 실제 거리 기반 TOF 측정만 남겨둔 정리 버전입니다.

필요한 입력값은 다음과 같습니다.

- 릴리즈 프레임
- 포수/네트 도착 프레임
- 후방 실제 거리(m)
- 릴리즈 보정값(m)
- 입력 FPS

계산식은 아래와 같습니다.

```text
effective_distance_m = target_distance_m - release_extension_m
time_sec = (arrival_frame - release_frame) / fps
speed_kmh = effective_distance_m / time_sec * 3.6
```

릴리즈 보정값은 공이 실제 측정 시작점보다 앞에서 릴리즈되는 거리를 보정하기 위한 값입니다.
