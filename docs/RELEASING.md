# PyQuadDir 릴리스 관리

소스 푸시와 사용자용 릴리스는 별도로 확인한다. 이미 릴리스를 제공하는 이 저장소에서 커밋·푸시를 요청받으면 최신 릴리스의 버전·태그·파일도 함께 점검한다. 요청된 게시 범위에서 수행하며, 소스 푸시만 성공한 상태를 릴리스 발행으로 보고하지 않는다.

## 커밋·푸시할 때

1. 작업 트리와 원격 최신 상태를 확인하고 다른 작업자의 변경을 보존한다.
2. `pyquaddir.py`, `q_dir.py`, `build_exe.py`, `version_info.txt`, `README.md`, `CHANGELOG.md`의 버전과 실제 변경을 대조한다.
3. GitHub 최신 릴리스·태그·첨부 실행 파일의 버전을 확인한다. 배포할 기능·수정이 릴리스보다 앞서 있으면 새 버전의 릴리스를 함께 준비한다. 문서만 바뀌었으면 그 사실과 기존 실행 파일 유지 여부를 구분한다.
4. 검증·빌드·릴리스가 미완료라면 완료 상태와 남은 작업을 따로 보고한다. 릴리스가 게시된 뒤에는 배포된 파일을 같은 버전으로 조용히 교체하지 않는다. 바이트가 바뀌면 새 버전을 사용한다.

## 새 버전 발행

1. 변경 기록과 `docs/releases/vX.Y.Z.md`를 작성한다. 사용자에게 필요한 수정 사항, 호환성·제한, 설치 방법, 첨부 파일을 적는다.
2. 테스트와 GUI 자체 검사는 별도 프로필에서 실행한다. 사용자 설정·탭·즐겨찾기와 실행 중인 앱을 보존한다.
3. `python build_exe.py --system-msvc-runtime --no-open`으로 Windows x64 실행 파일을 빌드한다. 같은 환경에서 `python build_exe.py --system-msvc-runtime --onedir --no-open`으로 ZIP용 폴더도 만든다. 빌드가 끝나면 실제 파일 버전, GUI 자체 검사, PyInstaller 구성과 SHA-256을 확인한다.
4. 아래 배포 파일을 준비한다. 개인 설정·로그·이전 실행 파일·자격 증명은 포함하지 않는다.
   - `PyQuadDir.exe`: 사용자용 Windows x64 실행 파일.
   - `PyQuadDir-vX.Y.Z-Windows-x64.zip`: 실행 파일과 `_internal` 폴더, 프로젝트 라이선스, 포함 구성 요소의 라이선스 고지, 설치 안내.
   - `PyQuadDir-vX.Y.Z-sources.zip`: 같은 버전의 앱 소스·빌드 안내와 제3자 대응 소스의 보존본 주소와 개별 파일 목록. 출처 URL·버전·SHA-256도 보존한다.
   - `SHA256SUMS.txt`: 공개하는 실행 파일과 ZIP의 실제 SHA-256.
5. 검증한 소스·문서를 커밋·푸시한 뒤 해당 커밋에 `vX.Y.Z` 태그를 만든다. 기존 태그를 이동하거나 강제로 덮어쓰지 않는다.
6. 태그와 릴리스 노트를 사용해 GitHub 릴리스를 만들고 배포 파일을 첨부한다. `latest` 지정은 실제 최신 정식 버전에만 적용한다.
7. 공개 릴리스 페이지에서 태그가 가리키는 커밋, 릴리스 노트, 자산 이름·크기·해시와 README 다운로드 링크를 확인한다. 원격 파일을 확인한 뒤에 발행 완료로 보고한다.

## v3.5.0 게시 전 확인

- CPython 3.11.9의 SQLite 3.45.1을 사용한다. 빠른 검색에 필요한 `_sqlite3.pyd`와 `sqlite3.dll`을 빌드 환경 원본과 대조하고 기존 구성 요소의 검증도 유지한다.
- Windows ZIP과 소스 ZIP의 `source-manifest.json`이 같은 릴리스 커밋을 가리키는지 확인한다. 공개한 두 실행 파일은 별도 프로필로 다시 실행한다.

## v3.4.0 게시 전 확인

GitHub의 새 Windows 실행 환경에서 tests/test_windows_portable.py가 별도 빌드 폴더에 ZIP을 만들어 첫 창을 측정한다. 로컬에서는 배포 ZIP의 해시와 실행을 확인한다. 단일 EXE와 ZIP 내부 구성 파일을 모두 대조하며 두 실행 파일의 해시는 source-manifest.json에 각각 기록한다.

