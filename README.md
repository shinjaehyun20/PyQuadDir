# PyQuadDir

![소스 버전](https://img.shields.io/badge/Source-v3.4.0-2563eb)
[![Windows 테스트](https://github.com/shinjaehyun20/PyQuadDir/actions/workflows/ci.yml/badge.svg?branch=feat%2Fv34-explorer)](https://github.com/shinjaehyun20/PyQuadDir/actions/workflows/ci.yml?query=branch%3Afeat%2Fv34-explorer)

**자주 쓰는 폴더 네 개를 한 창에 열고, 업무가 바뀌면 저장해 둔 배치로 돌아가세요.**

PyQuadDir는 패널마다 여러 탭을 열 수 있는 Windows 파일 탐색기입니다.

[Windows x64 다운로드 · v3.3.0](https://github.com/shinjaehyun20/PyQuadDir/releases/download/v3.3.0/PyQuadDir-v3.3.0-Windows-x64.zip) · [v3.4.0 시험판 실행](#v340-시험판-실행하기) · [업무 프리셋](#업무별로-패널과-폴더-저장하기) · [단축키](#qt-단축키)

> 아래 화면과 사용법은 **v3.4.0 시험판** 기준입니다. 업무 프리셋, 가로 한 줄 배치, 하위 폴더 검색은 정식 배포본 v3.3.0에 포함되지 않습니다.

![가로 한 줄로 배치한 네 패널과 각 패널의 폴더 탭](docs/bench/row.png)

[너비를 다르게 조정한 예시](docs/bench/row-custom.png) · [기본 2×2 화면](docs/bench/ux-light.png) · [다크 모드](docs/bench/ux-dark.png)

## Windows에서 시작하기

### v3.3.0 정식 버전 설치하기

1. [Windows x64 ZIP](https://github.com/shinjaehyun20/PyQuadDir/releases/download/v3.3.0/PyQuadDir-v3.3.0-Windows-x64.zip)을 내려받아 새 폴더에 압축을 풉니다. Python은 필요 없습니다.
2. 실행 파일은 서명되지 않았습니다. PowerShell에서 `Get-FileHash .\PyQuadDir.exe`를 실행해 [SHA256SUMS.txt](https://github.com/shinjaehyun20/PyQuadDir/releases/download/v3.3.0/SHA256SUMS.txt)의 EXE 값과 비교하세요.
3. `PyQuadDir.exe`를 실행합니다. [Microsoft Visual C++ v14 x64 런타임](https://learn.microsoft.com/en-us/cpp/windows/latest-supported-vc-redist?view=msvc-170) 14.44.35211.0 이상이 필요합니다.

[정식 버전 변경 사항과 전체 다운로드](https://github.com/shinjaehyun20/PyQuadDir/releases/tag/v3.3.0)

### v3.4.0 시험판 실행하기

[개발 브랜치 소스 ZIP](https://github.com/shinjaehyun20/PyQuadDir/archive/refs/heads/feat/v34-explorer.zip)을 풀고 `run.bat`이 있는 폴더에서 PowerShell을 엽니다. Python 3.11 이상이 필요하며, 처음에는 가상 환경과 패키지를 준비하기 위해 인터넷에 연결합니다.

```powershell
.\run.bat --profile-dir .\trial-profile
```

위 명령은 탭, 즐겨찾기와 프리셋을 별도 폴더에 저장합니다. 환경 변수 `QDIR_CONFIG_PATH`가 설정돼 있으면 해당 파일이 우선하므로 실행 전에 확인하세요.

<details>
<summary>직접 실행하거나 Windows 바로가기 만들기</summary>

가상 환경을 직접 관리한다면 다음 명령을 사용하세요.

```powershell
python -m pip install -r requirements.lock.txt
python pyquaddir.py --engine qt --profile-dir .\trial-profile
```

`q_dir.py`로도 같은 앱을 실행할 수 있습니다. `python q_dir.py --engine tk`는 폴더 탐색, 해시, 용량 확인과 내보내기를 지원합니다. 업무 프리셋과 검색 결과 탭은 기본 Qt 화면에서 사용하세요.

소스 폴더 위치를 정한 뒤 `.\setup\setup_desktop.ps1`을 실행하면 바탕화면과 시작 메뉴의 PickleTools 폴더에 **4분할 파일 탐색기** 바로가기가 생깁니다. `.\setup\setup_desktop.ps1 -VerifyOnly`로 연결을 확인할 수 있습니다.

</details>

## 업무별로 패널과 폴더 저장하기

예를 들어 매주 **원본 · 작업 중 · 검토 · 제출** 폴더를 오간다면 네 폴더를 한 번만 배치해 두세요.

1. **레이아웃 → 4분할 (가로 한 줄)**을 선택하고 각 패널에 필요한 폴더를 엽니다. 경계선을 끌어 파일 이름이 긴 패널을 넓힙니다.
2. **레이아웃 → 업무 프리셋 → 현재 작업 저장…**을 선택하고 `주간 보고`처럼 이름을 붙입니다.
3. 다음에는 **레이아웃 → 업무 프리셋 → 주간 보고**를 선택합니다. 방금 전 작업을 다시 열려면 **직전 작업으로 돌아가기**를 누르세요.

![주간 보고와 자료 검수 프리셋의 배치와 탭 개수를 보여 주는 메뉴](docs/bench/presets.png)

| 항목 | 동작 |
|---|---|
| 저장 범위 | 7가지 배치 중 선택한 배치와 분할 비율, 활성 패널, 숨겨진 패널을 포함한 네 패널의 폴더 탭 순서와 선택 상태, 보기 방식, 패널과 탭의 표시 이름을 저장합니다. |
| 다시 저장 | 같은 이름으로 저장할 때 덮어쓸지 묻습니다. 프리셋 이름을 바꾸거나 삭제해도 실제 파일과 폴더는 그대로입니다. |
| 전환 취소 | 잠긴 탭이 있거나 저장된 폴더를 열 수 없으면 현재 작업을 유지합니다. 폴더를 확인하는 동안 Esc로 취소할 수 있습니다. |
| 저장하지 않는 항목 | 검색 결과, 파일 선택과 스크롤 위치는 저장하지 않습니다. 전환 전에 검색 결과를 닫을지, 편집 중인 문서를 저장할지 확인합니다. |

**직전 작업으로 돌아가기**는 이번 실행에서 마지막으로 전환하기 직전의 배치와 폴더를 복원합니다.

## 패널과 화면 조정하기

- **배치** — [레이아웃 메뉴](docs/bench/row-menu.png)에서 **분할 창 비율 균등 정렬**로 패널 크기를 맞춥니다. Ctrl+1은 기본 2×2 배치로 돌아갑니다. 다시 실행하면 마지막 배치와 가로 한 줄에서 조정한 너비를 복원합니다.
- **좁은 창** — 창 너비가 860px 이하이면 한두 패널만 보입니다. 패널 번호를 눌러 전환하거나 창을 넓혀 이전 배치로 돌아갑니다. 숨겨진 메뉴는 **더 보기**에서 찾을 수 있습니다.
- **테마** — [보기 메뉴](docs/bench/ux-view.png) 맨 위에서 **라이트 모드** 또는 **다크 모드**를 선택합니다. 다음 실행에도 선택이 유지됩니다.
- **탭** — 폴더가 많아지면 탭 줄 오른쪽 화살표로 좌우로 넘깁니다. 패널 이름을 눌러 **열린 탭**에서 바로 이동하거나 **탭 작게 표시**를 선택하세요.
- **[파일 아이콘과 탭 예시](docs/bench/file-icons.png)** — 문서에는 Windows에 연결된 앱의 아이콘을, 사진에는 이미지 썸네일을 표시합니다. 연결된 아이콘이 없으면 확장자 앞글자를 표시합니다.
- **목록** — 열 제목을 클릭해 정렬 방향을 바꾸고, 우클릭해 표시할 열과 폴더 우선 정렬을 선택합니다. 열 경계를 끌어 너비를 조절합니다.

## 파일 찾기

| 하고 싶은 일 | 사용 방법 |
|---|---|
| 지금 보이는 목록에서 빠르게 찾기 | 패널의 깔때기 아이콘 옆 **이름 필터**에 이름이나 확장자를 입력합니다. Esc로 해제합니다. |
| 하위 폴더까지 검색하기 | 돋보기 **파일 찾기** 또는 Ctrl+F를 누르고 **하위 폴더 포함**을 선택합니다. 현재 폴더나 선택한 항목만 검색할 수도 있습니다. |
| 파일 안의 문구 찾기 | Ctrl+F의 **내용**에 문구를 입력합니다. 텍스트와 HTML 파일이 대상입니다. 이름, 확장자, 크기(바이트), 수정일 조건도 함께 쓸 수 있습니다. |
| 검색 결과에서 이동하기 | Enter로 해당 폴더에서 파일을 선택하고, Ctrl+Enter로 다른 패널에 표시합니다. Esc로 검색을 멈춰도 이미 찾은 결과는 남습니다. |

제외할 폴더 이름은 쉼표로 구분합니다. 기본 제외 목록에는 `.git`, `node_modules`, `__pycache__`, `.venv`, `.pytest_cache`가 포함됩니다. 심볼릭 링크와 정션은 따라가지 않습니다. 최근 검색어 10개와 마지막 조건은 설정에 남고, 결과 목록은 다시 실행할 때 사라집니다.

## 경로 복사와 파일 작업

- 파일이나 폴더를 우클릭하고 **복사** 바로 아래의 [경로 복사](docs/bench/ux-context.png)를 선택하세요. 여러 항목은 한 줄에 하나씩 복사됩니다. 검색 결과에서도 사용할 수 있습니다.
- 빈 곳을 우클릭하면 맨 위에 **현재 폴더 경로 복사**가 나옵니다. 경로를 복사하면 이전 파일 복사나 잘라내기 대기가 해제됩니다.
- 드래그할 때 Ctrl을 누르면 복사하고 Shift를 누르면 이동합니다. **Delete는 확인 후 휴지통을 거치지 않고 영구 삭제합니다.** 일괄 이름 변경 취소로 이동이나 삭제를 되돌릴 수 없습니다.
- **더 보기**에서 즐겨찾기 표시, 정렬, 압축, 미리보기와 도구 메뉴를 엽니다. 큰 텍스트는 처음 64KiB부터 표시하며 **더 보기**로 범위를 늘립니다.

## 내장 뷰어에서 읽고 편집하기

파일을 우클릭하고 **열기 옵션 → 내장 뷰어로 보기**를 선택하세요. 여러 파일을 빠르게 훑어볼 때는 오른쪽 미리보기 창을 켜 두세요. 아래 기능은 v3.4.0의 기본 Qt 화면에서 사용할 수 있습니다.

| 파일 | 볼 수 있는 내용 | 편집 방법 |
|---|---|---|
| PPTX · DOCX | 본문이 먼저 뜨고 변환이 끝나면 슬라이드나 인쇄 페이지가 나타납니다. 쪽 번호를 입력하거나 본문을 검색하세요. | **본문 편집**에서 문구를 선택해 수정합니다. 도형이나 배치 변경은 연결 앱을 이용하세요. |
| PDF | 페이지 이동, 확대·축소, 텍스트 검색 | 읽기 전용 |
| XLSX · XLSM | 시트별 표, 병합 셀, 행·열 간격과 기본 서식. 수식은 저장된 결과를 표시합니다. | XLSX에서 기존 일반 셀을 선택한 뒤 **셀 수정 사본**을 누르세요. 수식과 보호된 셀은 편집할 수 없습니다. |
| HTML · CSS | PC·태블릿·모바일 너비의 인쇄 화면과 원문 | **본문 편집**에서 수정하면 잠시 후 미리보기가 갱신됩니다. CSS는 **HTML 선택**으로 실제 페이지에 적용해 볼 수 있습니다. |
| Markdown · JSON | 서식이 적용된 문서 또는 항목별 트리와 원문 | 원문을 편집하고 결과를 확인하세요. |
| HWPX · HWP | HWPX는 문단과 표, HWP는 본문과 문서에 저장된 표지 이미지가 있으면 함께 표시합니다. | HWPX는 본문을 편집할 수 있습니다. HWP는 지원되는 문서에서 문구를 바꾼 사본을 만듭니다. |

원본을 보관하려면 **사본 저장**으로 새 파일을 만드세요. 기존 문서의 레이아웃이나 복잡한 서식은 연결 앱에서도 확인하세요.

- **PPTX·DOCX**의 페이지 보기에는 PC에 설치된 LibreOffice가 필요합니다. 글꼴과 줄바꿈이 Microsoft Office와 다를 수 있습니다. 변환할 수 없으면 간략 보기를 유지합니다.
- **HTML·CSS**는 PC의 Edge 또는 Chrome으로 정적인 인쇄 화면을 만듭니다. HTML 폴더와 하위 폴더의 상대 경로로 연결된 CSS 및 일반 이미지 파일을 지원합니다. JavaScript와 외부 리소스는 사용하지 않습니다. 인쇄용 스타일에 따라 브라우저 화면과 달라질 수 있습니다.
- **표시 범위**는 시트당 최대 5,000행과 256열입니다. HTML·CSS 등 원문 보기 대상은 최대 4MB입니다.

## Qt 단축키

앱에서 F1을 누르면 단축키 목록이 열립니다.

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

| 지정 방법 | 사용할 설정 |
|---|---|
| `--config` 또는 `QDIR_CONFIG_PATH` | 지정한 파일 하나만 사용합니다. |
| `--profile-dir` 또는 `QDIR_PROFILE_DIR` | 지정 폴더의 `.qdir_session.json`과 `.qdir_py_config.json`을 사용합니다. |
| 기본값 | 홈 폴더의 `.qdir_py_config.json`, `.pyquaddir_config.json`과 실행 폴더의 `.pyquaddir_session.json`, `.qdir_session.json`을 확인합니다. |

기본 설정에서는 수정 시각이 가장 최근인 유효한 파일부터 읽습니다. 저장할 때는 기존 설정 파일을 갱신하고, 첫 저장 때는 모든 후보에 기록을 시도합니다. 쓰기 가능한 경로에서 임시 파일을 교체하는 방식으로 저장합니다.

## 성능과 프로젝트 문서

폴더 목록, 썸네일, 미리보기 분석과 검색은 백그라운드에서 처리합니다. 같은 Windows PC에서 파일 2만 개가 든 시험 폴더를 열었을 때 첫 행이 보이기까지 걸린 시간은 기존 2,184ms에서 v3.4.0 개발 중 측정한 67ms로 줄었습니다. [측정 조건과 원본 기록](docs/BASELINE.md)은 단일 실행 기준입니다. 원격 경로 확인, 복사·이동, 압축과 일부 저장 작업은 환경에 따라 지연될 수 있습니다.

[시험판 변경 사항](docs/releases/v3.4.0.md) · [전체 변경 기록](CHANGELOG.md) · [구성](docs/ARCHITECTURE.md) · [화면 용어](docs/TERMS.md) · [기여 방법](CONTRIBUTING.md) · [보안 신고](SECURITY.md) · [빌드와 배포](docs/RELEASING.md)

자체 소스는 [MIT](LICENSE)로 배포합니다. PyQt6 포함 배포본에는 GPLv3 및 구성 요소별 라이선스가 적용됩니다. 배포 ZIP의 고지와 소스 목록을 함께 확인하세요.
