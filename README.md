# TVdda (실시간 TV & 라디오 웹앱)

별도 앱 설치 없이 웹 브라우저 및 홈 화면 웹앱(PWA)으로 국내 지상파·케이블 TV 및 라디오를 실시간 시청할 수 있는 경량 스트리밍 웹앱입니다.  
**iPad 1세대(iOS 5.1.1 Safari)** · **iPad mini 1세대(iOS 9.3.5)** 부터 최신 **iOS / iPadOS / Android / PC**까지 전 기기에서 원활하게 동작하도록 설계되었습니다.

## 접속 주소 (QNAP NAS 단독 기준)
- **고정 외부 접속 (HTTPS / 인터넷 어디서나)**: `https://ddaroqnap.taila3e79a.ts.net/` (또는 `/tvdda`)
- **Tailscale 사설망 접속**: `http://100.113.126.77:18080`
- **내부망 (같은 Wi-Fi / iPad 1세대 · iPad mini 1 권장)**: `http://192.168.0.23:18080`

## 주요 특징

1. **실시간 국내 TV & 라디오 35개 채널 지원**
   - **지상파**: KBS 1TV, KBS 2TV, MBC TV, SBS TV, EBS 1TV, EBS 2TV
   - **보도/시사**: KBS 뉴스24, SBS Biz
   - **드라마/예능/교양**: KBS 드라마/Joy/Story/Life/Kids/World, MBC 드라마넷/에브리원/M/ON, SBS Plus/funE/Life, EBS Kids
   - **스포츠**: SBS Sports, SBS Golf, SBS Golf 2
   - **라디오**: KBS 1라디오/해피FM/Cool FM, MBC 표준FM/FM4U/올댓뮤직, SBS 파워FM/러브FM/고릴라디오M, EBS FM
2. **iPad 1세대 (iOS 5.1.1 Safari) 완벽 호환 & VAAPI 하드웨어 경량 트랜스코딩**
   - **실시간 VAAPI 경량 트랜스코딩 (`/api/tc/...`)**: iPad 1세대(A4 칩 / 256MB RAM) 접속 시 QNAP Intel GPU(VAAPI)를 통해 모든 방송을 실시간 초경량 스트림(`480×270`, `24fps`, `~320Kbps`, `H.264 Baseline Level 3.0`, 비암호화 HLS)으로 변환하여 버퍼링·발열 없이 재생합니다.
   - **화질 전환 옵션 제공**: 플레이어 화면에서 `270p 초경량` / `360p 경량` / `원본 HD` 모드를 즉시 전환할 수 있습니다.
   - **실시간 HLS 리라이트 프록시 (`/api/hls/...`)**: 구형 기기의 TLS 1.0 차단 및 HTTPS Mixed Content 문제를 해결하기 위해 `m3u8` 플레이리스트, 하위 청크리스트, `.ts`/`.aac` 미디어 세그먼트, `AES-128` 암호화 키 전체를 서버가 중계합니다.
   - **순수 ES5 JavaScript & 저전력 레이아웃**: 최신 Flexbox/CSS 변수 미지원 구형 WebKit(Safari 5.1)에서도 깨짐 없는 반응형 UI와 iOS 5 전용 저전력 렌더링 모드를 제공합니다.
3. **초경량 무의존성 백엔드**
   - 외부 Python 패키지 설치 없이 표준 라이브러리(`ThreadingHTTPServer`)와 `ffmpeg`만으로 동작하며 Docker 컨테이너(`python:3.12-alpine` + `libva-intel-driver`) 및 QNAP NAS에 즉시 배포 가능합니다.

## 실행 및 배포 방법

```bash
# 로컬 직접 실행 (기본 포트: 8080)
python3 server.py

# Docker 실행
docker compose up -d --build

# QNAP NAS 원클릭 동기화 및 VAAPI 컨테이너 배포
./deploy_qnap.sh
```
