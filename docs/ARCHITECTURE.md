# PyQuadDir 구성

PyQuadDir는 네 개의 탐색 패널과 파일 미리보기를 한 데스크톱 창에 표시한다. 일반 실행에는 서버, 외부 API, 계정이 필요 없다.

~~~mermaid
flowchart LR
    Link["Windows 바로가기"] --> Run["run.bat / run.sh"]
    Run --> Env["setup/launch.py · .venv"]
    Env --> App["pyquaddir.py"]
    App --> GUI["Qt 창 또는 Tkinter 창"]
    GUI --> FS["파일과 폴더"]
    GUI --> Preview["미리보기 · 문서 편집"]
    GUI --> Compare["Git 상태 · 폴더 비교"]
    GUI --> Safe["파일 작업 · 아카이브 검사"]
    GUI --> Profile["로컬 탭과 설정 저장"]
~~~

## 파일 흐름

패널마다 현재 경로와 선택 항목을 관리한다. 선택한 항목의 미리보기는 로컬 파일을 읽는다. 사용자가 복사, 이름 변경, 아카이브 풀기를 선택하면 해당 모듈이 대상 경로와 충돌 여부를 점검한다. Git 비교는 로컬 작업 트리와 Git 이력을 읽으며, 일반 폴더 비교는 로컬 스냅샷도 지원한다.

## Qt에서 폴더를 읽는 순서

`pyquaddir_jobs.py`는 기존 `AsyncScanCoordinator`에 패널별 작업을 맡긴다. 입력 경로와 표시 옵션은 UI 스레드에서 복사한다. 작업자는 파일 정보를 읽어 한정된 큐로 보내고 Qt 타이머가 현재 세대의 결과만 화면에 적용한다. 이전 경로의 행은 나누어 지운다. 썸네일은 경로, 크기, 수정 시각, 요청 해상도와 SHA-256을 기준으로 최대 512개 보관한다.

`pyquaddir_search.py`는 검색 때마다 디렉터리를 순회하고 일치한 경로를 결과 모델에 추가한다. 검색어와 조건만 세션에 남는다.
`pyquaddir_preview.py`는 선택한 파일을 읽고 현재 선택과 일치할 때 미리보기를 표시한다. 취소는 새 결과의 반영을 멈춘다. 이미 시작된 시스템 파일 읽기는 반환 시점에 따라 늦게 끝날 수 있다.

## 실행 진입점과 디렉터리

| 위치 | 역할 |
| --- | --- |
| `run.bat`, `run.sh` | Python 실행 환경 준비 및 앱 실행 |
| `setup/launch.py`, `requirements.lock.txt` | 런타임 설치와 재사용, 실행 로그 |
| `setup/` | Windows 바로가기 정의와 설치·제거 |
| `pyquaddir.py`, `q_dir.py` | 애플리케이션 진입점 |
| `pyquaddir_workspace_ui.py`, `pyquaddir_addons.py` | 탐색 화면과 파일 작업 |
| `pyquaddir_hwp_preview.py`, `pyquaddir_document_edit.py` | 한글 미리보기와 문서 본문 편집 및 사본 저장 |
| `pyquaddir_viewer.py` | 오른쪽 미리보기와 별도 창이 공유하는 문서 보기, 페이지 이동, 찾기, 원문 전환 |
| `pyquaddir_render.py` | 슬라이드 순서, 한글 문단과 표, 임시 프로필에서 LibreOffice와 브라우저를 이용한 로컬 PDF 변환 |
| `pyquaddir_sheets.py` | 통합 문서의 시트 순서와 셀 주소, 기본 서식 해석 및 선택한 셀 변경과 재검증 |
| `pyquaddir_replace.py`, `pyquaddir_replace_ui.py` | 문서와 초안의 검색 결과, 선택 변경, 사본 저장과 백업 복원 |
| `pyquaddir_xray_diff.py`, `pyquaddir_folder_compare.py` | 변경 상태와 폴더 비교 |
| `archive_safe_core.py` | 아카이브 검사와 안전한 추출 |
| `tests/` | 로컬 회귀 테스트 |
| `logs/`, `.venv/` | 실행 로그와 로컬 Python 환경 |
