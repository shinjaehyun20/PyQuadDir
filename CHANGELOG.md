# PyQuadDir Changelog

## [v3.6.7] - 2026-12-23

- **8패널 지연 생성 엔진 (`#1~#8`) 및 보드 1/2 전환**: 부팅 시에는 `#1~#4`만 생성해 콜드스타트를 유지하고, `#5~#8`은 최초 진입 시에만 지연 생성(`ensure_pane`)합니다. 상단 툴바의 `보드1 (#1~4)` / `보드2 (#5~8)` 버튼(``Ctrl+` ``)과 `Ctrl+Alt+1~8` 직접 점프로 8개 업무 패널을 오갈 수 있습니다(미열람 `#5~#8` 설정·별칭·밀도·탭 별칭·스크롤 위치 무손실 보존, `4+4` 하위 호환 저장).
- **패널 헤더 드롭다운 스왑 (`이 자리에 다른 패널 보기`)**: 기존 패널 헤더 메뉴에서 화면 내 패널 맞교환, 백그라운드 패널 호출, `기본 보드 배치(#1~#4)로 정렬`을 제공합니다.
- **`6분할 (3×2 격자)` (`Ctrl+7`) 및 `8분할 (4×2 격자)` (`Ctrl+8`)**: 상·하 행 동시 3열/4열 스플리터 및 열 너비 동기화를 지원하며, 업무 프리셋 스키마(`pyquaddir_presets.py`)도 4/6/8패널 및 보드 2 `active` 인덱스를 모두 지원합니다.
- **`Ctrl+F` 다중 탭 검색 범위 확장**: `어디에서 찾을까요?` 드롭다운에 `현재 패널의 열린 모든 탭 (하위 포함)`(`scope=3`)과 `전체 패널의 열린 모든 탭 (하위 포함)`(`scope=4`)을 추가했습니다. 중복 및 상위/하위 포함 경로를 자동 병합하고, `scope=4`에서는 미생성 `#5~#8` 탭 경로도 위젯 생성 없이 함께 검색합니다.

## [v3.6.6] - 2026-12-22

- **같은 패널 내 형제 탭으로 파일 직접 이동/복사 (`ExplorerDropTabBar`, P0)**: 활성 탭을 벗어나지 않은 채 파일을 같은 패널의 다른 탭 헤더에 끌어다 놓으면 즉시 이동/복사됩니다(동일 드라이브 기본 이동, 타 드라이브 기본 복사, `Ctrl`=복사, `Shift`=이동, 우클릭 드래그 미니 메뉴). 탭 넘침 시 좌/우 가장자리 자동 스크롤, 다크/라이트 오버레이 및 마우스 무간섭 플로팅 배지, 5대 안전 차단 가드(활성 탭·비폴더 탭·동일 폴더·순환 경로·Google 문서 바로가기 타 볼륨)와 `G:` 비동기 큐 강제 라우팅을 지원합니다.
- **우클릭·툴바 `같은 패널 다른 탭` 서브메뉴 확장**: 파일 우클릭 및 상단 전송 메뉴에 `다른 탭/패널로 복사` · `다른 탭/패널로 이동`을 추가해 스크롤 밖 탭도 1클릭으로 전송할 수 있습니다. 중복 폴더명은 상위 폴더 경로로 자동 구분합니다.
- **탭 → 다른 패널 드래그·우클릭 이동 (`Work.move_tab_to_pane`)**: 탭 헤더를 끌어 표시 중인 다른 패널(`#1~#4`) 위에 놓거나 탭 우클릭 → `다른 패널로 탭 이동`을 누르면 독립 창으로 떼지 않고 해당 패널의 탭으로 바로 이동합니다(보기 방식·정렬·그룹·히스토리·필터 보존, 잠긴 탭 차단, 마지막 탭 이동 시 상위 폴더 보호 탭 유지). 모든 패널 밖으로 끌어 놓았을 때만 기존 `독립 창으로 분리`가 동작합니다.

## [v3.6.5] - 2026-12-22

- **즐겨찾기 Google 시트 바로 열기 (`안 1`)**: 상단 즐겨찾기 바에 Google 시트 URL(`https://docs.google.com/spreadsheets/d/...`)과 Google Drive 바로가기(`.gsheet`, `.gdoc`, `.gslides`) 파일을 등록하고, 클릭 시 로그인된 기본 브라우저에서 바로 엽니다(파일을 앱에서 중복 편집해 꼬이는 문제 없이 가볍게 유지).
- **등록 경로 3종**: 상단 즐겨찾기 바의 `시트 추가` 버튼, `즐겨찾기 편집` 창의 `Google 시트 추가` 버튼, `.gsheet` 파일 우클릭 `즐겨찾기에 추가 (Google 시트)` 메뉴를 지원합니다.
- **URL 자동 추출 및 우클릭 메뉴**: `.gsheet` JSON의 `url`/`doc_id`/`resource_id`에서 웹 URL을 자동 추출하며, 에메랄드 강조 버튼 우클릭으로 `기본 브라우저에서 열기`·`링크/경로 복사`·`파일 위치 폴더 열기`·`이 즐겨찾기 삭제`를 제공합니다. 기존 폴더 즐겨찾기와 완전 호환됩니다.

## [v3.6.4] - 2026-12-22

- **열려 있는(잠긴) 파일 드래그 이동 무반응 수정 (`P0`)**: 드래그 앤 드롭 이동(`_on_files_dropped`) 실패 시 비동기 새로고침으로 상태 표시줄이 덮여 아무 반응이 없던 문제를 `QMessageBox.warning` 안내 팝업으로 해결했습니다. 같은 폴더에 놓아 이동하지 않은 경우에도 `"이미 같은 폴더에 있어 이동하지 않았습니다."` 안내를 표시합니다.
- **대기열 이동 실패 알림 추가 (`P0`)**: 폴더·다중 파일·`8 MB` 이상 파일 이동이 대기열(`Transfers`)에서 실패할 때 완료 문구 대신 실패 건수·성공 건수와 안내 경고 창을 표시하고 대기열 창을 앞으로 띄웁니다.
- **교차 드라이브 이동 전 잠금 사전 차단 (`P0`)**: `check_move_unlocked()`가 이동 직전에 Windows `DELETE` 권한으로 파일 잠금(`WinError 32/33`)을 먼저 확인해, 열린 파일을 다른 드라이브로 옮길 때 복사본만 대상 폴더에 남는 현상을 막고 한글 조치 안내(`format_transfer_error`)를 반환합니다.

## [v3.6.3] - 2026-12-22

- **문단·목록 카드 세로 여백 정상화**: `AdaptiveStackedWidget`을 `QWidget` + `QVBoxLayout`(`show`/`hide`) 기반으로 변경해 `QStackedLayout`이 `heightForWidth()`를 무시하면서 생기던 과도한 카드 높이(1줄 문단 `63px` 등)를 제거했습니다.
- **목록 번호·불릿 기준선 정렬 및 에디토리얼 시트**: `1.`, `2.`, `3.`, `•` 마커와 본문을 상단·기준선에 맞춰 정렬하고 `MdDocumentSheet` 문서 카드로 가독성을 다듬었습니다. 우측 본문 편집 창이 열리면 좌측의 중복 `[원문]`·모드·저장 버튼을 숨기고 `실시간 미리 보기 · 우측 편집 반영` 배지만 표시합니다.
- **분할 편집 창 레이아웃·다크 모드 정비**: `DocumentEditPane`에 고정폭 한글/코드 폰트, 헤더(`DocEditHeader`), 상태 배지와 버튼을 1행에 묶은 하단 바(`DocEditFooter`, 잘림 방지)를 적용하고, 다크 모드에서 탭·에디터 외곽의 흰 테두리를 제거했습니다. 분할 핸들 색상을 부드럽게 다듬었습니다.

## [v3.6.2] - 2026-12-22

- **마크다운 초안 미리보기 디바운스 (`P0`)**: `.md`/`.markdown` 문서 본문 편집 시 글자 입력마다 `DocumentView.display(..., draft=True)`가 미리보기 캔버스를 동기적으로 재생성하던 문제를 `650ms` 단일 샷 타이머(`_md_draft_timer`)로 분리했습니다. 입력 중 포커스를 유지하고 `원문`/`미리 보기` 전환 직전에 대기 중인 초안을 즉시 반영합니다.
- **숨겨진 `원문 코드` 캔버스 재생성 생략 (`P0`)**: `MarkdownLiveEditorWidget`의 `원문 코드` 모드에서는 보이지 않는 라이브 캔버스를 재구성하지 않고 `_live_canvas_stale` 플래그로 지연 표시했다가 `바로 편집`·`분할` 전환 시 1회만 재생성합니다. 원문 입력 디바운스를 `300ms`에서 `500ms`로 완화했습니다.
- **스크롤 위치·포커스 보존 및 레이아웃 재계산 완화 (`P1`)**: `분할` 모드 등 재생성 시 세로 스크롤 위치를 복원하고(`_restore_live_scroll`), `raw_editor` 포커스를 유지합니다. `AutoHeightPlainTextEdit._adjust_height()`는 계산된 높이가 현재 높이와 다를 때만 `setFixedHeight()`를 호출합니다.

## [v3.6.1] - 2026-12-22

- **내부 저장 시 선택 폴더 자동 새로고침 (`P0`)**: `doc_editor.saved`(`PPTX`/`HWPX`/`DOCX`/`HTML`/`TXT` 본문·사본 저장), 마크다운 `Ctrl+S`(`_on_md_saved`), Excel `셀 수정 사본` 저장을 공통 `AutoRefreshCoordinator.notify_file_mutated()`로 연결해, 해당 부모 폴더가 열린 활성 탭만 선택·스크롤을 유지한 채 즉시 갱신합니다(`G:\` 등 무관한 패널 재스캔 차단, 비활성 탭은 활성화 시점에 1회 갱신).
- **창 복귀·무핸들 경량 시그니처 펄스 (`P0`+`P1`)**: `QFileSystemWatcher` 상시 핸들 점유 없이 `os.scandir` 1패스 즉시 종료 시그니처(`full`/`large` 분기)로 폴더 핸들 락을 차단하고, 창 활성화 복귀(`applicationStateChanged`/`showEvent`) 즉시 점검 및 로컬 `2.5초` / 클라우드(`G:\`·UNC) `6초` 주기 점검을 적용했습니다. 인라인 이름 바꾸기·드래그·팝업·모달 조작 중에는 갱신을 유예합니다.
- **미리보기 · 편집기 외부 변경 3분기 처리 (`P0`+`P1`)**: 읽기 전용 미리보기는 `300ms` 안정화 후 쪽 번호를 유지하며 자동 리로드하고, 입력 포커스 활성 시에는 보류 배너, 미저장 편집본(`dirty`) 보유 시에는 주황 경고 배지(`최신 파일 다시 읽기` / `내 수정본 유지`)로 덮어쓰기를 차단합니다. 자기 저장 직후 2초 억제 지문으로 이중 리로드를 방지합니다.

## [v3.6.0] - 2026-12-21

- **즐겨찾기 바 기본 표시 및 상태 복원**: 설정 파일에 키가 없을 때 기본 표시(`True`)로 시작하고, 토글 시점의 명시 플래그를 저장해 최소화 종료 뒤에도 숨겨지지 않습니다. (`Ctrl+Shift+B`)
- **패널 그룹 버튼·탭 세로 규격 개선**: 4분할 밀도에 맞춰 헤더 32px·그룹 버튼 및 탭 최소 높이 28px와 닫기 버튼 여백을 확보했습니다.
- **완전한 다크모드 & `더 보기 ▼` 버그 수정**: 숨겨진 툴바 버튼의 `.click()` 무반응을 제거하고 상단 테마 토글 복원, Fusion 스타일 고정, 전체 `QPalette`, Win32 DWM 다크 타이틀바, 뷰어 다크 배경을 적용했습니다.
- **`더 보기 ▼` 서브메뉴 4종 비활성 수정**: `다른 패널로 전송`, `압축 및 해제`, `정렬`, `드라이브` 메뉴의 부모를 숨겨진 툴바 버튼에서 메인 창으로 재배치하고 활성 상태를 보장해 모든 항목이 정상 동작하도록 고쳤습니다.
- **아이콘 보기 고해상도 아이콘·락-프리 캐시·2~3줄 파일명**: `SHGetImageList` 기반 고해상도(128px+) 파일 아이콘과 사전 문자열 절단을 제거한 `WrapAnywhere` 2~3줄 Delegate를 도입했으며, 락-프리 캐시(`_resolved_icons`)와 임시 배지 자동 업그레이드로 동시 4패널 스캔 시 아이콘 불일치를 제거했습니다.
- **임시 보관함 명칭·UX 개편**: `작업 바구니`를 `임시 보관함`으로 개편하고(기존 데이터 호환), 상단 카운터 배지·드래그 앤 드롭 추가 버튼을 제공합니다.
- **통합 뷰어 쉘 · 스마트 표/셀 상세 편집 확대 · HTML 문구·표 편집 · 인라인 찾기/바꾸기**: PPTX/HWPX(한글)/DOCX/HTML 공통 스마트 표와 하단 `선택한 셀 상세 편집` 창을 제공해 긴 셀 내용을 문단 1:1 서식 보존으로 쾌적하게 수정할 수 있으며, HTML `[문구·표 편집 | HTML 코드]` 탭, 비모달 인라인 결과 점프·선별 치환 패널, HWP 가로 2분할을 지원합니다.
- **인라인 편집 마크다운 + Mermaid 뷰어/에디터**: `.md`/`.markdown` 문서에서 `[바로 편집 | 분할 | 원문 코드]` 3모드, 오프라인 벡터 Mermaid(`sequenceDiagram`·`flowchart`) 렌더링, `Ctrl+F`/`Ctrl+H`/`Ctrl+S` 무손실 저장(`.bak` 선백업)을 지원합니다.
- **뷰어 페이지 이동 UX(`P0`) · 창 제어 개선**: `PageJumpSpinBox`(화살표 버튼 제거, 마우스 휠 오동작 차단, `Ctrl+G` 즉시 이동, 외부 `/ N` 총 쪽수 표시, `◀ 이전`/`다음 ▶` 버튼) 및 최소화·최대화 창 버튼을 지원합니다.

## [v3.5.0](docs/releases/v3.5.0.md) - 2026-12-14

- **빠른 검색**에서 자주 쓰는 폴더를 등록하고 파일명이나 문서 본문을 검색할 수 있습니다. 기본값은 파일명만 색인합니다.
- **파일 찾기**에 크기 단위와 검색 조건 예시를 추가했습니다. 결과는 수정일, 유형, 크기, 위치별로 정렬할 수 있습니다.
- **Google Drive 공유 문서함**에서 PC에 연결된 공유 폴더를 이름으로 찾아 엽니다.
- **납품 비교·전송**에서 최근 납품본과 파일 내용을 대조하고 선택한 문서만 복사합니다.
- 분리한 탭의 내용이 보이도록 고치고 원래 패널로 돌아가는 버튼을 추가했습니다. 열 너비를 직접 조절한 값도 저장합니다.

## [v3.4.0](docs/releases/v3.4.0.md) - 2026-12-14

- 여러 패널의 파일을 업무별 바구니에 모아 복사·압축·비교하거나 문구를 바꿀 수 있습니다. 버전 번호와 수정일을 대조하고 승인본을 직접 지정합니다.
- 문서 본문과 Excel 셀의 차이를 좌우로 표시합니다. 내장 뷰어, 편집, 문구 검색과 바꾸기를 지원합니다.
- 검색 조건과 태그, 최근 작업을 저장합니다. Space로 미리보기를 전환하며 마지막 파일 선택·스크롤·쪽 위치를 기억합니다.
- 폴더 이동 연결, 탭 분리, 빈 폴더 구조 복제, 일시정지와 취소가 가능한 전송 대기열을 추가했습니다.
- Qt의 Delete는 앱 휴지통으로 이동합니다. Shift+Delete는 확인 후 영구 삭제합니다. 이력에서 휴지통, 이름 변경 및 백업 후 문구 변경을 복구합니다.

- 레이아웃 메뉴에 업무 프리셋을 추가했습니다. 이름을 붙여 분할 비율과 폴더 탭을 저장하고 전환 직전의 작업으로 돌아갈 수 있습니다.

- 네 패널을 가로 한 줄로 배치하고 패널별 너비를 조절할 수 있습니다. 마지막 배치와 가로 한 줄의 너비 비율을 저장합니다.
- 모바일 패널 스위처 바를 없앴습니다. 작은 창에서는 패널 번호를 눌러 다른 패널로 전환합니다.

- 파일 찾기와 이름 필터를 구분하고 잘라내기, 복사, 붙여넣기, 이름 바꾸기에 아이콘을 추가했습니다.
- 우클릭 첫 메뉴에서 경로를 복사하고 보기 메뉴에서 라이트 모드와 다크 모드를 고를 수 있습니다.

- Ctrl+F로 폴더와 하위 폴더에서 파일 이름이나 텍스트를 찾고 결과 탭에서 위치를 엽니다.
- Qt에서 목록과 썸네일을 나누어 표시합니다. 검색 중 다른 패널을 사용하거나 Esc로 중지할 수 있습니다.
- 상단 도구와 패널 경로를 정리하고 표시 열과 폭을 저장합니다.
- 두 실행 파일을 같은 진입점으로 연결하고 전체 테스트를 Windows CI에 등록했습니다.

---

## [v3.3.0] - 2026-12-01

- Unified the Qt toolbar and context menu for creating folders, TXT, Markdown, HTML, Python and batch files. Fixed the right-click text action passing a Boolean as the proposed name.
- Grouped file actions by selection and clarified the destination of panel transfers and the effect of permanent deletion.
- Included panel and tab naming, folder comparison, change previews and document editing from the Windows desktop build. The Windows launcher forwards its arguments and returns the application's exit code.
- [Windows downloads and usage](docs/releases/v3.3.0.md)

## [v3.2.0] - 2026-11-17

### Fixed
- **Multi-File Move & Drag Selection Preservation (`FileTableView`, `FileIconListView`, `TkDirectoryTab`)**:
  - Replaced selection-clearing `setCurrentIndex(idx)` / `setCurrentItem(item)` calls on already-selected items with `QItemSelectionModel.SelectionFlag.NoUpdate` and pre-drag immutable `_drag_paths` snapshots across Details, Content, Tiles, Icons, and List views.
  - Preserved multi-selection on right-click context menus, copied all selected paths (`\n`-joined) on path copy, avoided self-folder drop traps when dropping onto a selected folder, and returned `"break"` on Tkinter `<ButtonPress-1>` multi-item drags.
- **Address Bar Paste & `Enter` Navigation (`AddressLineEdit`, `normalize_user_input_path`, `navigate_to`)**:
  - Consumed `Key_Return` / `Key_Enter` inside `AddressLineEdit` so `QDirMainWindow.keyPressEvent` no longer activates row 0 (`..` parent directory) after focus shifts to the file list.
  - Initialized default focus index to the first non-parent entry (`NoUpdate`) on refresh/focus-in.
  - Stripped quotes, newlines, trailing slashes, `file:///` URIs, and Windows Properties Unicode bidi/zero-width control characters (`\u202a`–`\u202e`, `\u200b`, `\ufeff`); pasting a file path navigates to its leaf parent directory and highlights the file without unexpectedly launching external executables.

### Added
- **Native Explorer Power Tools (`pyquaddir_addons.py` + `🧰 도구 ▾`)**:
  - **Multi-Rename Tool (`Ctrl+M` / multi-select `F2` / Undo `Ctrl+Shift+Z`)**: Prefix/suffix, regex/plain find-replace, `[N]` sequence counter, case/extension transforms, live preview, collision/ADS/reserved-name blocking, and 2-phase UUID staging with 1-click Undo.
  - **Compare & Sync Panes (`Shift+F2`)**: Side-by-side comparison across panes 1–4 by name, size, timestamp, and optional SHA-256 with non-overwriting selective sync copy.
  - **Folder Occupied Size Calculation (`Alt+Shift+Enter`)**: On-demand recursive directory byte/file count calculation rendered directly in `<DIR>` size cells and status summary.
  - **File Checksum & 3-Stage Duplicate Finder (`Ctrl+Shift+H`)**: MD5 / SHA-1 / SHA-256 calculation, clipboard hash verification, and size -> edge-hash -> full SHA-256 duplicate group detection (zero auto-delete).
  - **Export File List (`Ctrl+Shift+E`), Flat View (`Ctrl+B`), Tab Duplicate/Lock (`Ctrl+Shift+K` / `Ctrl+Shift+L`), and Quick Palette (`Ctrl+P`)**.

### Integration fixes and limits
- Guard the original Qt close/rename slots so tab-close signals respect locks and F2/the toolbar route multiple selections to batch rename.
- Protect all ancestor directories during add-on writes on Windows; reject junctions and keep destination files exclusive during selective copy. Failed copies delete only their own open file handle.
- Use full Windows file identities when excluding hard links from size and duplicate calculations.
- Add native Qt drag/drop and write-safety regressions; keep the archive core unchanged.
- Add-on writes require Windows. Recursive scans and hashes currently run synchronously; source publication does not publish a new downloadable executable.
- Match installation requirements and the packager to the actual PyQt6 engine; document supported `--engine qt` / `--engine tk` options and keep the Windows version resource in source control.
- Restrict only PyInstaller's child-process PATH to Windows and Python directories, preventing unrelated ICU DLLs from entering the executable. Keep the caller's environment and system-runtime policy unchanged.
- Unregister mock GUI exit callbacks before resetting test profiles, so interpreter shutdown cannot save test folders into a user's settings.

---

## [v3.1.1] - 2026-11-05

### Fixed
- Save detached session snapshots on Qt shutdown without reading deleted widgets.
- Restore saved window geometry; keep the supported minimum height at 420px.
- Keep long filenames readable in the Inspector and preserve pane state when closing it.
- Align Windows executable metadata and the application title with v3.1.1.

### Documentation
- Add direct Windows download, first-run steps and local-settings/privacy guidance.
- Make the Inspector regression fixture independent of a developer-specific path.

---

## [v3.1.0] - 2026-11-05

### Added
- **Safe Transactional Archive Core (`archive_safe_core.py`)**:
  - Pre-write full inspection (`inspect_archive_entries`) guarding against directory traversal (`..`), absolute/drive/UNC paths, NTFS Alternate Data Streams (`:`), Windows reserved device names (`CON`, `PRN`, `AUX`, `NUL`, `COM1-9`, `LPT1-9`), trailing dots/spaces, case-insensitive collisions, and symlink/junction escapes.
  - Zero-overwrite architecture: Completely eliminates `overwrite=True` execution paths and `os.replace` calls.
  - Kernel-handle verified rollback (`_delete_by_verified_handle` via Win32 `CreateFileW` + `GetFileInformationByHandle` + `SetFileInformationByHandle`) ensuring other writers' files are never unlinked during race conditions.
- **Empty Pane RubberBand Marquee Selection**:
  - Dragging over empty space in `FileTableView` and `FileIconListView` triggers `QRubberBand` multi-item selection while preserving file Drag & Drop.
- **Verification Test Suite (`tests/test_q_dir_v31.py`)**:
  - 17 comprehensive synthetic environment test suites (TC-01 ~ TC-17) covering encoding, collision, rollback, and permission constraints.

### Changed
- **InspectorPane Dark/Light Contrast Optimization**:
  - Added explicit QObject IDs (`InspectorTitleLabel`, `InspectorMetaLabel`, `InspectorPreviewLabel`) with high-contrast styling (`#38BDF8` dark / `#1E3A8A` light), achieving full WCAG AA (≥ 4.5:1) compliance and eliminating black-on-dark text artifacts.
- **Narrow Pane Tab Bar & Address Bar Usability**:
  - Fixed tab bar background rendering artifacts on narrow panels with `#0F172A` (dark) and `#E2E8F0` (light) styling.
  - Introduced `elide_middle_smart` to retain distinguishable prefixes and suffixes for long Korean folder names.
  - Added active tab indicator (`●`), full path tooltips, and permanently editable address bars (`setReadOnly(False)`).
- **Responsive Viewport Layout Lock**:
  - Preserved `preferred_desktop_layout` during narrow viewport (360px vertical / 780px horizontal) adaptations so desktop 4-quad multi-tab sessions are never overridden on restart.

---

## [v2.5.0] - 2026-10-23

### Added
- Real-time dual-path session persistence (`~/.pyquaddir_config.json` & `.pyquaddir_session.json`).
- `resolve_restorable_dir()` parent fallback for invalid/unmounted paths.
- Synchronized 50:50 top and bottom quad splitters (`_on_top_splitter_moved` / `_on_bottom_splitter_moved`).

### Fixed
- `ElidedLabel` (`QSizePolicy.Ignored`) zero-jump layout sizing on dynamic folder navigation.

---

## [v2.4.0] - 2026-10-22

### Added
- Virtual cloud drive (`G:`) safe normalization (`safe_norm_path`).
- Built-in lightweight zero-dependency `.xlsx` sheet viewer and HTML previewer.
- Pre-launch magic header and file health diagnostics (`diagnose_file_health`).

---

## [v2.2.0] - 2026-10-22

### Added
- Windows 11 antialiased vector command bar icons rendered via `QPainter`.
- `Ctrl + Mouse Wheel` 8-stage smooth zoom (details to 220px extra-large icons).
- Keyboard-first navigation (`Enter`/`Return` to execute/enter, `Backspace` to ascend).

---

## [v2.0.0] - 2026-10-22

### Added
- Complete UI overhaul with 8 view modes and live inspector.

---

## [v1.0.0] - 2026-10-22

### Initial Release
- 4-quad multi-tab file explorer for Windows desktop with dual Qt/Tkinter engine support.
