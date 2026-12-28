# PyQuadDir Project Status

- **Project ID**: `pyquaddir`
- **Workspace**: A local clone of this repository.
- **Windows executable**: `dist/PyQuadDir.exe`; desktop shortcuts should target the chosen local copy.
- **GitHub Repository**: `https://github.com/shinjaehyun20/PyQuadDir` (Public, MIT License)
- **Source Version**: `v3.6.8` (로컬 빌드)
- **Status**: `ACTIVE`; source publication and Windows binary releases are tracked separately.

## v3.6.8 이름 열 직접 너비 조절·드래그 패널 맞교환·단일 패널 순서 (2026-12-28)

- 파일 목록 `이름` 열을 직접 크기 조절 가능(`Interactive`) 상태로 전환하고 자동 채움(최소 180px), 좁은 6분할(`3×2`) 저장, 전 탭/패널 동기화, 헤더 우클릭 초기화(`이름 열 내용에 맞추기`·`컬럼 너비 자동 맞춤(초기화)`)를 추가
- 파란 패널 헤더 버튼을 다른 패널로 끌어다 놓는 드래그 앤 드롭 패널 순서 맞교환 및 헤더 드롭다운 이동 기능 추가
- `quad`·`4h`·`3x2`·`4x2`·`2h`·`2v`·`3_left`·`3_top` 모든 레이아웃이 단일 패널 순서(`viewport_grid_order`)를 공유하도록 통합

## v3.6.7 8패널 지연 생성·보드 전환·스왑·3×2/4×2 및 전체 탭 검색 (2026-12-23)

