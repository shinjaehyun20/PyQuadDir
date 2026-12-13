# PyQuadDir

![소스 버전](https://img.shields.io/badge/Source-v3.4.0-2563eb)
[정식 배포본 v3.3.0](https://github.com/shinjaehyun20/PyQuadDir/releases/tag/v3.3.0) · [변경 기록](CHANGELOG.md) · [측정 결과](docs/BASELINE.md)

네 개의 폴더를 한 창에서 열고 패널별로 탭을 관리하는 Windows 파일 탐색기입니다.
이 브랜치의 v3.4.0은 시험용입니다. 아래 찾기와 화면 변경은 정식 배포본 v3.3.0에 들어 있지 않습니다.

![4분할 목록과 이름 필터](docs/bench/ux-dark.png)

[라이트 모드 화면](docs/bench/ux-light.png) · [보기 메뉴](docs/bench/ux-view.png) · [경로 복사 메뉴](docs/bench/ux-context.png)

## Windows에서 시작하기

1. Windows x64 ZIP을 새 폴더에 풀고 `PyQuadDir.exe`를 실행합니다. ZIP 안에서 바로 실행하지 마세요.
2. 기존 세션과 분리하려면 압축을 푼 폴더에서 PowerShell로 `.\PyQuadDir.exe --profile-dir .\trial-profile`을 실행합니다. 별도 설정 파일을 지정하는 환경 변수 `QDIR_CONFIG_PATH`가 있으면 해당 파일이 우선합니다.
3. 설치 위치를 정한 뒤 필요하면 `.\setup\setup_desktop.ps1`을 실행합니다. 바탕화면과 시작 메뉴의 PickleTools 폴더에 ‘4분할 파일 탐색기’ 바로가기가 생깁니다. `-VerifyOnly`로 연결을 확인할 수 있습니다.

실행 파일은 서명되지 않았습니다. 배포자가 제공한 SHA256SUMS.txt와 `Get-FileHash .\PyQuadDir.exe`의 값을 확인하세요.
[Microsoft Visual C++ v14 x64](https://learn.microsoft.com/en-us/cpp/windows/latest-supported-vc-redist?view=msvc-170) 14.44.35211.0 이상이 필요합니다.
설치 안내는 사용자가 동의하면 다운로드 링크를 엽니다. 시스템 DLL이 없어 앱이 안내 전에 종료되면 Microsoft에서 직접 설치하세요.

## 네 폴더를 가로로 나란히 보기

기본 화면은 2×2입니다. 기본 Qt 앱에서 창 너비가 860px를 넘을 때 **레이아웃 → 4분할 (가로 한 줄)**을 선택하면 왼쪽부터 1~4번 패널이 나란히 놓입니다. 메뉴가 숨겨지면 **더 보기 → 레이아웃**에서 선택하세요.

- 세 경계선을 드래그해 필요한 패널을 넓히세요. 앱을 닫았다 열면 마지막 배치와 가로 한 줄에서 조정한 비율을 복원합니다.
- **레이아웃 → 분할 창 비율 균등 정렬**로 네 폭을 같게 맞춥니다. **Ctrl+1**로 2×2로 돌아갑니다.
- 창을 좁히면 두 패널 또는 한 패널을 표시합니다. 패널 번호를 눌러 다른 패널로 전환하세요. 창을 다시 넓히면 이전 배치가 돌아옵니다.

[가로 한 줄 예시](docs/bench/row.png) · [너비 조정 예시](docs/bench/row-custom.png) · [레이아웃 메뉴](docs/bench/row-menu.png)

## 폴더에서 파일 찾기

- **이름 필터**는 깔때기 그림이 있는 입력란입니다. 현재 목록에서 이름이나 확장자가 맞는 항목만 표시합니다. 입력 중 Esc를 누르면 필터가 해제됩니다.
- 돋보기 그림의 **파일 찾기** 또는 **Ctrl+F**로 하위 폴더까지 검색합니다. 이 폴더만 또는 선택한 항목만 검색할 수도 있습니다. 이름, 확장자, 텍스트 내용, 바이트 단위 크기, 수정일을 함께 지정할 수 있습니다.
- 제외할 폴더 이름은 쉼표로 구분합니다. 기본 목록에는 `.git`, `node_modules`, `__pycache__`, `.venv`, `.pytest_cache`가 포함됩니다. 심볼릭 링크와 정션은 따라가지 않습니다.
- 결과 탭에서 Enter를 누르면 해당 폴더에서 파일을 선택합니다. Ctrl+Enter는 다른 패널에서 엽니다. Esc로 중지하면 이미 찾은 결과가 남습니다.
- 최근 검색어 10개와 마지막 조건은 설정에 남습니다. 검색 결과 목록은 다시 실행할 때 복원하지 않습니다.

## 화면과 파일 작업

파일이나 폴더를 우클릭해 **복사** 바로 아래의 **경로 복사**를 선택합니다. 여러 개를 선택하면 한 줄에 한 경로씩 복사합니다. 빈 곳을 우클릭하면 첫 항목이 **현재 폴더 경로 복사**입니다. 검색 결과에서도 경로를 복사할 수 있습니다. 키보드로 메뉴를 열려면 Shift+F10을 누르세요. 경로를 복사하면 이전 파일 복사나 잘라내기 대기는 해제됩니다.

상단 **보기**의 첫 두 항목에서 **라이트 모드**와 **다크 모드**를 선택합니다. 사용 중인 모드에는 ‘현재’가 표시되고, 다음 실행에도 선택이 유지됩니다. 좁은 창에서 보기가 숨겨지면 **더 보기 → 보기**로 들어갑니다.

상단 **더 보기**에서 즐겨찾기 표시, 정렬, 압축, 미리보기와 도구 메뉴를 엽니다.
열 제목을 클릭하면 정렬 방향이 바뀝니다. 오른쪽 클릭으로 표시 열과 폴더 우선 정렬을 선택하고 경계를 끌어 폭을 조정합니다.
드래그할 때 Ctrl은 복사, Shift는 이동입니다. **영구 삭제**는 확인 후 휴지통을 거치지 않습니다. 일괄 이름 변경의 실행 취소는 이동이나 삭제에는 적용되지 않습니다.

Qt의 미리보기는 이미지, 텍스트, HTML, XLSX, 한글 문서와 DOCX의 일부 내용을 표시합니다.
큰 텍스트는 앞 64KiB부터 표시하며 **더 보기**로 범위를 늘립니다. 문서의 원래 지면 배치나 모든 서식을 재현하지는 않습니다.
폴더 목록과 썸네일, 미리보기 분석 및 검색은 백그라운드에서 처리합니다. 원격 경로 확인, 복사·이동, 압축과 일부 저장 작업은 지연될 수 있습니다.

## Qt 단축키

| 키 | 동작 |
|---|---|
| Ctrl+1~6 | 4분할, 좌우, 상하, 왼쪽 또는 위쪽 중심 3분할, 단일 패널 |
| Ctrl+T / Ctrl+W | 탭 열기 / 닫기 |
| Ctrl+Shift+K / Ctrl+Shift+L | 탭 복제 / 잠금 전환 |
| Alt+← / Alt+→ / Alt+↑ / Backspace | 뒤로 / 앞으로 / 상위 폴더 / 상위 폴더 |
| Ctrl+L / F5 | 주소 선택 / 새로고침 |
| Ctrl+F / F3 / Shift+F3 | 찾기 / 다음 결과 / 이전 결과 |
| Enter / Ctrl+Enter / Esc | 검색 결과 위치 열기 / 다른 패널에서 열기 / 작업 취소 |
| Ctrl+C / Ctrl+X / Ctrl+V | 복사 / 잘라내기 / 붙여넣기 |
| Ctrl+Shift+N / Delete | 새 폴더 / 확인 후 영구 삭제 |
| F2 / Ctrl+M / Ctrl+Shift+Z | 이름 바꾸기 / 일괄 이름 바꾸기 / 일괄 변경 취소 |
| Alt+F5 / Alt+F6 | 압축 / 압축 풀기 |
| Ctrl+P / Ctrl+B | 빠른 이동 / 하위 파일 모아보기 |
| Shift+F2 / Alt+Shift+Enter | 패널 비교 / 폴더 용량 |
| Ctrl+Shift+H / Ctrl+Shift+E | 해시와 중복 확인 / 목록 내보내기 |
| Ctrl+Shift+S / Ctrl+Shift+D / Ctrl+D | 기준선 저장 / 변경만 보기 / 변경 비교 |
| Ctrl+휠 / Shift+F10 / F1 | 보기 크기 / 바로 가기 메뉴 / 단축키 일람 |

## 설정과 세션

`--config` 또는 `QDIR_CONFIG_PATH`로 파일을 지정하면 그 파일만 사용합니다.
`--profile-dir` 또는 `QDIR_PROFILE_DIR`을 쓰면 지정 폴더의 `.qdir_session.json`과 `.qdir_py_config.json`을 사용합니다.

기본 홈 설정은 `~/.qdir_py_config.json`입니다. 이전 홈 설정 `~/.pyquaddir_config.json`과 실행 폴더의 `.pyquaddir_session.json`, `.qdir_session.json`도 읽습니다.
수정 시각이 가장 최근인 유효한 설정부터 읽고, 기존 파일이 있으면 해당 파일들에 저장합니다. 첫 저장 때는 모든 후보에 기록을 시도합니다. 쓰기 가능한 경로에서 임시 파일을 교체하는 방식으로 저장합니다.

## 소스에서 실행하기

Python 3.11 이상을 사용합니다. Windows에서 `run.bat`은 처음에 가상 환경과 의존성을 준비하므로 인터넷 연결이 필요할 수 있습니다.
직접 실행할 때는 아래 명령을 사용하세요.

```powershell
python -m pip install -r requirements.lock.txt
python pyquaddir.py --engine qt
python q_dir.py --engine tk
```

`q_dir.py`는 같은 앱을 실행하는 호환 진입점입니다. Tk에서는 폴더 탐색과 해시, 용량, 내보내기를 지원합니다. 결과 탭과 새 툴바는 Qt에서 사용하세요.

[구성](docs/ARCHITECTURE.md) · [화면 용어](docs/TERMS.md) · [기여 방법](CONTRIBUTING.md) · [보안 신고](SECURITY.md) · [빌드와 배포](docs/RELEASING.md)

자체 소스는 [MIT](LICENSE)로 배포합니다. PyQt6 포함 배포본에는 GPLv3 및 구성 요소별 라이선스가 적용됩니다. 배포 ZIP의 고지와 소스 목록을 함께 확인하세요.