Windows 전체 테스트와 두 진입점의 GUI·메뉴 자체 검사, 전후 측정, 독립 검토, 사용자 PC의 4분할·검색 확인을 마친다. 새 Windows 사용자 환경에서 ZIP으로 실행해 첫 창이 3초 안에 열리는지 확인한다. 기존 v3.3.0 자산은 계속 보존한다.

[PyQt의 배포 조건](https://www.riverbankcomputing.com/software/pyqt/intro/)과 [GPLv3 6(d)](https://gcc.gnu.org/onlinedocs/libstdc%2B%2B/manual/appendix_gpl.html)를 고려해 바이너리 옆에 앱 소스와 구성 요소 소스의 직접 다운로드 경로를 명시한다. 같은 조건으로 소스를 계속 내려받을 수 있어야 한다.
[기존 대응 소스 ZIP](https://github.com/shinjaehyun20/PyQuadDir/releases/download/v3.3.0/PyQuadDir-v3.3.0-sources.zip)의 upstream 폴더를 재사용한다. 기존 앱 코드는 v3.4.0 소스의 대체물이 아니다.
버전과 해시 목록은 두 ZIP의 `source-manifest.json`에 있다. 기존 ZIP 2개와 소스 20개를 확인하고 DLL·PYD 56개는 기존 EXE와 바이트 단위로 비교한다. 뷰어에 추가된 8개는 PyQt6 6.11.0과 PyQt6-Qt6 6.11.2 설치 파일 및 휠의 RECORD 해시와 대조한다. 구성 요소 또는 고지가 달라지거나 보존본 접근이 끊기면 게시 전 새 대응 소스를 준비한다.

기본 뷰어는 전용 시험 프로필에서 `PyQuadDir.exe --engine qt --self-test-gui --profile-dir <시험폴더> --self-test-viewer <파일경로>`로 검사한다. 시험 폴더의 `viewer.json`에서 쪽 수와 변환 메시지를 확인하고 `viewer.png`를 열어 화면을 확인한다. PPTX·DOCX는 LibreOffice, HTML·CSS는 Edge 또는 Chrome이 설치된 PC에서 페이지 출력을 점검한다. 시험 화면에는 문서 내용이 나오므로 공개 자료만 배포에 사용한다.

## Windows 빌드 기준

- CPython 3.11.9, Windows x64
- PyQt6 6.11.0, PyQt6-Qt6 6.11.2, PyQt6-sip 13.13.0
- PyInstaller 6.16.0, pyinstaller-hooks-contrib 2025.9
- olefile 0.47, pywin32 311
- Microsoft Visual C++ v14 x64 Runtime 14.44.35211.0 이상은 사용자 시스템에서 제공한다. 배포 파일은 Microsoft 런타임 DLL과 설치 프로그램을 포함하거나 자동 설치하지 않는다.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install PyQt6==6.11.0 PyQt6-Qt6==6.11.2 PyQt6-sip==13.13.0 PyInstaller==6.16.0 pyinstaller-hooks-contrib==2025.9 olefile==0.47 pywin32==311 pytest
.\.venv\Scripts\python.exe -m pytest -ra
.\.venv\Scripts\python.exe build_exe.py --system-msvc-runtime --no-open
.\.venv\Scripts\python.exe build_exe.py --system-msvc-runtime --onedir --no-open
$env:QT_QPA_PLATFORM = 'offscreen'
.\dist\PyQuadDir.exe --engine qt --self-test-gui --self-test-menu --profile-dir .\test-profile
Get-FileHash .\dist\PyQuadDir.exe -Algorithm SHA256
# v3.3.0 Windows ZIP과 소스 ZIP이 담긴 폴더를 지정한다.
.\.venv\Scripts\python.exe tools/package_windows.py .\previous-release
# 포터블 ZIP을 풀고 별도 데스크톱에서 창 생성과 종료를 확인한다.
.\.venv\Scripts\python.exe tools/windows_smoke.py .\unpacked\PyQuadDir.exe
```

메뉴 자체검사 결과는 지정한 프로필의 `menu-selftest.json`에서 확인한다. 테스트용 폴더 안에서 두 진입점의 생성 명령을 실제로 실행하며, 배포 ZIP에서 꺼낸 EXE에도 같은 검사를 적용한다. 제3자 라이브러리를 수정한 경우 해당 프로젝트 소스의 빌드 안내에 따라 라이브러리를 먼저 빌드·설치하고, 앱을 다시 패키징한다. 배포 ZIP의 라이선스와 소스 아카이브를 함께 유지한다.
