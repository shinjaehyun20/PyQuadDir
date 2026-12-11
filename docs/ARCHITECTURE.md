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

## AI 런타임

AI 호출과 BYOR/BYOK 설정이 필요 없는 데스크톱 도구다. 미리보기와 비교는 파일 형식별 로컬 처리 기능을 사용한다.

## 실행 진입점과 디렉터리

| 위치 | 역할 |
| --- | --- |
| `run.bat`, `run.sh` | Python 실행 환경 준비 및 앱 실행 |
| `setup/launch.py`, `requirements.lock.txt` | 런타임 설치와 재사용, 실행 로그 |
| `setup/` | Windows 바로가기 정의와 설치·제거 |
| `pyquaddir.py`, `q_dir.py` | 애플리케이션 진입점 |
| `pyquaddir_workspace_ui.py`, `pyquaddir_addons.py` | 탐색 화면과 파일 작업 |
| `pyquaddir_hwp_preview.py`, `pyquaddir_document_edit.py` | 문서 미리보기와 편집 |
| `pyquaddir_xray_diff.py`, `pyquaddir_folder_compare.py` | 변경 상태와 폴더 비교 |
| `archive_safe_core.py` | 아카이브 검사와 안전한 추출 |
| `tests/` | 로컬 회귀 테스트 |
| `logs/`, `.venv/` | 실행 로그와 로컬 Python 환경 |