- 지연 생성 8패널 엔진(`#1~#8`), `보드1 (#1~4)` / `보드2 (#5~8)` 전환(``Ctrl+` ``), `Ctrl+Alt+1~8` 패널 점프, 패널 헤더 드롭다운 `이 자리에 다른 패널 보기 (스왑)` 및 `4+4` 하위 호환 저장
- `6분할 (3×2 격자)` (`Ctrl+7`), `8분할 (4×2 격자)` (`Ctrl+8`) 및 4/6/8패널·보드 2 업무 프리셋 검증/복원
- `Ctrl+F` (`파일 찾기`)에 `현재 패널의 열린 모든 탭` / `전체 패널의 열린 모든 탭`(미생성 `#5~#8` 포함, 중복·상위/하위 경로 자동 병합) 추가

## v3.6.6 같은 패널 형제 탭 파일 드롭 및 패널 간 탭 이동 (2026-12-22)

- 같은 패널 내 형제 탭 헤더에 파일을 끌어다 놓아 활성 탭을 유지한 채 이동/복사(`ExplorerDropTabBar`, 볼륨 기반 자동 판별·`Ctrl`/`Shift`·우클릭 드래그 메뉴·가장자리 자동 스크롤·5대 안전 가드·`G:` 비동기 큐 라우팅)
- 파일 우클릭·상단 전송 메뉴에 `같은 패널 다른 탭` 섹션 추가(`다른 탭/패널로 복사` · `다른 탭/패널로 이동`, 중복 폴더명 자동 구분)
- 탭 헤더를 다른 패널(`#1~#4`)로 드래그하거나 탭 우클릭 → `다른 패널로 탭 이동`으로 탭 자체 이동 지원(보기·정렬·그룹·히스토리·필터 보존, 잠긴 탭 차단, 패널 밖 드롭 시 기존 `독립 창으로 분리` 유지)

## v3.6.5 즐겨찾기 Google 시트 바로 열기 (2026-12-22)

- 상단 즐겨찾기 바에 Google 시트 URL(`https://docs.google.com/spreadsheets/d/...`)과 `.gsheet`/`.gdoc`/`.gslides` 파일을 등록해 클릭 시 로그인된 기본 브라우저에서 바로 열기 지원(`시트 추가` 버튼, 관리 창 `Google 시트 추가`, 파일 우클릭 `즐겨찾기에 추가 (Google 시트)`)
- `.gsheet` 내부 JSON(`url`, `doc_id`, `resource_id`)에서 웹 URL 자동 추출 및 에메랄드 강조 버튼·우클릭 `링크/경로 복사`·`파일 위치 폴더 열기` 제공(기존 폴더 즐겨찾기 100% 하위 호환, EXE 용량 증가 없음)

## v3.6.4 열려 있는(잠긴) 파일 이동 경고 및 사전 차단 (2026-12-22)

- 드래그 앤 드롭 이동(`_on_files_dropped`) 실패 시 상태 표시줄 덮어쓰기로 무반응처럼 보이던 문제를 `QMessageBox.warning` 경고 창과 같은 폴더 이동 안내 메시지로 수정
- 대기열 전송(`Transfers`) 실패 시에도 완료 문구 대신 실패 건수·성공 건수와 안내 경고 창을 표시하도록 개선
- 이동 직전 Windows `DELETE` 권한 잠금 확인(`check_move_unlocked`)을 추가해 다른 드라이브 이동 시 잠긴 파일이 대상 폴더에 복사본만 남고 실패하는 현상을 사전 차단

## v3.6.3 마크다운 미리보기·분할 편집 UI 다듬기 (2026-12-22)

- `AdaptiveStackedWidget`을 `QVBoxLayout` `show`/`hide` 기반으로 교체해 `QStackedLayout`의 `heightForWidth` 무시로 인한 문단·목록 카드 세로 부풀음(63px→자연 높이) 제거
- 목록 번호·불릿(`1.`, `•`)과 본문의 상단·기준선 정렬 통일, 에디토리얼 문서 시트(`MdDocumentSheet`), 우측 본문 편집 연동 시 중복 좌측 `[원문]`·모드·저장 버튼 숨김 처리
- 우측 편집기(`DocumentEditPane`) 헤더/하단 통합 바(상태 배지+버튼 1행, 잘림 방지)·다크/라이트 테마 일괄 적용(`DocEditModeTabs::pane` 흰 테두리 제거) 및 분할 핸들 색상 개선

## v3.6.2 마크다운 편집 입력 끊김 수정 (2026-12-22)

- 마크다운(`.md`/`.markdown`) 본문 편집 시 키 입력마다 `DocumentView.display(draft=True)`가 동기적으로 캔버스를 재생성하던 문제를 `650ms` 디바운스(`_md_draft_timer`)와 포커스 복원으로 해결
- `원문 코드` 모드에서 숨겨진 미리보기 캔버스 재생성을 건너뛰고(`_live_canvas_stale`) 모드 전환 시 1회 반영하도록 개선, `분할` 모드 스크롤 위치 보존 및 디바운스 `500ms` 조정
- `AutoHeightPlainTextEdit._adjust_height()`에 높이 변경 여부 조건을 추가해 같은 줄 입력 시 불필요한 레이아웃 재계산 제거

## v3.6.1 무핸들 자동 새로고침 개선 (2026-12-22)

- 내부 편집·사본 저장 누락 3곳(`doc_editor.saved`, 마크다운 `Ctrl+S`, Excel `셀 수정 사본`)을 `AutoRefreshCoordinator.notify_file_mutated()`로 연결해 변경 폴더 활성 탭만 선택·스크롤 유지 즉시 갱신(비활성 탭은 활성화 시점 지연 갱신)
- `QFileSystemWatcher` 상시 핸들 점유 없이 `os.scandir` 1패스 즉시 종료 시그니처로 창 복귀 즉시 점검 및 로컬 `2.5초` / `G:\`·UNC `6초` 주기 점검(이름 바꾸기·드래그·팝업 조작 중 갱신 유예)
- 뷰어·편집기 외부 변경 3분기 처리(읽기 전용 `300ms` 안정화 자동 리로드 / 입력 포커스 시 보류 배너 / `dirty` 상태 주황 경고 배지 및 자기 저장 2초 억제)

## v3.6.0 개선 버전 (2026-12-21)

- 즐겨찾기 바 기본 표시(`True`) 및 토글 플래그 영구 보존(`Ctrl+Shift+B`), 패널 그룹 버튼·탭 세로 높이 28px+ 확장
- `더 보기 ▼` 숨은 버튼 무반응 및 서브메뉴 4종(`다른 패널로 전송`/`압축 및 해제`/`정렬`/`드라이브`) 비활성 수정, 상단 테마 토글 복원, Fusion + `QPalette` + Win32 DWM 다크 타이틀바 + 뷰어 다크 배경
- `SHGetImageList` 고해상도 아이콘(128px+)·락-프리 캐시(`_resolved_icons`)·임시 배지 자동 업그레이드 + `WrapAnywhere` 2~3줄 파일명 Delegate, `임시 보관함` 개편 및 상단 배지·드롭존
- PPTX/HWPX(한글)/DOCX/HTML 공통 스마트 표 + 하단 `선택한 셀 상세 편집` 창(문단 1:1 서식 보존), HTML `[문구·표 편집 | HTML 코드]` 보존 편집, 비모달 인라인 찾기/점프/선별 치환, HWP 가로 2분할
- **검증 및 빌드**: pytest `230 passed, 1 skipped, 0 failed` (`tests/test_v36_improvements.py` 10건 포함), `dist/PyQuadDir.exe` (`41.57 MB`, 파일 버전 `3.6.0.0`, SHA-12 `20751C6EA3C4`), 작업표시줄·바탕화면·앱모음 바로가기 3종 연결 확인(구버전 `v2.5.1` 바로가기는 `dist/99.old/`로 보관 이동)

## [v3.5.0 정식 버전](docs/releases/v3.5.0.md)

- **빠른 검색**에서 자주 쓰는 폴더를 등록하고 파일명이나 문서 본문을 검색할 수 있습니다. 기본값은 파일명만 색인합니다.
- **파일 찾기**에 크기 단위와 검색 조건 예시를 추가했습니다. 결과는 수정일, 유형, 크기, 위치별로 정렬할 수 있습니다.
- **Google Drive 공유 문서함**에서 PC에 연결된 공유 폴더를 이름으로 찾아 엽니다.
- **납품 비교·전송**에서 최근 납품본과 파일 내용을 대조하고 선택한 문서만 복사합니다.
- 분리한 탭의 내용이 보이도록 고치고 원래 패널로 돌아가는 버튼을 추가했습니다. 열 너비를 직접 조절한 값도 저장합니다.

## v3.4.0 정식 버전

[파일 작업](README.md#문서-비교와-작업-바구니)에는 작업 바구니, 판본 지정, 문서 본문 비교, 저장한 검색, 전송 대기열과 이력 복구가 있습니다. [복구 범위](docs/WORKSPACE.md)를 참고하세요.

Qt에서 [업무 프리셋](README.md#업무별로-패널과-폴더-저장하기)으로 가로 한 줄을 포함한 7가지 배치와 각 패널의 폴더 탭을 저장할 수 있습니다. 하위 폴더 검색, 백그라운드 폴더 읽기, 한 줄 툴바와 열 설정도 지원합니다.
[이전 버전과 같은 조건에서 측정한 결과](docs/BASELINE.md)를 참고하세요.
[v3.4.0 다운로드](https://github.com/shinjaehyun20/PyQuadDir/releases/tag/v3.4.0)와 [버전별 안내](docs/releases/v3.4.0.md)를 확인하세요. 아래 항목은 각 버전 발행 당시의 기록입니다.

## v3.3.0 changes

- Use the same six New commands from the Qt toolbar and the clicked pane. File, folder, archive and multi-selection menus offer actions for the current selection.
- [Release notes and downloads](docs/releases/v3.3.0.md)

## v3.2.0 changes

- Preserve all selected files when dragging in table, tile and icon views; keep multi-selection on right click.
- Consume address-bar Enter events so navigation stays in the requested directory; select pasted file paths without launching them.
- Add Qt tools for batch rename/undo, folder comparison and selective copy, folder size, checksums, duplicate search, list export, flat view, tab duplication/locking and quick navigation.
- Keep the existing archive core and profile isolation. In v3.2.0 these tools ran synchronously.
- See [README](README.md) for usage and limitations and [CHANGELOG](CHANGELOG.md) for changes. GitHub's latest downloadable executable may have a different version from the source.

## Summary of Capabilities (v3.1.0)
- **보안 및 트랜잭션 아카이브 코어 (archive_safe_core.py)**: `overwrite=True` 및 `os.replace` 전면 제거, 첫 바이트 쓰기 전 전수 검사(`inspect_archive_entries`: 상위 경로 탈출, 드라이브 문자, UNC, NTFS ADS, Windows 예약명, 끝 공백/점, 대소문자 중복, 심볼릭링크/Junction/Reparse 차단), 임시 스테이징 후 원자적(`os.rename`) 게시, 공유 쓰기 경합 시 게시 전 스테이징 식별자(`src_id`) 대조 커널 핸들 기반 롤백(`_delete_by_verified_handle`).
- **다크 모드 세부 정보 창 명암비 개선**: `InspectorPane` 내 `InspectorTitleLabel`, `InspectorMetaLabel`, `InspectorPreviewLabel` 오브젝트명 추가 및 고대비 팔레트(`#38BDF8` 다크 / `#1E3A8A` 라이트) 적용 (WCAG AA ≥ 4.5:1 준수).
- **좁은 패널 흰색 탭 바 제거 및 긴 한글 탭·주소창 가독성 확보**: 좁은 패널의 탭 바 배경을 다크 `#0F172A` / 라이트 `#E2E8F0`로 고정, `elide_middle_smart` 중간 생략으로 식별성 보존, 활성 탭 마커(`●`) 및 전체 경로 툴팁, 편집 가능한 주소창(`setReadOnly(False)`).
- **빈 영역 마우스 드래그 다중 선택 (QRubberBand)**: 패널 빈 영역 클릭 드래그 시 고무줄 사각형 선택(QRubberBand) 지원 (기존 파일 D&D 유지).
- **반응형 뷰포트 레이아웃 무손실 보존**: 360px 세로 / 780px 가로 모바일 뷰포트 전환 시에도 `preferred_desktop_layout`을 보존하여 프로그램 재실행 시 4분할 데스크톱 탭/세션 설정 보호.
- **Real-Time Session Restoration & Layout Lock (v2.5)**: Real-time dual-path session persistence (`~/.pyquaddir_config.json` & `.pyquaddir_session.json`) on every folder navigation/tab switch/exit with `resolve_restorable_dir()` parent fallback, `ElidedLabel` (`QSizePolicy.Ignored`) zero-jump layout stabilization, and 50:50 synchronized top/bottom quad splitters (`_on_top_splitter_moved` / `_on_bottom_splitter_moved`).
- **GUI engines**: `PyQt6` with built-in `Tkinter (ttk)` fallback (`--engine tk`). The full add-on UI requires Qt.
- **Virtual Drive (`G:`) Safe Path & Pre-Launch Diagnostics (v2.4)**: Removed `Path.resolve()` distortion via `safe_norm_path()`, added pre-launch magic header & cloud streaming diagnostics (`diagnose_file_health`), and local temp cache bypass execution (`copy_to_local_temp_cache`).
- **Built-in Universal `.xlsx` / `.html` / HEX Viewer (v2.4)**: Zero-dependency `.xlsx` sheet table parser (`parse_xlsx_preview_sheets`), HTML previewer, and smart encoding text reader (`read_text_file_smart`) plus `file:///` URL-encoded address bar navigation (`normalize_user_input_path`).
- **High-Visibility Vector Icon Command Bar (v2.2)**: Custom antialiased 20×20px Windows 11-style color vector icons rendered via `QPainter` (`create_ui_icon`) + full-width Favorites Bar (`⭐`).
- **`Ctrl + Mouse Wheel` Real-Time Zoom (v2.2)**: Smooth 8-stage view transition (`details` → `list` → `content` → `tiles` → `small_icons` → `medium_icons` → `large_icons` → `extra_large_icons` up to 220px).
- **Keyboard-First Navigation (v2.2)**: Full `Enter`/`Return` folder navigation & file execution and `Backspace` parent folder navigation across both `FileTableView` and `FileIconListView`.
- **Portfolio & Marketing Visual Showcase**: Privacy-safe (`Zero-PII`) Hero Banner (`assets/social-preview-banner.png`), animated action GIF (`assets/demo-quad-action.gif`), Dark/Light high-DPI screenshots (`assets/demo-dark.png`, `assets/demo-light.png`), and Mermaid 3-layer system architecture documentation.
- **Standalone Portable Build**: `build_exe.py` builds a standalone zero-install Windows executable (`dist/PyQuadDir.exe`).
