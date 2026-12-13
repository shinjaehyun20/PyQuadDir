# Windows 탐색기 측정

기준 소스는 main 12a9d89, Python 3.13.12, PyQt6 6.11.0, Windows x64다.
별도 프로필에서 QT_SCALE_FACTOR를 1, 1.5, 2로 지정하고 각각 `python tools/bench.py before`를 실행했다.
기준 소스에서 다시 측정하려면 이 스크립트와 docs/bench 디렉터리를 준비한다.
Qt offscreen의 논리 크기는 1440×900이다. 캡처 때만 경로 칸을 C:/sample로 표시했다.
[100%](bench/before-1-quad.png) · [150%](bench/before-1.5-quad.png) · [200%](bench/before-2-quad.png) · [좌우 분할](bench/before-1-2h.png)

[단일 실행 기록](bench/before-1.json)에서 4분할 첫 표의 뷰포트 높이는 202px이다.
Qt 모듈 로드 이후 앱 import부터 첫 표 다시 그리기까지 587.44ms였다.
좌우 분할에서 2만 파일을 열고 첫 행을 그릴 때까지 2183.89ms,
1024×768 PNG 200장 폴더로 이동한 뒤 이벤트 처리 사이 최대 간격은 1117.70ms였다.
재귀 검색은 지원하지 않아 10만 파일 첫 결과와 완료 시간을 측정할 수 없었다.
스크롤 값은 오프스크린 다시 그리기 비용이며 실제 모니터의 초당 프레임 수는 측정하지 않는다.
