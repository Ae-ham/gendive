# Auto Shortform Maker

긴 동영상에서 자막(`.srt`)을 기반으로 하이라이트 구간을 자동 선정해 세로형 숏폼(9:16)으로 잘라내는 간단한 CLI 도구입니다.

## 핵심 기능
- 자막 문장을 점수화해서 **흥미 구간 자동 추출**
- 구간 겹침을 제거해 **중복 없는 하이라이트 선택**
- FFmpeg로 **세로형(1080x1920) 크롭/스케일링**
- 출력 클립 길이, 개수, 해상도 커스터마이징

## 요구사항
- Python 3.10+
- FFmpeg 설치

## 빠른 시작
```bash
python3 shortform_maker.py \
  --video ./input.mp4 \
  --srt ./input.srt \
  --out-dir ./outputs \
  --clips 3 \
  --clip-seconds 25
```

## 동작 방식
1. `.srt` 자막을 파싱합니다.
2. 각 자막 문장에 대해 길이/감탄 표현/행동 유도 표현 등을 기준으로 점수를 계산합니다.
3. 점수가 높은 문장을 중심으로 `clip_seconds` 길이의 구간을 구성합니다.
4. 구간 겹침을 제거하며 상위 `clips`개를 선택합니다.
5. FFmpeg로 각 구간을 `9:16`으로 변환해 저장합니다.

## 다음 단계 (고도화)
- Whisper 기반 자동 자막 생성
- 얼굴/인물 추적 기반 스마트 크롭
- BGM/효과음 자동 삽입
- 업로드 API(TikTok/YouTube Shorts/Instagram Reels) 연동
