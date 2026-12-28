#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""
PyQuadDir Desktop Explorer (Quad-View File Manager for Windows)
================================================================
[v3.1 보안·무결성·트랜잭션 아카이브 엔진 & 프로필 격리/호환 패치 (기준본 v3.0 B3810E3827B1)]
1. [사전 전수 검사 (Pre-Write Full Inspection)] 첫 바이트 쓰기 전 ZIP·TAR 모든 엔트리 및 대상 경로 검증:
   - 상위 경로 탈출(`..`), 드라이브 문자(`C:\`, `C:rel`), 루트/절대 경로(`/absolute.txt`, `\absolute.txt`),
     UNC 네트워크 경로(`\\server\share`, `//server/share`), NTFS 대체 데이터 스트림(`file.txt:stream`, `::$DATA`),
     Windows 예약 장치명(`CON`, `PRN`, `AUX`, `NUL`, `COM1~9`, `LPT1~9`, 확장자 포함 `NUL.txt`),
     세그먼트 끝 공백/점(`file.txt `, `file.`, `dir./a`), 제어 문자 및 금지 특수문자를 100% 사전 차단합니다.
   - 아카이브 내부 심볼릭/하드 링크·FIFO·디바이스·Reparse 속성(ZIP `S_ISLNK`/`0x400`, TAR `issym`/`islnk`/`isdev`)과
     대상 폴더 트리의 기존 심볼릭 링크·Windows Junction(`mklink /J`)·Reparse Point를 모두 탐지해 차단합니다.
   - 아카이브 내부 대소문자 무시 중복(`Report.txt` vs `report.txt`), 파일↔폴더 경로 충돌, 대상 폴더 내 기존
     파일/디렉터리(대소문자 무시 포함) 충돌을 첫 쓰기 전에 차단합니다.
   - 파이썬 경로 검증을 우회하는 외부 추출기(`7z`, `tar`) CLI 폴백을 기본 비활성화했습니다.
2. [기본 덮어쓰기 금지 & 전용 스테이징(Staging) 추출 후 원자적 반영]:
   - 기본값(`overwrite=False`)으로 기존 파일·폴더 변경 및 덮어쓰기를 절대 금지합니다.
   - 전용 임시 스테이징 폴더에 먼저 추출·검증한 뒤 대상 폴더로 트랜잭션 반영하며, 중간 실패나 동시 충돌 시
     커밋된 항목을 즉시 롤백하여 기존 대상 파일(`existing.txt`)이 손상되거나 부분 반입이 남지 않습니다.
   - 압축 생성(`compress_items_to_archive`) 역시 기존 아카이브를 절대 먼저 삭제하거나 덮어쓰지 않습니다.
3. [기존 UI/UX 개선 유지 + Qt/Tk 설정 무손실 호환 + 테스트 전용 프로필(`--profile-dir`) 완벽 격리]:
   - 4분할 균등 폭 및 분할선 동기화, 다중 탭·세션 복원, 다크모드 즐겨찾기 가독성, Enter 실행/폴더 진입,
     Ctrl+마우스 휠 보기 전환, QRubberBand 드래그 선택, 360px/780px 반응형 뷰포트, 긴 한글 파일명 크기 안정성 유지.
   - Qt↔Tk 엔진 전환 시 상대 엔진의 보기·창·탭·즐겨찾기 설정을 지우지 않고 병합 보존합니다.
   - `--profile-dir <DIR>` / `--config <FILE>` / `QDIR_PROFILE_DIR` / `QDIR_CONFIG_PATH` 지정 시 사용자 홈(`~`)과
     실행 파일 인접 설정(`.pyquaddir_session.json`, `.qdir_session.json`)을 일절 읽거나 쓰지 않습니다.
================================================================
[v3.0 멀티 에이전트 오케스트레이션 통합 업데이트 — 5대 UX/기능 패치 & 모던 UI 리서치 반영]
1. [세션 #1] 다크모드 즐겨찾기 바 가시성 100% 보장 (FavToolbar 전용 QSS + 인라인 고대비 스타일):
   - 다크모드에서 즐겨찾기 라벨(#FBBF24 골드 앰버)과 즐겨찾기 버튼(#F8FAFC 선명한 화이트 텍스트, #0F172A 배경, #334155 보더, 호버 시 #2563EB)이 OS 기본 테마 간섭 없이 선명하게 표시됩니다.
2. [세션 #2] 패널 내 마우스 드래그 다중 영역 선택 (RubberBand / Marquee Selection):
   - 빈 공간이나 미선택 항목에서 마우스 좌클릭 드래그 시 Windows 탐색기처럼 반투명 선택 사각형(QRubberBand)이 나타나며 교차하는 모든 파일/폴더가 실시간으로 다중 선택됩니다('..' 상위 폴더 자동 제외).
   - 이미 선택된 항목 위에서 드래그할 때만 다른 패널로 파일 이동/복사(Drag & Drop)가 시작됩니다.
3. [세션 #2] 스마트폰 원격 브라우저 360px(세로) / 780px(가로) 반응형 뷰포트 엔진:
   - 최소 창 크기를 320x420px로 완화하고, 창 폭에 따라 자동으로:
     • 520px 이하에서는 1분할, 521~860px에서는 좌우 2분할. 패널 번호 메뉴로 전환합니다.
     • 860px 초과에서는 선택한 레이아웃과 가로 한 줄의 패널 비율을 복원합니다.
4. [세션 #3] 디렉토리·파일 다중 압축(.zip / .tar.gz / .tar) 및 스마트 압축 풀기 엔진:
   - 상단 [압축/해제 ▼] 버튼, 우클릭 메뉴, 단축키(Alt+F5 압축 / Alt+F6 해제) 지원.
   - 현재 폴더 풀기, '<파일명>/' 하위 폴더 생성 후 풀기, [1~4번 다른 패널로 즉시 압축 풀기] 지원.
   - 구형 알집/Windows ZIP의 한글 파일명(CP949/EUC-KR) 자동 감지 복원 및 Zip Slip 경로 탈출 차단.
5. [세션 #1] 디폴트(자세히) 및 타일(Tiles)·아이콘 보기 영역 확장 & 텍스트/아이콘 밀림 해결:
   - 타일 모드 그리드(292x80, 아이템 284x74, 아이콘 48px), 보통 아이콘(118x130), 큰 아이콘(144x160), 자세히 보기(행 높이 34px, 아이콘 22px) 및 한글 시각 폭 기반 스마트 말줄임(elide_middle_smart)을 적용해 아이콘과 텍스트가 절대 겹치거나 밀리지 않습니다.
================================================================
실제 Windows 로컬 드라이브(C:\, D:\) 및 Google Drive 데스크톱 가상 드라이브(G:\ 등)를
직접 제어하는 데스크톱 4분할(Quad) 다중 탭 파일 탐색기입니다.

[v2.5 핵심 업데이트 — 종료 전 디렉터리 세션 완벽 복원 & 창 크기 튐 방지 & 4분할 상하 너비 동기화]
1. 종료 전 디렉터리/탭/활성 상태 저장과 재실행 시 복원:
   - 폴더 이동·탭 추가·탭 닫기·탭 전환·종료 시점마다 각 패널(1~4번 창)의 열린 탭 경로, 활성 탭 번호,
     패널별 보기 모드, 창 크기 및 위치를 설정 후보에 저장합니다. 홈의 `.qdir_py_config.json`과
     `.pyquaddir_config.json`, 실행 폴더의 `.pyquaddir_session.json`과 `.qdir_session.json`을 지원합니다.
     격리 프로필을 쓰면 그 안의 세션과 설정만 사용합니다.
2. 텍스트 길이에 따른 창/패널 크기 튐(Jumping) 현상 완벽 제거 (`ElidedLabel` & `QSizePolicy.Ignored`):
   - 긴 폴더 경로와 상태 요약 텍스트를 폭에 맞춰 말줄임표(`...`)로 렌더링하는 `ElidedLabel`을 도입하고,
     모든 패널과 상태바의 최소 폭 힌트(`minimumSizeHint`)를 텍스트 길이와 분리하여 긴 폴더에 들어가도
     창이나 분할 패널 크기가 절대 흔들리지 않습니다.
3. 4분할(Quad) 레이아웃 상단·하단 패널 너비 완벽 통일 및 중앙 분할선 실시간 동기화:
   - 4분할 선택 시 위쪽(1·2번 창)과 아래쪽(3·4번 창)의 좌우 너비를 정확히 50:50으로 맞추고,
     위쪽 구분선을 드래그하면 아래쪽 구분선도 함께 움직이도록 동기화했습니다.

[v2.4 핵심 업데이트 — HTML / Excel(.xlsx) / PDF 실행 불능 및 Google Drive(G:) 근본 원인 해결]
1. 가상 드라이브 경로 왜곡(`Path.resolve()`) 전면 제거 & 표준 Win32 경로 유지:
   - 기존 코드에서 폴더 이동 시 호출하던 `Path.resolve()`가 Google Drive(G:) 가상 파일 시스템에서
     `\\?\` 디바이스 경로 또는 내부 볼륨 경로로 변형되어, Excel·Acrobat·Chrome이 파일 확장자/형식을
     인식하지 못하던 문제를 `safe_norm_path()`로 전면 교체해 해결했습니다.
2. 클라우드 스트리밍(G:) 사전 동기화(Full Pre-hydration) & 로컬 캐시(C:) 우회 실행 엔진:
   - Google Drive(G:)가 오프라인/스트리밍 지연 상태일 때 로컬에 이미 캐시된 가벼운 `.md` 파일은 열리지만,
     아직 다운로드되지 않은 `.html`, `.pdf`, `.xlsx`는 0 바이트 또는 불완전 스트림으로 전달되어
     Chrome에서는 빈 화면, Acrobat/Excel에서는 "파일이 손상되었거나 확장명이 잘못되었다"는 오류가 발생합니다.
   - 실행 전 파일 스트림을 먼저 읽어 동기화(Hydration)를 유도하고, 가상 드라이브 핸들 충돌 시
     로컬 임시 캐시(`%TEMP%\QDir_OpenCache`)로 복사 후 실행하는 우회 모드를 지원합니다.
3. 파일 매직 헤더(Magic Bytes) 정밀 진단기 (`diagnose_file_health`):
   - `.pdf`(`%PDF-`), `.xlsx`(`PK\x03\x04` ZIP), `.xls`(`D0 CF 11 E0` OLE2), 기업용 DRM 암호화(`FASOO`,
     `SoftCamp`, `MarkAny` 등 — 감리/PMO 문서에서 빈번), 확장자 불일치(실제 내용은 HTML/XLS인데 확장자만
     .xlsx인 경우)를 1ms 만에 판별하여 왜 안 열리는지 정확한 원인과 해결책을 즉시 안내합니다.
4. 내장 Excel(`.xlsx`) 표 뷰어 & 내장 HTML/텍스트 뷰어 탑재:
   - 외부 프로그램 없이도 `.xlsx` 엑셀 시트 내용, `.html` 웹 문서, `.md`/`.txt`를 PyQuadDir 내부에서
     즉시 표와 렌더링 화면으로 열람할 수 있습니다.
5. 주소창 `file:///` 및 `%20` URL 인코딩 자동 해독 & 다단계 안전 삭제(`safe_delete_path`) 지원.
"""

from __future__ import annotations

import argparse
import ctypes
import datetime
import json
import ntpath
import os
import platform
import re
import shutil
import subprocess
import sys
import tempfile
import uuid
import atexit
import urllib.parse
import xml.etree.ElementTree as ET
import stat
import tarfile
import zipfile
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple


# ---------------------------------------------------------------------------
# 공통 설정 및 확장자 색상 필터 프리셋
# ---------------------------------------------------------------------------
CONFIG_PATH = Path.home() / ".qdir_py_config.json"
APP_NAME = "PyQuadDir Desktop Explorer"
from pyquaddir_version import APP_VERSION
RELEASES_URL = "https://github.com/shinjaehyun20/PyQuadDir/releases/latest"

IMAGE_EXTENSIONS = {
    ".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp", ".ico", ".svg", ".tif", ".tiff"
}

HTML_EXTENSIONS = {".html", ".htm", ".xhtml"}
EXCEL_EXTENSIONS = {".xlsx", ".xlsm"}

TEXT_PREVIEW_EXTENSIONS = {
    ".txt", ".md", ".py", ".js", ".ts", ".jsx", ".tsx", ".html", ".htm", ".css",
    ".json", ".xml", ".yaml", ".yml", ".ini", ".cfg", ".conf", ".log", ".bat",
    ".cmd", ".ps1", ".sh", ".csv", ".tsv", ".sql", ".c", ".cpp", ".h", ".java",
    ".cs", ".go", ".rs", ".toml", ".env",
}

DEFAULT_COLOR_RULES: Dict[str, Dict[str, object]] = {
    "폴더 (Directory)": {
        "extensions": ["<DIR>"],
        "color_dark": "#FBBF24",   # 골드 앰버
        "color_light": "#B45309",
        "enabled": True,
    },
    "실행 및 스크립트 (Executable)": {
        "extensions": [".exe", ".msi", ".bat", ".cmd", ".ps1", ".vbs", ".com", ".sh"],
        "color_dark": "#34D399",   # 에메랄드 그린
        "color_light": "#047857",
        "enabled": True,
    },
    "압축 아카이브 (Archive)": {
        "extensions": [".zip", ".7z", ".rar", ".tar", ".gz", ".bz2", ".xz", ".iso", ".alz", ".egg"],
        "color_dark": "#C084FC",   # 퍼플
        "color_light": "#7E22CE",
        "enabled": True,
    },
    "이미지 및 그래픽 (Image)": {
        "extensions": [".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg", ".bmp", ".ico", ".psd", ".ai", ".tif"],
        "color_dark": "#38BDF8",   # 스카이 블루
        "color_light": "#0369A1",
        "enabled": True,
    },
    "문서 및 오피스 (Document)": {
        "extensions": [".pdf", ".doc", ".docx", ".xls", ".xlsx", ".ppt", ".pptx", ".hwp", ".hwpx", ".txt", ".md", ".csv", ".rtf"],
        "color_dark": "#FB923C",   # 코랄 오렌지
        "color_light": "#C2410C",
        "enabled": True,
    },
    "소스 코드 및 설정 (Code)": {
        "extensions": [".py", ".js", ".ts", ".jsx", ".tsx", ".html", ".htm", ".css", ".json", ".xml", ".yaml", ".yml", ".c", ".cpp", ".h", ".java", ".cs", ".go", ".rs", ".sql"],
        "color_dark": "#A3E635",   # 라임 그린
        "color_light": "#3F6212",
        "enabled": True,
    },
    "오디오 및 비디오 (Media)": {
        "extensions": [".mp4", ".mkv", ".avi", ".mov", ".wmv", ".webm", ".mp3", ".wav", ".flac", ".aac", ".ogg", ".m4a"],
        "color_dark": "#F472B6",   # 핑크 로즈
        "color_light": "#BE185D",
        "enabled": True,
    },
    "시스템 및 로그 (System)": {
        "extensions": [".dll", ".sys", ".ini", ".cfg", ".log", ".tmp", ".bak", ".dat", ".lnk"],
        "color_dark": "#94A3B8",   # 슬레이트 그레이
        "color_light": "#64748B",
        "enabled": True,
    },
}

VIEW_MODES_META: List[Tuple[str, str, int]] = [
    ("extra_large_icons", "아주 큰 아이콘", 148),
    ("large_icons", "큰 아이콘", 92),
    ("medium_icons", "보통 아이콘", 60),
    ("small_icons", "작은 아이콘", 32),
    ("list", "목록", 24),
    ("details", "자세히", 24),
    ("tiles", "타일", 52),
    ("content", "내용", 40),
]

ZOOM_WHEEL_ORDER: List[str] = [
    "details",            # 1단계: 자세히 (테이블)
    "list",               # 2단계: 목록
    "content",            # 3단계: 내용
    "tiles",              # 4단계: 타일
    "small_icons",        # 5단계: 작은 아이콘 (32px)
    "medium_icons",       # 6단계: 보통 아이콘 (60px)
    "large_icons",        # 7단계: 큰 아이콘 (92px)
    "extra_large_icons",  # 8단계: 아주 큰 아이콘 (148px~220px)
]

VIEW_MODE_LABELS: Dict[str, str] = {k: v for k, v, _ in VIEW_MODES_META}


# ---------------------------------------------------------------------------
# 경로 정규화 & URL 디코딩 & 가상 드라이브(Google Drive G:) 안전 헬퍼
# ---------------------------------------------------------------------------

ARCHIVE_EXTENSIONS = {
    ".zip", ".tar", ".gz", ".tgz", ".bz2", ".tbz2", ".xz", ".txz"
}

FILE_ATTRIBUTE_REPARSE_POINT = 0x0400
IO_REPARSE_TAG_MOUNT_POINT = 0xA0000003
IO_REPARSE_TAG_SYMLINK = 0xA000000C

WINDOWS_RESERVED_NAMES: Set[str] = {
    "CON", "PRN", "AUX", "NUL", "CONIN$", "CONOUT$", "CLOCK$",
    *(f"COM{i}" for i in range(1, 10)),
    *(f"LPT{i}" for i in range(1, 10)),
    "COM¹", "COM²", "COM³", "LPT¹", "LPT²", "LPT³",
}

WINDOWS_INVALID_CHARS: Set[str] = set('<>:"|?*')


def is_archive_file(file_path: str) -> bool:
    if not file_path or os.path.isdir(file_path):
        return False
    name_low = Path(file_path).name.lower()
    if name_low.endswith((".tar.gz", ".tar.bz2", ".tar.xz")):
        return True
    return Path(name_low).suffix in ARCHIVE_EXTENSIONS


def strip_archive_stem(file_path: str) -> str:
    name = Path(file_path).name
    low = name.lower()
    for compound in (".tar.gz", ".tar.bz2", ".tar.xz"):
        if low.endswith(compound):
            return name[: -len(compound)] or "extracted"
    return Path(name).stem or "extracted"


def decode_zip_filename(info: zipfile.ZipInfo) -> str:
    """구형 Windows/알집 ZIP 엔트리의 CP949/EUC-KR 한글 파일명(0x800 미설정 또는 CP437 모지바케)을 복원합니다."""
    raw_name = info.filename
    if all(ord(ch) < 128 for ch in raw_name):
        return raw_name
    try:
        raw_bytes = raw_name.encode("cp437")
    except UnicodeEncodeError:
        # 이미 정상 유니코드(예: 한글 음절 U+AC00~U+D7A3)인 경우 그대로 반환
        return raw_name
    for enc in ("utf-8", "cp949", "euc-kr"):
        try:
            return raw_bytes.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw_name


def is_symlink_or_reparse_point(path_str: str) -> bool:
    """
    지정된 경로가 심볼릭 링크, Windows 디렉터리 Junction(mklink /J), 마운트 포인트,
    또는 Reparse Point인지 정밀 판별합니다.
    """
    if not path_str:
        return False
    try:
        if os.path.islink(path_str):
            return True
    except Exception:
        pass
    try:
        st = os.lstat(path_str)
        if stat.S_ISLNK(st.st_mode):
            return True
        file_attrs = getattr(st, "st_file_attributes", 0)
        if isinstance(file_attrs, int) and (file_attrs & FILE_ATTRIBUTE_REPARSE_POINT):
            return True
        reparse_tag = getattr(st, "st_reparse_tag", 0)
        if isinstance(reparse_tag, int) and reparse_tag != 0:
            return True
    except FileNotFoundError:
        return False
    except Exception:
        pass
    if platform.system() == "Windows":
        try:
            attrs = ctypes.windll.kernel32.GetFileAttributesW(str(path_str))
            if attrs != 0xFFFFFFFF and (attrs & FILE_ATTRIBUTE_REPARSE_POINT):
                return True
        except Exception:
            pass
    return False


def _find_case_insensitive_existing(parent_dir: str, segment_name: str) -> Optional[str]:
    """parent_dir 내부에서 segment_name과 대소문자 구분 없이 일치하는 기존 항목 경로를 반환합니다."""
    if not parent_dir or not segment_name:
        return None
    direct = os.path.join(parent_dir, segment_name)
    try:
        if os.path.lexists(direct):
            return direct
    except Exception:
        pass
    try:
        if not os.path.isdir(parent_dir) or is_symlink_or_reparse_point(parent_dir):
            return None
        target_cf = segment_name.casefold()
        with os.scandir(parent_dir) as it:
            for entry in it:
                if entry.name.casefold() == target_cf:
                    return os.path.join(parent_dir, entry.name)
    except Exception:
        pass
    return None


def _ensure_no_reparse_in_base_dir(base_dir: str) -> None:
    """대상 기준 폴더 자체 및 상위 경로에 심볼릭 링크/Junction이 없는지 검사합니다."""
    norm_base = safe_norm_path(base_dir)
    if not norm_base:
        raise PermissionError("보안 차단: 유효하지 않은 대상 폴더 경로입니다.")
    curr = Path(norm_base)
    chain: List[Path] = []
    while True:
        chain.append(curr)
        if curr.parent == curr:
            break
        curr = curr.parent
    # 루트(드라이브 루트)는 제외하고 하위 경로 체인에서 링크/Junction 여부 확인
    for p in reversed(chain[:-1]):
        p_str = str(p)
        if os.path.lexists(p_str) and is_symlink_or_reparse_point(p_str):
            raise PermissionError(
                f"보안 차단: 대상 경로 체인에 심볼릭 링크 또는 Junction(Reparse Point)이 존재합니다 ({p_str})"
            )


def _validate_segment_security(seg: str, full_raw_path: str) -> None:
    """단일 경로 세그먼트에 대해 탈출·예약어·끝 공백/점·금지 문자·ADS 여부를 검증합니다."""
    if not seg:
        raise PermissionError(f"보안 차단: 빈 경로 세그먼트가 포함되어 있습니다 ({full_raw_path})")
    if seg == "..":
        raise PermissionError(f"보안 차단: 상위 폴더 탈출('..') 경로가 포함되어 있습니다 ({full_raw_path})")
    if seg == ".":
        raise PermissionError(f"보안 차단: 허용되지 않는 상대 현재 경로('.') 세그먼트입니다 ({full_raw_path})")
    if seg.endswith(" ") or seg.endswith("."):
        raise PermissionError(
            f"보안 차단: 파일/폴더 이름 끝에 공백 또는 마침표('.')를 사용할 수 없습니다 ({full_raw_path})"
        )
    if ":" in seg:
        raise PermissionError(
            f"보안 차단: NTFS 대체 데이터 스트림(ADS) 또는 드라이브 콜론(':')이 포함되어 있습니다 ({full_raw_path})"
        )
    for ch in seg:
        if ord(ch) < 32 or ch in WINDOWS_INVALID_CHARS:
            raise PermissionError(
                f"보안 차단: 파일명에 허용되지 않는 특수/제어 문자가 포함되어 있습니다 ({full_raw_path})"
            )
    stem = seg.rstrip(" .").split(".")[0].upper()
    if stem in WINDOWS_RESERVED_NAMES:
        raise PermissionError(
            f"보안 차단: Windows 예약 장치 파일명('{seg}')은 사용할 수 없습니다 ({full_raw_path})"
        )


def validate_archive_member_path(dest_root: str, member_rel_path: str) -> Tuple[str, List[str], bool]:
    r"""
    ZIP·TAR 항목의 경로를 첫 쓰기 전에 정밀 검증하고 (안전한 대상 절대경로, 세그먼트 리스트, 디렉터리 여부)를 반환합니다.
    차단 대상:
      - 빈 문자열, NULL 바이트, 제어 문자(< 0x20)
      - 절대 경로(`/absolute.txt`, `\absolute.txt`) 및 UNC 경로(`\\server\share\a`, `//server/share/a`)
      - Windows 드라이브 문자(`C:\evil.txt`, `C:/evil.txt`, `C:relative.txt`)
      - NTFS 대체 데이터 스트림(ADS: `file.txt:stream`, `file.txt::$DATA`, `dir:ads/a.txt`)
      - 상위 경로 탈출(`..`) 및 현재 경로(`.`) 세그먼트
      - 세그먼트 끝 공백/마침표(`file.txt `, `file.`), Windows 금지 특수문자(`<>:"|?*`)
      - Windows 예약 파일명(`CON`, `PRN`, `AUX`, `NUL`, `COM1..9`, `LPT1..9` 등 확장자 포함)
      - 대상 폴더 내부의 기존 심볼릭 링크 / Junction(Reparse Point) 경유
    """
    if not isinstance(member_rel_path, str) or not member_rel_path:
        raise PermissionError("보안 차단: 비어 있는 압축 항목 경로입니다.")
    if "\x00" in member_rel_path:
        raise PermissionError("보안 차단: NULL 바이트가 포함된 경로입니다.")
    for ch in member_rel_path:
        if ord(ch) < 32:
            raise PermissionError(f"보안 차단: 제어 문자가 포함된 압축 항목 경로입니다 ({member_rel_path!r})")

    # 1. 루트/절대 경로 및 UNC 경로 차단 (선행 '/' 또는 '\' 제거 금지!)
    if member_rel_path.startswith(("/", "\\")):
        if member_rel_path.startswith(("\\\\", "//")):
            raise PermissionError(f"보안 차단: UNC 네트워크 경로 형식은 허용되지 않습니다 ({member_rel_path})")
        raise PermissionError(f"보안 차단: 루트/절대 경로 형식은 허용되지 않습니다 ({member_rel_path})")

    # 2. 드라이브 문자 및 NTFS ADS(':') 차단
    if re.match(r"^[A-Za-z]:", member_rel_path):
        raise PermissionError(f"보안 차단: 드라이브 문자가 포함된 경로는 허용되지 않습니다 ({member_rel_path})")
    if ":" in member_rel_path:
        raise PermissionError(
            f"보안 차단: NTFS 대체 데이터 스트림(ADS) 또는 콜론(':') 경로는 허용되지 않습니다 ({member_rel_path})"
        )

    is_dir_entry = member_rel_path.endswith(("/", "\\"))
    normalized_slashes = member_rel_path.replace("\\", "/")
    if is_dir_entry:
        normalized_slashes = normalized_slashes.rstrip("/")

    if not normalized_slashes:
        raise PermissionError(f"보안 차단: 유효한 하위 경로가 없는 항목입니다 ({member_rel_path})")

    raw_segments = normalized_slashes.split("/")
    clean_segments: List[str] = []
    for seg in raw_segments:
        _validate_segment_security(seg, member_rel_path)
        clean_segments.append(seg)

    norm_root = safe_norm_path(dest_root)
    _ensure_no_reparse_in_base_dir(norm_root)

    target = safe_norm_path(os.path.join(norm_root, *clean_segments))
    try:
        common = os.path.commonpath([norm_root, target])
    except ValueError:
        raise PermissionError(f"보안 차단: 대상 폴더와 다른 드라이브를 가리키는 경로입니다 ({member_rel_path})")

    if common.casefold() != norm_root.casefold() or target.casefold() == norm_root.casefold():
        raise PermissionError(f"보안 차단: 대상 폴더 외부를 가리키는 압축 항목입니다 ({member_rel_path})")

    # 3. 대상 폴더 내부의 기존 경로 체인에 심볼릭 링크/Junction(Reparse Point)이 있는지 검사
    real_root = safe_norm_path(os.path.realpath(norm_root))
    curr_parent = norm_root
    for seg in clean_segments:
        existing_match = _find_case_insensitive_existing(curr_parent, seg)
        check_path = existing_match if existing_match is not None else os.path.join(curr_parent, seg)
        if os.path.lexists(check_path):
            if is_symlink_or_reparse_point(check_path):
                raise PermissionError(
                    f"보안 차단: 대상 경로에 심볼릭 링크 또는 Junction(Reparse Point)이 존재합니다 ({check_path})"
                )
            real_check = safe_norm_path(os.path.realpath(check_path))
            try:
                if os.path.commonpath([real_root, real_check]).casefold() != real_root.casefold():
                    raise PermissionError(
                        f"보안 차단: 대상 경로가 외부 디렉터리(Junction/심볼릭 링크)로 연결되어 있습니다 ({check_path})"
                    )
            except ValueError:
                raise PermissionError(
                    f"보안 차단: 대상 경로가 다른 드라이브(Junction)로 연결되어 있습니다 ({check_path})"
                )
        curr_parent = check_path

    return target, clean_segments, is_dir_entry


def _validate_safe_extract_dest(dest_root: str, member_rel_path: str) -> str:
    """하위 호환 래퍼: ZIP·TAR 항목 경로 검증 후 안전한 대상 절대 경로를 반환합니다."""
    target, _, _ = validate_archive_member_path(dest_root, member_rel_path)
    return target


def _check_zip_member_not_link_or_special(info: zipfile.ZipInfo, decoded_name: str) -> None:
    """ZIP 엔트리가 심볼릭 링크, Reparse Point, FIFO/소켓/디바이스 특수 파일인지 검사합니다."""
    unix_mode = (info.external_attr >> 16) & 0xFFFF
    dos_attr = info.external_attr & 0xFFFF
    if stat.S_ISLNK(unix_mode):
        raise PermissionError(f"보안 차단: ZIP 내부에 심볼릭 링크 항목이 포함되어 있습니다 ({decoded_name})")
    if (
        stat.S_ISFIFO(unix_mode)
        or stat.S_ISCHR(unix_mode)
        or stat.S_ISBLK(unix_mode)
        or stat.S_ISSOCK(unix_mode)
    ):
        raise PermissionError(f"보안 차단: ZIP 내부에 특수 디바이스/파이프 항목이 포함되어 있습니다 ({decoded_name})")
    if dos_attr & FILE_ATTRIBUTE_REPARSE_POINT:
        raise PermissionError(
            f"보안 차단: ZIP 내부에 Windows Junction/Reparse Point 속성 항목이 포함되어 있습니다 ({decoded_name})"
        )


def _check_tar_member_not_link_or_special(member: tarfile.TarInfo) -> None:
    """TAR 엔트리가 심볼릭 링크, 하드 링크, FIFO, 디바이스 파일인지 검사합니다."""
    if member.issym() or member.islnk():
        raise PermissionError(
            f"보안 차단: TAR 내부에 심볼릭/하드 링크 항목이 포함되어 있습니다 ({member.name} -> {member.linkname})"
        )
    if member.isfifo() or member.ischr() or member.isblk() or member.isdev():
        raise PermissionError(f"보안 차단: TAR 내부에 특수 디바이스/파이프 항목이 포함되어 있습니다 ({member.name})")
    if not (member.isfile() or member.isdir()):
        raise PermissionError(f"보안 차단: 지원하지 않는 TAR 특수 엔트리 유형입니다 ({member.name})")


def inspect_archive_entries(
    archive_path: str,
    target_root: str,
    overwrite: bool = False,
) -> Tuple[str, List[Dict[str, Any]]]:
    """
    첫 바이트를 디스크에 쓰기 전에 ZIP·TAR 아카이브의 모든 엔트리와 대상 폴더를 전수 검사합니다.
    검증 항목:
      1. 아카이브 형식 판별 (.zip / .tar 계열)
      2. 모든 엔트리의 경로 안전성 (.., 드라이브, 절대/루트, UNC, NTFS ADS, 예약어, 끝 공백/점)
      3. 아카이브 내 심볼릭/하드 링크·Junction/Reparse·특수 파일 차단
      4. 아카이브 내부 대소문자 무시 중복 파일(`a.txt` vs `A.TXT`) 및 파일↔폴더 충돌 차단
      5. 대상 폴더 내 기존 심볼릭 링크/Junction 차단 및 기존 파일/폴더 충돌 차단(`overwrite=False`)
    """
    arc_norm = safe_norm_path(archive_path)
    if overwrite:
        raise ValueError("보안 정책상 기존 파일 덮어쓰기(overwrite=True) 경로는 제공하지 않습니다.")
    if not os.path.isfile(arc_norm):
        raise FileNotFoundError(f"압축 파일을 찾을 수 없습니다: {arc_norm}")
    if is_symlink_or_reparse_point(arc_norm):
        raise PermissionError(f"보안 차단: 심볼릭 링크 또는 Junction 압축 파일은 열 수 없습니다 ({arc_norm})")

    norm_target_root = safe_norm_path(target_root)
    _ensure_no_reparse_in_base_dir(norm_target_root)

    low_name = Path(arc_norm).name.lower()
    archive_kind = ""
    raw_entries: List[Dict[str, Any]] = []

    if low_name.endswith(".zip") or zipfile.is_zipfile(arc_norm):
        archive_kind = "zip"
        with zipfile.ZipFile(arc_norm, "r") as zf:
            for idx, info in enumerate(zf.infolist()):
                decoded_name = decode_zip_filename(info)
                _check_zip_member_not_link_or_special(info, decoded_name)
                is_dir = decoded_name.endswith(("/", "\\")) or info.is_dir()
                raw_entries.append({
                    "index": idx,
                    "raw_name": decoded_name,
                    "is_dir": is_dir,
                    "zip_info": info,
                })
    elif tarfile.is_tarfile(arc_norm) or low_name.endswith(
        (".tar", ".tar.gz", ".tgz", ".tar.bz2", ".tbz2", ".tar.xz", ".txz")
    ):
        archive_kind = "tar"
        with tarfile.open(arc_norm, "r:*") as tf:
            for idx, member in enumerate(tf.getmembers()):
                _check_tar_member_not_link_or_special(member)
                raw_entries.append({
                    "index": idx,
                    "raw_name": member.name,
                    "is_dir": member.isdir(),
                    "tar_member_name": member.name,
                })
    else:
        raise ValueError(
            "지원하지 않는 압축 형식이거나 손상된 아카이브입니다 (보안을 위해 외부 추출기 실행이 비활성화됨)."
        )

    seen_files_ci: Dict[str, str] = {}
    seen_dirs_ci: Dict[str, str] = {}
    validated_plan: List[Dict[str, Any]] = []

    for entry in raw_entries:
        raw_name = str(entry["raw_name"])
        target_abs, segments, is_dir_syntax = validate_archive_member_path(norm_target_root, raw_name)
        is_dir = bool(entry["is_dir"] or is_dir_syntax)
        rel_norm = "/".join(segments)
        rel_ci = rel_norm.casefold()

        # 아카이브 내부 상위 디렉터리 프리픽스 충돌 검사
        for depth in range(1, len(segments)):
            prefix_rel = "/".join(segments[:depth])
            prefix_ci = prefix_rel.casefold()
            if prefix_ci in seen_files_ci:
                raise FileExistsError(
                    f"압축 항목 충돌 차단: 파일('{seen_files_ci[prefix_ci]}')과 하위 폴더 경로('{raw_name}')가 충돌합니다."
                )
            seen_dirs_ci.setdefault(prefix_ci, prefix_rel)

        if is_dir:
            if rel_ci in seen_files_ci:
                raise FileExistsError(
                    f"압축 항목 충돌 차단: 파일('{seen_files_ci[rel_ci]}')과 폴더('{raw_name}') 이름이 중복됩니다."
                )
            seen_dirs_ci.setdefault(rel_ci, raw_name)
        else:
            if rel_ci in seen_files_ci:
                raise FileExistsError(
                    f"보안/무결성 차단: 압축 파일 내 대소문자 중복 항목이 존재합니다 ('{seen_files_ci[rel_ci]}' vs '{raw_name}')"
                )
            if rel_ci in seen_dirs_ci:
                raise FileExistsError(
                    f"압축 항목 충돌 차단: 폴더('{seen_dirs_ci[rel_ci]}')와 파일('{raw_name}') 이름이 중복됩니다."
                )
            seen_files_ci[rel_ci] = raw_name

        # 대상 파일시스템 기존 항목(대소문자 무시 포함) 충돌 검사
        curr_fs_dir = norm_target_root
        for depth, seg in enumerate(segments):
            is_last = depth == len(segments) - 1
            existing_match = _find_case_insensitive_existing(curr_fs_dir, seg)
            if existing_match is not None:
                if is_symlink_or_reparse_point(existing_match):
                    raise PermissionError(
                        f"보안 차단: 대상 경로에 심볼릭 링크 또는 Junction(Reparse Point)이 존재합니다 ({existing_match})"
                    )
                if not overwrite:
                    raise FileExistsError(
                        f"기존 파일/폴더 보호(덮어쓰기 금지): 대상에 이미 '{existing_match}' 항목이 존재합니다."
                    )
                if not is_last and not os.path.isdir(existing_match):
                    raise FileExistsError(
                        f"경로 충돌 차단: 대상의 기존 파일('{existing_match}') 위에 하위 폴더를 생성할 수 없습니다."
                    )
                if is_last:
                    if is_dir and not os.path.isdir(existing_match):
                        raise FileExistsError(
                            f"경로 충돌 차단: 대상의 기존 파일('{existing_match}')과 압축 폴더('{raw_name}')가 충돌합니다."
                        )
                    if (not is_dir) and os.path.isdir(existing_match):
                        raise FileExistsError(
                            f"경로 충돌 차단: 대상의 기존 폴더('{existing_match}')와 압축 파일('{raw_name}')이 충돌합니다."
                        )
                curr_fs_dir = existing_match
            else:
                curr_fs_dir = os.path.join(curr_fs_dir, seg)

        validated_plan.append({
            **entry,
            "is_dir": is_dir,
            "segments": segments,
            "rel_norm": rel_norm,
            "target_abs": target_abs,
        })

    return archive_kind, validated_plan


def _assert_tree_contains_no_reparse_or_links(root_dir: str) -> None:
    """원본 또는 스테이징 트리를 순회하며 심볼릭 링크나 Junction(Reparse Point)이 없는지 검증합니다."""
    norm_r = safe_norm_path(root_dir)
    if is_symlink_or_reparse_point(norm_r):
        raise PermissionError(f"보안 차단: 루트 경로가 심볼릭 링크 또는 Junction입니다 ({norm_r})")
    if not os.path.isdir(norm_r):
        return
    for cur_root, dirs, files in os.walk(norm_r, followlinks=False):
        if is_symlink_or_reparse_point(cur_root):
            raise PermissionError(f"보안 차단: 하위 경로에 심볼릭 링크 또는 Junction이 포함되어 있습니다 ({cur_root})")
        for name in list(dirs) + list(files):
            full_p = os.path.join(cur_root, name)
            if is_symlink_or_reparse_point(full_p):
                raise PermissionError(
                    f"보안 차단: 경로 내부에 심볼릭 링크 또는 Junction(Reparse Point)이 포함되어 있습니다 ({full_p})"
                )


def compress_items_to_archive(
    src_paths: List[str],
    output_archive_path: str,
    archive_format: str = "zip",
    overwrite: bool = False,
) -> Tuple[bool, str, int]:
    """
    선택한 파일 및 디렉토리(하위 폴더 및 빈 폴더 포함)를 .zip, .tar.gz, .tar 포맷으로 압축합니다.
    - 기본값(overwrite=False)으로 기존 아카이브 파일을 절대 삭제하거나 덮어쓰지 않습니다.
    - 원본 항목에 심볼릭 링크/Junction이 있으면 사전 차단합니다.
    - 전용 임시 파일에 먼저 생성·검증한 뒤 최종 경로로 반영합니다.
    반환값: (성공 여부, 생성된 압축파일 경로 또는 오류 메시지, 압축된 항목 수)
    """
    if overwrite:
        return False, "보안 정책상 기존 아카이브 덮어쓰기(overwrite=True) 경로는 제공하지 않습니다.", 0
    if not src_paths:
        return False, "압축할 원본 파일이나 폴더가 지정되지 않았습니다.", 0

    valid_srcs: List[str] = []
    seen_top_names_ci: Set[str] = set()
    for raw_p in src_paths:
        norm_p = safe_norm_path(raw_p)
        if not norm_p or not os.path.lexists(norm_p):
            return False, f"압축할 원본 경로가 존재하지 않습니다: {raw_p}", 0
        try:
            _ensure_no_reparse_in_base_dir(norm_p)
            _assert_tree_contains_no_reparse_or_links(norm_p)
        except Exception as exc:
            return False, f"압축 보안 차단: {exc}", 0
        top_ci = Path(norm_p).name.casefold()
        if top_ci in seen_top_names_ci:
            return False, f"압축 차단: 대소문자를 무시했을 때 동일한 이름의 원본 항목이 중복 선택되었습니다 ({Path(norm_p).name})", 0
        seen_top_names_ci.add(top_ci)
        valid_srcs.append(norm_p)

    out_norm = safe_norm_path(output_archive_path)
    fmt = archive_format.lower().strip(".")
    if fmt == "zip" and not out_norm.lower().endswith(".zip"):
        out_norm += ".zip"
    elif fmt in ("tar.gz", "tgz") and not out_norm.lower().endswith((".tar.gz", ".tgz")):
        out_norm += ".tar.gz"
    elif fmt == "tar" and not out_norm.lower().endswith(".tar"):
        out_norm += ".tar"

    out_parent = safe_norm_path(os.path.dirname(out_norm))
    out_filename = Path(out_norm).name
    try:
        _validate_segment_security(out_filename, out_norm)
        if os.path.lexists(out_parent):
            _ensure_no_reparse_in_base_dir(out_parent)
    except Exception as exc:
        return False, f"압축 대상 경로 오류: {exc}", 0

    existing_archive = _find_case_insensitive_existing(out_parent, out_filename)
    if existing_archive is not None or os.path.lexists(out_norm):
        target_disp = existing_archive or out_norm
        if not overwrite:
            return (
                False,
                f"기존 아카이브 보호(덮어쓰기 금지): 대상 경로에 이미 '{target_disp}' 파일/폴더가 존재합니다.",
                0,
            )
        if os.path.isdir(target_disp) or is_symlink_or_reparse_point(target_disp):
            return False, f"압축 오류: 대상 경로('{target_disp}')가 폴더이거나 링크여서 덮어쓸 수 없습니다.", 0

    os.makedirs(out_parent, exist_ok=True)
    fd, tmp_archive = tempfile.mkstemp(prefix=".qdir_arc_stage_", suffix=".tmp", dir=out_parent)
    os.close(fd)
    item_count = 0

    try:
        if fmt == "zip":
            with zipfile.ZipFile(tmp_archive, "w", compression=zipfile.ZIP_DEFLATED, allowZip64=True) as zf:
                for src in valid_srcs:
                    src_p = Path(src)
                    base_name = src_p.name
                    if src_p.is_file():
                        zf.write(src, arcname=base_name)
                        item_count += 1
                    elif src_p.is_dir():
                        wrote_any = False
                        for root, dirs, files in os.walk(src, followlinks=False):
                            dirs[:] = [d for d in dirs if not d.casefold().startswith(".pyquaddir-")]
                            rel_root = os.path.relpath(root, src_p.parent).replace("\\", "/")
                            if not dirs and not files:
                                zinfo = zipfile.ZipInfo(rel_root.rstrip("/") + "/")
                                zinfo.external_attr = (stat.S_IFDIR | 0o755) << 16
                                zinfo.flag_bits |= 0x800
                                zf.writestr(zinfo, b"")
                                item_count += 1
                                wrote_any = True
                            for f_name in files:
                                full_f = os.path.join(root, f_name)
                                if safe_norm_path(full_f).casefold() in (
                                    out_norm.casefold(),
                                    safe_norm_path(tmp_archive).casefold(),
                                ):
                                    continue
                                arc_rel = os.path.relpath(full_f, src_p.parent).replace("\\", "/")
                                zf.write(full_f, arcname=arc_rel)
                                item_count += 1
                                wrote_any = True
                        if not wrote_any:
                            zinfo = zipfile.ZipInfo(base_name.rstrip("/") + "/")
                            zinfo.external_attr = (stat.S_IFDIR | 0o755) << 16
                            zinfo.flag_bits |= 0x800
                            zf.writestr(zinfo, b"")
                            item_count += 1
        else:
            mode_w = "w:gz" if fmt in ("tar.gz", "tgz") else "w"
            with tarfile.open(tmp_archive, mode_w) as tf:
                for src in valid_srcs:
                    src_p = Path(src)
                    tf.add(src, arcname=src_p.name, recursive=True,
                           filter=lambda info: None if any(part.casefold().startswith(".pyquaddir-")
                                                            for part in Path(info.name).parts) else info)
                    item_count += 1

        # 커밋 직전 기존 아카이브 존재 여부 재확인 (동시 충돌 방어, 기존 파일 삭제 절대 금지)
        race_existing = _find_case_insensitive_existing(out_parent, out_filename)
        if (race_existing is not None or os.path.lexists(out_norm)) and not overwrite:
            try:
                os.unlink(tmp_archive)
            except Exception:
                pass
            return (
                False,
                f"기존 아카이브 보호(동시 충돌 차단): '{race_existing or out_norm}' 파일이 이미 존재하여 보존했습니다.",
                0,
            )

        try:
            _publish_file_no_overwrite(tmp_archive, out_norm)
        except FileExistsError:
            if os.path.lexists(tmp_archive):
                try:
                    os.unlink(tmp_archive)
                except Exception:
                    pass
            return False, f"기존 아카이브 보호: '{out_norm}' 파일이 이미 존재합니다.", 0

        return True, out_norm, item_count
    except Exception as exc:
        if os.path.exists(tmp_archive):
            try:
                os.unlink(tmp_archive)
            except Exception:
                pass
        return False, f"압축 중 오류가 발생했습니다: {exc}", 0


def _write_stream_exclusive(src_stream: Any, dst_path: str) -> None:
    """스테이징 폴더 내부에 파일을 독점 생성(O_CREAT | O_EXCL) 모드로 안전하게 기록합니다."""
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_BINARY", 0)
    fd = os.open(dst_path, flags, 0o644)
    try:
        with os.fdopen(fd, "wb") as dst_f:
            shutil.copyfileobj(src_stream, dst_f)
    except Exception:
        try:
            os.unlink(dst_path)
        except Exception:
            pass
        raise


NodeIdentity = Tuple[int, int, int, int]
CommittedRecord = Tuple[str, str, Optional[NodeIdentity]]


def _supports_non_overwriting_rename() -> bool:
    """현재 OS의 os.rename이 기존 대상 존재 시 덮어쓰지 않고 실패(FileExistsError)하는지 반환합니다."""
    return os.name == "nt" or platform.system() == "Windows"


if os.name == "nt":
    from ctypes import wintypes as _wintypes

    class _WIN32_FILETIME(ctypes.Structure):
        _fields_ = [("dwLowDateTime", _wintypes.DWORD), ("dwHighDateTime", _wintypes.DWORD)]

    class _BY_HANDLE_FILE_INFORMATION(ctypes.Structure):
        _fields_ = [
            ("dwFileAttributes", _wintypes.DWORD),
            ("ftCreationTime", _WIN32_FILETIME),
            ("ftLastAccessTime", _WIN32_FILETIME),
            ("ftLastWriteTime", _WIN32_FILETIME),
            ("dwVolumeSerialNumber", _wintypes.DWORD),
            ("nFileSizeHigh", _wintypes.DWORD),
            ("nFileSizeLow", _wintypes.DWORD),
            ("nNumberOfLinks", _wintypes.DWORD),
            ("nFileIndexHigh", _wintypes.DWORD),
            ("nFileIndexLow", _wintypes.DWORD),
        ]

    class _FILE_DISPOSITION_INFO(ctypes.Structure):
        _fields_ = [("DeleteFile", _wintypes.BOOLEAN)]

    class _FILE_DISPOSITION_INFO_EX(ctypes.Structure):
        _fields_ = [("Flags", _wintypes.DWORD)]

    _k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    _k32.CreateFileW.argtypes = [
        _wintypes.LPCWSTR, _wintypes.DWORD, _wintypes.DWORD, _wintypes.LPVOID,
        _wintypes.DWORD, _wintypes.DWORD, _wintypes.HANDLE,
    ]
    _k32.CreateFileW.restype = _wintypes.HANDLE
    _k32.GetFileInformationByHandle.argtypes = [
        _wintypes.HANDLE, ctypes.POINTER(_BY_HANDLE_FILE_INFORMATION),
    ]
    _k32.GetFileInformationByHandle.restype = _wintypes.BOOL
    _k32.SetFileInformationByHandle.argtypes = [
        _wintypes.HANDLE, ctypes.c_int, _wintypes.LPVOID, _wintypes.DWORD,
    ]
    _k32.SetFileInformationByHandle.restype = _wintypes.BOOL
    _k32.CloseHandle.argtypes = [_wintypes.HANDLE]
    _k32.CloseHandle.restype = _wintypes.BOOL
    _INVALID_HANDLE_VALUES = (None, 0, -1, ctypes.c_void_p(-1).value)


def _stat_identity(path_str: str) -> Optional[NodeIdentity]:
    """파일/폴더의 (st_dev, st_ino, st_size, st_mtime_ns) 고유 식별자를 핸들/lstat으로 반환합니다."""
    if os.name == "nt":
        try:
            # FILE_READ_ATTRIBUTES(0x80), SHARE_ALL(0x7), OPEN_EXISTING(3), OPEN_REPARSE|BACKUP_SEMANTICS(0x02200000)
            h = _k32.CreateFileW(path_str, 0x0080, 0x07, None, 3, 0x02200000, None)
            if h not in _INVALID_HANDLE_VALUES:
                try:
                    info = _BY_HANDLE_FILE_INFORMATION()
                    if _k32.GetFileInformationByHandle(h, ctypes.byref(info)):
                        if info.dwFileAttributes & FILE_ATTRIBUTE_REPARSE_POINT:
                            return None
                        vol = int(info.dwVolumeSerialNumber)
                        ino = (int(info.nFileIndexHigh) << 32) | int(info.nFileIndexLow)
                        sz = (int(info.nFileSizeHigh) << 32) | int(info.nFileSizeLow)
                        mt = (int(info.ftLastWriteTime.dwHighDateTime) << 32) | int(info.ftLastWriteTime.dwLowDateTime)
                        return (vol, ino, sz, mt)
                finally:
                    _k32.CloseHandle(h)
        except Exception:
            pass
    try:
        st = os.lstat(path_str)
        if stat.S_ISLNK(st.st_mode) or (getattr(st, "st_file_attributes", 0) & FILE_ATTRIBUTE_REPARSE_POINT):
            return None
        mtime_ns = int(getattr(st, "st_mtime_ns", int(st.st_mtime * 1_000_000_000)))
        return (int(st.st_dev), int(st.st_ino), int(st.st_size), mtime_ns)
    except OSError:
        return None


def _same_identity(
    id_a: Optional[NodeIdentity],
    id_b: Optional[NodeIdentity],
    is_dir: bool = False,
) -> bool:
    """두 파일/디렉터리 식별자가 동일한 커널 객체인지 판별합니다."""
    if id_a is None or id_b is None:
        return False
    if id_a[1] != 0 and id_b[1] != 0:
        if is_dir:
            return (id_a[0], id_a[1]) == (id_b[0], id_b[1])
        return id_a == id_b
    return id_a == id_b


def _delete_by_verified_handle(
    path_str: str,
    expected_id: Optional[NodeIdentity],
    is_dir: bool = False,
) -> bool:
    """
    검사 후 이름만으로 삭제(lstat -> unlink/rmdir)하는 TOCTOU 경합을 제거하기 위해:
    - Windows: DELETE 권한과 FILE_FLAG_OPEN_REPARSE_POINT로 커널 핸들을 연 뒤,
      그 열린 핸들에서 직접 GetFileInformationByHandle로 게시 전 스테이징 ID(expected_id)와 일치하는지 검증하고,
      일치할 때만 SetFileInformationByHandle(FileDispositionInfoEx/FileDispositionInfo)로 열린 핸들 자체를 삭제합니다.
    - POSIX: O_NOFOLLOW로 파일 디스크립터를 먼저 열어 fstat이 expected_id와 일치하는지 검증한 뒤 삭제합니다.
    """
    if not path_str or expected_id is None:
        return False

    if os.name == "nt":
        try:
            # DELETE(0x00010000) | FILE_READ_ATTRIBUTES(0x0080) = 0x00010080
            h = _k32.CreateFileW(path_str, 0x00010080, 0x07, None, 3, 0x02200000, None)
            if h in _INVALID_HANDLE_VALUES:
                return False
            try:
                info = _BY_HANDLE_FILE_INFORMATION()
                if not _k32.GetFileInformationByHandle(h, ctypes.byref(info)):
                    return False
                if info.dwFileAttributes & FILE_ATTRIBUTE_REPARSE_POINT:
                    return False
                actual_is_dir = bool(info.dwFileAttributes & 0x0010)
                if actual_is_dir != is_dir:
                    return False
                curr_id: NodeIdentity = (
                    int(info.dwVolumeSerialNumber),
                    (int(info.nFileIndexHigh) << 32) | int(info.nFileIndexLow),
                    (int(info.nFileSizeHigh) << 32) | int(info.nFileSizeLow),
                    (int(info.ftLastWriteTime.dwHighDateTime) << 32) | int(info.ftLastWriteTime.dwLowDateTime),
                )
                if not _same_identity(curr_id, expected_id, is_dir=is_dir):
                    return False
                # FileDispositionInfoEx (Class=21, DELETE|POSIX_SEMANTICS=0x3) 우선 시도 후 FileDispositionInfo(Class=4) 폴백
                disp_ex = _FILE_DISPOSITION_INFO_EX(0x00000003)
                if _k32.SetFileInformationByHandle(h, 21, ctypes.byref(disp_ex), ctypes.sizeof(disp_ex)):
                    return True
                disp_std = _FILE_DISPOSITION_INFO(1)
                if _k32.SetFileInformationByHandle(h, 4, ctypes.byref(disp_std), ctypes.sizeof(disp_std)):
                    return True
                return False
            finally:
                _k32.CloseHandle(h)
        except Exception:
            return False

    # POSIX: O_NOFOLLOW로 fd를 먼저 열어 fstat으로 게시 전 스테이징 ID 검증
    fd = -1
    try:
        open_flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0)
        if is_dir and hasattr(os, "O_DIRECTORY"):
            open_flags |= os.O_DIRECTORY
        fd = os.open(path_str, open_flags)
        st_fd = os.fstat(fd)
        if stat.S_ISLNK(st_fd.st_mode) or (stat.S_ISDIR(st_fd.st_mode) != is_dir):
            return False
        curr_fd_id: NodeIdentity = (
            int(st_fd.st_dev),
            int(st_fd.st_ino),
            int(st_fd.st_size),
            int(getattr(st_fd, "st_mtime_ns", int(st_fd.st_mtime * 1_000_000_000))),
        )
        if not _same_identity(curr_fd_id, expected_id, is_dir=is_dir):
            return False
        st_path = os.lstat(path_str)
        if (int(st_path.st_dev), int(st_path.st_ino)) != (curr_fd_id[0], curr_fd_id[1]):
            return False
        fd_recheck = os.open(path_str, open_flags)
        try:
            st_fd2 = os.fstat(fd_recheck)
            if (int(st_fd2.st_dev), int(st_fd2.st_ino)) != (curr_fd_id[0], curr_fd_id[1]):
                return False
        finally:
            os.close(fd_recheck)
        if is_dir:
            os.rmdir(path_str)
        else:
            os.unlink(path_str)
        return True
    except OSError:
        return False
    finally:
        if fd >= 0:
            try:
                os.close(fd)
            except OSError:
                pass


def _safe_unlink_if_same_file(path_str: str, expected_id: Optional[NodeIdentity]) -> bool:
    """게시 전 스테이징 ID(expected_id)가 열린 핸들의 파일과 일치할 때만 안전하게 제거합니다."""
    return _delete_by_verified_handle(path_str, expected_id, is_dir=False)


def _safe_rmdir_if_same_dir(path_str: str, expected_id: Optional[NodeIdentity]) -> bool:
    """게시 전 스테이징 ID(expected_id)가 열린 핸들의 빈 폴더와 일치할 때만 안전하게 제거합니다."""
    return _delete_by_verified_handle(path_str, expected_id, is_dir=True)


def _publish_file_no_overwrite(src_file: str, dst_file: str) -> NodeIdentity:
    """
    overwrite=False 전용 파일 게시 함수 (os.replace 및 게시 후 대상 ID 재조회 절대 금지):
    - 항상 게시 전 스테이징 파일의 고유 식별자(src_id)만 반환하여, 게시 직후 다른 작성자가
      같은 이름의 파일을 삭제·교체하더라도 다른 작성자의 파일 ID가 우리 소유로 기록되지 않게 보장합니다.
    """
    parent_dir = os.path.dirname(dst_file)
    base_name = os.path.basename(dst_file)
    existing_ci = _find_case_insensitive_existing(parent_dir, base_name)
    if existing_ci is not None or os.path.lexists(dst_file):
        raise FileExistsError(f"기존 파일 보호(동시 충돌 차단): '{existing_ci or dst_file}' 항목이 이미 존재합니다.")

    # 반드시 게시(link/rename) 전에 스테이징 원본에서 식별자를 확보하고 이를 그대로 반환
    src_id = _stat_identity(src_file)
    if src_id is None:
        raise FileNotFoundError(f"스테이징 원본 파일을 찾을 수 없습니다: {src_file}")

    linked = False
    link_exc: Optional[OSError] = None
    try:
        os.link(src_file, dst_file)
        linked = True
    except FileExistsError as exc:
        raise FileExistsError(f"기존 파일 보호(동시 충돌 차단): '{dst_file}' 파일이 이미 존재합니다.") from exc
    except OSError as exc:
        link_exc = exc

    if linked:
        try:
            os.unlink(src_file)
        except OSError as unlink_exc:
            _safe_unlink_if_same_file(dst_file, src_id)
            raise RuntimeError(
                f"스테이징 파일 정리(unlink) 실패로 게시를 중단하고 롤백했습니다: {unlink_exc}"
            ) from unlink_exc
        return src_id

    if not _supports_non_overwriting_rename():
        raise RuntimeError(
            f"하드링크를 지원하지 않으며 비덮어쓰기 rename을 보장할 수 없어 게시를 중단합니다: {link_exc}"
        ) from link_exc

    existing_ci = _find_case_insensitive_existing(parent_dir, base_name)
    if existing_ci is not None or os.path.lexists(dst_file):
        raise FileExistsError(f"기존 파일 보호(동시 충돌 차단): '{existing_ci or dst_file}' 파일이 이미 존재합니다.")

    os.rename(src_file, dst_file)
    return src_id


def _snapshot_tree_records(src_dir: str, dst_dir: str) -> List[CommittedRecord]:
    """디렉터리 rename 전에 스테이징 내부 디렉터리/파일의 고유 식별자(prev_id)와 목표 경로를 기록합니다."""
    records: List[CommittedRecord] = []
    root_id = _stat_identity(src_dir)
    if root_id is None:
        raise FileNotFoundError(f"스테이징 디렉터리를 찾을 수 없습니다: {src_dir}")
    records.append(("dir", dst_dir, root_id))
    for cur_root, dirs, files in os.walk(src_dir, topdown=True, followlinks=False):
        rel_root = os.path.relpath(cur_root, src_dir)
        target_cur = dst_dir if rel_root == "." else os.path.join(dst_dir, rel_root)
        for d_name in dirs:
            s_d = os.path.join(cur_root, d_name)
            t_d = os.path.join(target_cur, d_name)
            records.append(("dir", t_d, _stat_identity(s_d)))
        for f_name in files:
            s_f = os.path.join(cur_root, f_name)
            t_f = os.path.join(target_cur, f_name)
            records.append(("file", t_f, _stat_identity(s_f)))
    return records


def _publish_dir_no_overwrite(
    src_dir: str,
    dst_dir: str,
    committed_records: List[CommittedRecord],
) -> None:
    """
    overwrite=False 전용 새 폴더 게시 함수 (os.replace, 공유 폴더 병합, 게시 후 대상 ID 재조회 절대 금지):
    - 게시 전 스테이징 트리에서 확보한 식별자(pre_records)만 기록하며, 게시 후 대상 경로에서 ID를 다시 읽지 않습니다.
    """
    parent_dir = os.path.dirname(dst_dir)
    base_name = os.path.basename(dst_dir)
    existing_ci = _find_case_insensitive_existing(parent_dir, base_name)
    if existing_ci is not None or os.path.lexists(dst_dir):
        raise FileExistsError(
            f"기존 폴더/파일 보호(공유 폴더 병합 금지): '{existing_ci or dst_dir}' 항목이 이미 존재합니다."
        )

    if _supports_non_overwriting_rename():
        pre_records = _snapshot_tree_records(src_dir, dst_dir)
        os.rename(src_dir, dst_dir)
        committed_records.extend(pre_records)
        return

    # 비Windows(POSIX): os.mkdir 독점 생성 직후 O_NOFOLLOW fd로 디렉터리 ID 확보
    os.mkdir(dst_dir, 0o755)
    committed_records.append(("dir", dst_dir, _stat_identity(dst_dir)))
    for entry_name in sorted(os.listdir(src_dir)):
        s_child = os.path.join(src_dir, entry_name)
        d_child = os.path.join(dst_dir, entry_name)
        if os.path.isdir(s_child) and not is_symlink_or_reparse_point(s_child):
            _publish_dir_no_overwrite(s_child, d_child, committed_records)
        else:
            f_id = _publish_file_no_overwrite(s_child, d_child)
            committed_records.append(("file", d_child, f_id))


def _rollback_committed_records(committed_records: List[CommittedRecord]) -> None:
    """
    트랜잭션 롤백: 게시 전 스테이징에서 기록한 고유 식별자(rec_id)를 열린 핸들에서 직접 검증하여
    일치하는 파일과 빈 디렉터리만 핸들 기반으로 제거합니다(경로 이름 기반 삭제 경합 원천 차단).
    """
    for kind, abs_p, rec_id in reversed(committed_records):
        if kind == "file":
            _safe_unlink_if_same_file(abs_p, rec_id)

    dir_records = [r for r in committed_records if r[0] == "dir"]
    dir_records.sort(key=lambda r: len(Path(r[1]).parts), reverse=True)
    for _, abs_d, rec_id in dir_records:
        _safe_rmdir_if_same_dir(abs_d, rec_id)


def extract_archive_smart(
    archive_path: str,
    dest_dir: str,
    create_subfolder: bool = False,
    overwrite: bool = False,
    atomic_subfolder_only: bool = False,
) -> Tuple[bool, str, int]:
    """
    .zip, .tar, .tar.gz, .tgz, .tar.bz2, .tar.xz 압축 파일을 안전하게 해제합니다.
    [v3.1 핵심 보안·무결성 정책]
    1. 첫 쓰기 전 전수 검사(`inspect_archive_entries`):
       - `..`, 드라이브 문자, 절대/루트 경로, UNC, NTFS ADS(`:`), 예약 파일명, 끝 공백/점,
         심볼릭/하드 링크·Junction/Reparse, 대소문자 중복 및 대상 기존 파일/폴더 충돌을 사전 차단합니다.
       - 외부 추출기(`7z`, `tar`) CLI 폴백은 검증 우회 방지를 위해 비활성화되었습니다.
    2. 기본 덮어쓰기 금지(`overwrite=False`) 및 전용 임시 스테이징 폴더 추출 후 원자적 반영:
       - 먼저 전용 스테이징 폴더에 전체 항목을 풀고 검증한 뒤 대상 폴더에 반영합니다.
       - 추출 실패나 동시 충돌 시 기존 대상 파일(`existing.txt`)은 100% 보존되며 부분 반입 파일이 남지 않습니다.
    반환값: (성공 여부, 압축 해제된 대상 폴더 경로 또는 오류 메시지, 해제된 파일 수)
    """
    if overwrite:
        return False, "압축 해제 실패: 보안 정책상 기존 파일 덮어쓰기(overwrite=True) 경로는 제공하지 않습니다.", 0
    arc_norm = safe_norm_path(archive_path)
    if not os.path.isfile(arc_norm):
        return False, f"압축 파일을 찾을 수 없습니다: {arc_norm}", 0

    dest_base = safe_norm_path(dest_dir)
    if not dest_base:
        return False, "대상 폴더 경로가 비어 있습니다.", 0

    try:
        _ensure_no_reparse_in_base_dir(dest_base)
    except Exception as exc:
        return False, f"압축 해제 실패: {exc}", 0

    if create_subfolder:
        sub_name = strip_archive_stem(arc_norm).rstrip(" .") or "extracted"
        try:
            _validate_segment_security(sub_name, sub_name)
        except Exception as exc:
            return False, f"압축 해제 실패: {exc}", 0
        existing_sub = _find_case_insensitive_existing(dest_base, sub_name)
        if existing_sub is not None:
            if is_symlink_or_reparse_point(existing_sub):
                return (
                    False,
                    f"압축 해제 실패: 보안 차단 - 대상 하위 경로가 링크/Junction입니다 ({existing_sub})",
                    0,
                )
            if not overwrite:
                return (
                    False,
                    f"압축 해제 실패: 기존 폴더/파일 보호(덮어쓰기 금지) - '{existing_sub}' 항목이 이미 존재합니다.",
                    0,
                )
        target_root = safe_norm_path(os.path.join(dest_base, sub_name))
    else:
        target_root = dest_base

    # 1단계: 첫 쓰기 전 전수 검사 (이 단계에서는 디스크에 어떠한 폴더나 파일도 쓰지 않음)
    try:
        archive_kind, plan = inspect_archive_entries(arc_norm, target_root, overwrite=overwrite)
    except Exception as exc:
        return False, f"압축 해제 실패: {exc}", 0

    # 2단계: 전용 임시 스테이징 디렉터리에 전체 추출 및 무결성 검증
    stage_parent_base = dest_base if os.path.isdir(dest_base) else os.path.dirname(dest_base)
    try:
        os.makedirs(stage_parent_base, exist_ok=True)
        _ensure_no_reparse_in_base_dir(stage_parent_base)
    except Exception as exc:
        return False, f"압축 해제 실패: {exc}", 0

    staging_dir = tempfile.mkdtemp(prefix=".qdir_extract_stage_", dir=stage_parent_base)
    extracted_count = 0

    try:
        if archive_kind == "zip":
            with zipfile.ZipFile(arc_norm, "r") as zf:
                for item in plan:
                    segs: List[str] = item["segments"]
                    stage_target = safe_norm_path(os.path.join(staging_dir, *segs))
                    if os.path.commonpath([staging_dir, stage_target]).casefold() != staging_dir.casefold():
                        raise PermissionError(f"보안 차단: 스테이징 경로 이탈 감지 ({item['raw_name']})")
                    if item["is_dir"]:
                        os.makedirs(stage_target, exist_ok=True)
                        continue
                    os.makedirs(os.path.dirname(stage_target), exist_ok=True)
                    zinfo: zipfile.ZipInfo = item["zip_info"]
                    with zf.open(zinfo, "r") as src_f:
                        _write_stream_exclusive(src_f, stage_target)
                    extracted_count += 1
        elif archive_kind == "tar":
            with tarfile.open(arc_norm, "r:*") as tf:
                members = tf.getmembers()
                for item in plan:
                    segs = item["segments"]
                    stage_target = safe_norm_path(os.path.join(staging_dir, *segs))
                    if os.path.commonpath([staging_dir, stage_target]).casefold() != staging_dir.casefold():
                        raise PermissionError(f"보안 차단: 스테이징 경로 이탈 감지 ({item['raw_name']})")
                    if item["is_dir"]:
                        os.makedirs(stage_target, exist_ok=True)
                        continue
                    os.makedirs(os.path.dirname(stage_target), exist_ok=True)
                    member = members[int(item["index"])]
                    src_f = tf.extractfile(member)
                    if src_f is None:
                        raise IOError(f"TAR 항목 스트림을 읽을 수 없습니다: {item['raw_name']}")
                    with src_f:
                        _write_stream_exclusive(src_f, stage_target)
                    extracted_count += 1

        # 스테이징 트리 전체에 링크/Junction이 없는지 사후 검증
        _assert_tree_contains_no_reparse_or_links(staging_dir)

        # 3단계: 원자적/트랜잭션 반영 (동시 충돌 시 100% 롤백)
        _ensure_no_reparse_in_base_dir(dest_base)

        committed_records: List[CommittedRecord] = []
        if create_subfolder or not os.path.lexists(target_root):
            parent_of_target = os.path.dirname(target_root)
            os.makedirs(parent_of_target, exist_ok=True)
            _ensure_no_reparse_in_base_dir(parent_of_target)
            try:
                _publish_dir_no_overwrite(staging_dir, target_root, committed_records)
            except Exception:
                _rollback_committed_records(committed_records)
                raise
            return True, target_root, extracted_count

        if atomic_subfolder_only and not overwrite:
            raise FileExistsError(
                f"원자적 전용 새 폴더 게시 모드: 대상 폴더('{target_root}')가 이미 존재하여 공유 폴더 반입을 거부합니다."
            )
        if not os.path.isdir(target_root) or is_symlink_or_reparse_point(target_root):
            raise PermissionError(f"보안/충돌 차단: 대상 경로가 유효한 일반 폴더가 아닙니다 ({target_root})")
        _ensure_no_reparse_in_base_dir(target_root)

        top_names = sorted(os.listdir(staging_dir))
        # 커밋 직전 모든 최상위 항목에 대해 동시 충돌 및 링크 재검사
        for top_name in top_names:
            existing_top = _find_case_insensitive_existing(target_root, top_name)
            if existing_top is not None:
                if is_symlink_or_reparse_point(existing_top):
                    raise PermissionError(
                        f"보안 차단: 대상 경로에 링크/Junction이 감지되었습니다 ({existing_top})"
                    )
                if not overwrite:
                    raise FileExistsError(
                        f"기존 파일/폴더 보호(동시 충돌 및 공유 폴더 병합 차단): '{existing_top}' 항목이 이미 존재합니다."
                    )

        try:
            for top_name in top_names:
                src_top = os.path.join(staging_dir, top_name)
                dst_top = os.path.join(target_root, top_name)
                existing_top = _find_case_insensitive_existing(target_root, top_name)
                if existing_top is not None and not overwrite:
                    raise FileExistsError(
                        f"기존 파일/폴더 보호(동시 충돌 및 공유 폴더 병합 차단): '{existing_top}' 항목이 이미 존재합니다."
                    )
                if os.path.isdir(src_top) and not is_symlink_or_reparse_point(src_top):
                    _publish_dir_no_overwrite(src_top, dst_top, committed_records)
                else:
                    f_id = _publish_file_no_overwrite(src_top, dst_top)
                    committed_records.append(("file", dst_top, f_id))
        except Exception:
            _rollback_committed_records(committed_records)
            raise

        return True, target_root, extracted_count
    except Exception as exc:
        return False, f"압축 해제 실패: {exc}", 0
    finally:
        if os.path.exists(staging_dir):
            shutil.rmtree(staging_dir, ignore_errors=True)


def elide_middle_smart(text: str, max_visual_cols: int = 20) -> str:
    """한글(폭 2)과 영문/숫자(폭 1)의 시각적 폭을 계산해 확장자를 보존하며 가운데 말줄임을 수행합니다."""
    def _vlen(s: str) -> int:
        return sum(2 if ord(ch) > 127 else 1 for ch in s)

    if _vlen(text) <= max_visual_cols:
        return text
    keep_tail = min(6, max(3, len(text) // 3))
    tail = text[-keep_tail:]
    target_head = max(4, max_visual_cols - _vlen(tail) - 2)
    head_chars: List[str] = []
    acc = 0
    for ch in text:
        w = 2 if ord(ch) > 127 else 1
        if acc + w > target_head:
            break
        head_chars.append(ch)
        acc += w
    return f"{''.join(head_chars)}…{tail}"


_INVISIBLE_PATH_CHARS_RE = re.compile(
    r"[\u200b-\u200f\u202a-\u202e\u2060\u2066-\u2069\ufeff]"
)
_HEX_PERCENT_RE = re.compile(r"%[0-9A-Fa-f]{2}")
_WIN_DRIVE_PREFIX_RE = re.compile(r"^[A-Za-z]:(?:[\\/]|$)")


def _clean_raw_path_text(raw_input: str) -> str:
    """
    주소창/클립보드 입력에서 유니코드 방향·제로폭 제어문자(\u202a~\u202e, \u200b~\u200f, \ufeff),
    개행/탭 공백, Windows 탐색기 '경로로 복사' 따옴표를 안전하게 제거합니다.
    """
    if raw_input is None:
        return ""
    s = _INVISIBLE_PATH_CHARS_RE.sub("", str(raw_input)).replace("\x00", "")
    if "\r" in s or "\n" in s:
        non_empty_lines = [ln.strip() for ln in s.splitlines() if ln.strip()]
        s = non_empty_lines[0] if non_empty_lines else ""

    double_quotes = '"\u201c\u201d'
    single_quotes = "'\u2018\u2019"
    while s:
        prev = s
        s = _INVISIBLE_PATH_CHARS_RE.sub("", s).strip()
        if len(s) >= 2 and (
            (s[0] in double_quotes and s[-1] in double_quotes)
            or (s[0] in single_quotes and s[-1] in single_quotes)
        ):
            s = s[1:-1]
            continue
        # 큰따옴표(")는 Windows 파일명에 사용할 수 없으므로 비대칭 잔여 따옴표도 제거
        s = s.strip(double_quotes)
        if s == prev:
            break
    return _INVISIBLE_PATH_CHARS_RE.sub("", s).strip()


def safe_norm_path(path_str: str) -> str:
    """
    Google Drive(G:) 등 가상 드라이브에서 `Path.resolve()` 호출 시 발생하는
    Reparse Point 우회 및 `\\\\?\\` 확장 경로 왜곡을 방지하고 안전하게 표준 경로를 반환합니다.
    """
    s = _clean_raw_path_text(path_str)
    if not s:
        return ""
    if s[:8].upper() in ("\\\\?\\UNC\\", "//?/UNC/"):
        s = "\\\\" + s[8:]
    elif s.startswith(("\\\\?\\", "//?/")):
        s = s[4:]
    if platform.system() == "Windows":
        s = s.replace("/", "\\")
        if len(s) == 2 and s[0].isalpha() and s[1] == ":":
            s += "\\"
        return ntpath.normpath(ntpath.abspath(s))
    return os.path.normpath(os.path.abspath(s))


def normalize_user_input_path(raw_input: str) -> str:
    """
    사용자가 주소창에 입력하거나 붙여넣은 문자열을 실제 로컬/가상 드라이브 경로로 정규화합니다.
    - Windows 탐색기 '경로로 복사' 따옴표, 후행 슬래시/백슬래시, 앞뒤 공백·개행 제거
    - Windows 속성창 복사 시 포함되는 유니코드 방향 제어문자(\u202a~\u202e, \u200b, \ufeff 등) 제거
    - `file:///` 및 `%20` 등 URL 인코딩 경로 해독 (실제 존재하는 리터럴 `%` 파일명 보존)
    """
    s = _clean_raw_path_text(raw_input)
    if not s:
        return ""

    was_file_url = False
    if s.lower().startswith("file:"):
        was_file_url = True
        url_candidate = s
        if url_candidate[5:].startswith("\\"):
            url_candidate = "file://" + url_candidate[5:].lstrip("\\/").replace("\\", "/")
        parsed = urllib.parse.urlparse(url_candidate)
        path_part = _INVISIBLE_PATH_CHARS_RE.sub("", urllib.parse.unquote(parsed.path or ""))
        netloc_part = _INVISIBLE_PATH_CHARS_RE.sub("", urllib.parse.unquote(parsed.netloc or ""))
        if netloc_part and netloc_part.lower() != "localhost":
            if len(netloc_part) == 2 and netloc_part[0].isalpha() and netloc_part[1] in (":", "|"):
                s = f"{netloc_part[0]}:{path_part}"
            else:
                s = f"//{netloc_part}{path_part}"
        else:
            if re.match(r"^/+[A-Za-z][:|](?:[\\/]|$)", path_part):
                trimmed = path_part.lstrip("/")
                s = f"{trimmed[0]}:{trimmed[2:]}"
            else:
                s = path_part

    if s[:8].upper() in ("\\\\?\\UNC\\", "//?/UNC/"):
        s = "\\\\" + s[8:]
    elif s.startswith(("\\\\?\\", "//?/")):
        s = s[4:]

    s = os.path.expandvars(os.path.expanduser(s))

    if not was_file_url and "%" in s and _HEX_PERCENT_RE.search(s):
        literal_exists = False
        try:
            probe = s.replace("/", "\\") if platform.system() == "Windows" else s
            literal_exists = os.path.lexists(probe)
        except OSError:
            literal_exists = False
        if not literal_exists:
            try:
                unquoted = urllib.parse.unquote(s)
                if unquoted != s:
                    s = _INVISIBLE_PATH_CHARS_RE.sub("", unquoted)
            except Exception:
                pass

    s = _clean_raw_path_text(s)
    if not s:
        return ""

    is_win_style = (
        platform.system() == "Windows"
        or bool(_WIN_DRIVE_PREFIX_RE.match(s))
        or s.startswith("\\\\")
        or (was_file_url and s.startswith("//") and len(s) > 2 and s[2] != "/")
    )
    if is_win_style:
        s = s.replace("/", "\\")
        if len(s) == 2 and s[0].isalpha() and s[1] == ":":
            return f"{s}\\"
        return ntpath.normpath(s)
    return os.path.normpath(s)


def _looks_like_file_leaf(leaf_name: str) -> bool:
    """마지막 경로 세그먼트가 파일명 형태(유효 확장자 또는 dotfile)인지 판별합니다."""
    if not leaf_name or leaf_name in (".", ".."):
        return False
    if leaf_name.startswith(".") and len(leaf_name) > 1 and "." not in leaf_name[1:]:
        return True
    suffix = Path(leaf_name).suffix
    if not suffix or len(suffix) < 2 or len(suffix) > 16:
        return False
    ext_body = suffix[1:]
    return any(ch.isalpha() for ch in ext_body) and all(
        ch.isalnum() or ch in ("_", "-") for ch in ext_body
    )


def resolve_address_bar_target(
    raw_input: str,
    allow_missing_file_parent: bool = True,
) -> Dict[str, Any]:
    """
    주소창 입력 경로를 분석하여 이동 대상 디렉터리와 선택할 파일 정보를 반환합니다.
    반환 키:
      - kind: 'empty' | 'dir' | 'existing_file' | 'missing_file_in_existing_dir' | 'not_found'
      - normalized_input: 정규화된 입력 경로 문자열
      - target_dir: 이동할 최종(리프) 디렉터리 경로
      - select_file: 이동 후 목록에서 자동 선택·포커싱할 파일 경로 (파일 경로 입력 시)
      - missing_leaf_name: 존재하지 않는 리프 파일명 (부모 디렉터리가 실제 존재할 때)
    """
    cleaned = _clean_raw_path_text(raw_input)
    if not cleaned:
        return {
            "kind": "empty",
            "normalized_input": "",
            "target_dir": "",
            "select_file": "",
            "missing_leaf_name": "",
        }

    had_trailing_sep = cleaned.endswith(("/", "\\")) or cleaned.lower().endswith(("%2f", "%5c"))
    decoded_str = normalize_user_input_path(raw_input)
    if not decoded_str:
        return {
            "kind": "empty",
            "normalized_input": "",
            "target_dir": "",
            "select_file": "",
            "missing_leaf_name": "",
        }

    target = Path(decoded_str)
    try:
        exists = target.exists()
        is_dir = exists and target.is_dir()
        is_file = exists and target.is_file()
    except OSError:
        exists = is_dir = is_file = False

    if is_dir:
        return {
            "kind": "dir",
            "normalized_input": decoded_str,
            "target_dir": safe_norm_path(str(target)),
            "select_file": "",
            "missing_leaf_name": "",
        }

    if is_file and not had_trailing_sep:
        parent_dir = safe_norm_path(str(target.parent))
        file_norm = safe_norm_path(str(target))
        return {
            "kind": "existing_file",
            "normalized_input": decoded_str,
            "target_dir": parent_dir,
            "select_file": file_norm,
            "missing_leaf_name": "",
        }

    if not exists and allow_missing_file_parent and not had_trailing_sep:
        parent = target.parent
        if parent != target:
            try:
                parent_ok = parent.exists() and parent.is_dir()
            except OSError:
                parent_ok = False
            if parent_ok and _looks_like_file_leaf(target.name):
                return {
                    "kind": "missing_file_in_existing_dir",
                    "normalized_input": decoded_str,
                    "target_dir": safe_norm_path(str(parent)),
                    "select_file": "",
                    "missing_leaf_name": target.name,
                }

    return {
        "kind": "not_found",
        "normalized_input": decoded_str,
        "target_dir": "",
        "select_file": "",
        "missing_leaf_name": "",
    }


# ---------------------------------------------------------------------------
# 파일 매직 헤더(Magic Bytes) & 클라우드 스트리밍 상태 정밀 진단기
# ---------------------------------------------------------------------------
def diagnose_file_health(file_path: str) -> Dict[str, object]:
    """
    파일을 열기 전 실제 바이트 헤더와 Windows 클라우드 파일 속성을 정밀 검사합니다.
    반환 딕셔너리:
      - status: 'ok' | 'empty' | 'cloud_offline' | 'drm_encrypted' | 'ext_mismatch' | 'corrupted'
      - title: 요약 제목
      - detail: 상세 원인 및 해결 방법 설명
      - suggested_ext: 확장자 불일치 시 실제 포맷 확장자 (예: '.xls', '.html')
      - header_hex: 첫 16바이트 HEX 문자열
    """
    norm_p = safe_norm_path(file_path)
    p = Path(norm_p)
    ext = p.suffix.lower()

    # Windows 파일 속성 확인 (Cloud Offline / Recall on Data Access 여부)
    is_cloud_placeholder = False
    if platform.system() == "Windows":
        try:
            attrs = ctypes.windll.kernel32.GetFileAttributesW(ctypes.c_wchar_p(norm_p))
            if attrs != -1:
                # FILE_ATTRIBUTE_OFFLINE(0x1000) | FILE_ATTRIBUTE_RECALL_ON_OPEN(0x40000) | FILE_ATTRIBUTE_RECALL_ON_DATA_ACCESS(0x400000) | FILE_ATTRIBUTE_UNPINNED(0x100000)
                if attrs & (0x1000 | 0x40000 | 0x400000 | 0x100000):
                    is_cloud_placeholder = True
        except Exception:
            pass

    try:
        stat_size = p.stat().st_size
    except Exception:
        stat_size = -1

    try:
        with open(norm_p, "rb") as f:
            head = f.read(4096)
    except OSError as exc:
        win_err = getattr(exc, "winerror", None)
        return {
            "status": "cloud_offline",
            "title": "클라우드 파일 스트리밍(다운로드) 실패",
            "detail": (
                f"'{p.name}' 파일은 현재 PC에 저장되지 않은 '구글 드라이브 온라인 전용(스트리밍)' 파일입니다.\n"
                f"현재 Google Drive 데스크톱 프로그램이 오프라인이거나 연결이 끊겨 있어(WinError {win_err}) "
                f"실제 파일 데이터를 가져올 수 없습니다.\n\n"
                f"• 이미 로컬 캐시에 저장된 마크다운(.md) 등은 열리지만, 아직 다운로드되지 않은 HTML·엑셀·PDF는 "
                f"데이터를 읽지 못해 빈 화면이나 '손상된 파일' 오류가 발생합니다.\n"
                f"• 해결: 작업 표시줄 우측 하단의 [Google Drive] 앱을 재시작하여 온라인 상태로 연결해 주세요."
            ),
            "suggested_ext": "",
            "header_hex": "",
        }

    header_hex = head[:16].hex(" ").upper() if head else "(0 Bytes)"

    # 1) 0 바이트 파일이거나, 메타데이터 크기는 있는데 실제 읽힌 바이트가 0인 경우 (클라우드 스트리밍 차단)
    if len(head) == 0:
        if stat_size > 0 or is_cloud_placeholder:
            return {
                "status": "cloud_offline",
                "title": "구글 드라이브 스트리밍 데이터 미수신 (0 바이트 응답)",
                "detail": (
                    f"'{p.name}' 파일의 목록상 크기는 {format_size(stat_size)}이지만, "
                    f"실제 파일 데이터를 읽었을 때 0 바이트가 반환되었습니다.\n\n"
                    f"• 원인: Google Drive(G:) 가상 드라이브가 현재 오프라인/연결 끊김 상태여서 클라우드에서 파일 본문을 내려받지 못했습니다.\n"
                    f"• 그래서 크롬에서는 흰 빈 화면으로 뜨고, 엑셀과 아크로뱃에서는 '파일이 손상되었다'고 표시됩니다.\n"
                    f"• 해결: Google Drive 데스크톱 앱의 인터넷 연결/로그인 상태를 확인하거나 해당 폴더를 '오프라인 사용 가능'으로 설정해 주세요."
                ),
                "suggested_ext": "",
                "header_hex": header_hex,
            }
        return {
            "status": "empty",
            "title": "내용이 비어 있는 0 바이트(0 B) 파일",
            "detail": (
                f"'{p.name}' 파일은 실제 크기가 0 B인 빈 파일입니다.\n"
                f"내용이 전혀 없기 때문에 브라우저(HTML)에서는 빈 화면으로 열리고, "
                f"엑셀(.xlsx)이나 아크로뱃(.pdf)에서는 형식 오류(손상된 파일)가 발생합니다."
            ),
            "suggested_ext": "",
            "header_hex": header_hex,
        }

    # 2) 모든 바이트가 0x00(NULL)으로만 채워진 미동기화 플레이스홀더 검사
    if len(head) >= 64 and all(b == 0 for b in head):
        return {
            "status": "cloud_offline",
            "title": "미동기화 클라우드 파일 (NULL 블록 감지)",
            "detail": (
                f"'{p.name}' 파일의 데이터 영역이 모두 빈 값(0x00)으로 채워져 있습니다.\n"
                f"구글 드라이브(G:) 동기화가 완료되지 않았거나 오프라인 상태에서 캐시가 깨진 파일입니다."
            ),
            "suggested_ext": "",
            "header_hex": header_hex,
        }

    # 3) 기업/공공기관 문서 보안(DRM) 암호화 시그니처 검사 (감리/PMO 문서에서 매우 흔함)
    head_upper = head[:256].upper()
    drm_markers = [
        (b"FASOO", "Fasoo (파수닷컴) 문서보안 DRM"),
        (b"FSD", "Fasoo (파수닷컴) 문서보안 DRM"),
        (b"SOFTCAMP", "SoftCamp (소프트캠프) 문서보안 DRM"),
        (b"SCDSA", "SoftCamp (소프트캠프) 문서보안 DRM"),
        (b"MARKANY", "MarkAny (마크애니) 문서보안 DRM"),
        (b"DOCUMENT SAFER", "MarkAny Document Safer DRM"),
        (b"NASCA", "NASCA 문서보안 DRM"),
    ]
    for marker_bytes, drm_name in drm_markers:
        if marker_bytes in head_upper:
            return {
                "status": "drm_encrypted",
                "title": f"기업/기관 문서보안(DRM) 암호화 파일 ({drm_name})",
                "detail": (
                    f"'{p.name}' 파일은 [{drm_name}]으로 암호화되어 있는 보안 문서입니다.\n"
                    f"(파일 헤더: {header_hex})\n\n"
                    f"• 원인: 발주처/감리단/사내 PC의 DRM 에이전트가 설치되지 않은 환경에서 열면 "
                    f"엑셀(Excel)이나 아크로뱃(Acrobat)이 암호화된 헤더를 읽지 못해 '파일 형식 또는 확장명이 잘못되었다'거나 '손상되었다'고 표시합니다."
                ),
                "suggested_ext": "",
                "header_hex": header_hex,
            }

    # 4) PDF 파일(.pdf) 매직 헤더 검사 (%PDF-)
    if ext == ".pdf":
        if b"%PDF-" not in head[:1024]:
            # 혹시 HTML 에러 페이지가 .pdf 이름으로 저장된 경우인지 확인
            if b"<HTML" in head_upper or b"<!DOCTYPE HTML" in head_upper:
                return {
                    "status": "ext_mismatch",
                    "title": "확장자 불일치 (.pdf 이름이지만 실제 내용은 웹 HTML 문서)",
                    "detail": (
                        f"'{p.name}' 파일은 확장자가 .pdf로 되어 있으나, 실제 내부 데이터는 PDF(`%PDF-`)가 아니라 "
                        f"웹 페이지(HTML) 코드입니다.\n(헤더: {header_hex})\n\n"
                        f"• 원인: 웹사이트나 클라우드에서 다운로드할 때 로그인/오류 웹페이지가 .pdf 확장자로 저장된 경우입니다.\n"
                        f"• 아래 [내장 뷰어로 내용 확인] 버튼을 누르면 파일 안에 어떤 텍스트/웹페이지가 들어있는지 바로 볼 수 있습니다."
                    ),
                    "suggested_ext": ".html",
                    "header_hex": header_hex,
                }
            if head[:4] == b"PK\x03\x04":
                return {
                    "status": "ext_mismatch",
                    "title": "확장자 불일치 (.pdf 이름이지만 실제 내용은 ZIP/오피스 포맷)",
                    "detail": (
                        f"'{p.name}' 파일은 확장자가 .pdf이지만 실제 파일 헤더는 ZIP/Office(`PK\\x03\\x04`) 형식입니다.\n"
                        f"Adobe Acrobat에서는 열리지 않으며 확장자를 원래 형식으로 변경해야 합니다."
                    ),
                    "suggested_ext": ".zip",
                    "header_hex": header_hex,
                }
            return {
                "status": "corrupted",
                "title": "유효한 PDF 헤더(`%PDF-`)가 없는 손상/암호화 파일",
                "detail": (
                    f"'{p.name}' 파일 시작 부분에 표준 PDF 시그니처(`%PDF-`)가 존재하지 않습니다.\n"
                    f"• 실제 파일 시작 바이트(HEX): {header_hex}\n\n"
                    f"다운로드 중 파일이 깨졌거나 문서 보안(DRM)으로 암호화된 파일일 가능성이 높습니다."
                ),
                "suggested_ext": "",
                "header_hex": header_hex,
            }

    # 5) Excel 파일(.xlsx) 매직 헤더 검사 (표준 .xlsx는 PK\x03\x04 ZIP 아카이브여야 함!)
    if ext in (".xlsx", ".xlsm"):
        if head[:4] == b"\xd0\xcf\x11\xe0":
            # 구형 Excel 97-2003 (.xls) 또는 비밀번호/IRM 암호화된 오피스 문서(OLE2 Compound Document)
            return {
                "status": "ext_mismatch",
                "title": "구형 엑셀(.xls) 형식 또는 암호 보호된 문서 (확장자 불일치)",
                "detail": (
                    f"'{p.name}' 파일은 확장자가 `.xlsx`로 되어 있지만, 실제 내부 바이너리 구조는 "
                    f"ZIP(`.xlsx`)이 아니라 **OLE2 복합 문서(`.xls` 구형 엑셀 또는 암호 설정 문서, 헤더: D0 CF 11 E0)**입니다!\n\n"
                    f"• 원인: 최신 Microsoft Excel은 실제 구조가 `.xls`인 파일의 이름만 `.xlsx`로 되어 있으면 보안 정책상 "
                    f"'파일 형식 또는 파일 확장명이 잘못되어 열 수 없습니다'라며 실행을 차단합니다.\n"
                    f"• 해결: 아래 [.xls 확장자로 사본 만들어 바로 열기] 버튼을 누르면 즉시 정상 실행됩니다!"
                ),
                "suggested_ext": ".xls",
                "header_hex": header_hex,
            }
        if b"<HTML" in head_upper or b"<TABLE" in head_upper or b"<!DOCTYPE" in head_upper:
            # 웹 시스템(PMO/ERP)에서 엑셀 다운로드 시 흔히 발생하는 HTML Table -> .xlsx 저장 케이스
            return {
                "status": "ext_mismatch",
                "title": "웹 표(HTML) 형식의 엑셀 파일 (확장자 불일치)",
                "detail": (
                    f"'{p.name}' 파일은 확장자가 `.xlsx`이지만, 실제 내용은 그룹웨어/PMO 웹 시스템에서 내려받은 **HTML 표(`<table ...>`)** 데이터입니다!\n\n"
                    f"• 원인: Excel에서 `.xlsx` 확장자는 반드시 ZIP(OOXML) 구조만 허용하므로, HTML 표가 들어있으면 '확장명이 잘못되었다'며 열기를 거부합니다.\n"
                    f"• 해결: 아래 [내장 뷰어로 바로 보기] 또는 [.xls / .html로 사본 열어보기]를 클릭하세요!"
                ),
                "suggested_ext": ".xls",
                "header_hex": header_hex,
            }
        if head[:4] != b"PK\x03\x04":
            return {
                "status": "corrupted",
                "title": "표준 Excel(.xlsx) 헤더가 아닌 파일",
                "detail": (
                    f"'{p.name}' 파일이 표준 `.xlsx` (PK ZIP) 구조를 가지고 있지 않습니다.\n"
                    f"• 파일 시작 바이트(HEX): {header_hex}\n\n"
                    f"구글 드라이브 스트리밍 미완료, DRM 암호화, 또는 텍스트(CSV) 파일의 확장자만 `.xlsx`로 변경된 상태일 수 있습니다."
                ),
                "suggested_ext": "",
                "header_hex": header_hex,
            }

    return {
        "status": "ok",
        "title": "정상",
        "detail": "",
        "suggested_ext": "",
        "header_hex": header_hex,
    }


def read_text_file_smart(file_path: str, max_bytes: int = 262144) -> Tuple[str, str]:
    """UTF-8, UTF-8-SIG, CP949, UTF-16 순으로 텍스트/HTML 파일을 안전하게 읽어 (내용, 인코딩)을 반환합니다."""
    try:
        with open(file_path, "rb") as stream:
            raw = stream.read(max_bytes)
    except Exception as exc:
        return f"파일 읽기 오류: {exc}", "오류"
    if not raw:
        return "", "빈 파일 (0 B)"
    for enc in ("utf-8-sig", "utf-8", "cp949", "euc-kr", "utf-16"):
        try:
            return raw.decode(enc), enc.upper()
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="replace"), "UTF-8 (일부 대체)"


def parse_xlsx_preview_sheets(file_path: str, max_rows: int = 200) -> Tuple[List[Tuple[str, List[List[str]]]], str]:
    """Compatibility adapter; the two Qt surfaces share the sparse sheet model."""
    from pyquaddir_sheets import workbook
    try:
        sheets = workbook(Path(file_path).read_bytes(), max_rows=max_rows, max_cols=50)
        return [(sheet.title, [[sheet.cells.get((r, c), ("",))[0] for c in range(1, sheet.cols + 1)]
                               for r in range(1, sheet.rows + 1)]) for sheet in sheets], ""
    except Exception as exc:
        return [], str(exc)


def safe_delete_path(target_path: str) -> Tuple[bool, str]:
    """
    로컬 드라이브 및 Google Drive(G:) 등 가상 드라이브의 파일/폴더를 다단계로 안전하게 삭제합니다.
    """
    norm_p = safe_norm_path(target_path)
    if not os.path.exists(norm_p) and not os.path.islink(norm_p):
        return True, ""

    is_dir = os.path.isdir(norm_p) and not os.path.islink(norm_p)

    if platform.system() == "Windows":
        try:
            ctypes.windll.kernel32.SetFileAttributesW(ctypes.c_wchar_p(norm_p), 0x80)
        except Exception:
            pass

    last_exc: Optional[Exception] = None
    try:
        if is_dir:
            def _onerror(func, path, exc_info):
                if platform.system() == "Windows":
                    try:
                        ctypes.windll.kernel32.SetFileAttributesW(ctypes.c_wchar_p(path), 0x80)
                    except Exception:
                        pass
                func(path)

            shutil.rmtree(norm_p, onerror=_onerror)
        else:
            os.unlink(norm_p)
        if not os.path.exists(norm_p):
            return True, ""
    except Exception as exc:
        last_exc = exc

    if platform.system() == "Windows":
        try:
            CREATE_NO_WINDOW = 0x08000000
            cmd = ["cmd.exe", "/c", "rd", "/s", "/q", norm_p] if is_dir else ["cmd.exe", "/c", "del", "/f", "/q", norm_p]
            subprocess.run(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                creationflags=CREATE_NO_WINDOW,
                timeout=8,
            )
            if not os.path.exists(norm_p):
                return True, ""
        except Exception:
            pass

        try:
            class SHFILEOPSTRUCTW(ctypes.Structure):
                _fields_ = [
                    ("hwnd", ctypes.c_void_p),
                    ("wFunc", ctypes.c_uint),
                    ("pFrom", ctypes.c_wchar_p),
                    ("pTo", ctypes.c_wchar_p),
                    ("fFlags", ctypes.c_ushort),
                    ("fAnyOperationsAborted", ctypes.c_int),
                    ("hNameMappings", ctypes.c_void_p),
                    ("lpszProgressTitle", ctypes.c_wchar_p),
                ]

            op = SHFILEOPSTRUCTW()
            op.hwnd = None
            op.wFunc = 3  # FO_DELETE
            op.pFrom = norm_p + "\0\0"
            op.pTo = None
            op.fFlags = 0x0010 | 0x0400 | 0x0004
            res = ctypes.windll.shell32.SHFileOperationW(ctypes.byref(op))
            if res == 0 and not os.path.exists(norm_p):
                return True, ""
        except Exception:
            pass

    win_err = getattr(last_exc, "winerror", None)
    err_str = str(last_exc) if last_exc else "알 수 없는 삭제 거부 오류"
    if win_err in (387, 380, 362, 4390) or "인터넷" in err_str or "클라우드" in err_str or "network" in err_str.lower():
        return (
            False,
            f"{Path(norm_p).name}: Google Drive 데스크톱(G:) 클라우드 오프라인 보호 오류 (WinError {win_err})\n"
            f"   → 원인: Google Drive 데스크톱 프로그램이 현재 오프라인/일시중지 상태여서 온라인 전용 파일 삭제를 차단했습니다.\n"
            f"   → 해결: 우측 하단 트레이의 [Google Drive] 아이콘 상태를 확인하거나 구글 드라이브 웹에서 삭제해 주세요.",
        )
    return False, f"{Path(norm_p).name}: {err_str}"


def copy_to_local_temp_cache(file_path: str, override_ext: Optional[str] = None) -> str:
    """
    가상 드라이브(G:)에서 직접 열 때 발생하는 파일 잠금/스트리밍 오류나 확장자 불일치를 우회하기 위해
    로컬 `%TEMP%\\QDir_OpenCache` 폴더로 사본을 복사한 뒤 그 경로를 반환합니다.
    """
    norm_p = safe_norm_path(file_path)
    p = Path(norm_p)
    cache_dir = (
        (_ACTIVE_PROFILE_DIR / "QDir_OpenCache")
        if _ACTIVE_PROFILE_DIR is not None
        else (
            Path(safe_norm_path(os.environ["QDIR_PROFILE_DIR"])) / "QDir_OpenCache"
            if os.environ.get("QDIR_PROFILE_DIR", "").strip()
            else Path(tempfile.gettempdir()) / "QDir_OpenCache"
        )
    )
    cache_dir.mkdir(parents=True, exist_ok=True)

    target_name = f"{p.stem}{override_ext}" if override_ext else p.name
    dest_path = cache_dir / target_name
    shutil.copy2(norm_p, dest_path)
    return str(dest_path)


def open_path_with_os(target_path: str, use_local_cache_for_virtual: bool = False) -> None:
    """
    파일이나 폴더를 OS 기본 프로그램으로 안전하게 실행합니다.
    - 클라우드(G:) 파일 실행 전 사전 동기화(Pre-hydration)를 수행합니다.
    - Windows에서는 ShellExecuteW에 상위 폴더를 Working Directory로 지정하여 실행합니다.
    """
    norm_p = safe_norm_path(target_path)

    if os.path.isfile(norm_p):
        if use_local_cache_for_virtual:
            norm_p = copy_to_local_temp_cache(norm_p)
        else:
            # 클라우드 스트리밍 파일 전체/앞부분 사전 읽기(Hydration 유도)
            try:
                with open(norm_p, "rb") as f:
                    f.read(65536)
            except Exception:
                pass

    if platform.system() == "Windows":
        work_dir = norm_p if os.path.isdir(norm_p) else os.path.dirname(norm_p)
        try:
            res = ctypes.windll.shell32.ShellExecuteW(
                None, "open", norm_p, None, work_dir, 1  # SW_SHOWNORMAL = 1
            )
            if res > 32:
                return
        except Exception:
            pass
        os.startfile(norm_p)  # type: ignore[attr-defined]
    elif platform.system() == "Darwin":
        subprocess.Popen(["open", norm_p])
    else:
        subprocess.Popen(["xdg-open", norm_p])


_ACTIVE_PROFILE_DIR: Optional[Path] = None
_ACTIVE_CONFIG_PATH: Optional[Path] = None


def set_active_profile(
    profile_dir: Optional[str] = None,
    config_path: Optional[str] = None,
) -> None:
    """
    테스트 전용 프로필 폴더(`--profile-dir` / `QDIR_PROFILE_DIR`) 또는 단일 설정 파일(`--config` / `QDIR_CONFIG_PATH`)을
    활성화합니다. 지정된 경우 사용자 홈(`~`)이나 실행 파일 인접(`.pyquaddir_session.json`, `.qdir_session.json`)을 절대 읽거나 쓰지 않습니다.
    """
    global _ACTIVE_PROFILE_DIR, _ACTIVE_CONFIG_PATH
    _ACTIVE_CONFIG_PATH = Path(safe_norm_path(config_path)) if config_path else None
    _ACTIVE_PROFILE_DIR = Path(safe_norm_path(profile_dir)) if profile_dir else None


def get_active_profile_dir() -> Optional[Path]:
    """현재 활성화된 격리 프로필 디렉터리를 반환합니다 (미설정 기본 실행 시 None, 폴더 자동 생성 없음)."""
    if _ACTIVE_PROFILE_DIR is not None:
        return _ACTIVE_PROFILE_DIR
    env_prof = os.environ.get("QDIR_PROFILE_DIR", "").strip()
    if env_prof:
        return Path(safe_norm_path(env_prof))
    if _ACTIVE_CONFIG_PATH is not None:
        return _ACTIVE_CONFIG_PATH.parent
    env_cfg = os.environ.get("QDIR_CONFIG_PATH", "").strip()
    if env_cfg:
        return Path(safe_norm_path(env_cfg)).parent
    return None


def get_snapshot_storage_dir() -> Path:
    """기준선 스냅샷 저장소 경로를 계산만 하여 반환합니다 (명시적 저장 전 디스크에 폴더를 생성하지 않음)."""
    prof_dir = get_active_profile_dir()
    if prof_dir is not None:
        return prof_dir / "snapshots"
    return Path(safe_norm_path(str(Path.home() / ".pyquaddir_snapshots")))


def is_isolated_profile_active() -> bool:
    """현재 테스트 전용 격리 프로필 또는 지정 설정 파일 모드가 활성화되어 있는지 반환합니다."""
    return bool(
        _ACTIVE_CONFIG_PATH is not None
        or _ACTIVE_PROFILE_DIR is not None
        or os.environ.get("QDIR_CONFIG_PATH", "").strip()
        or os.environ.get("QDIR_PROFILE_DIR", "").strip()
    )


def get_config_candidate_paths() -> List[Path]:
    """
    설정/세션 후보 경로를 반환합니다.
    - 격리 프로필(`--profile-dir` / `QDIR_PROFILE_DIR` / `--config` / `QDIR_CONFIG_PATH`)이 지정된 경우,
      오직 해당 격리 경로만 반환하며 사용자 홈과 실행 파일 인접 설정은 절대 건드리지 않습니다.
    """
    if _ACTIVE_CONFIG_PATH is not None:
        return [_ACTIVE_CONFIG_PATH]

    env_cfg = os.environ.get("QDIR_CONFIG_PATH", "").strip()
    if env_cfg:
        return [Path(safe_norm_path(env_cfg))]

    if _ACTIVE_PROFILE_DIR is not None:
        return [
            _ACTIVE_PROFILE_DIR / ".qdir_session.json",
            _ACTIVE_PROFILE_DIR / ".qdir_py_config.json",
        ]

    env_prof = os.environ.get("QDIR_PROFILE_DIR", "").strip()
    if env_prof:
        prof_p = Path(safe_norm_path(env_prof))
        return [
            prof_p / ".qdir_session.json",
            prof_p / ".qdir_py_config.json",
        ]

    paths: List[Path] = []
    try:
        if getattr(sys, "frozen", False):
            exe_dir = Path(os.path.dirname(os.path.abspath(sys.executable)))
        else:
            exe_dir = Path(os.path.dirname(os.path.abspath(__file__)))
        for name in (".pyquaddir_session.json", ".qdir_session.json"):
            cand = exe_dir / name
            if cand not in paths:
                paths.append(cand)
    except Exception:
        pass
    for home_cand in (Path.home() / ".pyquaddir_config.json", CONFIG_PATH):
        if home_cand not in paths:
            paths.append(home_cand)
    return paths


def load_app_config() -> Dict[str, object]:
    """가장 최근에 저장된 설정/세션 파일을 읽어 반환합니다."""
    candidates = [p for p in get_config_candidate_paths() if p.exists()]
    if not candidates:
        return {}
    candidates.sort(key=lambda p: p.stat().st_mtime if p.exists() else 0.0, reverse=True)
    for c_path in candidates:
        try:
            data = json.loads(c_path.read_text(encoding="utf-8"))
            if isinstance(data, dict) and data:
                return data
        except Exception:
            continue
    return {}


def merge_engine_config(
    existing: Dict[str, object],
    new_data: Dict[str, object],
    engine: str = "qt",
) -> Dict[str, object]:
    """
    Qt와 Tk 엔진 전환 시에도 기존 보기·창·탭·즐겨찾기·색상 규칙 설정이 절대 유실되지 않도록
    기존 설정과 새 설정을 비파괴적으로 병합하고 엔진별 스냅샷(`engines.qt`, `engines.tk`)을 함께 유지합니다.
    """
    merged: Dict[str, object] = json.loads(json.dumps(existing)) if isinstance(existing, dict) else {}
    qt_only_keys = (
        "default_view_mode",
        "show_icons",
        "show_file_extensions",
        "show_hidden_files",
        "pane_tab_view_modes",
        "window_geometry",
    )

    for k, v in new_data.items():
        if k in ("favorites", "color_rules") and not v and merged.get(k):
            continue
        merged[k] = v

    # Tk에서 저장할 때 Qt 전용 키가 누락되어 있으면 기존 값을 보존하고 탭별 보기 모드를 탭 수에 맞춰 동기화
    if engine == "tk":
        for qk in qt_only_keys:
            if qk not in new_data and qk in existing:
                merged[qk] = existing[qk]
        default_vm = str(merged.get("default_view_mode", "details"))
        pane_tabs = merged.get("pane_tabs")
        old_vms = existing.get("pane_tab_view_modes")
        if isinstance(pane_tabs, list):
            synced_vms: List[List[str]] = []
            for p_i, t_list in enumerate(pane_tabs):
                t_count = len(t_list) if isinstance(t_list, list) else 1
                prev_p_vms = (
                    old_vms[p_i]
                    if isinstance(old_vms, list) and p_i < len(old_vms) and isinstance(old_vms[p_i], list)
                    else []
                )
                row_vms = [
                    str(prev_p_vms[t_i]) if t_i < len(prev_p_vms) else default_vm
                    for t_i in range(t_count)
                ]
                synced_vms.append(row_vms)
            merged["pane_tab_view_modes"] = synced_vms
        # Tk에서 지원하지 않는 Qt 3분할 레이아웃(3_left, 3_top)이 기존 설정에 있었다면 qt_layout_mode에 보존
        prev_layout = str(existing.get("layout_mode", ""))
        if prev_layout in ("3_left", "3_top"):
            merged["qt_preferred_layout"] = prev_layout

    merged.setdefault("default_view_mode", "details")
    merged.setdefault("show_icons", True)
    merged.setdefault("show_file_extensions", True)
    merged.setdefault("show_hidden_files", False)
    merged.setdefault("window_geometry", [80, 60, 1520, 940, False])
    merged["schema_version"] = "3.1"
    merged["last_engine"] = engine

    engines_map = merged.get("engines")
    if not isinstance(engines_map, dict):
        engines_map = {}
    engines_map[engine] = json.loads(json.dumps(new_data))
    merged["engines"] = engines_map
    return merged


def save_app_config(data: Dict[str, object], engine: str = "qt") -> None:
    """
    기존 설정과 병합하여 원자적(임시 파일 기록 후 교체)으로 설정을 저장합니다.
    격리 프로필이 활성화된 경우 오직 격리 프로필 경로에만 기록합니다.
    """
    existing = load_app_config()
    merged = merge_engine_config(existing, data, engine=engine)
    payload = json.dumps(merged, ensure_ascii=False, indent=2)
    all_cands = get_config_candidate_paths()
    if is_isolated_profile_active():
        target_cands = all_cands
    else:
        existing_cands = [p for p in all_cands if p.exists()]
        target_cands = existing_cands if existing_cands else all_cands
    for c_path in target_cands:
        try:
            c_path.parent.mkdir(parents=True, exist_ok=True)
            tmp_p = c_path.with_name(f"{c_path.name}.tmp_{os.getpid()}")
            tmp_p.write_text(payload, encoding="utf-8")
            os.replace(str(tmp_p), str(c_path))
        except Exception:
            pass


def resolve_restorable_dir(path_str: str) -> Optional[str]:
    """
    저장된 디렉터리 경로를 복원할 때 해당 폴더가 존재하면 그대로 반환하고,
    만약 종료 사이에 하위 폴더가 삭제/이동되었다면 가장 가까운 상위 폴더를 찾아 반환합니다.
    """
    if not path_str:
        return None
    norm = normalize_user_input_path(str(path_str))
    if not norm:
        return None
    curr = Path(norm)
    for _ in range(15):
        try:
            if curr.exists() and curr.is_dir():
                return safe_norm_path(str(curr))
        except Exception:
            pass
        parent = curr.parent
        if parent == curr:
            break
        curr = parent
    return None


def get_default_favorites() -> List[Dict[str, str]]:
    home = Path.home()
    candidates = [
        ("홈 폴더", home),
        ("바탕화면", home / "Desktop"),
        ("다운로드", home / "Downloads"),
        ("문서", home / "Documents"),
        ("사진", home / "Pictures"),
    ]
    favs: List[Dict[str, str]] = []
    for name, path in candidates:
        if path.exists() and path.is_dir():
            favs.append({"name": name, "path": safe_norm_path(str(path))})
    return favs


def get_mounted_drives() -> List[Dict[str, object]]:
    drives: List[Dict[str, object]] = []
    if platform.system() == "Windows":
        try:
            bitmask = ctypes.windll.kernel32.GetLogicalDrives()
        except Exception:
            bitmask = 0
        for i in range(26):
            if bitmask & (1 << i):
                letter = f"{chr(65 + i)}:\\"
                if os.path.exists(letter):
                    label = _get_windows_volume_label(letter)
                    free_b, total_b = _safe_disk_usage(letter)
                    drives.append({
                        "root": letter,
                        "label": label,
                        "free": free_b,
                        "total": total_b,
                    })
    else:
        for root_candidate in ("/", str(Path.home())):
            if os.path.exists(root_candidate):
                free_b, total_b = _safe_disk_usage(root_candidate)
                drives.append({
                    "root": root_candidate,
                    "label": "루트" if root_candidate == "/" else "홈",
                    "free": free_b,
                    "total": total_b,
                })
    return drives


def _get_windows_volume_label(drive_root: str) -> str:
    if platform.system() != "Windows":
        return ""
    try:
        vol_buf = ctypes.create_unicode_buffer(261)
        fs_buf = ctypes.create_unicode_buffer(261)
        ctypes.windll.kernel32.GetVolumeInformationW(
            ctypes.c_wchar_p(drive_root),
            vol_buf,
            ctypes.sizeof(vol_buf),
            None,
            None,
            None,
            fs_buf,
            ctypes.sizeof(fs_buf),
        )
        return vol_buf.value or "로컬 디스크"
    except Exception:
        return "로컬 디스크"


def _safe_disk_usage(path: str) -> Tuple[int, int]:
    try:
        usage = shutil.disk_usage(path)
        return usage.free, usage.total
    except Exception:
        return 0, 0


def format_size(size_bytes: int) -> str:
    if size_bytes < 0:
        return ""
    if size_bytes < 1024:
        return f"{size_bytes:,} B"
    units = ["KB", "MB", "GB", "TB", "PB"]
    val = float(size_bytes)
    for unit in units:
        val /= 1024.0
        if val < 1024.0 or unit == units[-1]:
            return f"{val:,.1f} {unit}" if val < 100 else f"{val:,.0f} {unit}"
    return f"{size_bytes:,} B"


def classify_size_bucket(size_b: int, is_dir: bool) -> str:
    if is_dir:
        return "0. 폴더"
    if size_b == 0:
        return "1. 빈 파일 (0 B)"
    if size_b < 100 * 1024:
        return "2. 아주 작음 (< 100 KB)"
    if size_b < 5 * 1024 * 1024:
        return "3. 보통 (100 KB ~ 5 MB)"
    if size_b < 100 * 1024 * 1024:
        return "4. 큼 (5 MB ~ 100 MB)"
    return "5. 아주 큼 (> 100 MB)"


NEW_ITEM_TYPES = (
    ("폴더\tCtrl+Shift+N", None),
    ("텍스트 문서 (.txt)", "새 텍스트 문서.txt"),
    ("마크다운 문서 (.md)", "노트.md"),
    ("HTML 문서 (.html)", "index.html"),
    ("Python 파일 (.py)", "script.py"),
    ("배치 파일 (.bat)", "run.bat"),
)


def suggested_new_name(directory: Path, filename: str, folder: bool = False) -> str:
    """Suggest a free name; the final write independently enforces exclusive creation."""
    stem, suffix = (filename, "") if folder else os.path.splitext(filename)
    name, number = filename, 2
    while os.path.lexists(directory / name):
        name = f"{stem} ({number}){suffix}"
        number += 1
    return name


def menu_action(menu, label, callback, *args):
    action = menu.addAction(label)
    action.triggered.connect(lambda checked=False: callback(*args))
    return action

def populate_new_menu(menu, get_tab):
    def create(default_name):
        tab = get_tab()
        if tab is not None:
            if default_name is None:
                tab.create_new_folder()
            else:
                tab.create_new_text_file(default_name)

    for label, default_name in NEW_ITEM_TYPES:
        menu_action(menu, label, create, default_name)

def show_keyboard_context_menu(view):
    index = view.currentIndex()
    selection = view.selectionModel()
    if not selection.isSelected(index):
        selected = selection.selectedIndexes()
        index = selected[0] if selected else None
    pos = view.viewport().rect().center()
    if index is not None and index.isValid():
        view.scrollTo(index)
        pos = view.visualRect(index).center()
    view.dir_tab._show_context_menu(pos)


def _transfer_identity(path: Path):
    """Identify the object reached through an existing path, including directory aliases."""
    info = path.stat()
    if not info.st_ino:
        raise OSError(f"파일 시스템에서 항목을 식별할 수 없습니다: {path}")
    return info.st_dev, info.st_ino


def _transfer_target_identity(target: Path):
    try:
        return _transfer_identity(target)
    except FileNotFoundError:
        if os.path.lexists(target):
            raise OSError(f"대상 항목을 열 수 없습니다: {target}")
        return None


def _contains_transfer_path(folder_identity, path: Path) -> bool:
    # Only use the canonical path for comparison; transfer with the user's original path.
    physical_path = path.resolve(strict=True)
    return any(_transfer_identity(parent) == folder_identity
               for parent in (physical_path, *physical_path.parents))


def get_unique_target_path(dest_dir: Path, name: str) -> Path:
    candidate = dest_dir / name
    if not candidate.exists():
        return candidate
    stem = Path(name).stem
    suffix = Path(name).suffix
    counter = 1
    while True:
        new_name = f"{stem} ({counter}){suffix}"
        candidate = dest_dir / new_name
        if not candidate.exists():
            return candidate
        counter += 1


def match_color_hex(
    color_rules: Dict[str, Dict[str, object]],
    dark_mode: bool,
    color_filter_enabled: bool,
    is_dir: bool,
    ext: str,
) -> Optional[str]:
    if not color_filter_enabled:
        return None
    color_key = "color_dark" if dark_mode else "color_light"
    if is_dir:
        dir_rule = color_rules.get("폴더 (Directory)")
        if dir_rule and dir_rule.get("enabled", True):
            return str(dir_rule.get(color_key, "#FBBF24"))
        return None
    if not ext:
        return None
    ext_lower = ext.lower()
    for cat_name, rule in color_rules.items():
        if cat_name.startswith("폴더") or not rule.get("enabled", True):
            continue
        exts = rule.get("extensions", [])
        if isinstance(exts, list) and ext_lower in exts:
            return str(rule.get(color_key, "#38BDF8"))
    return None


def get_initial_4_paths() -> List[str]:
    home = Path.home()
    first_drive = home.anchor or str(home)
    return [
        first_drive,
        str(home / "Desktop") if (home / "Desktop").is_dir() else str(home),
        str(home / "Downloads") if (home / "Downloads").is_dir() else str(home),
        str(home / "Documents") if (home / "Documents").is_dir() else str(home),
    ]


# ---------------------------------------------------------------------------
# 엔진 선택 및 PyQt6 부트스트랩
# ---------------------------------------------------------------------------
def _check_or_install_pyqt6() -> bool:
    if "--tk" in sys.argv:
        return False
    if getattr(sys, "frozen", False):
        try:
            import PyQt6  # noqa: F401
            return True
        except ImportError:
            return False
    try:
        import PyQt6  # noqa: F401
        return True
    except ImportError:
        if (
            getattr(sys, "frozen", False)
            or getattr(sys, "_qdir_self_test_gui", False)
            or os.environ.get("QDIR_NO_AUTO_INSTALL")
        ):
            return False

    msg = (
        "고해상도 썸네일 및 탐색기 기능을 지원하는 'PyQt6' 엔진이 아직 설치되어 있지 않습니다.\n\n"
        "• [예(Y)] 클릭: PyQt6를 자동 설치(pip install PyQt6) 후 실행\n"
        "• [아니오(N)] 클릭: 별도 설치 없이 내장 Tkinter 엔진으로 즉시 실행"
    )
    install = False
    if platform.system() == "Windows":
        try:
            res = ctypes.windll.user32.MessageBoxW(0, msg, "PyQuadDir 실행 엔진 선택", 0x24)
            install = (res == 6)
        except Exception:
            install = False
    else:
        if sys.stdin and sys.stdin.isatty():
            print(msg)
            ans = input("PyQt6 자동 설치 진행 [Y/n]: ").strip().lower()
            install = ans in ("", "y", "yes")

    if install:
        try:
            subprocess.check_call([sys.executable, "-m", "pip", "install", "PyQt6"])
            import PyQt6  # noqa: F401
            return True
        except Exception as exc:
            print(f"PyQt6 설치 실패 ({exc}) -> 내장 Tkinter 엔진으로 구동합니다.")
            return False
    return False


# ===========================================================================
# 1. PyQt6 기반 메인 PyQuadDir 엔진
# ===========================================================================
def run_pyqt6_app() -> None:
    from PyQt6.QtCore import (
        QFileInfo,
        QItemSelection,
        QItemSelectionModel,
        QMimeData,
        QPoint,
        QPointF,
        QRect,
        QRectF,
        QSize,
        QTimer,
        Qt,
        QUrl,
        pyqtSignal,
    )
    from PyQt6.QtGui import (
        QColor,
        QDesktopServices,
        QDrag,
        QFont,
        QFontMetrics,
        QIcon,
        QImageReader,
        QKeySequence,
        QPainter,
        QPalette,
        QPen,
        QPixmap,
        QShortcut,
        QTextLayout,
        QTextOption,
    )
    from PyQt6.QtWidgets import (
        QAbstractItemView,
        QApplication,
        QCheckBox,
        QColorDialog,
        QDialog,
        QDialogButtonBox,
        QFileIconProvider,
        QFormLayout,
        QFrame,
        QHBoxLayout,
        QHeaderView,
        QInputDialog,
        QLabel,
        QLineEdit,
        QListView,
        QListWidget,
        QListWidgetItem,
        QMainWindow,
        QMenu,
        QMessageBox,
        QPlainTextEdit,
        QPushButton,
        QRubberBand,
        QSizePolicy,
        QSplitter,

        QStackedWidget,
        QStatusBar,
        QStyle,
        QStyledItemDelegate,
        QTabBar,
        QTableWidget,
        QTableWidgetItem,
        QTabWidget,
        QTextBrowser,
        QToolBar,
        QToolButton,
        QVBoxLayout,
        QWidget,
    )

    def build_app_palette(dark_mode: bool) -> QPalette:
        pal = QPalette()
        if dark_mode:
            bg = QColor("#0B1120")
            base = QColor("#0F172A")
            alt = QColor("#131C31")
            surface = QColor("#1E293B")
            fg = QColor("#F8FAFC")
            dim = QColor("#94A3B8")
            accent = QColor("#2563EB")
            link = QColor("#38BDF8")
        else:
            bg = QColor("#E2E8F0")
            base = QColor("#FFFFFF")
            alt = QColor("#F8FAFC")
            surface = QColor("#F1F5F9")
            fg = QColor("#0F172A")
            dim = QColor("#64748B")
            accent = QColor("#2563EB")
            link = QColor("#1D4ED8")
        pal.setColor(QPalette.ColorRole.Window, bg)
        pal.setColor(QPalette.ColorRole.WindowText, fg)
        pal.setColor(QPalette.ColorRole.Base, base)
        pal.setColor(QPalette.ColorRole.AlternateBase, alt)
        pal.setColor(QPalette.ColorRole.ToolTipBase, surface)
        pal.setColor(QPalette.ColorRole.ToolTipText, fg)
        pal.setColor(QPalette.ColorRole.Text, fg)
        pal.setColor(QPalette.ColorRole.Button, surface)
        pal.setColor(QPalette.ColorRole.ButtonText, fg)
        pal.setColor(QPalette.ColorRole.BrightText, QColor("#FFFFFF"))
        pal.setColor(QPalette.ColorRole.Highlight, accent)
        pal.setColor(QPalette.ColorRole.HighlightedText, QColor("#FFFFFF"))
        pal.setColor(QPalette.ColorRole.Link, link)
        pal.setColor(QPalette.ColorRole.PlaceholderText, dim)
        pal.setColor(QPalette.ColorGroup.Disabled, QPalette.ColorRole.Text, dim)
        pal.setColor(QPalette.ColorGroup.Disabled, QPalette.ColorRole.ButtonText, dim)
        pal.setColor(QPalette.ColorGroup.Disabled, QPalette.ColorRole.WindowText, dim)
        return pal

    def apply_native_dark_titlebar(widget: QWidget, dark_mode: bool) -> None:
        if sys.platform != "win32" or widget is None:
            return
        try:
            import ctypes
            hwnd = int(widget.winId())
            val = ctypes.c_int(1 if dark_mode else 0)
            dwmapi = ctypes.windll.dwmapi
            for attr in (20, 19):  # DWMWA_USE_IMMERSIVE_DARK_MODE (Win11/Win10)
                if dwmapi.DwmSetWindowAttribute(hwnd, attr, ctypes.byref(val), ctypes.sizeof(val)) == 0:
                    break
        except Exception:
            pass

    class ElidedLabel(QLabel):
        """
        텍스트 길이에 따라 위젯의 minimumSizeHint가 늘어나면서 창이나 분할 패널 크기가
        튀는(Jumping) 현상을 원천 방지하는 말줄임(Elide) 전용 라벨입니다.
        """
        def __init__(
            self,
            text: str = "",
            elide_mode: Qt.TextElideMode = Qt.TextElideMode.ElideRight,
            parent: Optional[QWidget] = None,
        ):
            super().__init__(text, parent)
            self._elide_mode = elide_mode
            self.setMinimumWidth(0)
            self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)

        def minimumSizeHint(self) -> QSize:
            return QSize(0, super().minimumSizeHint().height())

        def sizeHint(self) -> QSize:
            return QSize(120, super().sizeHint().height())

        def paintEvent(self, event) -> None:
            painter = QPainter(self)
            metrics = QFontMetrics(self.font())
            avail_w = max(10, self.contentsRect().width())
            elided = metrics.elidedText(self.text(), self._elide_mode, avail_w)
            painter.drawText(
                self.contentsRect(),
                int(self.alignment() | Qt.AlignmentFlag.AlignVCenter),
                elided,
            )
            painter.end()

    class AddressLineEdit(QLineEdit):
        """
        주소창 전용 QLineEdit 서브클래스:
        - Return/Enter 입력 시 QLineEdit 기본 구현의 `event.ignore()`로 인해 부모 QDirMainWindow로
          키 이벤트가 버블링되어 `activate_selected_or_current()`(`..` 상위 폴더 이동)가 연쇄 호출되는
          버그를 `event.accept()`로 원천 차단합니다.
        - 포커스 진입 시 즉시 해당 패널을 활성 패널로 동기화하며, Escape 입력 시 현재 경로를 복원합니다.
        """
        focused = pyqtSignal()
        escapePressed = pyqtSignal()

        def set_location(self, path):
            from pyquaddir_shared import display_path
            self.real_path = path
            self.caption = display_path(path)
            self.setText(path if self.hasFocus() else self.caption)

        def focusOutEvent(self, event) -> None:
            super().focusOutEvent(event)
            if self.text() == getattr(self, "real_path", None):
                self.setText(self.caption)

        def focusInEvent(self, event) -> None:
            super().focusInEvent(event)
            if self.text() == getattr(self, "caption", None) and self.caption != self.real_path:
                self.setText(self.real_path)
            self.focused.emit()

        def keyPressEvent(self, event) -> None:
            if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
                self.returnPressed.emit()
                event.accept()
                return
            if event.key() == Qt.Key.Key_Escape:
                self.escapePressed.emit()
                event.accept()
                return
            super().keyPressEvent(event)

    class FilterLineEdit(QLineEdit):
        """필터 입력창 전용 QLineEdit: Enter 버블링 차단 및 포커스 시 패널 활성화."""
        focused = pyqtSignal()
        escapePressed = pyqtSignal()

        def focusInEvent(self, event) -> None:
            super().focusInEvent(event)
            self.focused.emit()

        def keyPressEvent(self, event) -> None:
            if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
                self.returnPressed.emit()
                event.accept()
                return
            if event.key() == Qt.Key.Key_Escape:
                self.escapePressed.emit()
                event.accept()
                return
            super().keyPressEvent(event)

    # -----------------------------------------------------------------------
    # 고시인성 벡터 UI 아이콘 생성기 (20x20px 선명한 그래픽)
    # -----------------------------------------------------------------------
    def create_ui_icon(kind: str, dark_mode: bool = True, size: int = 20) -> QIcon:
        pix = QPixmap(size, size)
        pix.fill(Qt.GlobalColor.transparent)
        p = QPainter(pix)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        fg_main = QColor("#E2E8F0" if dark_mode else "#334155")
        accent_blue = QColor("#38BDF8" if dark_mode else "#2563EB")
        accent_green = QColor("#34D399" if dark_mode else "#059669")
        accent_amber = QColor("#FBBF24" if dark_mode else "#D97706")
        accent_purple = QColor("#C084FC" if dark_mode else "#7C3AED")
        accent_red = QColor("#F87171" if dark_mode else "#DC2626")

        if kind in ("cut", "copy", "paste", "rename", "filter", "path", "view", "light", "dark", "favorite"):
            from pyquaddir_controls import paint_command
            paint_command(p, kind, size, fg_main, accent_blue, accent_amber)
        elif kind == "search":
            p.setPen(QPen(accent_blue, 2))
            p.drawEllipse(QRectF(2, 2, size - 8, size - 8))
            p.drawLine(size - 8, size - 8, size - 2, size - 2)
        elif kind == "new":
            pen = QPen(accent_blue, 1.8)
            p.setPen(pen)
            p.setBrush(QColor(37, 99, 235, 45))
            p.drawEllipse(QRectF(2.0, 2.0, size - 4.0, size - 4.0))
            pen_plus = QPen(accent_blue, 2.2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
            p.setPen(pen_plus)
            mid = size / 2.0
            p.drawLine(QPointF(mid, 5.5), QPointF(mid, size - 5.5))
            p.drawLine(QPointF(5.5, mid), QPointF(size - 5.5, mid))

        elif kind == "sort":
            pen_up = QPen(accent_blue, 2.2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
            p.setPen(pen_up)
            p.drawLine(QPointF(6.0, 16.0), QPointF(6.0, 4.0))
            p.drawLine(QPointF(3.0, 7.5), QPointF(6.0, 4.0))
            p.drawLine(QPointF(9.0, 7.5), QPointF(6.0, 4.0))

            pen_dn = QPen(fg_main, 2.2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
            p.setPen(pen_dn)
            p.drawLine(QPointF(14.0, 4.0), QPointF(14.0, 16.0))
            p.drawLine(QPointF(11.0, 12.5), QPointF(14.0, 16.0))
            p.drawLine(QPointF(17.0, 12.5), QPointF(14.0, 16.0))

        elif kind == "preview":
            p.setPen(QPen(fg_main, 1.8))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRoundedRect(QRectF(2.0, 3.5, 16.0, 13.0), 2.5, 2.5)
            p.setPen(QPen(accent_blue, 2.0))
            p.setBrush(QColor(37, 99, 235, 95))
            p.drawRoundedRect(QRectF(10.5, 3.5, 7.5, 13.0), 2.0, 2.0)

        elif kind == "details":
            p.setPen(QPen(fg_main, 1.8))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRoundedRect(QRectF(2.0, 3.5, 16.0, 13.0), 2.5, 2.5)
            p.setPen(QPen(accent_blue, 1.8, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            p.drawLine(QPointF(10.0, 4.0), QPointF(10.0, 16.0))
            for y_pos in (7.0, 10.0, 13.0):
                p.drawLine(QPointF(12.2, y_pos), QPointF(15.8, y_pos))

        elif kind == "4h":
            p.setPen(Qt.PenStyle.NoPen)
            for index, color in enumerate((accent_blue, accent_green, accent_amber, accent_purple)):
                p.setBrush(color)
                p.drawRoundedRect(QRectF(1 + index * 4.7, 2, 3.7, 16), 1, 1)
        elif kind == "layout":
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(accent_blue)
            p.drawRoundedRect(QRectF(2.0, 2.0, 7.2, 7.2), 1.8, 1.8)
            p.setBrush(accent_green)
            p.drawRoundedRect(QRectF(10.8, 2.0, 7.2, 7.2), 1.8, 1.8)
            p.setBrush(accent_amber)
            p.drawRoundedRect(QRectF(2.0, 10.8, 7.2, 7.2), 1.8, 1.8)
            p.setBrush(accent_purple)
            p.drawRoundedRect(QRectF(10.8, 10.8, 7.2, 7.2), 1.8, 1.8)

        elif kind == "back":
            pen = QPen(fg_main, 2.4, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
            p.setPen(pen)
            p.drawLine(QPointF(15.5, 10.0), QPointF(4.5, 10.0))
            p.drawLine(QPointF(9.5, 5.0), QPointF(4.5, 10.0))
            p.drawLine(QPointF(9.5, 15.0), QPointF(4.5, 10.0))

        elif kind == "forward":
            pen = QPen(fg_main, 2.4, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
            p.setPen(pen)
            p.drawLine(QPointF(4.5, 10.0), QPointF(15.5, 10.0))
            p.drawLine(QPointF(10.5, 5.0), QPointF(15.5, 10.0))
            p.drawLine(QPointF(10.5, 15.0), QPointF(15.5, 10.0))

        elif kind == "up":
            pen = QPen(accent_blue, 2.4, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
            p.setPen(pen)
            p.drawLine(QPointF(10.0, 15.5), QPointF(10.0, 4.5))
            p.drawLine(QPointF(5.0, 9.5), QPointF(10.0, 4.5))
            p.drawLine(QPointF(15.0, 9.5), QPointF(10.0, 4.5))

        elif kind == "refresh":
            pen = QPen(accent_green, 2.2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
            p.setPen(pen)
            p.drawArc(QRectF(3.5, 3.5, 13.0, 13.0), 45 * 16, 270 * 16)
            p.drawLine(QPointF(14.5, 3.0), QPointF(16.5, 6.8))
            p.drawLine(QPointF(12.2, 6.8), QPointF(16.5, 6.8))

        elif kind == "delete":
            pen = QPen(accent_red, 2.0, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
            p.setPen(pen)
            p.drawLine(QPointF(4.0, 5.5), QPointF(16.0, 5.5))
            p.drawLine(QPointF(8.0, 3.5), QPointF(12.0, 3.5))
            p.drawRoundedRect(QRectF(5.5, 5.5, 9.0, 11.5), 1.5, 1.5)
            p.drawLine(QPointF(8.5, 8.5), QPointF(8.5, 14.0))
            p.drawLine(QPointF(11.5, 8.5), QPointF(11.5, 14.0))

        elif kind == "archive":
            p.setPen(QPen(accent_purple, 1.9))
            p.setBrush(QColor(192, 132, 252, 45))
            p.drawRoundedRect(QRectF(3.0, 3.0, 14.0, 14.0), 2.5, 2.5)
            p.setPen(QPen(accent_amber, 2.0, Qt.PenStyle.DotLine))
            p.drawLine(QPointF(10.0, 4.0), QPointF(10.0, 12.0))
            p.setPen(QPen(fg_main, 1.8))
            p.drawRect(QRectF(8.2, 11.5, 3.6, 3.2))

        p.end()
        return QIcon(pix)

    def get_entry_icon_or_thumbnail(icon_provider, path_str, is_dir, ext, mtime, icon_px, show_icons=True):
        # Avoid blocking shell icon lookups for remote files. Images arrive separately.
        if not show_icons:
            return QIcon()
        kind = QFileIconProvider.IconType
        return icon_provider.icon(kind.Folder if is_dir else kind.File)

    class SortableTableWidgetItem(QTableWidgetItem):
        def __init__(
            self,
            text: str,
            sort_key: object,
            is_dir: bool = False,
            is_parent: bool = False,
        ):
            super().__init__(text)
            self.sort_key = sort_key
            self.is_dir = is_dir
            self.is_parent = is_parent

        def __lt__(self, other: "QTableWidgetItem") -> bool:
            if isinstance(other, SortableTableWidgetItem):
                header = self.tableWidget().horizontalHeader() if self.tableWidget() else None
                order = header.sortIndicatorOrder() if header else Qt.SortOrder.AscendingOrder
                if self.is_parent != other.is_parent:
                    return self.is_parent if order == Qt.SortOrder.AscendingOrder else not self.is_parent
                if self.is_dir != other.is_dir:
                    return self.is_dir if order == Qt.SortOrder.AscendingOrder else not self.is_dir
                try:
                    return self.sort_key < other.sort_key  # type: ignore[operator]
                except TypeError:
                    return str(self.sort_key) < str(other.sort_key)
            return super().__lt__(other)

    # -----------------------------------------------------------------------
    # The standalone viewer and preview pane use the same file dispatch and editor.
    class BuiltinFileViewerDialog(QDialog):
        def __init__(self, file_path, parent):
            super().__init__(parent)
            self.file_path = safe_norm_path(file_path)
            self.setWindowTitle("PyQuadDir  ·  " + Path(file_path).name)
            self.setWindowFlags(
                Qt.WindowType.Window
                | Qt.WindowType.WindowMinMaxButtonsHint
                | Qt.WindowType.WindowCloseButtonHint
            )
            self._host_main_window = parent.main_window
            self._restore_viewer_geometry()
            layout = QVBoxLayout(self)
            layout.setContentsMargins(0, 0, 0, 0)
            pane = self.viewer = InspectorPane(parent.main_window, self)
            pane.standalone = True
            pane.setMinimumWidth(0)
            pane.setMaximumWidth(16777215)
            if hasattr(pane, "split_view"):
                pane.split_view.setHandleWidth(8)
            pane.btn_diff_mode.setChecked(False)
            pane._diff_mode_checked = False
            pane.btn_diff_mode.hide()
            pane.wide_button.hide()
            pane.pin.hide()
            pane.btn_close.clicked.disconnect()
            pane.btn_close.clicked.connect(self.reject)
            pane.btn_close.setText("닫기")
            pane.title_lbl.setTextFormat(Qt.TextFormat.PlainText)
            pane.title_lbl.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
            ext_badge = Path(file_path).suffix.lstrip(".").upper() or "FILE"
            pane.title_lbl.setText(f"[{ext_badge}]  {Path(file_path).name}")
            pane.title_lbl.setToolTip(self.file_path)
            pane.name_heading.hide()
            header = pane.layout().itemAt(0).layout()
            self._ratio_buttons = {}
            self._split_ratio_mode = "even"
            ratio_specs = (
                ("even", "5:5"),
                ("wide_edit", "편집 넓게"),
                ("full_edit", "편집 전체"),
            )
            for mode_key, label_text in ratio_specs:
                btn = QToolButton(pane)
                btn.setText(label_text)
                btn.setCheckable(True)
                btn.setObjectName(f"ViewerRatio_{mode_key}")
                btn.setToolTip(f"미리보기·편집 비율 전환: {label_text}")
                btn.clicked.connect(lambda _checked=False, mk=mode_key: self.apply_split_ratio(mk))
                header.insertWidget(header.indexOf(pane.btn_close), btn)
                self._ratio_buttons[mode_key] = btn
            self._ratio_buttons["even"].setChecked(True)
            for button in (pane.replace_button, pane.doc_editor.edit_button,
                           pane.btn_hwp_copy, pane.btn_native_edit, pane.btn_copy_path):
                header.insertWidget(header.indexOf(pane.btn_close), button)
            pane.btn_native_edit.setText("연결 앱에서 열기")
            pane.setObjectName("DocumentWindow")
            dm = bool(getattr(parent.main_window, "dark_mode", False))
            btn_bg, btn_fg, btn_bd = (("#1E293B", "#F8FAFC", "#475569") if dm else ("#FFFFFF", "#0F172A", "#899BB0"))
            handle_bg = "#2A2F3D" if dm else "#E2E8F0"
            pane.setStyleSheet(pane.styleSheet() + f"""
                QFrame#DocumentWindow {{ border: none; }}
                QToolButton {{ padding: 4px 8px; color: {btn_fg}; background: {btn_bg}; border: 1px solid {btn_bd}; border-radius: 5px; }}
                QToolButton:hover, QToolButton:checked {{ color: white; background: #2563eb; border-color: #2563eb; }}
                QToolButton#EditSource {{ color: white; background: #2563eb; border-color: #2563eb; }}
                QToolButton#EditSource:hover {{ background: #1d4ed8; }}
                QComboBox, QSpinBox, QLineEdit {{ min-height: 22px; }}
                QSplitter::handle {{ background-color: {handle_bg}; }}
                QSplitter::handle:hover {{ background-color: #3B82F6; }}
            """)
            if hasattr(parent.main_window, "_apply_native_titlebar"):
                parent.main_window._apply_native_titlebar(self)
            pane.doc_editor.edit_button.setObjectName("EditSource")
            layout.addWidget(pane)
            pane.inspect_path(self.file_path)
            if getattr(parent.main_window, "autorefresh", None) is not None:
                parent.main_window.autorefresh.register_inspector(pane)
            QShortcut(QKeySequence("Ctrl+F"), self, activated=lambda: pane.find_document(False))
            QShortcut(QKeySequence("Ctrl+H"), self, activated=pane.find_document)

        def _restore_viewer_geometry(self) -> None:
            screen = QApplication.primaryScreen()
            avail = screen.availableGeometry() if screen is not None else None
            default_w, default_h = 1360, 880
            if avail is not None:
                default_w = min(default_w, int(avail.width() * 0.92))
                default_h = min(default_h, int(avail.height() * 0.92))
            cfg = getattr(self._host_main_window, "config", None)
            saved = cfg.get("viewer_dialog_geometry") if isinstance(cfg, dict) else None
            if isinstance(saved, list) and len(saved) >= 2:
                try:
                    w = max(840, int(saved[0]))
                    h = max(560, int(saved[1]))
                    if avail is not None:
                        w = min(w, int(avail.width() * 0.98))
                        h = min(h, int(avail.height() * 0.98))
                    self.resize(w, h)
                    if len(saved) >= 3 and bool(saved[2]):
                        self.setWindowState(self.windowState() | Qt.WindowState.WindowMaximized)
                    return
                except (TypeError, ValueError):
                    pass
            self.resize(default_w, default_h)

        def _save_viewer_geometry(self) -> None:
            cfg = getattr(self._host_main_window, "config", None)
            if not isinstance(cfg, dict):
                return
            rect = self.normalGeometry() if self.isMaximized() else self.geometry()
            cfg["viewer_dialog_geometry"] = [
                max(840, int(rect.width())),
                max(560, int(rect.height())),
                bool(self.isMaximized()),
            ]
            save_fn = getattr(self._host_main_window, "save_config", None)
            if callable(save_fn):
                try:
                    save_fn()
                except Exception:
                    pass

        def apply_split_ratio(self, mode: str) -> None:
            if mode not in self._ratio_buttons:
                return
            self._split_ratio_mode = mode
            for key, btn in self._ratio_buttons.items():
                btn.setChecked(key == mode)
            pane = self.viewer
            if not hasattr(pane, "split_view"):
                return
            sv = pane.split_view
            left_widget = sv.widget(0) if sv.count() >= 2 else None
            if left_widget is pane.doc_editor:
                left_widget = None
            total = max(600, sv.width() if sv.width() > 0 else self.width())
            if mode == "full_edit":
                if left_widget is not None:
                    left_widget.hide()
                pane.doc_editor.show()
                if sv.count() >= 2:
                    sv.setSizes([0, total])
            elif mode == "wide_edit":
                if left_widget is not None:
                    left_widget.show()
                pane.doc_editor.show()
                if sv.count() >= 2:
                    sv.setSizes([int(total * 0.30), int(total * 0.70)])
            else:
                if left_widget is not None:
                    left_widget.show()
                if sv.count() >= 2:
                    sv.setSizes([int(total * 0.50), int(total * 0.50)])

        def done(self, result):
            if not self.viewer.doc_editor.request_leave():
                return
            self._save_viewer_geometry()
            if getattr(self._host_main_window, "autorefresh", None) is not None:
                self._host_main_window.autorefresh.unregister_inspector(self.viewer)
            self.viewer.clear_document()
            self.viewer.main_window.jobs.cancel(self.viewer)
            super().done(result)

    def perform_file_transfer_qt(
        parent_widget: QWidget,
        src_paths: List[str],
        dest_dir_str: str,
        mode: str = "copy",
    ) -> Tuple[int, List[str]]:
        from pyquaddir_work import check_move_unlocked, format_transfer_error
        dest_norm = safe_norm_path(dest_dir_str)
        dest_dir = Path(dest_norm)
        if not dest_dir.exists() or not dest_dir.is_dir():
            return 0, [f"대상 폴더가 존재하지 않습니다: {dest_dir_str}"]

        ordered_sources: List[str] = []
        seen_sources: set[str] = set()
        for raw_src in list(src_paths):
            if not raw_src:
                continue
            norm_s = safe_norm_path(str(raw_src))
            norm_key = os.path.normcase(norm_s)
            if norm_key not in seen_sources:
                seen_sources.add(norm_key)
                ordered_sources.append(norm_s)

        success_count = 0
        errors: List[str] = []
        apply_all_choice: Optional[str] = None

        for src_norm in ordered_sources:
            src = Path(src_norm)
            target = dest_dir / src.name
            try:
                source_identity = _transfer_identity(src)
                if src.is_dir() and _contains_transfer_path(source_identity, dest_dir):
                    errors.append(
                        f"폴더를 자기 자신의 하위 폴더로 {('이동' if mode == 'move' else '복사')}할 수 없습니다: {src.name}"
                    )
                    continue
                target_identity = _transfer_target_identity(target)
            except (OSError, RuntimeError) as error:
                errors.append(f"'{src.name}' 전송 위치 확인 실패: {error}")
                continue

            if source_identity == target_identity:
                if mode == "move":
                    continue
                target = get_unique_target_path(dest_dir, f"{src.stem} - 복사본{src.suffix}")

            elif target_identity is not None:
                choice = apply_all_choice
                if choice is None:
                    msg_box = QMessageBox(parent_widget)
                    msg_box.setWindowTitle("파일/폴더 이름 충돌")
                    msg_box.setText(
                        f"대상 폴더에 이미 '{src.name}' 항목이 존재합니다.\n어떻게 처리할까요?"
                    )
                    btn_rename = msg_box.addButton("자동 번호 붙이기 (권장)", QMessageBox.ButtonRole.AcceptRole)
                    btn_overwrite = msg_box.addButton("덮어쓰기", QMessageBox.ButtonRole.DestructiveRole)
                    btn_skip = msg_box.addButton("건너뛰기", QMessageBox.ButtonRole.RejectRole)
                    chk_all = QCheckBox("다음 충돌 항목에도 모두 동일하게 적용")
                    msg_box.setCheckBox(chk_all)
                    msg_box.exec()

                    clicked = msg_box.clickedButton()
                    if clicked == btn_rename:
                        choice = "rename"
                    elif clicked == btn_overwrite:
                        choice = "overwrite"
                    else:
                        choice = "skip"

                    if chk_all.isChecked():
                        apply_all_choice = choice

                if choice == "skip":
                    continue
                elif choice == "rename":
                    target = get_unique_target_path(dest_dir, src.name)
                elif choice == "overwrite":
                    # The conflict dialog may have been open while either path changed.
                    try:
                        current_source = _transfer_identity(src)
                        current_target = _transfer_identity(target)
                        if current_source != source_identity or current_target != target_identity or current_source == current_target:
                            raise OSError("선택한 항목이 변경되었습니다.")
                        if target.is_dir() and _contains_transfer_path(current_target, src):
                            raise OSError("대상 폴더 안에 원본이 있습니다.")
                    except (OSError, RuntimeError) as error:
                        errors.append(f"'{target.name}' 덮어쓰기 취소: {error}")
                        continue
                    ok_del, err_del = safe_delete_path(str(target))
                    if not ok_del:
                        errors.append(f"{target.name} 덮어쓰기 실패: {err_del}")
                        continue

            try:
                if os.path.lexists(target):
                    raise FileExistsError(f"대상에 이미 항목이 있습니다: {target}")
                if mode == "move":
                    if src.is_file() and not src.is_symlink():
                        check_move_unlocked(src)
                    shutil.move(str(src), str(target))
                else:
                    if src.is_dir():
                        shutil.copytree(str(src), str(target))
                    else:
                        shutil.copy2(str(src), str(target))
                success_count += 1
            except Exception as exc:
                errors.append(format_transfer_error(src.name, mode, exc))

        return success_count, errors

    # -----------------------------------------------------------------------
    # 1-A. 자세히(Details) 및 내용(Content) 보기용 테이블 뷰 (RubberBand 드래그 다중 선택 탑재)
    # -----------------------------------------------------------------------
    class FileTableView(QTableWidget):
        filesDropped = pyqtSignal(list, str, Qt.KeyboardModifier)
        middleClickedFolder = pyqtSignal(str)
        paneFocused = pyqtSignal()

        def __init__(self, tab_widget: "DirectoryTab", parent: Optional[QWidget] = None):
            super().__init__(parent)
            self.dir_tab = tab_widget

            self.setColumnCount(4)
            self.setHorizontalHeaderLabels(["이름", "크기", "유형", "수정한 날짜"])
            self.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
            self.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
            self.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
            self.setAlternatingRowColors(True)
            self.setShowGrid(False)
            self.setWordWrap(False)
            self.setTextElideMode(Qt.TextElideMode.ElideMiddle)
            self.verticalHeader().setVisible(False)
            self.verticalHeader().setDefaultSectionSize(34)
            self.verticalHeader().setMinimumSectionSize(30)
            self.setIconSize(QSize(22, 22))

            header = self.horizontalHeader()
            header.setMinimumHeight(23)
            header.setSectionResizeMode(0, QHeaderView.ResizeMode.Interactive)
            header.setSectionResizeMode(1, QHeaderView.ResizeMode.Interactive)
            header.setSectionResizeMode(2, QHeaderView.ResizeMode.Interactive)
            header.setSectionResizeMode(3, QHeaderView.ResizeMode.Interactive)
            self.setColumnWidth(0, 260)
            self.setColumnWidth(1, 95)
            self.setColumnWidth(2, 105)
            self.setColumnWidth(3, 142)
            header.setSortIndicatorShown(True)
            if hasattr(self, "metaObject"):
                header.setStretchLastSection(False)
                header.setMinimumSectionSize(45)
                from PyQt6.QtWidgets import QStyledItemDelegate

                class DateDelegate(QStyledItemDelegate):
                    def initStyleOption(delegate, option, index):
                        super().initStyleOption(option, index)
                        if self.columnWidth(3) < 128 and len(option.text) >= 16:
                            option.text = option.text[5:16]

                self.setItemDelegateForColumn(3, DateDelegate(self))
                from pyquaddir_controls import install_columns
                install_columns(self)

            self.setDragEnabled(False)
            self.setAcceptDrops(True)
            self.viewport().setAcceptDrops(True)
            self.setDropIndicatorShown(True)
            self.setDragDropMode(QAbstractItemView.DragDropMode.DropOnly)

            self._rubber_band = QRubberBand(QRubberBand.Shape.Rectangle, self.viewport())
            self._press_pos: Optional[QPoint] = None
            self._drag_mode: str = "none"  # "none" | "marquee" | "file_drag"
            self._initial_selected_rows: set[int] = set()
            self._drag_paths: List[str] = []
            self._pressed_row: int = -1

        def _apply_name_column_width(self, *, force: bool = False) -> None:
            if not hasattr(self, "metaObject"):
                return
            if not force and getattr(self, "_user_resizing_columns", False):
                return
            tab = getattr(self, "dir_tab", None)
            win = getattr(tab, "main_window", None)
            if win is None:
                return
            saved_name = win.config.get("name_column_width")
            if isinstance(saved_name, int) and not isinstance(saved_name, bool) and saved_name >= 120:
                target = max(120, min(saved_name, 1200))
            else:
                width = self.viewport().width()
                if width <= 0:
                    return
                if not force and width == getattr(self, "_last_name_vp_width", None):
                    return
                self._last_name_vp_width = width
                visible_others = sum(self.columnWidth(i) for i in (1, 2, 3) if not self.isColumnHidden(i))
                target = max(180, width - visible_others - 2)
            if self.columnWidth(0) != target:
                self.setColumnWidth(0, target)

        def resizeEvent(self, event) -> None:
            super().resizeEvent(event)
            if hasattr(self, "_column_tier"):
                self.apply_responsive_columns(self._column_tier)
            self._apply_name_column_width()

        def apply_responsive_columns(self, viewport_tier: str) -> None:
            self._column_tier = viewport_tier
            width = self.viewport().width() if hasattr(self, "metaObject") else 0
            density = viewport_tier
            if viewport_tier == "desktop" and 0 < width < 560:
                if width < 320:
                    density = "compact"
                else:
                    density = "narrow_pane" if width < 425 else "medium_pane"
            if density == getattr(self, "_column_density", None):
                self._apply_name_column_width()
                return
            self._column_density = density
            size, kind, date = {
                "compact": (0, 0, 0),
                "mobile_portrait": (74, 0, 0),
                "mobile_landscape": (82, 0, 118),
                "narrow_pane": (73, 88, 0),
                "medium_pane": (73, 88, 115),
            }.get(density, (95, 105, 142))
            for index, value in ((1, size), (2, kind), (3, date)):
                self.setColumnHidden(index, value == 0)
                if value:
                    self.setColumnWidth(index, value)

            if density == "desktop" and hasattr(self, "metaObject"):
                columns = self.dir_tab.main_window.config.get("columns", [])
                if isinstance(columns, list) and len(columns) == 3:
                    for i, value in enumerate(columns, 1):
                        if isinstance(value, list) and len(value) == 2 and isinstance(value[1], int):
                            self.setColumnWidth(i, max(45, min(value[1], 800)))
                            self.setColumnHidden(i, not value[0])
            self._apply_name_column_width(force=True)

        def selectAll(self) -> None:
            self.clearSelection()
            sel_model = self.selectionModel()
            if sel_model is None:
                return
            selection = QItemSelection()
            max_col = self.columnCount() - 1
            for row in range(self.rowCount()):
                if self.isRowHidden(row):
                    continue
                first_item = self.item(row, 0)
                if first_item is None or bool(first_item.data(Qt.ItemDataRole.UserRole + 1)):
                    continue
                left_idx = self.model().index(row, 0)
                right_idx = self.model().index(row, max_col)
                selection.select(left_idx, right_idx)
            sel_model.select(selection, QItemSelectionModel.SelectionFlag.Select)

        def focusInEvent(self, event) -> None:
            super().focusInEvent(event)
            self.dir_tab._ensure_non_parent_current_index()
            self.paneFocused.emit()

        def contextMenuEvent(self, event) -> None:
            if event.reason() == event.Reason.Keyboard:
                show_keyboard_context_menu(self)
            else:
                self.dir_tab._show_context_menu(event.pos())
            event.accept()

        def keyPressEvent(self, event) -> None:
            if event.key() == Qt.Key.Key_Space and event.modifiers() == Qt.KeyboardModifier.NoModifier:
                if not event.isAutoRepeat():
                    self.paneFocused.emit()
                    win = self.dir_tab.main_window
                    win.toggle_inspector_pane("preview", not win.btn_preview_toggle.isChecked())
                event.accept()
                return
            if event.key() == Qt.Key.Key_Menu or (
                event.key() == Qt.Key.Key_F10 and event.modifiers() == Qt.KeyboardModifier.ShiftModifier
            ):
                show_keyboard_context_menu(self)
                event.accept()
                return
            if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
                self.paneFocused.emit()
                self.dir_tab.activate_selected_or_current()
                event.accept()
                return
            if event.key() == Qt.Key.Key_Backspace:
                self.paneFocused.emit()
                self.dir_tab.go_up()
                event.accept()
                return
            super().keyPressEvent(event)

        def wheelEvent(self, event) -> None:
            if event.modifiers() & Qt.KeyboardModifier.ControlModifier:
                self.paneFocused.emit()
                delta = event.angleDelta().y() or event.angleDelta().x()
                if delta > 0:
                    self.dir_tab.step_view_mode_zoom(1)
                elif delta < 0:
                    self.dir_tab.step_view_mode_zoom(-1)
                event.accept()
                return
            super().wheelEvent(event)

        def _is_row_selected_valid(self, row: int) -> bool:
            if row < 0 or row >= self.rowCount() or self.isRowHidden(row):
                return False
            first = self.item(row, 0)
            if first is None or bool(first.data(Qt.ItemDataRole.UserRole + 1)):
                return False
            if first.isSelected():
                return True
            sel_model = self.selectionModel()
            if sel_model is not None:
                idx0 = self.model().index(row, 0)
                if idx0.isValid() and hasattr(sel_model, 'isSelected') and sel_model.isSelected(idx0):
                    return True
            return False

        def _set_current_index_no_update(self, idx) -> None:
            if not idx.isValid():
                return
            sel_model = self.selectionModel()
            if sel_model is not None:
                sel_model.setCurrentIndex(idx, QItemSelectionModel.SelectionFlag.NoUpdate)

        def _selected_valid_rows(self) -> set[int]:
            rows: set[int] = set()
            sel_model = self.selectionModel()
            if sel_model is not None and hasattr(sel_model, 'selectedRows'):
                for m_idx in sel_model.selectedRows(0):
                    r = m_idx.row()
                    if self._is_row_selected_valid(r):
                        rows.add(r)
            for item in self.selectedItems():
                r = item.row()
                if self._is_row_selected_valid(r):
                    rows.add(r)
            return rows

        def mousePressEvent(self, event) -> None:
            self.paneFocused.emit()
            pos = event.position().toPoint() if hasattr(event, "position") else event.pos()

            if event.button() == Qt.MouseButton.MiddleButton:
                idx = self.indexAt(pos)
                if idx.isValid():
                    item = self.item(idx.row(), 0)
                    if item is not None:
                        full_path = item.data(Qt.ItemDataRole.UserRole)
                        if full_path and (item.data(Qt.ItemDataRole.UserRole + 1) or os.path.isdir(full_path)):
                            self.middleClickedFolder.emit(full_path)
                            return

            if event.button() == Qt.MouseButton.RightButton:
                self._press_pos = None
                self._drag_mode = "none"
                self._drag_paths = []
                self._pressed_row = -1
                idx = self.indexAt(pos)
                modifiers = event.modifiers()
                has_mod = bool(
                    modifiers & (Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.ShiftModifier)
                )
                if idx.isValid():
                    first_item = self.item(idx.row(), 0)
                    is_parent = (
                        bool(first_item.data(Qt.ItemDataRole.UserRole + 1))
                        if first_item is not None
                        else True
                    )
                    if is_parent:
                        if not has_mod:
                            self.clearSelection()
                        self._set_current_index_no_update(idx)
                    elif self._is_row_selected_valid(idx.row()):
                        self._set_current_index_no_update(idx)
                    else:
                        if not has_mod:
                            self.clearSelection()
                            self.selectRow(idx.row())
                        else:
                            sel_model = self.selectionModel()
                            if sel_model is not None:
                                max_col = max(0, self.columnCount() - 1)
                                sel = QItemSelection(
                                    self.model().index(idx.row(), 0),
                                    self.model().index(idx.row(), max_col),
                                )
                                sel_model.select(
                                    sel,
                                    QItemSelectionModel.SelectionFlag.Select
                                    | QItemSelectionModel.SelectionFlag.Rows,
                                )
                        self._set_current_index_no_update(idx)
                else:
                    if not has_mod:
                        self.clearSelection()
                event.accept()
                return

            if event.button() == Qt.MouseButton.LeftButton:
                self._press_pos = pos
                idx = self.indexAt(pos)
                modifiers = event.modifiers()

                was_selected = idx.isValid() and self._is_row_selected_valid(idx.row())

                if (
                    was_selected
                    and not (modifiers & (Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.ShiftModifier))
                ):
                    self._drag_mode = "file_drag"
                    self._pressed_row = idx.row()
                    self._drag_paths = self.selected_file_paths()
                    self._set_current_index_no_update(idx)
                    event.accept()
                    return

                self._drag_mode = "marquee"
                self._pressed_row = -1
                self._drag_paths = []
                if modifiers & Qt.KeyboardModifier.ControlModifier:
                    self._initial_selected_rows = self._selected_valid_rows()
                else:
                    self._initial_selected_rows = set()
                super().mousePressEvent(event)
                return

            super().mousePressEvent(event)

        def mouseDoubleClickEvent(self, event) -> None:
            if event.button() == Qt.MouseButton.LeftButton:
                self.paneFocused.emit()
                pos = event.position().toPoint() if hasattr(event, "position") else event.pos()
                idx = self.indexAt(pos)
                self._press_pos = None
                self._drag_mode = "none"
                self._pressed_row = -1
                self._drag_paths = []
                if idx.isValid():
                    self.doubleClicked.emit(idx)
                    event.accept()
                    return
            super().mouseDoubleClickEvent(event)

        def mouseMoveEvent(self, event) -> None:
            if not (event.buttons() & Qt.MouseButton.LeftButton) or self._press_pos is None:
                super().mouseMoveEvent(event)
                return

            pos = event.position().toPoint() if hasattr(event, "position") else event.pos()
            dist = (pos - self._press_pos).manhattanLength()

            if self._drag_mode == "file_drag":
                if dist >= QApplication.startDragDistance():
                    self._drag_mode = "none"
                    self._press_pos = None
                    self._pressed_row = -1
                    self.startDrag(Qt.DropAction.CopyAction | Qt.DropAction.MoveAction)
                event.accept()
                return

            if self._drag_mode == "marquee":
                if dist >= 4 or self._rubber_band.isVisible():
                    rect = QRect(self._press_pos, pos).normalized()
                    self._rubber_band.setGeometry(rect)
                    if not self._rubber_band.isVisible():
                        self._rubber_band.show()
                    self._update_marquee_selection(rect, event.modifiers())
                event.accept()
                return

            super().mouseMoveEvent(event)

        def mouseReleaseEvent(self, event) -> None:
            pos = event.position().toPoint() if hasattr(event, "position") else event.pos()
            if event.button() == Qt.MouseButton.LeftButton:
                if self._rubber_band.isVisible():
                    self._rubber_band.hide()
                elif self._drag_mode == "file_drag" and self._press_pos is not None:
                    idx = self.indexAt(pos)
                    target_row = idx.row() if idx.isValid() else self._pressed_row
                    if 0 <= target_row < self.rowCount():
                        first_item = self.item(target_row, 0)
                        if first_item is None or bool(first_item.data(Qt.ItemDataRole.UserRole + 1)):
                            target_row = self._pressed_row
                    if 0 <= target_row < self.rowCount():
                        self.clearSelection()
                        self.selectRow(target_row)
                        focus_idx = (
                            idx
                            if (idx.isValid() and idx.row() == target_row)
                            else self.model().index(target_row, 0)
                        )
                        self._set_current_index_no_update(focus_idx)
                    self._press_pos = None
                    self._drag_mode = "none"
                    self._pressed_row = -1
                    self._drag_paths = []
                    event.accept()
                    return
                self._press_pos = None
                self._drag_mode = "none"
                self._pressed_row = -1
                self._drag_paths = []
            super().mouseReleaseEvent(event)

        def _update_marquee_selection(self, rect: QRect, modifiers: Qt.KeyboardModifier) -> None:
            sel_model = self.selectionModel()
            if sel_model is None:
                return

            target_rows: set[int] = set(self._initial_selected_rows)
            max_col = self.columnCount() - 1
            vp_width = max(10, self.viewport().width())

            for row in range(self.rowCount()):
                if self.isRowHidden(row):
                    continue
                first_item = self.item(row, 0)
                if first_item is None or bool(first_item.data(Qt.ItemDataRole.UserRole + 1)):
                    continue
                idx0 = self.model().index(row, 0)
                vis_rect = self.visualRect(idx0)
                if not vis_rect.isValid():
                    continue
                row_rect = QRect(0, vis_rect.top(), vp_width, vis_rect.height())
                if rect.intersects(row_rect):
                    if (modifiers & Qt.KeyboardModifier.ControlModifier) and (row in self._initial_selected_rows):
                        target_rows.discard(row)
                    else:
                        target_rows.add(row)

            selection = QItemSelection()
            for r in sorted(target_rows):
                left_idx = self.model().index(r, 0)
                right_idx = self.model().index(r, max_col)
                selection.select(left_idx, right_idx)

            sel_model.select(
                selection,
                QItemSelectionModel.SelectionFlag.ClearAndSelect | QItemSelectionModel.SelectionFlag.Rows,
            )

        def selected_file_paths(self) -> List[str]:
            paths: List[str] = []
            seen_paths: set[str] = set()
            for row in sorted(self._selected_valid_rows()):
                name_item = self.item(row, 0)
                if name_item is not None:
                    is_parent = bool(name_item.data(Qt.ItemDataRole.UserRole + 1))
                    path = name_item.data(Qt.ItemDataRole.UserRole)
                    if path and not is_parent:
                        p_str = str(path)
                        norm_key = os.path.normcase(safe_norm_path(p_str))
                        if norm_key not in seen_paths:
                            seen_paths.add(norm_key)
                            paths.append(p_str)
            return paths

        def startDrag(self, supportedActions) -> None:
            try:
                paths = list(self._drag_paths) if self._drag_paths else self.selected_file_paths()
            finally:
                self._drag_paths = []
            if not paths:
                return
            mime = QMimeData()
            urls = [QUrl.fromLocalFile(p) for p in paths]
            mime.setUrls(urls)

            drag = QDrag(self)
            drag.setMimeData(mime)
            if hasattr(drag, "setPixmap"):
                from pyquaddir_controls import badge
                badge(drag, len(paths))
            drag.exec(Qt.DropAction.CopyAction | Qt.DropAction.MoveAction)

        def dragLeaveEvent(self, event):
            from pyquaddir_controls import highlight
            highlight(self, False)
            super().dragLeaveEvent(event)

        def dragEnterEvent(self, event) -> None:
            if event.mimeData().hasUrls():
                if hasattr(self, "metaObject"):
                    from pyquaddir_controls import highlight
                    highlight(self, True)
                event.acceptProposedAction()
            else:
                super().dragEnterEvent(event)

        def dragMoveEvent(self, event) -> None:
            if event.mimeData().hasUrls():
                event.acceptProposedAction()
            else:
                super().dragMoveEvent(event)

        def dropEvent(self, event) -> None:
            if hasattr(self, "metaObject"):
                from pyquaddir_controls import highlight
                highlight(self, False)
            if not event.mimeData().hasUrls():
                return
            src_paths: List[str] = []
            seen_src: set[str] = set()
            for url in event.mimeData().urls():
                if url.isLocalFile():
                    local_p = url.toLocalFile()
                    if local_p and os.path.exists(local_p):
                        norm_p = safe_norm_path(local_p)
                        norm_key = os.path.normcase(norm_p)
                        if norm_key not in seen_src:
                            seen_src.add(norm_key)
                            src_paths.append(norm_p)
            if not src_paths:
                return

            target_dir = self.dir_tab.current_path
            pos = event.position().toPoint() if hasattr(event, "position") else event.pos()
            idx = self.indexAt(pos)
            if idx.isValid():
                row_item = self.item(idx.row(), 0)
                if row_item is not None:
                    candidate_path = row_item.data(Qt.ItemDataRole.UserRole)
                    if candidate_path and os.path.isdir(candidate_path):
                        cand_norm = safe_norm_path(str(candidate_path))
                        if os.path.normcase(cand_norm) not in seen_src:
                            target_dir = cand_norm

            modifiers = event.modifiers()
            event.acceptProposedAction()
            self.filesDropped.emit(src_paths, target_dir, modifiers)

    # -----------------------------------------------------------------------
    # 1-B. 썸네일/아이콘/목록/타일 보기용 리스트 뷰 (RubberBand 드래그 다중 선택 탑재)
    # -----------------------------------------------------------------------
    class IconGridItemDelegate(QStyledItemDelegate):
        """Render IconMode cards with uniform icons and 2-3 line WrapAnywhere labels."""

        def _elide_tail_preserving_ext(self, text: str, fm: QFontMetrics, max_w: int) -> str:
            if fm.horizontalAdvance(text) <= max_w:
                return text
            dot = text.rfind(".")
            ext = text[dot:] if 0 < dot and len(text) - dot <= 10 else ""
            if ext and fm.horizontalAdvance("…" + ext) < max_w:
                stem = text[:dot]
                avail = max(8, max_w - fm.horizontalAdvance("…" + ext))
                head = fm.elidedText(stem, Qt.TextElideMode.ElideRight, avail).rstrip("…")
                return f"{head}…{ext}" if head else fm.elidedText(text, Qt.TextElideMode.ElideMiddle, max_w)
            return fm.elidedText(text, Qt.TextElideMode.ElideMiddle, max_w)

        def paint(self, painter: QPainter, option, index) -> None:
            view = self.parent()
            if not isinstance(view, QListWidget) or view.viewMode() != QListView.ViewMode.IconMode:
                super().paint(painter, option, index)
                return

            painter.save()
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            rect = option.rect.adjusted(2, 2, -2, -2)
            selected = bool(option.state & QStyle.StateFlag.State_Selected)
            hovered = bool(option.state & QStyle.StateFlag.State_MouseOver)
            dark = bool(getattr(getattr(view, "dir_tab", None), "main_window", None)
                        and view.dir_tab.main_window.dark_mode)

            if selected:
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(QColor("#2563EB"))
                painter.drawRoundedRect(rect, 6, 6)
            elif hovered:
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(QColor("#1E293B" if dark else "#EFF6FF"))
                painter.drawRoundedRect(rect, 6, 6)

            icon_sz = view.iconSize()
            icon_w = max(24, icon_sz.width())
            icon_h = max(24, icon_sz.height())
            icon_rect = QRect(
                rect.left() + (rect.width() - icon_w) // 2,
                rect.top() + 5,
                icon_w,
                icon_h,
            )
            icon = index.data(Qt.ItemDataRole.DecorationRole)
            if isinstance(icon, QIcon) and not icon.isNull():
                mode = QIcon.Mode.Selected if selected else QIcon.Mode.Normal
                pix = icon.pixmap(icon_w, icon_h, mode)
                if not pix.isNull():
                    scaled = pix.scaled(
                        icon_w, icon_h,
                        Qt.AspectRatioMode.KeepAspectRatio,
                        Qt.TransformationMode.SmoothTransformation,
                    )
                    dx = icon_rect.left() + (icon_w - scaled.width()) // 2
                    dy = icon_rect.top() + (icon_h - scaled.height()) // 2
                    painter.drawPixmap(dx, dy, scaled)

            text = str(index.data(Qt.ItemDataRole.DisplayRole) or "")
            font = index.data(Qt.ItemDataRole.FontRole)
            if not isinstance(font, QFont):
                font = option.font
            painter.setFont(font)
            fm = QFontMetrics(font)
            fg = index.data(Qt.ItemDataRole.ForegroundRole)
            if selected:
                text_color = QColor("#FFFFFF")
            elif isinstance(fg, QColor) and fg.isValid():
                text_color = fg
            elif hasattr(fg, "color"):
                text_color = fg.color()
            else:
                text_color = QColor("#F8FAFC" if dark else "#0F172A")
            painter.setPen(text_color)

            text_x = rect.left() + 4
            text_y = icon_rect.bottom() + 5
            text_w = max(16, rect.width() - 8)
            avail_h = max(fm.lineSpacing(), rect.bottom() - text_y - 2)
            max_lines = 3 if (selected and avail_h >= fm.lineSpacing() * 3) else 2
            max_lines = max(1, min(max_lines, int(avail_h // max(1, fm.lineSpacing()))))

            opt = QTextOption(Qt.AlignmentFlag.AlignHCenter)
            opt.setWrapMode(QTextOption.WrapMode.WrapAnywhere)
            layout = QTextLayout(text, font)
            layout.setTextOption(opt)
            layout.beginLayout()
            lines = []
            y = 0
            while len(lines) < max_lines:
                line = layout.createLine()
                if not line.isValid():
                    break
                line.setLineWidth(text_w)
                line.setPosition(QPointF(0, y))
                lines.append(line)
                y += fm.lineSpacing()
            layout.endLayout()

            for i, line in enumerate(lines):
                start = line.textStart()
                end = start + line.textLength()
                seg = text[start:end]
                if i == max_lines - 1 and end < len(text):
                    seg = self._elide_tail_preserving_ext(text[start:], fm, text_w)
                draw_rect = QRect(text_x, int(text_y + i * fm.lineSpacing()), text_w, fm.lineSpacing())
                painter.drawText(draw_rect, int(Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop), seg)

            painter.restore()

    class FileIconListView(QListWidget):
        filesDropped = pyqtSignal(list, str, Qt.KeyboardModifier)
        middleClickedFolder = pyqtSignal(str)
        paneFocused = pyqtSignal()

        def __init__(self, tab_widget: "DirectoryTab", parent: Optional[QWidget] = None):
            super().__init__(parent)
            self.dir_tab = tab_widget
            self.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
            self.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
            self.setResizeMode(QListView.ResizeMode.Adjust)
            self.setMovement(QListView.Movement.Static)
            self.setWrapping(True)
            self.setWordWrap(True)
            self.setTextElideMode(Qt.TextElideMode.ElideMiddle)
            self.setUniformItemSizes(True)
            if hasattr(self, "setItemDelegate"):
                self.setItemDelegate(IconGridItemDelegate(self))

            self.setDragEnabled(False)
            self.setAcceptDrops(True)
            self.viewport().setAcceptDrops(True)
            self.setDropIndicatorShown(True)
            self.setDragDropMode(QAbstractItemView.DragDropMode.DropOnly)

            self._rubber_band = QRubberBand(QRubberBand.Shape.Rectangle, self.viewport())
            self._press_pos: Optional[QPoint] = None
            self._drag_mode: str = "none"
            self._initial_selected_rows: set[int] = set()
            self._drag_paths: List[str] = []
            self._pressed_item: Optional[QListWidgetItem] = None

        def selectAll(self) -> None:
            self.clearSelection()
            for i in range(self.count()):
                item = self.item(i)
                if item is None or item.isHidden():
                    continue
                if bool(item.data(Qt.ItemDataRole.UserRole + 1)):
                    continue
                item.setSelected(True)

        def focusInEvent(self, event) -> None:
            super().focusInEvent(event)
            self.dir_tab._ensure_non_parent_current_index()
            self.paneFocused.emit()

        def contextMenuEvent(self, event) -> None:
            if event.reason() == event.Reason.Keyboard:
                show_keyboard_context_menu(self)
            else:
                self.dir_tab._show_context_menu(event.pos())
            event.accept()

        def keyPressEvent(self, event) -> None:
            if event.key() == Qt.Key.Key_Space and event.modifiers() == Qt.KeyboardModifier.NoModifier:
                if not event.isAutoRepeat():
                    self.paneFocused.emit()
                    win = self.dir_tab.main_window
                    win.toggle_inspector_pane("preview", not win.btn_preview_toggle.isChecked())
                event.accept()
                return
            if event.key() == Qt.Key.Key_Menu or (
                event.key() == Qt.Key.Key_F10 and event.modifiers() == Qt.KeyboardModifier.ShiftModifier
            ):
                show_keyboard_context_menu(self)
                event.accept()
                return
            if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
                self.paneFocused.emit()
                self.dir_tab.activate_selected_or_current()
                event.accept()
                return
            if event.key() == Qt.Key.Key_Backspace:
                self.paneFocused.emit()
                self.dir_tab.go_up()
                event.accept()
                return
            super().keyPressEvent(event)

        def wheelEvent(self, event) -> None:
            if event.modifiers() & Qt.KeyboardModifier.ControlModifier:
                self.paneFocused.emit()
                delta = event.angleDelta().y() or event.angleDelta().x()
                if delta > 0:
                    self.dir_tab.step_view_mode_zoom(1)
                elif delta < 0:
                    self.dir_tab.step_view_mode_zoom(-1)
                event.accept()
                return
            super().wheelEvent(event)

        def _set_current_item_no_update(self, item: Optional[QListWidgetItem]) -> None:
            if item is None:
                return
            self.setCurrentItem(item, QItemSelectionModel.SelectionFlag.NoUpdate)

        def _selected_valid_indices(self) -> set[int]:
            indices: set[int] = set()
            for i in range(self.count()):
                it = self.item(i)
                if (
                    it is not None
                    and not it.isHidden()
                    and it.isSelected()
                    and not bool(it.data(Qt.ItemDataRole.UserRole + 1))
                ):
                    indices.add(i)
            return indices

        def mousePressEvent(self, event) -> None:
            self.paneFocused.emit()
            pos = event.position().toPoint() if hasattr(event, "position") else event.pos()

            if event.button() == Qt.MouseButton.MiddleButton:
                item = self.itemAt(pos)
                if item is not None:
                    full_path = item.data(Qt.ItemDataRole.UserRole)
                    if full_path and (item.data(Qt.ItemDataRole.UserRole + 1) or os.path.isdir(full_path)):
                        self.middleClickedFolder.emit(full_path)
                        return

            if event.button() == Qt.MouseButton.RightButton:
                self._press_pos = None
                self._drag_mode = "none"
                self._drag_paths = []
                self._pressed_item = None
                item = self.itemAt(pos)
                modifiers = event.modifiers()
                has_mod = bool(
                    modifiers & (Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.ShiftModifier)
                )
                if item is not None:
                    is_parent = bool(item.data(Qt.ItemDataRole.UserRole + 1))
                    if is_parent:
                        if not has_mod:
                            self.clearSelection()
                        self._set_current_item_no_update(item)
                    elif item.isSelected() and not item.isHidden():
                        self._set_current_item_no_update(item)
                    else:
                        if not has_mod:
                            self.clearSelection()
                        item.setSelected(True)
                        self._set_current_item_no_update(item)
                else:
                    if not has_mod:
                        self.clearSelection()
                event.accept()
                return

            if event.button() == Qt.MouseButton.LeftButton:
                self._press_pos = pos
                item = self.itemAt(pos)
                modifiers = event.modifiers()

                was_selected = False
                if item is not None and not item.isHidden():
                    is_parent = bool(item.data(Qt.ItemDataRole.UserRole + 1))
                    was_selected = item.isSelected() and not is_parent

                if (
                    was_selected
                    and not (modifiers & (Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.ShiftModifier))
                ):
                    self._drag_mode = "file_drag"
                    self._pressed_item = item
                    self._drag_paths = self.selected_file_paths()
                    self._set_current_item_no_update(item)
                    event.accept()
                    return

                self._drag_mode = "marquee"
                self._pressed_item = None
                self._drag_paths = []
                if modifiers & Qt.KeyboardModifier.ControlModifier:
                    self._initial_selected_rows = self._selected_valid_indices()
                else:
                    self._initial_selected_rows = set()
                super().mousePressEvent(event)
                return

            super().mousePressEvent(event)

        def mouseDoubleClickEvent(self, event) -> None:
            if event.button() == Qt.MouseButton.LeftButton:
                self.paneFocused.emit()
                pos = event.position().toPoint() if hasattr(event, "position") else event.pos()
                item = self.itemAt(pos)
                self._press_pos = None
                self._drag_mode = "none"
                self._pressed_item = None
                self._drag_paths = []
                if item is not None:
                    self.itemDoubleClicked.emit(item)
                    event.accept()
                    return
            super().mouseDoubleClickEvent(event)

        def mouseMoveEvent(self, event) -> None:
            if not (event.buttons() & Qt.MouseButton.LeftButton) or self._press_pos is None:
                super().mouseMoveEvent(event)
                return

            pos = event.position().toPoint() if hasattr(event, "position") else event.pos()
            dist = (pos - self._press_pos).manhattanLength()

            if self._drag_mode == "file_drag":
                if dist >= QApplication.startDragDistance():
                    self._drag_mode = "none"
                    self._press_pos = None
                    self._pressed_item = None
                    self.startDrag(Qt.DropAction.CopyAction | Qt.DropAction.MoveAction)
                event.accept()
                return

            if self._drag_mode == "marquee":
                if dist >= 4 or self._rubber_band.isVisible():
                    rect = QRect(self._press_pos, pos).normalized()
                    self._rubber_band.setGeometry(rect)
                    if not self._rubber_band.isVisible():
                        self._rubber_band.show()
                    self._update_marquee_selection(rect, event.modifiers())
                event.accept()
                return

            super().mouseMoveEvent(event)

        def mouseReleaseEvent(self, event) -> None:
            pos = event.position().toPoint() if hasattr(event, "position") else event.pos()
            if event.button() == Qt.MouseButton.LeftButton:
                if self._rubber_band.isVisible():
                    self._rubber_band.hide()
                elif self._drag_mode == "file_drag" and self._press_pos is not None:
                    target_item = self.itemAt(pos)
                    if target_item is None or bool(target_item.data(Qt.ItemDataRole.UserRole + 1)):
                        target_item = self._pressed_item
                    if target_item is not None and not bool(target_item.data(Qt.ItemDataRole.UserRole + 1)):
                        self.clearSelection()
                        target_item.setSelected(True)
                        self._set_current_item_no_update(target_item)
                    self._press_pos = None
                    self._drag_mode = "none"
                    self._pressed_item = None
                    self._drag_paths = []
                    event.accept()
                    return
                self._press_pos = None
                self._drag_mode = "none"
                self._pressed_item = None
                self._drag_paths = []
            super().mouseReleaseEvent(event)

        def _update_marquee_selection(self, rect: QRect, modifiers: Qt.KeyboardModifier) -> None:
            sel_model = self.selectionModel()
            if sel_model is None:
                return

            target_indices: set[int] = set(self._initial_selected_rows)
            for i in range(self.count()):
                it = self.item(i)
                if it is None or it.isHidden() or bool(it.data(Qt.ItemDataRole.UserRole + 1)):
                    continue
                item_rect = self.visualItemRect(it)
                if item_rect.isValid() and rect.intersects(item_rect):
                    if (modifiers & Qt.KeyboardModifier.ControlModifier) and (i in self._initial_selected_rows):
                        target_indices.discard(i)
                    else:
                        target_indices.add(i)

            selection = QItemSelection()
            for idx_row in sorted(target_indices):
                m_idx = self.model().index(idx_row, 0)
                selection.select(m_idx, m_idx)

            sel_model.select(selection, QItemSelectionModel.SelectionFlag.ClearAndSelect)

        def selected_file_paths(self) -> List[str]:
            paths: List[str] = []
            seen_paths: set[str] = set()
            for idx_row in sorted(self._selected_valid_indices()):
                item = self.item(idx_row)
                if item is None:
                    continue
                is_parent = bool(item.data(Qt.ItemDataRole.UserRole + 1))
                p = item.data(Qt.ItemDataRole.UserRole)
                if p and not is_parent:
                    p_str = str(p)
                    norm_key = os.path.normcase(safe_norm_path(p_str))
                    if norm_key not in seen_paths:
                        seen_paths.add(norm_key)
                        paths.append(p_str)
            return paths

        def startDrag(self, supportedActions) -> None:
            try:
                paths = list(self._drag_paths) if self._drag_paths else self.selected_file_paths()
            finally:
                self._drag_paths = []
            if not paths:
                return
            mime = QMimeData()
            urls = [QUrl.fromLocalFile(p) for p in paths]
            mime.setUrls(urls)

            drag = QDrag(self)
            drag.setMimeData(mime)
            if hasattr(drag, "setPixmap"):
                from pyquaddir_controls import badge
                badge(drag, len(paths))
            drag.exec(Qt.DropAction.CopyAction | Qt.DropAction.MoveAction)

        def dragLeaveEvent(self, event):
            from pyquaddir_controls import highlight
            highlight(self, False)
            super().dragLeaveEvent(event)

        def dragEnterEvent(self, event) -> None:
            if event.mimeData().hasUrls():
                if hasattr(self, "metaObject"):
                    from pyquaddir_controls import highlight
                    highlight(self, True)
                event.acceptProposedAction()
            else:
                super().dragEnterEvent(event)

        def dragMoveEvent(self, event) -> None:
            if event.mimeData().hasUrls():
                event.acceptProposedAction()
            else:
                super().dragMoveEvent(event)

        def dropEvent(self, event) -> None:
            if hasattr(self, "metaObject"):
                from pyquaddir_controls import highlight
                highlight(self, False)
            if not event.mimeData().hasUrls():
                return
            src_paths: List[str] = []
            seen_src: set[str] = set()
            for url in event.mimeData().urls():
                if url.isLocalFile():
                    local_p = url.toLocalFile()
                    if local_p and os.path.exists(local_p):
                        norm_p = safe_norm_path(local_p)
                        norm_key = os.path.normcase(norm_p)
                        if norm_key not in seen_src:
                            seen_src.add(norm_key)
                            src_paths.append(norm_p)
            if not src_paths:
                return

            target_dir = self.dir_tab.current_path
            pos = event.position().toPoint() if hasattr(event, "position") else event.pos()
            item = self.itemAt(pos)
            if item is not None:
                candidate_path = item.data(Qt.ItemDataRole.UserRole)
                if candidate_path and os.path.isdir(candidate_path):
                    cand_norm = safe_norm_path(str(candidate_path))
                    if os.path.normcase(cand_norm) not in seen_src:
                        target_dir = cand_norm

            modifiers = event.modifiers()
            event.acceptProposedAction()
            self.filesDropped.emit(src_paths, target_dir, modifiers)

    # -----------------------------------------------------------------------
    # 2. 개별 탭 위젯 (스마트 파일 진단 & 로컬 캐시 우회 실행 탑재)
    # -----------------------------------------------------------------------
    class DirectoryTab(QWidget):
        pathChanged = pyqtSignal(str)
        statusUpdated = pyqtSignal(str)
        selectionChangedSignal = pyqtSignal(str)
        openInNewTabRequested = pyqtSignal(str)
        paneActivated = pyqtSignal()

        def __init__(
            self,
            initial_path: str,
            main_window: "QDirMainWindow",
            pane: "ExplorerPane",
            parent: Optional[QWidget] = None,
            *, preset_tab=None,
        ):
            super().__init__(parent)
            self.main_window = main_window
            self.pane = pane
            self.icon_provider = QFileIconProvider()

            self.history: List[str] = []
            self.history_index: int = -1
            self.current_path: str = ""
            self._handling_address_enter: bool = False

            self.view_mode: str = self.main_window.default_view_mode
            self.extra_zoom_px: int = 148
            self.sort_by: str = "name"
            self.sort_asc: bool = True
            self.group_by: str = "none"

            self._build_ui()
            self.refresh_nav_icons()
            if preset_tab is not None:
                # The preset worker has already checked this exact folder.
                self.view_mode = preset_tab["view"]
                self.setProperty("workspaceName", preset_tab["name"])
                self._enter_directory(initial_path, True)
            else:
                self.navigate_to(initial_path, record_history=True)

        def _build_ui(self) -> None:
            layout = QVBoxLayout(self)
            layout.setContentsMargins(2, 1, 2, 1)
            layout.setSpacing(1)

            nav_layout = QHBoxLayout()
            nav_layout.setContentsMargins(0, 0, 0, 0)
            nav_layout.setSpacing(3)

            self.btn_back = QToolButton()
            self.btn_back.setToolTip("뒤로 가기 (Alt+Left)")
            self.btn_back.clicked.connect(self.go_back)

            self.btn_forward = QToolButton()
            self.btn_forward.setToolTip("앞으로 가기 (Alt+Right)")
            self.btn_forward.clicked.connect(self.go_forward)

            self.btn_up = QToolButton()
            self.btn_up.setToolTip("상위 폴더로 이동 (Backspace / Alt+Up)")
            self.btn_up.clicked.connect(self.go_up)

            self.btn_refresh = QToolButton()
            self.btn_refresh.setToolTip("새로고침 (F5)")
            self.btn_refresh.clicked.connect(self.refresh_preserving_view)

            self.address_edit = AddressLineEdit()
            self.address_edit.setPlaceholderText("폴더/파일 경로 또는 file:/// 주소 입력 후 Enter")
            self.address_edit.focused.connect(self.paneActivated.emit)
            self.address_edit.returnPressed.connect(self._on_address_entered)
            self.address_edit.escapePressed.connect(self._on_address_escaped)

            self.btn_star = QToolButton()
            self.btn_star.setText("추가")
            self.btn_star.setToolTip("현재 폴더를 즐겨찾기 바에 추가")
            self.btn_star.clicked.connect(self._add_current_to_favorites)

            self.filter_edit = FilterLineEdit()
            self.filter_edit.setPlaceholderText("이름 필터")
            self.filter_edit.setToolTip("현재 목록의 이름·확장자만 필터링합니다. 하위 폴더와 내용 검색은 Ctrl+F")
            if hasattr(self.filter_edit, "metaObject"):
                self.filter_edit.setAccessibleName("현재 목록 이름 필터")
                self.filter_icon = self.filter_edit.addAction(
                    create_ui_icon("filter", self.main_window.dark_mode), QLineEdit.ActionPosition.LeadingPosition)
                self.filter_icon.triggered.connect(lambda: self.filter_edit.setFocus())
            self.filter_edit.setFixedWidth(135)
            self.filter_edit.setClearButtonEnabled(True)
            self.filter_edit.focused.connect(self.paneActivated.emit)
            self.filter_edit.textChanged.connect(self.apply_filter)
            self.filter_edit.returnPressed.connect(lambda: self.stack.currentWidget().setFocus())
            self.filter_edit.escapePressed.connect(self._on_filter_escaped)

            if hasattr(self, "metaObject"):
                self.nav_menu = QToolButton()
                self.nav_menu.setText("•••")
                self.nav_menu.setStyleSheet("QToolButton { padding: 0px; font-size: 11px; }")
                self.nav_menu.setToolTip("폴더 이동 및 즐겨찾기")
                self.nav_menu.setFixedSize(23, 24)
                self.nav_menu.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
                menu = QMenu(self.nav_menu)
                for btn in (self.btn_back, self.btn_forward, self.btn_up, self.btn_refresh, self.btn_star):
                    menu.addAction(btn.toolTip(), btn.click)
                self.nav_menu.setMenu(menu)
                nav_layout.addWidget(self.nav_menu)
                self.nav_menu.hide()

            for w in (self.btn_back, self.btn_forward, self.btn_up, self.btn_refresh):
                w.setFixedSize(28, 28)
                w.setIconSize(QSize(18, 18))
                nav_layout.addWidget(w)

            if hasattr(self, "metaObject"):
                for btn in (self.btn_star, self.btn_back, self.btn_forward, self.btn_up, self.btn_refresh):
                    btn.setStyleSheet("QToolButton { padding: 1px; }")
                    btn.setIconSize(QSize(18, 18))
            self.btn_star.setFixedSize(28, 28)
            nav_layout.addWidget(self.address_edit, stretch=1)
            nav_layout.addWidget(self.btn_star)
            nav_layout.addWidget(self.filter_edit)
            layout.addLayout(nav_layout)

            self.stack = QStackedWidget()

            self.table = FileTableView(self)
            self.table.doubleClicked.connect(self._on_table_double_clicked)
            self.table.itemSelectionChanged.connect(self._on_selection_changed)
            self.table.filesDropped.connect(self._on_files_dropped)
            self.table.middleClickedFolder.connect(self.openInNewTabRequested.emit)
            self.table.paneFocused.connect(self.paneActivated.emit)

            self.icon_list = FileIconListView(self)
            self.icon_list.itemDoubleClicked.connect(self._on_icon_double_clicked)
            self.icon_list.itemSelectionChanged.connect(self._on_selection_changed)
            self.icon_list.filesDropped.connect(self._on_files_dropped)
            self.icon_list.middleClickedFolder.connect(self.openInNewTabRequested.emit)
            self.icon_list.paneFocused.connect(self.paneActivated.emit)

            self.stack.addWidget(self.table)
            self.stack.addWidget(self.icon_list)
            layout.addWidget(self.stack, stretch=1)

            self.address_edit.setReadOnly(False)
            self.address_edit.setClearButtonEnabled(True)
            self.address_edit.setMinimumWidth(140)
            self.address_edit.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

            self.summary_label = ElidedLabel("", Qt.TextElideMode.ElideRight)
            self.summary_label.setObjectName("PaneSummaryLabel")
            layout.addWidget(self.summary_label)
            self.summary_label.hide()

        def refresh_nav_icons(self) -> None:
            dm = self.main_window.dark_mode
            if hasattr(self, "filter_icon"):
                self.filter_icon.setIcon(create_ui_icon("filter", dm))
            self.btn_star.setIcon(create_ui_icon("favorite", dm, 18))
            self.btn_back.setIcon(create_ui_icon("back", dm, 18))
            self.btn_forward.setIcon(create_ui_icon("forward", dm, 18))
            self.btn_up.setIcon(create_ui_icon("up", dm, 18))
            self.btn_refresh.setIcon(create_ui_icon("refresh", dm, 18))

        def selected_file_paths(self) -> List[str]:
            if self.stack.currentWidget() == self.icon_list:
                return self.icon_list.selected_file_paths()
            return self.table.selected_file_paths()

        def _reset_safe_focus_index(self) -> None:
            """
            목록 새로고침 직후 선택 상태를 비우고 기본 포커스 커서를 0번 상위 폴더('..')가 아닌
            첫 번째 실제 항목(없으면 무효 인덱스)에 두어 의도치 않은 상위 폴더 이동을 방지합니다.
            """
            self.table.clearSelection()
            tbl_sel = self.table.selectionModel()
            first_tbl_row = -1
            for r in range(self.table.rowCount()):
                if self.table.isRowHidden(r):
                    continue
                it = self.table.item(r, 0)
                if it is not None and not bool(it.data(Qt.ItemDataRole.UserRole + 1)):
                    first_tbl_row = r
                    break
            if tbl_sel is not None:
                target_idx = (
                    self.table.model().index(first_tbl_row, 0)
                    if first_tbl_row >= 0
                    else self.table.model().index(-1, -1)
                )
                tbl_sel.setCurrentIndex(target_idx, QItemSelectionModel.SelectionFlag.NoUpdate)

            self.icon_list.clearSelection()
            lst_sel = self.icon_list.selectionModel()
            first_lst_row = -1
            for i in range(self.icon_list.count()):
                l_it = self.icon_list.item(i)
                if l_it is None or l_it.isHidden():
                    continue
                if not bool(l_it.data(Qt.ItemDataRole.UserRole + 1)):
                    first_lst_row = i
                    break
            if lst_sel is not None:
                target_l_idx = (
                    self.icon_list.model().index(first_lst_row, 0)
                    if first_lst_row >= 0
                    else self.icon_list.model().index(-1, -1)
                )
                lst_sel.setCurrentIndex(target_l_idx, QItemSelectionModel.SelectionFlag.NoUpdate)

        def _ensure_non_parent_current_index(self) -> None:
            """위젯 포커스 진입 시 Qt 기본 동작이 0번 '..' 항목으로 커서를 되돌리지 않도록 보호합니다."""
            if self.selected_file_paths():
                return
            if self.stack.currentWidget() == self.icon_list:
                curr_it = self.icon_list.currentItem()
                if curr_it is None or bool(curr_it.data(Qt.ItemDataRole.UserRole + 1)):
                    lst_sel = self.icon_list.selectionModel()
                    for i in range(self.icon_list.count()):
                        it = self.icon_list.item(i)
                        if it is not None and not it.isHidden() and not bool(it.data(Qt.ItemDataRole.UserRole + 1)):
                            if lst_sel is not None:
                                lst_sel.setCurrentIndex(
                                    self.icon_list.model().index(i, 0),
                                    QItemSelectionModel.SelectionFlag.NoUpdate,
                                )
                            break
            else:
                curr_row = self.table.currentRow()
                curr_item = self.table.item(curr_row, 0) if curr_row >= 0 else None
                if curr_item is None or bool(curr_item.data(Qt.ItemDataRole.UserRole + 1)):
                    tbl_sel = self.table.selectionModel()
                    for r in range(self.table.rowCount()):
                        it = self.table.item(r, 0)
                        if it is not None and not self.table.isRowHidden(r) and not bool(it.data(Qt.ItemDataRole.UserRole + 1)):
                            if tbl_sel is not None:
                                tbl_sel.setCurrentIndex(
                                    self.table.model().index(r, 0),
                                    QItemSelectionModel.SelectionFlag.NoUpdate,
                                )
                            break

        def select_specific_file(self, target_file_path: str) -> bool:
            if getattr(self, "_loading", False):
                self._select_after_load = target_file_path
            return self._select_loaded(target_file_path)

        def _select_loaded(self, target_file_path):
            norm_target = safe_norm_path(target_file_path).casefold()
            if self.filter_edit.text().strip():
                target_name_cf = Path(target_file_path).name.casefold()
                if self.filter_edit.text().strip().casefold() not in target_name_cf:
                    self.filter_edit.clear()

            if self.stack.currentWidget() == self.icon_list:
                self.icon_list.clearSelection()
                for i in range(self.icon_list.count()):
                    it = self.icon_list.item(i)
                    if it is not None:
                        p = it.data(Qt.ItemDataRole.UserRole)
                        if p and safe_norm_path(str(p)).casefold() == norm_target:
                            self.icon_list.setCurrentItem(it)
                            it.setSelected(True)
                            self.icon_list.scrollToItem(
                                it, QAbstractItemView.ScrollHint.PositionAtCenter
                            )
                            return True
            else:
                self.table.clearSelection()
                for row in range(self.table.rowCount()):
                    it = self.table.item(row, 0)
                    if it is not None:
                        p = it.data(Qt.ItemDataRole.UserRole)
                        if p and safe_norm_path(str(p)).casefold() == norm_target:
                            self.table.setCurrentCell(row, 0)
                            if hasattr(self.table, "metaObject"):
                                flags = QItemSelectionModel.SelectionFlag
                                self.table.selectionModel().select(self.table.model().index(row, 0),
                                                                   flags.ClearAndSelect | flags.Rows)
                            else:
                                self.table.selectRow(row)
                            self.table.scrollToItem(
                                it, QAbstractItemView.ScrollHint.PositionAtCenter
                            )
                            return True
            return False

        def set_view_mode(self, mode: str) -> None:
            self.view_mode = mode
            if mode == "extra_large_icons" and self.extra_zoom_px < 148:
                self.extra_zoom_px = 148
            self.refresh()
            self.stack.currentWidget().setFocus()
            self.main_window.save_config()

        def step_view_mode_zoom(self, step: int) -> None:
            curr_idx = (
                ZOOM_WHEEL_ORDER.index(self.view_mode)
                if self.view_mode in ZOOM_WHEEL_ORDER
                else 0
            )

            if self.view_mode == "extra_large_icons" and step > 0:
                if self.extra_zoom_px < 220:
                    self.extra_zoom_px = min(220, self.extra_zoom_px + 24)
                    self.refresh()
                    self.main_window.statusBar().showMessage(
                        f"[Ctrl+마우스 휠] 보기 확대: 아주 큰 아이콘 ({self.extra_zoom_px}px)", 2500
                    )
                return

            if self.view_mode == "extra_large_icons" and step < 0 and self.extra_zoom_px > 148:
                self.extra_zoom_px = max(148, self.extra_zoom_px - 24)
                self.refresh()
                self.main_window.statusBar().showMessage(
                    f"[Ctrl+마우스 휠] 보기 축소: 아주 큰 아이콘 ({self.extra_zoom_px}px)", 2500
                )
                return

            new_idx = max(0, min(len(ZOOM_WHEEL_ORDER) - 1, curr_idx + (1 if step > 0 else -1)))
            if new_idx != curr_idx:
                new_mode = ZOOM_WHEEL_ORDER[new_idx]
                self.extra_zoom_px = 148
                self.set_view_mode(new_mode)
                mode_kr = VIEW_MODE_LABELS.get(new_mode, new_mode)
                self.main_window.statusBar().showMessage(
                    f"[Ctrl+마우스 휠] 보기 모드 전환: {mode_kr}", 2500
                )

        def set_sort(self, sort_by: Optional[str] = None, ascending: Optional[bool] = None) -> None:
            if sort_by is not None:
                self.sort_by = sort_by
            if ascending is not None:
                self.sort_asc = ascending
            if hasattr(self.main_window, "jobs"):
                col = {"name": 0, "size": 1, "type": 2, "modified": 3}.get(self.sort_by, -1)
                order = Qt.SortOrder.AscendingOrder if self.sort_asc else Qt.SortOrder.DescendingOrder
                self.table.horizontalHeader().setSortIndicator(col, order)
            self.refresh()

        def set_group_by(self, group_by: str) -> None:
            self.group_by = group_by
            self.refresh()

        def navigate_to(
            self,
            path_str: str,
            record_history: bool = True,
            activate_file: bool = False,
            allow_missing_file_parent: bool = True,
        ) -> bool:
            if self.current_path and hasattr(self.main_window, "open_shared"):
                from pyquaddir_shared import INDEX, is_index_path
                if INDEX in str(path_str).lower() and is_index_path(normalize_user_input_path(path_str)):
                    self.address_edit.set_location(self.current_path)
                    self.main_window.open_shared()
                    return False
            resolved = resolve_address_bar_target(
                path_str,
                allow_missing_file_parent=allow_missing_file_parent,
            )
            kind = str(resolved["kind"])
            decoded_str = str(resolved["normalized_input"])

            if kind == "empty":
                self.address_edit.setText(self.current_path)
                return False

            # 파일 경로 입력 시: 해당 파일이 담긴 마지막(부모) 디렉터리로 진입 후 파일을 선택·포커싱만 수행 (기본값 activate_file=False)
            if kind == "existing_file":
                parent_dir = str(resolved["target_dir"])
                file_norm = str(resolved["select_file"])
                if self.navigate_to(
                    parent_dir,
                    record_history=record_history,
                    activate_file=False,
                    allow_missing_file_parent=False,
                ):
                    self.select_specific_file(file_norm)
                    if activate_file:
                        self._activate_path(file_norm)
                    return True
                return False

            # 존재하지 않는 파일명이 붙은 경로라도 부모 디렉터리가 실제 존재하면 해당 디렉터리로 안전 이동 후 상태 안내
            if kind == "missing_file_in_existing_dir":
                parent_dir = str(resolved["target_dir"])
                missing_name = str(resolved["missing_leaf_name"])
                if self.navigate_to(
                    parent_dir,
                    record_history=record_history,
                    activate_file=False,
                    allow_missing_file_parent=False,
                ):
                    self.main_window.show_status_message(
                        f"'{missing_name}' 파일이 아직 없어 상위 폴더('{parent_dir}')로 이동했습니다.",
                        4500,
                    )
                    return True
                return False

            if kind != "dir":
                QMessageBox.warning(
                    self,
                    "경로 오류",
                    f"폴더나 파일을 찾을 수 없거나 접근할 수 없습니다:\n{decoded_str}",
                )
                self.address_edit.setText(self.current_path)
                return False

            return self._enter_directory(str(resolved["target_dir"]), record_history)

        def _enter_directory(self, norm_path: str, record_history: bool) -> bool:
            self.current_path = norm_path
            if hasattr(self.address_edit, "metaObject"):
                self.address_edit.set_location(norm_path)
            else:
                self.address_edit.setText(norm_path)
            self.address_edit.setToolTip(f"전체 경로: {norm_path}\n(클릭하여 직접 경로 편집 후 Enter)")
            self.address_edit.setCursorPosition(len(self.address_edit.text()))

            if record_history:
                if self.history_index < len(self.history) - 1:
                    self.history = self.history[: self.history_index + 1]
                if not self.history or self.history[-1] != norm_path:
                    self.history.append(norm_path)
                self.history_index = len(self.history) - 1

            self.btn_back.setEnabled(self.history_index > 0)
            self.btn_forward.setEnabled(self.history_index < len(self.history) - 1)

            self.refresh()
            self.pathChanged.emit(norm_path)
            return True

        def _on_address_entered(self) -> None:
            self._handling_address_enter = True
            try:
                self.paneActivated.emit()
                raw_text = self.address_edit.text()
                if hasattr(self.main_window, "open_shared") and raw_text.strip() == "공유 문서함":
                    self.address_edit.set_location(self.current_path)
                    self.main_window.open_shared()
                    return
                if not _clean_raw_path_text(raw_text):
                    self.address_edit.setText(self.current_path)
                    return
                if self.navigate_to(raw_text, record_history=True, activate_file=False):
                    self.stack.currentWidget().setFocus()
            finally:
                self._handling_address_enter = False

        def _on_address_escaped(self) -> None:
            self.address_edit.setText(self.current_path)
            self.stack.currentWidget().setFocus()

        def _on_filter_escaped(self) -> None:
            if self.filter_edit.text():
                self.filter_edit.clear()
            self.stack.currentWidget().setFocus()

        def go_back(self) -> None:
            self.paneActivated.emit()
            if self.history_index > 0:
                self.history_index -= 1
                self.navigate_to(self.history[self.history_index], record_history=False)

        def go_forward(self) -> None:
            self.paneActivated.emit()
            if self.history_index < len(self.history) - 1:
                self.history_index += 1
                self.navigate_to(self.history[self.history_index], record_history=False)

        def go_up(self) -> None:
            self.paneActivated.emit()
            if not self.current_path:
                return
            parent = Path(self.current_path).parent
            parent_norm = safe_norm_path(str(parent))
            if parent_norm != self.current_path:
                self.navigate_to(parent_norm, record_history=True)

        def _collect_sorted_entries(self, p: Path) -> List[Dict[str, object]]:
            raw_entries: List[os.DirEntry] = []
            stop = getattr(self, "stop", None)
            with os.scandir(p) as it:
                for entry in it:
                    if stop and stop.is_set():
                        return []
                    if not self.main_window.show_hidden_files and entry.name.startswith("."):
                        continue
                    raw_entries.append(entry)

            records: List[Dict[str, object]] = []
            if getattr(self, "stream", None):
                raw_entries.sort(key=lambda e: e.name.casefold(), reverse=not self.sort_asc)
                if self.folders_first:
                    raw_entries.sort(key=lambda e: not e.is_dir(follow_symlinks=False))
            for entry in raw_entries:
                if stop and stop.is_set():
                    return []
                error = ""
                try:
                    is_dir = entry.is_dir(follow_symlinks=False)
                except Exception:
                    is_dir = False

                try:
                    stat = entry.stat(follow_symlinks=False)
                    size_b = 0 if is_dir else stat.st_size
                    mtime = stat.st_mtime
                    ctime = stat.st_ctime
                    date_str = datetime.datetime.fromtimestamp(mtime).strftime("%Y-%m-%d %H:%M")
                    day_group = datetime.datetime.fromtimestamp(mtime).strftime("%Y-%m-%d")
                except Exception as exc:
                    error = f"{entry.name} · {exc}"
                    size_b = 0
                    mtime = 0.0
                    ctime = 0.0
                    date_str = "-"
                    day_group = "날짜 미상"

                ext = "" if is_dir else Path(entry.name).suffix.lower()
                if is_dir:
                    disp_name = entry.name
                    type_str = "폴더"
                    size_str = "<DIR>"
                else:
                    if self.main_window.show_file_extensions or not ext:
                        disp_name = entry.name
                    else:
                        disp_name = Path(entry.name).stem
                    type_str = f"{ext[1:].upper()} 파일" if ext else "파일"
                    size_str = format_size(size_b)

                records.append({
                    "name": entry.name,
                    "disp_name": disp_name,
                    "path": safe_norm_path(entry.path),
                    "is_dir": is_dir,
                    "ext": ext,
                    "size_b": size_b,
                    "size_str": size_str,
                    "type_str": type_str,
                    "mtime": mtime,
                    "ctime": ctime,
                    "date_str": date_str,
                    "day_group": day_group,
                    "error": error,
                })
                if getattr(self, "stream", None) and len(records) == 96:
                    self.stream(records)
                    records = []

            def _key_fn(r: Dict[str, object]) -> object:
                if self.sort_by == "modified":
                    return r["mtime"]
                if self.sort_by == "created":
                    return r["ctime"]
                if self.sort_by == "size":
                    return r["size_b"]
                if self.sort_by == "type":
                    return str(r["type_str"]).lower()
                if self.sort_by == "ext":
                    return str(r["ext"]).lower()
                return str(r["name"]).lower()

            if not getattr(self, "folders_first", True):
                return sorted(records, key=_key_fn, reverse=not self.sort_asc)
            dirs = [r for r in records if r["is_dir"]]
            files = [r for r in records if not r["is_dir"]]
            dirs.sort(key=_key_fn, reverse=not self.sort_asc)
            files.sort(key=_key_fn, reverse=not self.sort_asc)
            return dirs + files

        def refresh(self) -> None:
            if not self.current_path:
                return

            p = Path(self.current_path)
            if hasattr(self.main_window, "jobs"):
                from pyquaddir_jobs import load_directory, collector
                factory = getattr(self, "_prepare_records", None)
                work = collector(self, DirectoryTab._collect_sorted_entries, factory, classify_size_bucket)
                load_directory(self, work, IMAGE_EXTENSIONS, getattr(self, "_restore_view", None))
                self._restore_view = None
                return
            try:
                records = self._collect_sorted_entries(p)
            except PermissionError:
                self.summary_label.setText("접근 권한이 없는 폴더입니다.")
                return
            except Exception as exc:
                self.summary_label.setText(f"읽기 오류: {exc}")
                return

            dir_count = sum(1 for r in records if r["is_dir"])
            file_count = sum(1 for r in records if not r["is_dir"])
            total_bytes = sum(int(r["size_b"]) for r in records if not r["is_dir"])  # type: ignore[arg-type]

            self._dir_count = dir_count
            self._file_count = file_count
            self._total_bytes = total_bytes

            has_parent = safe_norm_path(str(p.parent)) != self.current_path

            if self.view_mode in ("details", "content"):
                self.stack.setCurrentWidget(self.table)
                self._populate_table_view(p, records, has_parent)
            else:
                self.stack.setCurrentWidget(self.icon_list)
                self._populate_icon_view(p, records, has_parent)

            self.apply_filter(self.filter_edit.text())
            self._reset_safe_focus_index()
            self.update_status_summary()

        def refresh_preserving_view(self) -> None:
            """Reload the displayed folder while retaining surviving selected paths and scroll position."""
            view = self.stack.currentWidget()
            role = Qt.ItemDataRole.UserRole
            selected = {os.path.normcase(path) for path in self.selected_file_paths()}
            if not hasattr(view, "verticalScrollBar"):
                self.refresh()
                return
            current = view.currentIndex()
            current_path = view.model().index(current.row(), 0).data(role) if current.isValid() else None
            current_key = os.path.normcase(current_path) if current_path else None
            vertical = view.verticalScrollBar()
            horizontal = view.horizontalScrollBar()
            scroll = (vertical.value(), horizontal.value())

            def restore():
                blocked = view.blockSignals(True)
                try:
                    model = view.model()
                    selection = QItemSelection()
                    for row in range(model.rowCount()):
                        index = model.index(row, 0)
                        path = index.data(role)
                        if not path or view.isRowHidden(row):
                            continue
                        key = os.path.normcase(path)
                        if key in selected:
                            selection.select(index, index)
                        if key == current_key:
                            view.selectionModel().setCurrentIndex(index, QItemSelectionModel.SelectionFlag.NoUpdate)
                    if not selection.isEmpty():
                        view.selectionModel().select(
                            selection, QItemSelectionModel.SelectionFlag.Select | QItemSelectionModel.SelectionFlag.Rows
                        )
                    vertical.setValue(scroll[0])
                    horizontal.setValue(scroll[1])
                finally:
                    view.blockSignals(blocked)
                self.update_status_summary()
                win = self.main_window
                if win.inspector_pane.isVisible() and win.active_pane().current_tab() is self:
                    remaining = self.selected_file_paths()
                    win.on_active_selection_changed(remaining[0] if remaining else "")

            self._restore_view = restore
            self.refresh()
            if not hasattr(self.main_window, "jobs"):
                restore()

        def _populate_table_view(
            self, p: Path, records: List[Dict[str, object]], has_parent: bool, append=False
        ) -> None:
            self.table.setSortingEnabled(False)
            if not append:
                self.table.setRowCount(0)

            icon_px = 40 if self.view_mode == "content" else 22
            row_h = 52 if self.view_mode == "content" else 34
            self.table.setIconSize(QSize(icon_px, icon_px))
            self.table.verticalHeader().setDefaultSectionSize(row_h)
            self.table.apply_responsive_columns(getattr(self.main_window, "viewport_tier", "desktop"))

            grouped_rows: List[Tuple[str, Optional[Dict[str, object]]]] = []
            if self.group_by == "none" or hasattr(self.main_window, "jobs"):
                for r in records:
                    if "heading" in r:
                        grouped_rows.append(("group:" + r["heading"], None))
                    grouped_rows.append(("item", r))
            else:
                groups: Dict[str, List[Dict[str, object]]] = {}
                for r in records:
                    if self.group_by == "type":
                        g_key = "폴더" if r["is_dir"] else str(r["type_str"])
                    elif self.group_by == "modified":
                        g_key = f"{r['day_group']}"
                    elif self.group_by == "size":
                        g_key = classify_size_bucket(int(r["size_b"]), bool(r["is_dir"]))  # type: ignore[arg-type]
                    else:
                        g_key = "기타"
                    groups.setdefault(g_key, []).append(r)

                for g_title in sorted(groups.keys()):
                    grouped_rows.append((f"group:{g_title} ({len(groups[g_title])}개)", None))
                    for r in groups[g_title]:
                        grouped_rows.append(("item", r))

            total_rows = len(grouped_rows) + (1 if has_parent else 0)
            row_idx = self.table.rowCount() if append else 0
            self.table.setRowCount(row_idx + total_rows)
            if has_parent:
                parent_str = safe_norm_path(str(p.parent))
                item_name = SortableTableWidgetItem(".. (상위 폴더)", "", is_dir=True, is_parent=True)
                item_name.setData(Qt.ItemDataRole.UserRole, parent_str)
                item_name.setData(Qt.ItemDataRole.UserRole + 1, True)
                item_name.setFlags(Qt.ItemFlag.ItemIsEnabled)
                font = item_name.font()
                font.setBold(True)
                item_name.setFont(font)

                item_size = SortableTableWidgetItem("", -1, is_dir=True, is_parent=True)
                item_size.setFlags(Qt.ItemFlag.ItemIsEnabled)
                item_type = SortableTableWidgetItem("상위 폴더", "", is_dir=True, is_parent=True)
                item_type.setFlags(Qt.ItemFlag.ItemIsEnabled)
                item_date = SortableTableWidgetItem("", 0, is_dir=True, is_parent=True)
                item_date.setFlags(Qt.ItemFlag.ItemIsEnabled)

                self.table.setItem(0, 0, item_name)
                self.table.setItem(0, 1, item_size)
                self.table.setItem(0, 2, item_type)
                self.table.setItem(0, 3, item_date)
                row_idx = 1

            for kind, rec in grouped_rows:
                if kind.startswith("group:") and rec is None:
                    g_label = kind.split("group:", 1)[1]
                    hdr_item = SortableTableWidgetItem(f"▼ {g_label}", g_label, is_dir=True, is_parent=True)
                    hdr_item.setData(Qt.ItemDataRole.UserRole, "")
                    hdr_item.setData(Qt.ItemDataRole.UserRole + 1, True)
                    hdr_item.setFlags(Qt.ItemFlag.ItemIsEnabled)
                    f = hdr_item.font()
                    f.setBold(True)
                    hdr_item.setFont(f)
                    hdr_item.setForeground(QColor("#38BDF8" if self.main_window.dark_mode else "#2563EB"))

                    for c_i in range(4):
                        cell = hdr_item if c_i == 0 else SortableTableWidgetItem("", 0, is_dir=True, is_parent=True)
                        cell.setFlags(Qt.ItemFlag.ItemIsEnabled)
                        self.table.setItem(row_idx, c_i, cell)
                    row_idx += 1
                    continue

                assert rec is not None
                is_dir = bool(rec["is_dir"])
                ext = str(rec["ext"])
                size_b = int(rec["size_b"])  # type: ignore[arg-type]
                mtime = float(rec["mtime"])  # type: ignore[arg-type]
                disp_name = str(rec["disp_name"])
                full_path = str(rec["path"])
                size_str = str(rec["size_str"])
                type_str = str(rec["type_str"])
                date_str = str(rec["date_str"])

                item_name = SortableTableWidgetItem(disp_name, disp_name.lower(), is_dir=is_dir)
                item_name.setData(Qt.ItemDataRole.UserRole, full_path)
                item_name.setData(Qt.ItemDataRole.UserRole + 1, False)

                icon = get_entry_icon_or_thumbnail(
                    self.icon_provider,
                    full_path,
                    is_dir,
                    ext,
                    mtime,
                    icon_px,
                    show_icons=self.main_window.show_icons,
                )
                if not icon.isNull():
                    item_name.setIcon(icon)

                item_size = SortableTableWidgetItem(size_str, size_b, is_dir=is_dir)
                item_size.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                item_type = SortableTableWidgetItem(type_str, type_str.lower(), is_dir=is_dir)
                item_date = SortableTableWidgetItem(date_str, mtime, is_dir=is_dir)
                if hasattr(item_date, "setToolTip"):
                    item_date.setToolTip(date_str)

                color = self.main_window.get_color_for_entry(is_dir=is_dir, ext=ext)
                if color is not None:
                    for col_item in (item_name, item_size, item_type, item_date):
                        col_item.setForeground(color)
                if is_dir:
                    f = item_name.font()
                    f.setBold(True)
                    item_name.setFont(f)

                self.table.setItem(row_idx, 0, item_name)
                self.table.setItem(row_idx, 1, item_size)
                self.table.setItem(row_idx, 2, item_type)
                self.table.setItem(row_idx, 3, item_date)
                row_idx += 1

            if self.group_by == "none" and not hasattr(self.main_window, "jobs"):
                self.table.setSortingEnabled(True)

        def _populate_icon_view(
            self, p: Path, records: List[Dict[str, object]], has_parent: bool, append=False
        ) -> None:
            self.icon_list.setUpdatesEnabled(False)
            try:
                if not append:
                    self.icon_list.clear()

                xl_px = self.extra_zoom_px
                mode_specs = {
                    "extra_large_icons": (
                        xl_px,
                        QSize(xl_px + 44, xl_px + 64),
                        QSize(xl_px + 36, xl_px + 56),
                        QListView.ViewMode.IconMode,
                        QListView.Flow.LeftToRight,
                        10,
                        True,
                        20,
                    ),
                    "large_icons": (
                        64,
                        QSize(114, 128),
                        QSize(108, 120),
                        QListView.ViewMode.IconMode,
                        QListView.Flow.LeftToRight,
                        8,
                        True,
                        16,
                    ),
                    "medium_icons": (
                        48,
                        QSize(102, 114),
                        QSize(96, 108),
                        QListView.ViewMode.IconMode,
                        QListView.Flow.LeftToRight,
                        6,
                        True,
                        14,
                    ),
                    "small_icons": (
                        26,
                        QSize(200, 40),
                        QSize(192, 36),
                        QListView.ViewMode.ListMode,
                        QListView.Flow.LeftToRight,
                        4,
                        False,
                        20,
                    ),
                    "list": (
                        22,
                        QSize(228, 34),
                        QSize(220, 30),
                        QListView.ViewMode.ListMode,
                        QListView.Flow.TopToBottom,
                        2,
                        False,
                        24,
                    ),
                    "tiles": (
                        48,
                        QSize(292, 80),
                        QSize(284, 74),
                        QListView.ViewMode.ListMode,
                        QListView.Flow.LeftToRight,
                        6,
                        False,
                        24,
                    ),
                }
                icon_px, grid_sz, item_hint, lv_mode, flow, spacing, w_wrap, max_vcols = mode_specs.get(
                    self.view_mode, mode_specs["medium_icons"]
                )
                self.icon_list.setViewMode(lv_mode)
                self.icon_list.setFlow(flow)
                self.icon_list.setWrapping(True)
                self.icon_list.setWordWrap(w_wrap)
                self.icon_list.setIconSize(QSize(icon_px, icon_px))
                self.icon_list.setGridSize(grid_sz)
                self.icon_list.setSpacing(spacing)

                align_flag = (
                    (Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop)
                    if lv_mode == QListView.ViewMode.IconMode
                    else (Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
                )

                if has_parent:
                    parent_str = safe_norm_path(str(p.parent))
                    p_item = QListWidgetItem(".. (상위 폴더)")
                    p_item.setData(Qt.ItemDataRole.UserRole, parent_str)
                    p_item.setData(Qt.ItemDataRole.UserRole + 1, True)
                    p_item.setFlags(Qt.ItemFlag.ItemIsEnabled)
                    p_item.setSizeHint(item_hint)
                    p_item.setTextAlignment(align_flag)
                    f = p_item.font()
                    f.setBold(True)
                    p_item.setFont(f)
                    self.icon_list.addItem(p_item)

                for rec in records:
                    is_dir = bool(rec["is_dir"])
                    ext = str(rec["ext"])
                    mtime = float(rec["mtime"])  # type: ignore[arg-type]
                    disp_name = str(rec["disp_name"])
                    full_path = str(rec["path"])
                    size_str = str(rec["size_str"])
                    type_str = str(rec["type_str"])

                    if lv_mode == QListView.ViewMode.IconMode:
                        # Pass full name so IconGridItemDelegate wraps across 2-3 lines.
                        label_text = disp_name
                    elif self.view_mode == "tiles":
                        safe_name = elide_middle_smart(disp_name, max_vcols)
                        meta_line = elide_middle_smart(f"{type_str} · {size_str}", max_vcols + 4)
                        label_text = f"{safe_name}\n{meta_line}"
                    else:
                        label_text = elide_middle_smart(disp_name, max_vcols)

                    item = QListWidgetItem(label_text)
                    item.setData(Qt.ItemDataRole.UserRole, full_path)
                    item.setData(Qt.ItemDataRole.UserRole + 1, False)
                    item.setSizeHint(item_hint)
                    item.setTextAlignment(align_flag)
                    item.setToolTip(f"{disp_name}\n유형: {type_str}\n크기: {size_str}\n수정한 날짜: {rec['date_str']}")

                    icon = get_entry_icon_or_thumbnail(
                        self.icon_provider,
                        full_path,
                        is_dir,
                        ext,
                        mtime,
                        icon_px,
                        show_icons=self.main_window.show_icons,
                    )
                    if not icon.isNull():
                        item.setIcon(icon)

                    color = self.main_window.get_color_for_entry(is_dir=is_dir, ext=ext)
                    if color is not None:
                        item.setForeground(color)
                    if is_dir:
                        f = item.font()
                        f.setBold(True)
                        item.setFont(f)

                    self.icon_list.addItem(item)
            finally:
                self.icon_list.setUpdatesEnabled(True)

        def apply_filter(self, keyword: str) -> None:
            kw = keyword.strip().lower()
            if hasattr(self.main_window, "jobs"):
                from pyquaddir_jobs import filter_rows
                filter_rows(self, kw)
                return
            for row in range(self.table.rowCount()):
                name_item = self.table.item(row, 0)
                if name_item is None:
                    continue
                if name_item.data(Qt.ItemDataRole.UserRole + 1):
                    self.table.setRowHidden(row, False)
                    continue
                text = name_item.text().lower()
                self.table.setRowHidden(row, bool(kw and kw not in text))

            for i in range(self.icon_list.count()):
                l_item = self.icon_list.item(i)
                if l_item is None:
                    continue
                if l_item.data(Qt.ItemDataRole.UserRole + 1):
                    l_item.setHidden(False)
                    continue
                text = l_item.text().lower()
                l_item.setHidden(bool(kw and kw not in text))

        def _on_selection_changed(self) -> None:
            self.update_status_summary()
            sel = self.selected_file_paths()
            if sel:
                self.selectionChangedSignal.emit(sel[0])
            else:
                self.selectionChangedSignal.emit("")

        def update_status_summary(self) -> None:
            selected_paths = self.selected_file_paths()
            free_b, total_b = 0, 0
            free_str = f"여유 {format_size(free_b)}" if total_b > 0 else ""
            mode_kr = VIEW_MODE_LABELS.get(self.view_mode, self.view_mode)

            if selected_paths:
                sel_bytes = sum(getattr(self, "_sizes", {}).get(p, 0) for p in selected_paths)
                msg = (
                    f"[{mode_kr}] 선택: {len(selected_paths)}개 ({format_size(sel_bytes)})  |  "
                    f"폴더 {getattr(self, '_dir_count', 0)}개, 파일 {getattr(self, '_file_count', 0)}개 "
                    f"({format_size(getattr(self, '_total_bytes', 0))})"
                )
            else:
                msg = (
                    f"[{mode_kr}] 폴더 {getattr(self, '_dir_count', 0)}개, 파일 {getattr(self, '_file_count', 0)}개 "
                    f"({format_size(getattr(self, '_total_bytes', 0))})"
                )
            if free_str:
                msg += f"  |  {free_str}"

            self.summary_label.setText(msg)
            self.statusUpdated.emit(f"[{self.pane.pane_title}] {msg}")

        def activate_selected_or_current(self) -> None:
            self.paneActivated.emit()
            selected_paths = self.selected_file_paths()
            if selected_paths:
                dirs = [p for p in selected_paths if os.path.isdir(p)]
                files = [p for p in selected_paths if os.path.isfile(p)]
                if len(selected_paths) == 1 and dirs:
                    self.navigate_to(dirs[0], record_history=True)
                    return
                if dirs and not files:
                    self.navigate_to(dirs[0], record_history=True)
                    for extra_d in dirs[1:]:
                        self.openInNewTabRequested.emit(extra_d)
                    return
                for f_path in files:
                    self._activate_path(f_path)
                return

            if self.stack.currentWidget() == self.icon_list:
                curr_item = self.icon_list.currentItem()
                if curr_item is not None:
                    full_path = curr_item.data(Qt.ItemDataRole.UserRole)
                    if full_path:
                        self._activate_path(str(full_path))
            else:
                row = self.table.currentRow()
                if row >= 0:
                    name_item = self.table.item(row, 0)
                    if name_item is not None:
                        full_path = name_item.data(Qt.ItemDataRole.UserRole)
                        if full_path:
                            self._activate_path(str(full_path))

        def _on_table_double_clicked(self, index) -> None:
            self.paneActivated.emit()
            row = index.row()
            name_item = self.table.item(row, 0)
            if name_item is None:
                return
            full_path = name_item.data(Qt.ItemDataRole.UserRole)
            if not full_path:
                return
            self._activate_path(str(full_path))

        def _on_icon_double_clicked(self, item: QListWidgetItem) -> None:
            self.paneActivated.emit()
            full_path = item.data(Qt.ItemDataRole.UserRole)
            if not full_path:
                return
            self._activate_path(str(full_path))

        def _activate_path(self, full_path: str) -> None:
            norm_p = safe_norm_path(full_path)
            from pyquaddir_shared import is_index_path
            if is_index_path(norm_p) or os.path.isdir(norm_p):
                self.navigate_to(norm_p, record_history=True)
                return

            if not os.path.exists(norm_p):
                QMessageBox.warning(self, "파일 없음", f"파일을 찾을 수 없습니다:\n{norm_p}")
                return

            # 파일 실행 전 매직 헤더 및 클라우드 스트리밍 상태 정밀 진단
            diag = diagnose_file_health(norm_p)
            status = str(diag.get("status", "ok"))
            suggested_ext = str(diag.get("suggested_ext", ""))

            if status != "ok":
                msg_box = QMessageBox(self)
                msg_box.setIcon(QMessageBox.Icon.Warning)
                msg_box.setWindowTitle(str(diag.get("title", "파일 실행 진단 안내")))
                msg_box.setText(str(diag.get("detail", "")))

                btn_fix_ext = None
                if suggested_ext:
                    btn_fix_ext = msg_box.addButton(
                        f"{suggested_ext} 확장자로 로컬 캐시 사본 만들어 바로 열기",
                        QMessageBox.ButtonRole.AcceptRole,
                    )
                btn_viewer = msg_box.addButton(
                    "내장 뷰어로 내용 확인", QMessageBox.ButtonRole.ActionRole
                )
                btn_cache_open = msg_box.addButton(
                    "로컬 캐시(C:)로 복사 후 기본 프로그램 실행", QMessageBox.ButtonRole.ActionRole
                )
                btn_raw_open = msg_box.addButton(
                    "그냥 원본 경로로 열기", QMessageBox.ButtonRole.ActionRole
                )
                msg_box.addButton("취소", QMessageBox.ButtonRole.RejectRole)
                msg_box.exec()

                clicked = msg_box.clickedButton()
                if btn_fix_ext is not None and clicked == btn_fix_ext:
                    try:
                        cached_p = copy_to_local_temp_cache(norm_p, override_ext=suggested_ext)
                        open_path_with_os(cached_p)
                    except Exception as exc:
                        QMessageBox.warning(self, "실행 오류", str(exc))
                elif clicked == btn_viewer:
                    self.open_builtin_viewer(norm_p)
                elif clicked == btn_cache_open:
                    try:
                        open_path_with_os(norm_p, use_local_cache_for_virtual=True)
                        if hasattr(self.main_window, "file_work"):
                            self.main_window.file_work.recent(norm_p)
                    except Exception as exc:
                        QMessageBox.warning(self, "실행 오류", str(exc))
                elif clicked == btn_raw_open:
                    try:
                        open_path_with_os(norm_p, use_local_cache_for_virtual=False)
                        if hasattr(self.main_window, "file_work"):
                            self.main_window.file_work.recent(norm_p)
                    except Exception as exc:
                        QMessageBox.warning(self, "실행 오류", str(exc))
                return

            # 정상 파일: 만약 C:/D:가 아닌 가상/네트워크 드라이브(예: G:\)에 있는 HTML/XLSX/PDF라면
            # 원본 실행을 시도하되, 가상 드라이브 핸들 잠금 방지를 위해 안전하게 실행
            try:
                open_path_with_os(norm_p)
                if hasattr(self.main_window, "file_work"):
                    self.main_window.file_work.recent(norm_p)
            except Exception as exc:
                QMessageBox.warning(self, "실행 오류", f"파일을 열 수 없습니다:\n{norm_p}\n\n오류: {exc}")

        def open_builtin_viewer(self, file_path: str) -> None:
            if hasattr(self.main_window, "file_work"):
                self.main_window.file_work.recent(file_path)
            dlg = BuiltinFileViewerDialog(file_path, self)
            dlg.exec()
            dlg.deleteLater()

        def _on_files_dropped(
            self, src_paths: List[str], target_dir: str, modifiers: Qt.KeyboardModifier
        ) -> None:
            paths_snapshot: List[str] = []
            seen_src: set[str] = set()
            for raw_p in list(src_paths):
                if not raw_p:
                    continue
                norm_p = safe_norm_path(str(raw_p))
                norm_key = os.path.normcase(norm_p)
                if norm_key not in seen_src:
                    seen_src.add(norm_key)
                    paths_snapshot.append(norm_p)
            if not paths_snapshot:
                return

            self.paneActivated.emit()
            if modifiers & Qt.KeyboardModifier.ShiftModifier:
                mode = "move"
            elif modifiers & Qt.KeyboardModifier.ControlModifier:
                mode = "copy"
            else:
                menu = QMenu(self)
                act_copy = menu.addAction(f"여기에 복사 ({len(paths_snapshot)}개 항목)")
                act_move = menu.addAction(f"여기에 이동 ({len(paths_snapshot)}개 항목)")
                menu.addSeparator()
                menu.addAction("취소")
                chosen = menu.exec(self.cursor().pos())
                if chosen == act_copy:
                    mode = "copy"
                elif chosen == act_move:
                    mode = "move"
                else:
                    return

            work = getattr(self.main_window, "file_work", None)
            if work and work.queue_if_needed(paths_snapshot, target_dir, mode):
                return
            count, errors = perform_file_transfer_qt(self, paths_snapshot, target_dir, mode=mode)
            self.main_window.refresh_all_panes()
            action_kr = "이동" if mode == "move" else "복사"
            if errors:
                QMessageBox.warning(self, f"{action_kr} 실패", "\n".join(errors[:10]))
                self.main_window.show_status_message(str(errors[0]).splitlines()[0], 6000)
            elif count == 0 and mode == "move":
                self.main_window.show_status_message("이미 같은 폴더에 있어 이동하지 않았습니다.", 3500)
            else:
                self.main_window.show_status_message(
                    f"{count}개 항목을 '{target_dir}'(으)로 {action_kr}했습니다.", 4000
                )

        def _add_current_to_favorites(self) -> None:
            self.paneActivated.emit()
            if self.current_path:
                self.main_window.add_favorite(self.current_path)

        def _panel_destinations(self):
            win = self.main_window
            visible = [p for p in win.panes if p.isVisible()]
            positions = {
                "quad": ("왼쪽 위", "오른쪽 위", "왼쪽 아래", "오른쪽 아래"),
                "2h": ("왼쪽", "오른쪽"), "2v": ("위", "아래"),
                "3_left": ("왼쪽", "오른쪽 위", "오른쪽 아래"),
                "3_top": ("위", "왼쪽 아래", "오른쪽 아래"),
            }.get(win.current_layout_mode, ())
            destinations = []
            try:
                source = _transfer_identity(Path(self.current_path))
            except OSError:
                return []
            for i, pane in enumerate(visible):
                path = pane.current_path()
                if pane is self.pane or pane.width() == 0 or pane.height() == 0 or not path:
                    continue
                try:
                    if _transfer_identity(Path(path)) == source:
                        continue
                except OSError:
                    continue
                position = positions[i] if len(visible) == len(positions) else f"{pane.pane_index + 1}번 패널"
                ui = getattr(win, "workspace_ui", None)
                alias = ui.pane_alias(pane.pane_index) if ui else ""
                title = f"{position} · {alias}" if alias else position
                destinations.append((title, Path(path).name or path, path))
            labels = [os.path.normcase(name) for _, name, _ in destinations]
            result = []
            for title, name, path in destinations:
                if labels.count(os.path.normcase(name)) > 1:
                    name = path
                result.append((f"{title} · {name}".replace("&", "&&"), path))
            return result

        def _sibling_tab_destinations(self) -> List[Tuple[str, str]]:
            from pyquaddir_work import format_sibling_tab_labels

            tab_widget = getattr(self.pane, "tab_widget", None)
            if tab_widget is None:
                return []
            try:
                source = _transfer_identity(Path(self.current_path))
            except OSError:
                return []
            items: List[Tuple[int, str]] = []
            for i in range(tab_widget.count()):
                w = tab_widget.widget(i)
                if w is self or not isinstance(w, DirectoryTab):
                    continue
                path = getattr(w, "current_path", "")
                if not path or not os.path.isdir(path):
                    continue
                try:
                    if _transfer_identity(Path(path)) == source:
                        continue
                except OSError:
                    continue
                items.append((i + 1, path))
            return format_sibling_tab_labels(items)

        def _add_transfer_actions(self, menu, selected, destinations, sibling_destinations=None):
            if sibling_destinations is None:
                sibling_destinations = self._sibling_tab_destinations()
            has_siblings = bool(sibling_destinations)
            if has_siblings:
                labels = (("다른 탭/패널로 복사", "copy"), ("다른 탭/패널로 이동", "move"))
            else:
                labels = (("다른 패널로 복사", "copy"), ("다른 패널로 이동", "move"))
            for label, mode in labels:
                sub = menu.addMenu(label)
                if hasattr(sub, "setToolTipsVisible"):
                    sub.setToolTipsVisible(True)
                if has_siblings:
                    if hasattr(sub, "addSection"):
                        sub.addSection("같은 패널 다른 탭")
                    for destination_label, path in sibling_destinations:
                        action = menu_action(sub, destination_label, self._transfer_to_pane, selected, path, mode)
                        if hasattr(action, "setToolTip"):
                            action.setToolTip(path)
                    if destinations:
                        sub.addSeparator()
                        if hasattr(sub, "addSection"):
                            sub.addSection("다른 패널")
                for destination_label, path in destinations:
                    action = menu_action(sub, destination_label, self._transfer_to_pane, selected, path, mode)
                    if hasattr(action, "setToolTip"):
                        action.setToolTip(path)

        def _add_archive_actions(self, menu, selected, destinations):
            is_archive = len(selected) == 1 and is_archive_file(selected[0])
            sub = menu.addMenu("압축 풀기 / 압축" if is_archive else "압축")
            if is_archive:
                folder_name = strip_archive_stem(selected[0]).replace("&", "&&")
                menu_action(sub, f"‘{folder_name}’ 폴더에 풀기\tAlt+F6",
                            lambda: self.extract_selected_archive(create_subfolder=True))
                menu_action(sub, "현재 폴더에 풀기", lambda: self.extract_selected_archive(create_subfolder=False))
                if destinations:
                    others = sub.addMenu("다른 패널에 풀기")
                    for label, path in destinations:
                        menu_action(others, label, lambda dest: self.extract_selected_archive(
                            dest_override=dest, create_subfolder=True), path)
                sub.addSeparator()
            menu_action(sub, "ZIP으로 압축", self.quick_compress_selected, "zip")
            menu_action(sub, "이름과 형식 지정…\tAlt+F5", self.compress_selected_interactive)

        def _build_context_menu(self):
            selected = self.selected_file_paths()
            single = selected[0] if len(selected) == 1 else None
            folder = bool(single and os.path.isdir(single))
            archive = bool(single and is_archive_file(single))
            win = self.main_window
            addons = getattr(win, "_addons_controller", None)
            destinations = self._panel_destinations() if selected else []
            sibling_destinations = self._sibling_tab_destinations() if selected else []
            menu = QMenu(self)

            def add_path():
                paths = selected or [self.current_path]
                label = "경로 복사" if selected else "현재 폴더 경로 복사"
                if len(paths) > 1:
                    label += f" ({len(paths)}개)"

                action = menu_action(menu, label, win.copy_paths, paths)
                if hasattr(action, "setIcon"):
                    action.setIcon(create_ui_icon("path", win.dark_mode))

            if not selected:
                add_path()
                menu.addSeparator()
            if single:
                menu_action(menu, "열기\tEnter", self._activate_path, single)
                if folder:
                    menu_action(menu, "새 탭에서 열기", self.openInNewTabRequested.emit, single)
                else:
                    options = menu.addMenu("열기 옵션")
                    menu_action(options, "내장 뷰어로 보기", self.open_builtin_viewer, single)
                    menu_action(options, "로컬 캐시 복사본 열기",
                                lambda: open_path_with_os(single, use_local_cache_for_virtual=True))
                    if Path(single).suffix.lower() in {".gsheet", ".gdoc", ".gslides"}:
                        menu_action(menu, "즐겨찾기에 추가 (Google 시트)", win.add_favorite, single)
                menu.addSeparator()
            if selected:
                copy_action = menu_action(menu, "복사\tCtrl+C", win.set_clipboard_files, selected, "copy")
                add_path()
                cut_action = menu_action(menu, "잘라내기\tCtrl+X", win.set_clipboard_files, selected, "move")
                if hasattr(copy_action, "setIcon"):
                    copy_action.setIcon(create_ui_icon("copy", win.dark_mode))
                    cut_action.setIcon(create_ui_icon("cut", win.dark_mode))
                if destinations or sibling_destinations:
                    self._add_transfer_actions(menu, selected, destinations, sibling_destinations=sibling_destinations)
                menu.addSeparator()
            if len(selected) <= 1:
                populate_new_menu(menu.addMenu("새로 만들기"), lambda: self)
            if not selected and win.clipboard_paths:
                menu_action(menu, f"여기에 붙여넣기 ({len(win.clipboard_paths)}개)\tCtrl+V", self.paste_files_here)
            if archive or len(selected) > 1:
                self._add_archive_actions(menu, selected, destinations)
            if single:
                menu_action(menu, "이름 바꾸기\tF2", self.rename_selected_item)
            elif selected and addons is not None:
                menu_action(menu, "일괄 이름 바꾸기…\tCtrl+M", addons.open_multi_rename)
            if hasattr(win, "file_work"):
                win.file_work.context(menu, selected)
            if hasattr(win, "open_replace"):
                menu_action(menu, "내용 찾기 및 바꾸기…\tCtrl+H", win.open_replace, selected or [self.current_path])
            if selected:
                menu_action(menu, "휴지통으로 이동…\tDelete", self.delete_selected_items)
                menu_action(menu, "영구 삭제…\tShift+Delete", self.delete_selected_items, True)
            else:
                menu_action(menu, "새로 고침\tF5", self.refresh)

            def add_view(parent):
                sub = parent.addMenu("보기")
                if hasattr(self, "metaObject"):
                    from pyquaddir_controls import theme_choices
                    theme_choices(sub, win, create_ui_icon)
                for key, label, _ in VIEW_MODES_META:
                    menu_action(sub, ("• " if key == self.view_mode else "") + label, self.set_view_mode, key)

            if not selected:
                add_view(menu)
            more = menu.addMenu("더 보기")
            if selected:
                if len(selected) > 1:
                    populate_new_menu(more.addMenu("새로 만들기"), lambda: self)
                if win.clipboard_paths:
                    menu_action(more, f"여기에 붙여넣기 ({len(win.clipboard_paths)}개)\tCtrl+V", self.paste_files_here)
                if single and not archive:
                    self._add_archive_actions(more, selected, destinations)
                add_view(more)
            menu_action(more, "탐색기에서 이 폴더 열기", open_path_with_os, self.current_path)
            menu_action(more, "여기서 터미널 열기", self._open_terminal_here)
            if single:
                menu_action(more, "속성" if folder else "속성 및 파일 진단", self._show_properties, single)
            if addons is not None:
                addons.populate_tab_context_menu(more, self, selected)
            return menu

        def _show_context_menu(self, pos: QPoint) -> None:
            self.paneActivated.emit()
            view = self.icon_list if self.stack.currentWidget() is self.icon_list else self.table
            menu = self._build_context_menu()
            try:
                menu.exec(view.viewport().mapToGlobal(pos))
            finally:
                menu.deleteLater()

        def _transfer_to_pane(self, src_paths: List[str], dest_dir: str, mode: str) -> None:
            from pyquaddir_work import validate_sibling_tab_target

            paths_snapshot = list(src_paths)
            if not paths_snapshot:
                return
            action_kr = "이동" if mode == "move" else "복사"
            valid, reason = validate_sibling_tab_target(
                paths_snapshot,
                dest_dir,
                is_active=False,
                is_folder_tab=True,
                mode=mode,
            )
            if not valid:
                QMessageBox.warning(self, f"{action_kr} 불가", reason)
                self.main_window.show_status_message(reason, 5000)
                return
            work = getattr(self.main_window, "file_work", None)
            if work and work.queue_if_needed(paths_snapshot, dest_dir, mode):
                return
            count, errors = perform_file_transfer_qt(self, paths_snapshot, dest_dir, mode=mode)
            self.main_window.refresh_all_panes()
            if errors:
                QMessageBox.warning(self, f"{action_kr} 실패", "\n".join(errors[:10]))
                self.main_window.show_status_message(str(errors[0]).splitlines()[0], 6000)
            elif count == 0 and mode == "move":
                self.main_window.show_status_message("이미 같은 폴더에 있어 이동하지 않았습니다.", 3500)
            else:
                self.main_window.show_status_message(
                    f"{count}개 항목을 '{dest_dir}'(으)로 {action_kr} 완료!", 4000
                )

        def paste_files_here(self) -> None:
            paths_snapshot = list(self.main_window.clipboard_paths)
            if not paths_snapshot:
                return
            mode = self.main_window.clipboard_mode
            work = getattr(self.main_window, "file_work", None)
            if work and work.queue_if_needed(paths_snapshot, self.current_path, mode):
                return
            count, errors = perform_file_transfer_qt(
                self,
                paths_snapshot,
                self.current_path,
                mode=mode,
            )
            if mode == "move" and count > 0:
                if errors:
                    self.main_window.clipboard_paths = [p for p in paths_snapshot if os.path.exists(p)]
                else:
                    self.main_window.clipboard_paths.clear()
            self.main_window.refresh_all_panes()
            if errors:
                QMessageBox.warning(self, "붙여넣기 오류", "\n".join(errors[:10]))
            elif count > 0:
                action_kr = "이동" if mode == "move" else "복사"
                self.main_window.show_status_message(
                    f"{count}개 항목을 '{self.current_path}'(으)로 {action_kr}했습니다.", 4000
                )

        def create_new_folder(self) -> None:
            self._prompt_create_item("새 폴더", folder=True)

        def create_new_text_file(self, default_filename: str = "새 텍스트 문서.txt") -> None:
            self._prompt_create_item(default_filename, folder=False)

        def _prompt_create_item(self, default_name: str, *, folder: bool) -> None:
            directory = Path(self.current_path)
            dialog = QInputDialog(self)
            dialog.setWindowTitle("새 폴더 만들기" if folder else "새 파일 만들기")
            dialog.setLabelText(f"생성 위치: {directory}\n이름:")
            name = suggested_new_name(directory, default_name, folder)
            while True:
                dialog.setTextValue(name)
                editor = dialog.findChild(QLineEdit)
                if editor is not None:
                    stem = name if folder else os.path.splitext(name)[0]
                    QTimer.singleShot(0, lambda n=len(stem): editor.setSelection(0, n))
                if not dialog.exec():
                    break
                name = dialog.textValue()
                target = directory / name
                try:
                    if "/" in name or "\\" in name:
                        raise ValueError("이름에 경로 구분자를 사용할 수 없습니다.")
                    _validate_segment_security(name, name)
                    if folder:
                        target.mkdir()
                    else:
                        with target.open("xb"):
                            pass
                except FileExistsError:
                    name = suggested_new_name(directory, name, folder)
                    dialog.setLabelText(f"같은 이름이 있습니다. 새 이름을 확인하세요.\n생성 위치: {directory}")
                    continue
                except (OSError, ValueError) as error:
                    QMessageBox.warning(self, "생성 실패", str(error))
                    continue
                self.refresh()
                self.select_specific_file(str(target))
                break
            dialog.deleteLater()

        def rename_selected_item(self) -> None:
            paths = self.selected_file_paths()
            if len(paths) != 1:
                return
            src = Path(safe_norm_path(paths[0]))
            new_name, ok = QInputDialog.getText(
                self, "이름 바꾸기", "새 이름을 입력하세요:", text=src.name
            )
            if ok and new_name.strip() and new_name.strip() != src.name:
                from pyquaddir_addons import validate_safe_filename_segment
                if validate_safe_filename_segment(new_name.strip()):
                    QMessageBox.warning(self, "이름 변경", "경로 없이 이름만 입력하세요.")
                    return
                target = src.parent / new_name.strip()
                if target.exists():
                    QMessageBox.warning(self, "이름 중복", "해당 이름의 파일이나 폴더가 이미 존재합니다.")
                    return
                try:
                    src.rename(target)
                    work = getattr(self.main_window, "file_work", None)
                    if work:
                        work.guard(lambda: work.store.rename([(src, target)]))
                    self.main_window.refresh_all_panes()
                except Exception as exc:
                    QMessageBox.warning(self, "이름 변경 실패", f"이름을 변경할 수 없습니다:\n{exc}")

        def delete_selected_items(self, permanent=False) -> None:
            paths = self.selected_file_paths()
            if not paths:
                return
            if not permanent:
                work = getattr(self.main_window, "file_work", None)
                if work:
                    work.trash(paths)
                else:
                    QMessageBox.warning(self, "삭제 중지", "휴지통을 사용할 수 없습니다.")
                return
            sample_names = "\n".join(f"• {Path(p).name}" for p in paths[:6])
            if len(paths) > 6:
                sample_names += f"\n... 외 {len(paths) - 6}개"

            ans = QMessageBox.question(
                self,
                "영구 삭제",
                f"선택한 {len(paths)}개 항목을 휴지통을 거치지 않고 영구 삭제할까요?\n\n{sample_names}",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if ans != QMessageBox.StandardButton.Yes:
                return

            errors: List[str] = []
            for p_str in paths:
                ok_del, err_msg = safe_delete_path(p_str)
                if not ok_del and err_msg:
                    errors.append(err_msg)

            self.main_window.refresh_all_panes()
            if errors:
                msg_box = QMessageBox(self)
                msg_box.setIcon(QMessageBox.Icon.Warning)
                msg_box.setWindowTitle("삭제 중 클라우드/파일 시스템 안내")
                msg_box.setText("\n\n".join(errors[:6]))
                btn_open_exp = msg_box.addButton(
                    "Windows 탐색기에서 이 폴더 열기", QMessageBox.ButtonRole.ActionRole
                )
                msg_box.addButton("확인", QMessageBox.ButtonRole.AcceptRole)
                msg_box.exec()
                if msg_box.clickedButton() == btn_open_exp:
                    open_path_with_os(self.current_path)

        def _open_terminal_here(self) -> None:
            try:
                if platform.system() == "Windows":
                    subprocess.Popen("start cmd", cwd=self.current_path, shell=True)
                elif platform.system() == "Darwin":
                    subprocess.Popen(["open", "-a", "Terminal", self.current_path])
                else:
                    subprocess.Popen(["x-terminal-emulator"], cwd=self.current_path)
            except Exception as exc:
                QMessageBox.warning(self, "터미널 실행 실패", f"터미널을 열 수 없습니다:\n{exc}")

        def _show_properties(self, target_path: str) -> None:
            norm_p = safe_norm_path(target_path)
            p = Path(norm_p)
            try:
                st = p.stat()
                created = datetime.datetime.fromtimestamp(st.st_ctime).strftime("%Y-%m-%d %H:%M:%S")
                modified = datetime.datetime.fromtimestamp(st.st_mtime).strftime("%Y-%m-%d %H:%M:%S")
                size_info = f"{format_size(st.st_size)} ({st.st_size:,} 바이트)" if p.is_file() else "폴더 (Directory)"
            except Exception as exc:
                QMessageBox.information(self, "속성", f"경로: {norm_p}\n상태 조회 오류: {exc}")
                return

            diag_str = ""
            if p.is_file():
                diag = diagnose_file_health(norm_p)
                diag_str = (
                    f"\n[파일 바이너리 헤더 진단]\n"
                    f"• 첫 16바이트(HEX): {diag.get('header_hex', '')}\n"
                    f"• 상태 판정: {diag.get('title', '정상')}\n"
                )
                if diag.get("detail"):
                    diag_str += f"• 상세 설명:\n{diag.get('detail')}\n"

            info_text = (
                f"이름: {p.name}\n"
                f"전체 경로: {norm_p}\n"
                f"유형: {'폴더' if p.is_dir() else (p.suffix or '파일')}\n"
                f"크기: {size_info}\n"
                f"생성 일시: {created}\n"
                f"수정 일시: {modified}"
                f"{diag_str}"
            )
            QMessageBox.information(self, f"'{p.name}' 상세 속성 및 헤더 진단", info_text)

        def quick_compress_selected(self, fmt: str = "zip") -> None:
            paths = self.selected_file_paths()
            if not paths:
                QMessageBox.information(self, "압축 안내", "먼저 압축할 파일이나 폴더를 선택해 주세요.")
                return
            if len(paths) == 1:
                stem = Path(paths[0]).stem if os.path.isfile(paths[0]) else Path(paths[0]).name
            else:
                stem = Path(self.current_path).name or "Archive"
            ext = ".zip" if fmt == "zip" else (".tar.gz" if fmt == "tar.gz" else ".tar")
            out_path = get_unique_target_path(Path(self.current_path), f"{stem}{ext}")
            ok, result_msg, cnt = compress_items_to_archive(paths, str(out_path), archive_format=fmt)
            self.main_window.refresh_all_panes()
            if ok:
                self.select_specific_file(result_msg)
                self.main_window.show_status_message(
                    f"{cnt}개 항목을 '{Path(result_msg).name}'(으)로 압축했습니다.", 4000
                )
            else:
                QMessageBox.warning(self, "압축 오류", result_msg)

        def compress_selected_interactive(self) -> None:
            paths = self.selected_file_paths()
            if not paths:
                QMessageBox.information(self, "압축 안내", "먼저 압축할 파일이나 폴더를 선택해 주세요.")
                return
            if len(paths) == 1:
                stem = Path(paths[0]).stem if os.path.isfile(paths[0]) else Path(paths[0]).name
            else:
                stem = Path(self.current_path).name or "Archive"
            default_name = f"{stem}.zip"
            name_str, ok = QInputDialog.getText(
                self,
                "파일/폴더 압축하기",
                "생성할 압축 파일 이름 (.zip, .tar.gz, .tar 지원):",
                text=default_name,
            )
            if not (ok and name_str.strip()):
                return
            fname = name_str.strip()
            low = fname.lower()
            if low.endswith((".tar.gz", ".tgz")):
                fmt = "tar.gz"
            elif low.endswith(".tar"):
                fmt = "tar"
            else:
                fmt = "zip"
                if not low.endswith(".zip"):
                    fname += ".zip"
            out_path = Path(self.current_path) / fname
            ok_c, result_msg, cnt = compress_items_to_archive(paths, str(out_path), archive_format=fmt)
            self.main_window.refresh_all_panes()
            if ok_c:
                self.select_specific_file(result_msg)
                self.main_window.show_status_message(
                    f"{cnt}개 항목을 '{Path(result_msg).name}'(으)로 압축 완료!", 4000
                )
            else:
                QMessageBox.warning(self, "압축 오류", result_msg)

        def extract_selected_archive(
            self, dest_override: Optional[str] = None, create_subfolder: bool = True
        ) -> None:
            paths = self.selected_file_paths()
            archives = [p for p in paths if is_archive_file(p)]
            if not archives:
                QMessageBox.information(
                    self,
                    "압축 풀기 안내",
                    "먼저 압축을 풀 아카이브 파일(.zip, .tar.gz, .tar, .7z 등)을 선택해 주세요.",
                )
                return
            dest_base = dest_override or self.current_path
            total_extracted = 0
            last_target_dir = ""
            errors: List[str] = []
            for arc in archives:
                ok_e, msg_or_dir, cnt = extract_archive_smart(
                    arc, dest_base, create_subfolder=create_subfolder
                )
                if ok_e:
                    total_extracted += cnt
                    last_target_dir = msg_or_dir
                else:
                    errors.append(f"{Path(arc).name}: {msg_or_dir}")
            self.main_window.refresh_all_panes()
            if last_target_dir and os.path.exists(last_target_dir) and dest_override is None:
                self.select_specific_file(last_target_dir)
            if errors:
                QMessageBox.warning(self, "압축 해제 오류", "\n".join(errors[:8]))
            else:
                self.main_window.show_status_message(
                    f"압축 해제 완료 ({total_extracted}개 파일 -> '{last_target_dir}')", 4000
                )

        def resizeEvent(self, event) -> None:
            super().resizeEvent(event)
            if hasattr(self, "filter_edit"):
                self.apply_responsive_mode(self.main_window.viewport_tier)

        def apply_responsive_mode(self, viewport_tier: str) -> None:
            width = self.width()
            if width < 285:
                density = "compact"
            elif width < 350 or viewport_tier == "mobile_portrait":
                density = "mobile_portrait"
            elif width < 435 or viewport_tier == "mobile_landscape":
                density = "mobile_landscape"
            else:
                density = "desktop"
            if (density, viewport_tier) == getattr(self, "_nav_density", None):
                return
            self._nav_density = (density, viewport_tier)
            address, filter_width, button = {
                "compact": (42, 74, 22),
                "mobile_portrait": (82, 76, 24),
                "mobile_landscape": (102, 82, 25),
                "desktop": (140, 115, 28),
            }[density]
            self.address_edit.setMinimumWidth(address)
            self.address_edit.setClearButtonEnabled(density != "compact")
            self.filter_edit.setFixedWidth(filter_width)
            self.filter_edit.setPlaceholderText("이름 필터" if density == "desktop" else "필터")
            if hasattr(self, "nav_menu"):
                self.nav_menu.setVisible(density == "compact")
            for w in (self.btn_back, self.btn_forward, self.btn_up, self.btn_refresh, self.btn_star):
                w.setFixedSize(button, button)
                show = density != "compact" and (w is not self.btn_forward or density != "mobile_portrait")
                w.setVisible(show)
            self.table.apply_responsive_columns(viewport_tier)

    # -----------------------------------------------------------------------
    # 3. 우측 미리 보기 창 (HTML + Excel .xlsx 시트 프리뷰 + 헤더 진단 지원)
    # -----------------------------------------------------------------------
    class InspectorPane(QFrame):
        _xrayHtmlReady = pyqtSignal(int, str, str)

        def __init__(self, main_window: "QDirMainWindow", parent: Optional[QWidget] = None):
            super().__init__(parent)
            self.main_window = main_window
            self.setObjectName("InspectorPane")
            self.mode: str = "preview"
            self.current_target_path: str = ""
            self._inspect_seq: int = 0
            self._diff_mode_checked: bool = True
            self.xray_provider: Optional[object] = None
            self.diff_provider: Optional[object] = None
            self._fallback_coordinator: Optional[object] = None
            self.setFixedWidth(320)
            self._xrayHtmlReady.connect(self._apply_async_xray_html)
            self._build_ui()

        def _build_ui(self) -> None:
            layout = QVBoxLayout(self)
            layout.setContentsMargins(8, 8, 8, 8)
            layout.setSpacing(6)

            hdr = QHBoxLayout()
            self.title_lbl = QLabel("미리 보기 창")
            self.title_lbl.setObjectName("InspectorTitleLabel")
            hdr.addWidget(self.title_lbl, stretch=1)

            self.btn_diff_mode = QToolButton()
            self.btn_diff_mode.setObjectName("InspectorDiffModeBtn")
            self.btn_diff_mode.setText("변경점 우선")
            self.btn_diff_mode.setToolTip("변경점이 있는 파일 선택 시 인라인 Unified Diff를 우선 표시합니다")
            self.btn_diff_mode.setCheckable(True)
            self.btn_diff_mode.setChecked(True)
            self.btn_diff_mode.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            self.btn_diff_mode.clicked.connect(self._on_diff_mode_toggled)
            hdr.addWidget(self.btn_diff_mode)

            self.btn_close = QToolButton()
            self.btn_close.setObjectName("InspectorCloseBtn")
            self.btn_close.setText("X")
            self.btn_close.setToolTip("창 닫기")
            self.btn_close.clicked.connect(self.main_window.close_inspector_pane)
            hdr.addWidget(self.btn_close)
            layout.addLayout(hdr)

            self.img_label = QLabel()
            self.img_label.setObjectName("InspectorPreviewLabel")
            self.img_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            self.img_label.setMinimumHeight(180)
            self.img_label.setWordWrap(True)
            layout.addWidget(self.img_label)

            self.name_heading = QPlainTextEdit()
            self.name_heading.setReadOnly(True)
            self.name_heading.setWordWrapMode(QTextOption.WrapMode.WrapAnywhere)
            self.name_heading.setMaximumHeight(52)
            self.name_heading.setMinimumWidth(0)
            self.name_heading.setStyleSheet("font-weight: 700; font-size: 13px;")
            layout.insertWidget(1, self.name_heading)
            self.btn_copy_path = QToolButton()
            self.btn_copy_path.setText("경로 복사")
            self.btn_copy_path.clicked.connect(lambda: self.main_window.copy_paths([self.current_target_path]))
            tools_row = QHBoxLayout()
            view_tools = QHBoxLayout()
            tools_row.addWidget(self.btn_copy_path)
            self.doc_editor = None
            if hasattr(self, "metaObject"):
                from pyquaddir_document_edit import DocumentEditPane
                self.doc_editor = DocumentEditPane(self, lambda: self.inspect_path(self.doc_editor.target_path))
                self.doc_editor.saved.connect(lambda path: self.main_window.show_status_message(f"저장됨 · {path}"))
                self.doc_editor.saved.connect(
                    lambda path: self.main_window.autorefresh.notify_file_mutated(
                        path, getattr(self.doc_editor, "target_path", "") or self.current_target_path
                    )
                    if getattr(self.main_window, "autorefresh", None) is not None
                    else None
                )
                self.replace_button = QToolButton(self)
                self.replace_button.setText("찾기·바꾸기")
                self.replace_button.setToolTip("문서에서 찾기(Ctrl+F) 및 바꾸기(Ctrl+H)")
                self.replace_button.clicked.connect(lambda: self.find_document())
                self.replace_button.hide()
                tools_row.addWidget(self.replace_button)
                tools_row.addWidget(self.doc_editor.edit_button)
                self.btn_hwp_copy = QToolButton(self)
                self.btn_hwp_copy.setText("문구 수정")
                self.btn_hwp_copy.setToolTip("선택한 문구를 바꾼 새 HWP 사본을 저장합니다")
                self.btn_hwp_copy.clicked.connect(self._edit_hwp_copy)
                self.btn_hwp_copy.hide()
                tools_row.addWidget(self.btn_hwp_copy)
                self.wide_button = QToolButton(self)
                self.wide_button.setText("넓게 보기")
                self.wide_button.setCheckable(True)
                self.wide_button.setToolTip("미리 보기와 편집 공간의 폭을 바꿉니다")
                self.wide_button.toggled.connect(self.main_window._fit_inspector_surface)
                view_tools.addWidget(self.wide_button)
                self.pin = QToolButton(self)
                self.pin.setText("고정")
                self.pin.setCheckable(True)
                self.pin.setToolTip("선택한 파일이 바뀌어도 현재 미리보기를 유지합니다")
                view_tools.addWidget(self.pin)
                self.doc_editor.saved.connect(lambda path: self.main_window.file_work.recent(path)
                                              if hasattr(self.main_window, "file_work") else None)
                self.btn_native_edit = QToolButton(self)
                self.btn_native_edit.setText("연결 앱에서 편집")
                self.btn_native_edit.setToolTip("이 파일 형식에 연결된 앱에서 문서를 엽니다")
                self.btn_native_edit.clicked.connect(self._open_native_document)
                self.btn_native_edit.hide()
                view_tools.addWidget(self.btn_native_edit)
            layout.addLayout(tools_row)
            layout.addLayout(view_tools)
            self.find_panel = None
            self.external_change_banner = None
            if hasattr(self, "metaObject"):
                from pyquaddir_viewer_find import ViewerFindPanel
                self.find_panel = ViewerFindPanel(self)
                layout.addWidget(self.find_panel)
                from pyquaddir_autorefresh import ExternalChangeBanner
                self.external_change_banner = ExternalChangeBanner(
                    dark_mode=getattr(self.main_window, "dark_mode", True),
                    parent=self,
                )
                layout.addWidget(self.external_change_banner)

            self.html_browser = QTextBrowser()
            self.html_browser.setObjectName("InspectorHtmlBrowser")
            self.html_browser.setOpenExternalLinks(True)
            self.html_browser.hide()
            layout.addWidget(self.html_browser, stretch=1)

            self.excel_table = QTableWidget()
            self.excel_table.setObjectName("InspectorExcelTable")
            self.excel_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
            self.excel_table.setAlternatingRowColors(True)
            self.excel_table.hide()
            layout.addWidget(self.excel_table, stretch=1)

            self.text_preview = QPlainTextEdit()
            self.text_preview.setObjectName("InspectorTextPreview")
            self.text_preview.setReadOnly(True)
            self.text_preview.hide()
            layout.addWidget(self.text_preview, stretch=1)
            if hasattr(self.main_window, "jobs"):
                self.more = QPushButton("더 보기")
                self.more.hide()
                layout.addWidget(self.more)
                from pyquaddir_preview import inspect
                self.more.clicked.connect(lambda: inspect(self, self.current_target_path, globals(),
                                                          self.preview_limit + 65536))

            self.meta_label = QTextBrowser()
            self.meta_label.setPlainText("파일이나 폴더를 선택하면 여기에 정보가 표시됩니다.")
            self.meta_label.setObjectName("InspectorMetaLabel")
            self.meta_label.setWordWrapMode(QTextOption.WrapMode.WrapAnywhere)
            self.meta_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            self.meta_label.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
            self.meta_label.setMinimumWidth(0)
            self.meta_label.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
            layout.addWidget(self.meta_label, stretch=1)
            if self.doc_editor is not None:
                self.rich = None
                self.split_view = QSplitter(Qt.Orientation.Horizontal)
                self.split_view.setChildrenCollapsible(False)
                self.split_view.addWidget(self.doc_editor)
                self.doc_editor.editor.textChanged.connect(self.preview_draft)
                self.split_view.hide()
                layout.addWidget(self.split_view, stretch=4)
            self.apply_theme(getattr(self.main_window, "dark_mode", True))

        def apply_theme(self, dark_mode: bool) -> None:
            if dark_mode:
                self.setStyleSheet(
                    "QFrame#InspectorPane { background-color: #1E293B; color: #F8FAFC; border: 1px solid #334155; border-radius: 8px; } "
                    "QLabel#InspectorTitleLabel { color: #38BDF8; font-weight: 700; font-size: 13px; background: transparent; } "
                    "QLabel#InspectorPreviewLabel { color: #E2E8F0; background-color: #0F172A; border: 1px solid #334155; border-radius: 6px; padding: 6px; } "
                    "QTextBrowser#InspectorMetaLabel { color: #F8FAFC; background-color: #0F172A; border: 1px solid #334155; border-radius: 6px; padding: 8px; font-size: 12px; } "
                    "QToolButton#InspectorDiffModeBtn { color: #CBD5E1; background-color: #0F172A; border: 1px solid #475569; border-radius: 5px; padding: 2px 6px; font-size: 11px; font-weight: 600; } "
                    "QToolButton#InspectorDiffModeBtn:checked { color: #FFFFFF; background-color: #1D4ED8; border-color: #60A5FA; font-weight: 700; } "
                    "QToolButton#InspectorCloseBtn { color: #F8FAFC; background-color: #334155; border: 1px solid #475569; border-radius: 5px; padding: 2px 7px; font-weight: bold; } "
                    "QToolButton#InspectorCloseBtn:hover { background-color: #EF4444; color: #FFFFFF; border-color: #F87171; }"
                )
            else:
                self.setStyleSheet(
                    "QFrame#InspectorPane { background-color: #FFFFFF; color: #0F172A; border: 1px solid #CBD5E1; border-radius: 8px; } "
                    "QLabel#InspectorTitleLabel { color: #1E3A8A; font-weight: 700; font-size: 13px; background: transparent; } "
                    "QLabel#InspectorPreviewLabel { color: #1E293B; background-color: #F8FAFC; border: 1px solid #CBD5E1; border-radius: 6px; padding: 6px; } "
                    "QTextBrowser#InspectorMetaLabel { color: #0F172A; background-color: #F8FAFC; border: 1px solid #CBD5E1; border-radius: 6px; padding: 8px; font-size: 12px; } "
                    "QToolButton#InspectorDiffModeBtn { color: #334155; background-color: #F1F5F9; border: 1px solid #CBD5E1; border-radius: 5px; padding: 2px 6px; font-size: 11px; font-weight: 600; } "
                    "QToolButton#InspectorDiffModeBtn:checked { color: #FFFFFF; background-color: #1D4ED8; border-color: #1E40AF; font-weight: 700; } "
                    "QToolButton#InspectorCloseBtn { color: #0F172A; background-color: #E2E8F0; border: 1px solid #CBD5E1; border-radius: 5px; padding: 2px 7px; font-weight: bold; } "
                    "QToolButton#InspectorCloseBtn:hover { background-color: #EF4444; color: #FFFFFF; border-color: #DC2626; }"
                )
            if getattr(self, "find_panel", None) is not None:
                self.find_panel.apply_theme(dark_mode)
            if getattr(self, "external_change_banner", None) is not None:
                self.external_change_banner.set_theme_mode(dark_mode)
            if (
                getattr(self, "doc_editor", None) is not None
                and hasattr(self.doc_editor, "apply_theme")
                and (self.doc_editor.document is not None or self.doc_editor.isVisible())
            ):
                self.doc_editor.apply_theme(dark_mode)
            if self.isVisible() and self.mode == "preview" and self.current_target_path:
                self.inspect_path(self.current_target_path)

        def is_diff_mode_enabled(self) -> bool:
            if hasattr(self.btn_diff_mode, "isChecked"):
                return bool(self.btn_diff_mode.isChecked())
            return bool(self._diff_mode_checked)

        def _on_diff_mode_toggled(self, checked: Optional[bool] = None) -> None:
            if isinstance(checked, bool):
                self._diff_mode_checked = checked
            elif hasattr(self.btn_diff_mode, "isChecked"):
                self._diff_mode_checked = bool(self.btn_diff_mode.isChecked())
            else:
                self._diff_mode_checked = not self._diff_mode_checked
                self.btn_diff_mode.setChecked(self._diff_mode_checked)
            if self.current_target_path:
                self.inspect_path(self.current_target_path)

        def _set_html_browser_content(self, html_str: str) -> None:
            if hasattr(self.html_browser, "setHtml"):
                self.html_browser.setHtml(html_str)
            else:
                self.html_browser.setPlainText(html_str)

        def _apply_async_xray_html(self, seq: int, target_norm: str, html_str: str) -> None:
            try:
                if seq != self._inspect_seq or self.mode != "preview":
                    return
                if not self.current_target_path or safe_norm_path(self.current_target_path) != safe_norm_path(target_norm):
                    return
                self.img_label.hide()
                self.excel_table.hide()
                self.text_preview.hide()
                self._set_html_browser_content(html_str)
                self.html_browser.show()
            except RuntimeError:
                return

        def _start_directory_xray_preview(self, norm_p: str, req_seq: int, dark_mode: bool) -> bool:
            bg_col = "#0F172A" if dark_mode else "#F8FAFC"
            fg_col = "#E2E8F0" if dark_mode else "#1E293B"
            loading_html = (
                f"<div style='background:{bg_col};color:{fg_col};padding:12px;font-family:sans-serif;font-size:12px;'>"
                "<b>폴더 분석 스캔 중...</b><br/>하위 구성 및 변경 상태를 분석하고 있습니다.</div>"
            )
            if callable(self.xray_provider):
                self.img_label.hide()
                self._set_html_browser_content(loading_html)
                self.html_browser.show()
                started = bool(self.xray_provider(norm_p, req_seq, dark_mode, self._xrayHtmlReady.emit))
                if started:
                    return True
                self.html_browser.hide()

            try:
                import pyquaddir_xray_diff as _xd
            except ImportError:
                return False

            self.img_label.hide()
            self._set_html_browser_content(loading_html)
            self.html_browser.show()

            if self._fallback_coordinator is None and hasattr(_xd, "AsyncScanCoordinator"):
                self._fallback_coordinator = _xd.AsyncScanCoordinator(max_workers=1)

            snap_dir = get_snapshot_storage_dir()
            store = _xd.SnapshotStore(str(snap_dir)) if (hasattr(_xd, "SnapshotStore") and snap_dir.exists()) else None
            coord = self._fallback_coordinator

            if coord is not None and hasattr(coord, "submit_latest"):
                holder: List[int] = [0]
                fb_tok_ready = threading.Event()

                def _worker() -> None:
                    fb_tok_ready.wait(timeout=1.0)
                    try:
                        radar = _xd.scan_directory_change_radar(norm_p, snapshot_store=store)
                        xray = _xd.build_directory_xray(norm_p, radar=radar)
                        rendered = _xd.render_directory_xray_html(xray, dark_mode=dark_mode)
                        tok = holder[0]
                        if not hasattr(coord, "is_current") or coord.is_current("inspector_xray", tok):
                            self._xrayHtmlReady.emit(req_seq, norm_p, rendered)
                    except BaseException:
                        pass

                try:
                    tok, _fut = coord.submit_latest("inspector_xray", _worker)
                    holder[0] = tok
                finally:
                    fb_tok_ready.set()
            else:
                try:
                    radar = _xd.scan_directory_change_radar(norm_p, snapshot_store=store)
                    xray = _xd.build_directory_xray(norm_p, radar=radar)
                    rendered = _xd.render_directory_xray_html(xray, dark_mode=dark_mode)
                    self._xrayHtmlReady.emit(req_seq, norm_p, rendered)
                except Exception:
                    return False
            return True

        def _try_render_file_diff_html(self, norm_p: str, dark_mode: bool) -> Optional[str]:
            if callable(self.diff_provider):
                try:
                    provided = self.diff_provider(norm_p, dark_mode)
                    if provided:
                        return str(provided)
                    return None
                except Exception:
                    pass
            try:
                import pyquaddir_xray_diff as _xd
            except ImportError:
                return None
            try:
                snap_dir = get_snapshot_storage_dir()
                store = _xd.SnapshotStore(str(snap_dir)) if (hasattr(_xd, "SnapshotStore") and snap_dir.exists()) else None
                bundle = _xd.compute_file_diff_bundle(norm_p, snapshot_store=store)
                if not bundle or not bundle.get("has_changes", True):
                    return None
                rendered = _xd.render_unified_diff_html(bundle, dark_mode=dark_mode, max_lines=600)
                return str(rendered) if rendered else None
            except Exception:
                return None

        def cleanup(self) -> None:
            if getattr(self.main_window, "autorefresh", None) is not None:
                self.main_window.autorefresh.unregister_inspector(self)
            coord = self._fallback_coordinator
            self._fallback_coordinator = None
            if coord is not None and hasattr(coord, "shutdown"):
                try:
                    coord.shutdown()
                except Exception:
                    pass

        def open_replace_dialog(self, replace=True, initial=""):
            from pyquaddir_replace_ui import ReplaceDialog
            edit = self.doc_editor
            path = edit.document.path if edit.document else self.current_target_path
            if not path:
                return
            dialog = ReplaceDialog(self, self.main_window, [path], editor=edit, replace=replace,
                                   initial=initial if "\u2029" not in initial else "", from_view=True)
            dialog.exec()
            if dialog.changed:
                self.main_window.refresh_all_panes()
                self.inspect_path(str(path))
            dialog.deleteLater()

        def find_document(self, replace=True):
            edit = self.doc_editor
            path = edit.document.path if edit.document else self.current_target_path
            if not path:
                return
            if Path(path).suffix.lower() == ".pdf" and replace:
                if getattr(self, "find_panel", None) is not None:
                    self.find_panel.open_panel(replace=False)
                QMessageBox.information(self, "PDF", "PDF에서는 본문 찾기만 지원합니다.")
                return
            if self.replace_button.isHidden() and getattr(self, "find_panel", None) is None:
                return
            initial = ""
            for field in (edit.editor, self.text_preview, getattr(self.rich, "text", None)):
                if field and field.isVisible() and field.textCursor().hasSelection():
                    initial = field.textCursor().selectedText()
                    break
            if getattr(self, "find_panel", None) is not None:
                self.find_panel.open_panel(replace=replace, initial=initial)
                return
            self.open_replace_dialog(replace=replace, initial=initial)

        def _edit_hwp_copy(self):
            from pyquaddir_hwp_preview import show_legacy_editor
            original = self.current_target_path
            selected = self.text_preview.textCursor().selectedText() if self.text_preview.isVisible() else ""
            saved = show_legacy_editor(self, original, selected)
            if saved:
                window = self.main_window
                window.refresh_all_panes()
                tab = window.active_pane().current_tab()
                if tab and os.path.normcase(safe_norm_path(str(saved.parent))) == os.path.normcase(tab.current_path):
                    tab.select_specific_file(str(saved))
                window.statusBar().showMessage(f"HWP 수정 사본 저장 · {saved}", 10000)

        def _open_native_document(self):
            try:
                open_path_with_os(self.current_target_path)
            except OSError as exc:
                QMessageBox.warning(self, "문서 열기", str(exc))

        def set_mode(self, mode: str) -> None:
            self.mode = mode
            self.title_lbl.setText("미리 보기 창" if mode == "preview" else "세부 정보 창")
            if hasattr(self, "btn_diff_mode"):
                self.btn_diff_mode.setVisible(mode == "preview")
            self.inspect_path(self.current_target_path)

        def clear_document(self):
            if getattr(self, "rich", None) is not None:
                if hasattr(self.main_window, "file_work"):
                    self.main_window.file_work.remember_page(self)
                self.rich.stop()
                self.rich.hide()
                self.rich.deleteLater()
                self.rich = None
            hwp_split = getattr(self, "_hwp_split", None)
            if hwp_split is not None:
                hwp_split.hide()
                hwp_split.deleteLater()
                self._hwp_split = None
            if hasattr(self, "split_view"):
                self.split_view.hide()

        def preview_draft(self):
            if self.rich and self.rich.kind == "source" and self.doc_editor.document:
                self.rich.display(self.doc_editor.editor.toPlainText(), draft=True)

        def resizeEvent(self, event):
            super().resizeEvent(event)
            if hasattr(self, "split_view"):
                self.split_view.setOrientation(Qt.Orientation.Horizontal if self.width() >= 720
                                               else Qt.Orientation.Vertical)

        def inspect_path(self, path_str: str) -> None:
            if getattr(self, "doc_editor", None) is not None:
                if self.doc_editor.set_target(path_str, self.mode == "preview"):
                    return
                if self.current_target_path != path_str:
                    self.css_companion = None
                    work = getattr(self.main_window, "file_work", None)
                    self.last_page = work.data["pages"].get(os.path.normcase(os.path.abspath(path_str)), 1) if work and path_str else 1
                elif self.rich:
                    self.last_page = self.rich.page.value()
                self.clear_document()
                extension = Path(path_str or "").suffix.lower()
                from pyquaddir_replace import SUPPORTED
                self.replace_button.setVisible(self.mode == "preview" and bool(path_str)
                                               and (extension or Path(path_str).name.lower()) in SUPPORTED)
                self.btn_hwp_copy.setVisible(self.mode == "preview" and extension == ".hwp" and os.name == "nt")
                self.btn_native_edit.setVisible(self.mode == "preview" and (getattr(self, "standalone", False) or extension in {".hwp", ".hwpx", ".docx", ".pptx", ".xlsx", ".xlsm", ".pdf"}))
            self._inspect_seq += 1
            req_seq = self._inspect_seq
            if hasattr(self, "btn_diff_mode"):
                self.btn_diff_mode.setVisible(self.mode == "preview" and not getattr(self, "standalone", False))
            if hasattr(self.meta_label, "setMaximumHeight"):
                self.meta_label.setMaximumHeight(16777215 if self.mode == "details" else 44)
            self.current_target_path = path_str
            if getattr(self.main_window, "autorefresh", None) is not None:
                self.main_window.autorefresh.record_inspector_target(self, path_str)
            self.name_heading.setPlainText(Path(path_str).name if path_str else "")
            self.name_heading.setToolTip(path_str)
            self.btn_copy_path.setEnabled(bool(path_str))
            self.html_browser.hide()
            self.excel_table.hide()
            self.text_preview.hide()

            if hasattr(self.main_window, "jobs"):
                from pyquaddir_preview import inspect
                inspect(self, path_str, globals())
                return
            if not path_str or not os.path.exists(path_str):
                self.img_label.show()
                self.img_label.setPixmap(QPixmap())
                self.img_label.setText("항목을 선택해 미리 보거나\n세부 정보를 확인하세요.")
                self.meta_label.setPlainText("")
                return

            norm_p = safe_norm_path(path_str)
            p = Path(norm_p)
            is_dir = p.is_dir()
            ext = "" if is_dir else p.suffix.lower()

            try:
                st = p.stat()
                size_b = 0 if is_dir else st.st_size
                ctime_str = datetime.datetime.fromtimestamp(st.st_ctime).strftime("%Y-%m-%d %H:%M:%S")
                mtime_str = datetime.datetime.fromtimestamp(st.st_mtime).strftime("%Y-%m-%d %H:%M:%S")
                atime_str = datetime.datetime.fromtimestamp(st.st_atime).strftime("%Y-%m-%d %H:%M:%S")
            except Exception:
                size_b = 0
                ctime_str = mtime_str = atime_str = "-"

            dark_mode = bool(getattr(self.main_window, "dark_mode", True))
            if self.mode == "preview":
                if is_dir:
                    if self._start_directory_xray_preview(norm_p, req_seq, dark_mode):
                        self.meta_label.setPlainText(f"{p.name}  (폴더 분석)")
                        self.meta_label.show()
                        return
                elif self.is_diff_mode_enabled():
                    diff_html = self._try_render_file_diff_html(norm_p, dark_mode)
                    if diff_html:
                        self.img_label.hide()
                        self._set_html_browser_content(diff_html)
                        self.html_browser.show()
                        self.meta_label.setPlainText(f"{p.name}  ({format_size(size_b)})")
                        self.meta_label.show()
                        return

            img_dims = ""
            if not is_dir and ext in IMAGE_EXTENSIONS:
                self.img_label.show()
                reader = QImageReader(norm_p)
                reader.setAutoTransform(True)
                orig_sz = reader.size()
                if orig_sz.isValid():
                    img_dims = f"{orig_sz.width()} × {orig_sz.height()} px"
                img = reader.read()
                if not img.isNull():
                    pix = QPixmap.fromImage(img).scaled(
                        QSize(300, 260),
                        Qt.AspectRatioMode.KeepAspectRatio,
                        Qt.TransformationMode.SmoothTransformation,
                    )
                    self.img_label.setPixmap(pix)
                else:
                    self.img_label.setPixmap(QPixmap())
                    self.img_label.setText("이미지를 불러올 수 없습니다.")

            elif self.mode == "preview" and not is_dir and ext == ".hwp":
                self.img_label.hide()
                self.text_preview.show()
                from pyquaddir_hwp_preview import legacy_preview
                self.text_preview.setPlainText(legacy_preview(norm_p))

            elif self.mode == "preview" and not is_dir and ext in (".hwpx", ".docx"):
                self.img_label.hide()
                self.text_preview.show()
                try:
                    from pyquaddir_document_edit import read_document_preview
                    self.text_preview.setPlainText(read_document_preview(norm_p) or "(빈 문서)")
                except Exception as exc:
                    self.text_preview.setPlainText(f"문서 미리 보기를 열 수 없습니다. {exc}")

            elif self.mode == "preview" and not is_dir and ext in EXCEL_EXTENSIONS:
                diag = diagnose_file_health(norm_p)
                if diag["status"] == "ok":
                    sheets, _ = parse_xlsx_preview_sheets(norm_p, max_rows=80)
                    if sheets and sheets[0][1]:
                        self.img_label.hide()
                        self.excel_table.show()
                        rows_data = sheets[0][1]
                        r_cnt = len(rows_data)
                        c_cnt = max((len(r) for r in rows_data), default=0)
                        self.excel_table.setRowCount(r_cnt)
                        self.excel_table.setColumnCount(c_cnt)
                        for r_i, row_vals in enumerate(rows_data):
                            for c_i, cell_val in enumerate(row_vals):
                                self.excel_table.setItem(r_i, c_i, QTableWidgetItem(str(cell_val)))
                    else:
                        self.img_label.hide()
                        self.text_preview.show()
                        self.text_preview.setPlainText("표시할 엑셀 시트 데이터가 없습니다.")
                else:
                    self.img_label.hide()
                    self.text_preview.show()
                    self.text_preview.setPlainText(f"{diag['title']}\n\n{diag['detail']}")

            elif self.mode == "preview" and not is_dir and ext in HTML_EXTENSIONS:
                self.img_label.hide()
                self.html_browser.show()
                try:
                    content, _ = read_text_file_smart(norm_p, max_bytes=131072)
                    self.html_browser.setSearchPaths([str(p.parent)])
                    if content.strip():
                        self.html_browser.setHtml(content)
                    else:
                        diag = diagnose_file_health(norm_p)
                        self.html_browser.setPlainText(f"{diag['title']}\n\n{diag['detail']}")
                except Exception as exc:
                    self.html_browser.setPlainText(f"HTML 미리 보기 실패: {exc}")

            elif self.mode == "preview" and not is_dir and ext in TEXT_PREVIEW_EXTENSIONS:
                self.img_label.hide()
                self.text_preview.show()
                try:
                    content, _ = read_text_file_smart(norm_p, max_bytes=65536)
                    if content:
                        self.text_preview.setPlainText(content)
                    else:
                        diag = diagnose_file_health(norm_p)
                        self.text_preview.setPlainText(f"{diag['title']}\n\n{diag['detail']}")
                except Exception as exc:
                    self.text_preview.setPlainText(f"텍스트 미리 보기 실패: {exc}")
            else:
                self.img_label.show()
                ic = QFileIconProvider().icon(QFileInfo(norm_p))
                self.img_label.setPixmap(ic.pixmap(QSize(72, 72)))

            if self.mode == "details":
                self.img_label.hide()
                lines = [
                    f"이름: {p.name}",
                    f"유형: {'폴더' if is_dir else (ext.upper()[1:] + ' 파일' if ext else '파일')}",
                    f"위치: {p.parent}",
                ]
                if not is_dir:
                    lines.append(f"크기: {format_size(size_b)} ({size_b:,} 바이트)")
                    diag = diagnose_file_health(norm_p)
                    lines.append(f"헤더 진단: {diag.get('title', '정상')} ({diag.get('header_hex', '')})")
                if img_dims:
                    lines.append(f"해상도: {img_dims}")
                lines.extend([
                    f"수정한 날짜: {mtime_str}",
                    f"만든 날짜: {ctime_str}",
                    f"액세스한 날짜: {atime_str}",
                ])
                self.meta_label.setPlainText("\n".join(lines))
                self.meta_label.show()
            else:
                short_info = f"{p.name}"
                if img_dims:
                    short_info += f"  ({img_dims}, {format_size(size_b)})"
                elif not is_dir:
                    short_info += f"  ({format_size(size_b)})"
                self.meta_label.setPlainText(short_info)
                self.meta_label.show()

    # -----------------------------------------------------------------------
    # 4. 개별 탐색 패널 (1~4번 창) 및 형제 탭 드롭 수신 탭 바
    # -----------------------------------------------------------------------
    class ExplorerDropTabBar(QTabBar):
        """같은 패널 내 다른 형제 탭 헤더로 파일 드래그 앤 드롭 이동/복사를 수신하는 탭 바."""

        def __init__(self, pane: "ExplorerPane", parent: Optional[QWidget] = None):
            super().__init__(parent)
            self._pane = pane
            self.setAcceptDrops(True)
            # setChangeCurrentOnDrag(True)는 무효 탭 강제 전환 및 활성 탭 유지 방해를 유발하므로 절대 켜지 않음
            self._drop_index: int = -1
            self._drop_valid: bool = False
            self._drop_mode: str = "move"
            self._drop_reason: str = ""
            self._badge_label: Optional[QLabel] = None
            self._edge_scroll_dir: int = 0
            self._edge_scroll_timer = QTimer(self)
            self._edge_scroll_timer.setInterval(140)
            self._edge_scroll_timer.timeout.connect(self._perform_edge_scroll)

        @staticmethod
        def _extract_local_paths(mime_data) -> List[str]:
            if mime_data is None or not mime_data.hasUrls():
                return []
            paths: List[str] = []
            seen: set[str] = set()
            for url in mime_data.urls():
                if not url.isLocalFile():
                    continue
                local_p = url.toLocalFile()
                if not local_p:
                    continue
                norm_p = safe_norm_path(local_p)
                key = os.path.normcase(norm_p)
                if key not in seen:
                    seen.add(key)
                    paths.append(norm_p)
            return paths

        def _scroll_buttons_sorted(self) -> List[QToolButton]:
            buttons = [b for b in self.findChildren(QToolButton) if b.isVisible()]
            buttons.sort(key=lambda b: b.geometry().center().x())
            return buttons

        def _detect_edge_scroll(self, pos: QPoint) -> int:
            buttons = self._scroll_buttons_sorted()
            if not buttons:
                return 0
            left_btn = buttons[0] if len(buttons) >= 1 else None
            right_btn = buttons[-1] if len(buttons) >= 2 else left_btn
            for btn in buttons:
                if btn.geometry().contains(pos):
                    if btn is left_btn and len(buttons) >= 2:
                        return -1
                    return 1 if btn.geometry().center().x() >= self.width() // 2 else -1
            if pos.x() <= 28 and left_btn is not None and left_btn.isEnabled() and len(buttons) >= 2:
                return -1
            if pos.x() >= max(0, self.width() - 28) and right_btn is not None and right_btn.isEnabled():
                return 1
            return 0

        def _perform_edge_scroll(self) -> None:
            if self._edge_scroll_dir == 0:
                self._edge_scroll_timer.stop()
                return
            buttons = self._scroll_buttons_sorted()
            if not buttons:
                self._edge_scroll_timer.stop()
                return
            target_btn = buttons[0] if self._edge_scroll_dir < 0 else buttons[-1]
            if target_btn.isEnabled():
                target_btn.click()

        def _ensure_badge(self) -> QLabel:
            if self._badge_label is None:
                lbl = QLabel(self)
                lbl.setWindowFlags(
                    Qt.WindowType.ToolTip
                    | Qt.WindowType.FramelessWindowHint
                    | Qt.WindowType.WindowDoesNotAcceptFocus
                )
                lbl.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
                lbl.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
                self._badge_label = lbl
            return self._badge_label

        def _update_badge(self, idx: int, dst_dir: str, mode: str, valid: bool, reason: str) -> None:
            if idx < 0 or idx >= self.count():
                if self._badge_label is not None:
                    self._badge_label.hide()
                return
            lbl = self._ensure_badge()
            dark = self.palette().window().color().lightness() < 128
            if valid:
                tab_name = self.tabText(idx).replace("&&", "&") or Path(dst_dir).name or dst_dir
                if mode == "move":
                    text = f"→ 이동 · [{tab_name}]"
                    bg = "#1E3A8A" if dark else "#DBEAFE"
                    fg = "#EFF6FF" if dark else "#1E40AF"
                    bd = "#3B82F6" if dark else "#2563EB"
                else:
                    text = f"+ 복사 · [{tab_name}]"
                    bg = "#064E3B" if dark else "#D1FAE5"
                    fg = "#ECFDF5" if dark else "#065F46"
                    bd = "#10B981" if dark else "#059669"
            else:
                text = f"⊘ {reason}"
                bg = "#1E293B" if dark else "#F1F5F9"
                fg = "#CBD5E1" if dark else "#475569"
                bd = "#64748B" if dark else "#94A3B8"
            lbl.setText(text)
            lbl.setStyleSheet(
                f"QLabel {{ background: {bg}; color: {fg}; border: 1px solid {bd}; "
                "border-radius: 5px; padding: 3px 8px; font-weight: 600; font-size: 11px; }}"
            )
            lbl.adjustSize()
            tab_rect = self.tabRect(idx)
            lbl.move(self.mapToGlobal(tab_rect.bottomLeft()) + QPoint(0, 4))
            lbl.show()

        def _reset_drag_state(self) -> None:
            self._edge_scroll_timer.stop()
            self._edge_scroll_dir = 0
            changed = (self._drop_index != -1) or bool(self._drop_reason)
            self._drop_index = -1
            self._drop_valid = False
            self._drop_mode = "move"
            self._drop_reason = ""
            if self._badge_label is not None:
                self._badge_label.hide()
            if changed:
                self.update()

        def _evaluate_drag(self, pos: QPoint, src_paths: List[str], modifiers: Qt.KeyboardModifier):
            from pyquaddir_work import resolve_tab_drop_action, validate_sibling_tab_target

            idx = self.tabAt(pos)
            if idx < 0 or idx >= self.count():
                return -1, "", "move", False, ""
            w = self._pane.tab_widget.widget(idx)
            is_active = (idx == self.currentIndex())
            is_folder_tab = isinstance(w, DirectoryTab) and bool(getattr(w, "current_path", ""))
            dst_dir = str(w.current_path) if is_folder_tab else ""
            ctrl = bool(modifiers & Qt.KeyboardModifier.ControlModifier)
            shift = bool(modifiers & Qt.KeyboardModifier.ShiftModifier)
            mode = resolve_tab_drop_action(src_paths, dst_dir, ctrl_pressed=ctrl, shift_pressed=shift)
            valid, reason = validate_sibling_tab_target(
                src_paths,
                dst_dir,
                is_active=is_active,
                is_folder_tab=is_folder_tab,
                mode=mode,
            )
            return idx, dst_dir, mode, valid, reason

        def dragEnterEvent(self, event) -> None:
            src_paths = self._extract_local_paths(event.mimeData())
            if not src_paths:
                self._reset_drag_state()
                event.ignore()
                return
            self.dragMoveEvent(event)

        def dragMoveEvent(self, event) -> None:
            src_paths = self._extract_local_paths(event.mimeData())
            if not src_paths:
                self._reset_drag_state()
                event.ignore()
                return
            pos = event.position().toPoint() if hasattr(event, "position") else event.pos()
            scroll_dir = self._detect_edge_scroll(pos)
            if scroll_dir != 0:
                if self._drop_index != -1:
                    self._drop_index = -1
                    self._drop_valid = False
                    self._drop_reason = ""
                    if self._badge_label is not None:
                        self._badge_label.hide()
                    self.update()
                self._edge_scroll_dir = scroll_dir
                if not self._edge_scroll_timer.isActive():
                    self._edge_scroll_timer.start()
                event.ignore()
                return
            self._edge_scroll_timer.stop()
            self._edge_scroll_dir = 0

            modifiers = event.modifiers() if hasattr(event, "modifiers") else Qt.KeyboardModifier.NoModifier
            idx, dst_dir, mode, valid, reason = self._evaluate_drag(pos, src_paths, modifiers)
            if idx < 0:
                self._reset_drag_state()
                event.ignore()
                return

            prev = (self._drop_index, self._drop_valid, self._drop_mode, self._drop_reason)
            self._drop_index = idx
            self._drop_valid = valid
            self._drop_mode = mode
            self._drop_reason = reason
            if prev != (idx, valid, mode, reason):
                self.update()
            self._update_badge(idx, dst_dir, mode, valid, reason)
            if valid:
                event.setDropAction(
                    Qt.DropAction.MoveAction if mode == "move" else Qt.DropAction.CopyAction
                )
                event.accept()
            else:
                event.ignore()

        def dropEvent(self, event) -> None:
            src_paths = self._extract_local_paths(event.mimeData())
            pos = event.position().toPoint() if hasattr(event, "position") else event.pos()
            modifiers = event.modifiers() if hasattr(event, "modifiers") else Qt.KeyboardModifier.NoModifier
            right_held = bool(QApplication.mouseButtons() & Qt.MouseButton.RightButton)
            idx, dst_dir, mode, valid, reason = self._evaluate_drag(pos, src_paths, modifiers)
            self._reset_drag_state()
            if not src_paths or idx < 0:
                event.ignore()
                return
            if not valid:
                event.ignore()
                if reason:
                    self._pane.main_window.show_status_message(reason, 4000)
                return

            if right_held and not (modifiers & (Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.ShiftModifier)):
                menu = QMenu(self)
                act_move = menu.addAction(f"여기로 이동 ({len(src_paths)}개 항목)")
                act_copy = menu.addAction(f"여기로 복사 ({len(src_paths)}개 항목)")
                menu.addSeparator()
                menu.addAction("취소")
                default_act = act_move if mode == "move" else act_copy
                font = default_act.font()
                font.setBold(True)
                default_act.setFont(font)
                chosen = menu.exec(self.mapToGlobal(pos))
                menu.deleteLater()
                if chosen == act_move:
                    mode = "move"
                elif chosen == act_copy:
                    mode = "copy"
                else:
                    event.ignore()
                    return

            event.setDropAction(
                Qt.DropAction.MoveAction if mode == "move" else Qt.DropAction.CopyAction
            )
            event.accept()
            self._pane.drop_files_to_tab_index(idx, src_paths, mode)

        def dragLeaveEvent(self, event) -> None:
            self._reset_drag_state()
            super().dragLeaveEvent(event)

        def hideEvent(self, event) -> None:
            self._reset_drag_state()
            super().hideEvent(event)

        def leaveEvent(self, event) -> None:
            if not self._edge_scroll_timer.isActive():
                self._reset_drag_state()
            super().leaveEvent(event)

        def paintEvent(self, event) -> None:
            super().paintEvent(event)
            if self._drop_index < 0 or self._drop_index >= self.count():
                return
            rect = self.tabRect(self._drop_index)
            if not rect.isValid():
                return
            dark = self.palette().window().color().lightness() < 128
            painter = QPainter(self)
            painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
            inner = QRectF(rect).adjusted(1.0, 1.0, -1.0, -1.0)
            if self._drop_valid:
                if self._drop_mode == "move":
                    fill = QColor(59, 130, 246, 62) if dark else QColor(37, 99, 235, 36)
                    stroke = QColor("#3B82F6") if dark else QColor("#2563EB")
                else:
                    fill = QColor(16, 185, 129, 62) if dark else QColor(5, 150, 105, 36)
                    stroke = QColor("#10B981") if dark else QColor("#059669")
                painter.fillRect(inner, fill)
                pen = QPen(stroke, 1.2)
                painter.setPen(pen)
                painter.drawRect(inner)
                bar_rect = QRectF(rect.left() + 1.0, rect.top() + 0.5, max(0.0, rect.width() - 2.0), 2.5)
                painter.fillRect(bar_rect, stroke)
            else:
                stroke = QColor(148, 163, 184, 170) if dark else QColor(100, 116, 139, 170)
                pen = QPen(stroke, 1.2, Qt.PenStyle.DashLine)
                painter.setPen(pen)
                painter.drawRect(inner)
            painter.end()

    class ExplorerPane(QFrame):
        paneActivated = pyqtSignal(int)

        def __init__(
            self,
            pane_index: int,
            main_window: "QDirMainWindow",
            initial_tabs: Optional[List[str]] = None,
            initial_active_tab: int = 0,
            initial_view_modes: Optional[List[str]] = None,
            parent: Optional[QWidget] = None,
        ):
            super().__init__(parent)
            self.pane_index = pane_index
            self.pane_title = f"패널 {pane_index + 1}"
            self.main_window = main_window
            self.setFrameShape(QFrame.Shape.StyledPanel)
            self.setObjectName("ExplorerPane")
            # 텍스트 길이에 따라 패널 크기가 절대 변하지 않도록 Ignored 정책 및 최소 크기 고정
            self.setMinimumSize(160, 120)
            self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Ignored)

            self._build_ui()

            tabs_to_open = initial_tabs or [str(Path.home())]
            for t_i, t_path in enumerate(tabs_to_open):
                restorable = resolve_restorable_dir(t_path)
                if restorable:
                    tab = self.add_new_tab(restorable)
                    if initial_view_modes and t_i < len(initial_view_modes):
                        v_mode = initial_view_modes[t_i]
                        if v_mode in VIEW_MODE_LABELS and v_mode != tab.view_mode:
                            tab.set_view_mode(v_mode)
            if self.tab_widget.count() == 0:
                self.add_new_tab(str(Path.home()))

            if 0 <= initial_active_tab < self.tab_widget.count():
                self.tab_widget.setCurrentIndex(initial_active_tab)

        def _build_ui(self) -> None:
            layout = QVBoxLayout(self)
            layout.setContentsMargins(3, 3, 3, 3)
            layout.setSpacing(2)

            header_bar = QHBoxLayout()
            header_bar.setContentsMargins(4, 2, 4, 2)
            header_bar.setSpacing(4)

            self.badge_label = QLabel(f" #{self.pane_index + 1} ")
            self.badge_label.setObjectName("PaneBadge")
            self.badge_label.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
            header_bar.addWidget(self.badge_label)

            self.path_title_label = ElidedLabel("", Qt.TextElideMode.ElideMiddle)
            self.path_title_label.setObjectName("PaneTitlePath")
            header_bar.addWidget(self.path_title_label, stretch=1)

            self.btn_new_tab = QToolButton()
            self.btn_new_tab.setText("새 탭")
            self.btn_new_tab.setIcon(create_ui_icon("new", self.main_window.dark_mode, 16))
            self.btn_new_tab.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
            self.btn_new_tab.setToolTip("현재 패널에 새 탭 추가 (Ctrl+T)")
            self.btn_new_tab.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
            self.btn_new_tab.clicked.connect(lambda: self.add_new_tab(self.current_path()))
            header_bar.addWidget(self.btn_new_tab)

            layout.addLayout(header_bar)

            self.tab_widget = QTabWidget()
            if hasattr(self.tab_widget, "setTabBar"):
                self.tab_widget.setTabBar(ExplorerDropTabBar(self, self.tab_widget))
            self.tab_widget.setMinimumWidth(0)
            self.tab_widget.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
            self.tab_widget.setTabsClosable(True)
            self.tab_widget.setMovable(True)
            self.tab_widget.setDocumentMode(False)
            self.tab_widget.setUsesScrollButtons(True)
            self.tab_widget.tabBar().setDrawBase(False)
            self.tab_widget.tabBar().setExpanding(False)
            self.tab_widget.tabBar().setElideMode(Qt.TextElideMode.ElideMiddle)
            self.tab_widget.tabCloseRequested.connect(self.close_tab)
            self.tab_widget.currentChanged.connect(self._on_tab_changed)
            self.tab_widget.tabBarClicked.connect(lambda _idx: self.paneActivated.emit(self.pane_index))
            layout.addWidget(self.tab_widget, stretch=1)

        def set_active_visual(self, is_active: bool) -> None:
            self.setProperty("activePane", "true" if is_active else "false")
            self.style().unpolish(self)
            self.style().polish(self)

        def add_new_tab(self, path_str: Optional[str] = None, *, preset_tab=None) -> DirectoryTab:
            if preset_tab is None:
                target = resolve_restorable_dir(path_str or "") or str(Path.home())
            else:
                target = preset_tab["path"]
            tab = DirectoryTab(target, self.main_window, self, preset_tab=preset_tab)
            tab.pathChanged.connect(lambda new_p, t=tab: self._update_tab_title(t, new_p))
            tab.statusUpdated.connect(lambda text: self.main_window.show_status_message(text)
                                      if self.current_tab() is tab and self.main_window.active_pane_index == self.pane_index else None)
            tab.selectionChangedSignal.connect(self.main_window.on_active_selection_changed)
            tab.openInNewTabRequested.connect(self._open_folder_tab)
            tab.paneActivated.connect(lambda: self.paneActivated.emit(self.pane_index))

            idx = self.tab_widget.addTab(tab, self._short_tab_name(target))
            self.tab_widget.setTabToolTip(idx, target)
            self.tab_widget.setCurrentIndex(idx)
            self._update_tab_title(tab, target)
            self.main_window.save_config()
            return tab

        def _open_folder_tab(self, path):
            from pyquaddir_shared import is_index_path
            if hasattr(self.main_window, "open_shared") and is_index_path(path):
                self.main_window.open_shared(new_tab=True)
            else:
                self.add_new_tab(path)

        def drop_files_to_tab_index(self, index: int, src_paths: List[str], mode: str) -> bool:
            """같은 패널의 형제 탭 헤더에 드롭된 파일을 활성 탭 전환 없이 전송한다."""
            from pyquaddir_work import validate_sibling_tab_target

            if index < 0 or index >= self.tab_widget.count():
                return False
            w = self.tab_widget.widget(index)
            if not isinstance(w, DirectoryTab) or not getattr(w, "current_path", ""):
                self.main_window.show_status_message("폴더 탭이 아닙니다.", 4000)
                return False
            dst_dir = str(w.current_path)
            tab_label = self.tab_widget.tabText(index).replace("&&", "&") or Path(dst_dir).name or dst_dir
            paths_snapshot: List[str] = []
            seen: set[str] = set()
            for raw_p in list(src_paths):
                if not raw_p:
                    continue
                norm_p = safe_norm_path(str(raw_p))
                key = os.path.normcase(norm_p)
                if key not in seen:
                    seen.add(key)
                    paths_snapshot.append(norm_p)
            if not paths_snapshot:
                return False

            action_kr = "이동" if mode == "move" else "복사"
            valid, reason = validate_sibling_tab_target(
                paths_snapshot,
                dst_dir,
                is_active=(index == self.tab_widget.currentIndex()),
                is_folder_tab=True,
                mode=mode,
            )
            if not valid:
                self.main_window.show_status_message(reason, 4000)
                return False

            work = getattr(self.main_window, "file_work", None)
            has_gdrive = any(
                os.path.splitdrive(os.path.abspath(p))[0].upper() == "G:"
                for p in (*paths_snapshot, dst_dir)
            )
            if work is not None:
                if has_gdrive:
                    work.queue.enqueue(paths_snapshot, dst_dir, mode)
                    self.main_window.show_status_message(
                        f"{len(paths_snapshot)}개 항목을 '[{tab_label}]'(으)로 {action_kr} 대기열에 추가했습니다.",
                        4000,
                    )
                    return True
                if work.queue_if_needed(paths_snapshot, dst_dir, mode):
                    return True

            owner_tab = self.current_tab() or w
            count, errors = perform_file_transfer_qt(owner_tab, paths_snapshot, dst_dir, mode=mode)
            self.main_window.refresh_all_panes()
            if errors:
                QMessageBox.warning(owner_tab, f"{action_kr} 실패", "\n".join(errors[:10]))
                self.main_window.show_status_message(str(errors[0]).splitlines()[0], 6000)
                return False
            if count == 0 and mode == "move":
                self.main_window.show_status_message("이미 같은 폴더에 있어 이동하지 않았습니다.", 3500)
                return False
            self.main_window.show_status_message(
                f"{count}개 항목을 '[{tab_label}]'(으)로 {action_kr}했습니다.",
                4000,
            )
            return True

        def close_tab(self, index: int) -> None:
            if self.tab_widget.count() <= 1:
                return
            w = self.tab_widget.widget(index)
            if isinstance(w, DirectoryTab) and len(self.get_all_tab_paths()) <= 1:
                return
            controller = getattr(self.main_window, "_addons_controller", None)
            if controller is not None and w is not None:
                if not controller.tab_locks.can_close_tab(w):
                    controller._notify("잠긴 탭은 닫을 수 없습니다. (Ctrl+Shift+L로 잠금 해제)")
                    return
                controller.tab_locks.unregister(w)
            self.tab_widget.removeTab(index)
            if w is not None:
                if hasattr(self.main_window, "jobs"):
                    self.main_window.jobs.cancel(w)
                w.deleteLater()
            self.main_window.save_config()

        def current_tab(self) -> Optional[DirectoryTab]:
            w = self.tab_widget.currentWidget()
            return w if isinstance(w, DirectoryTab) else None

        def current_path(self) -> str:
            t = self.current_tab()
            return t.current_path if t else str(Path.home())

        def navigate_current_tab(self, path_str: str) -> None:
            t = self.current_tab()
            if t:
                t.navigate_to(path_str, record_history=True)

        def refresh_all_tabs(self) -> None:
            self.btn_new_tab.setIcon(create_ui_icon("new", self.main_window.dark_mode, 16))
            for i in range(self.tab_widget.count()):
                w = self.tab_widget.widget(i)
                if isinstance(w, DirectoryTab):
                    w.refresh_nav_icons()
                    w.refresh_preserving_view()

        def get_all_tab_paths(self) -> List[str]:
            paths: List[str] = []
            for i in range(self.tab_widget.count()):
                w = self.tab_widget.widget(i)
                if isinstance(w, DirectoryTab) and w.current_path:
                    paths.append(w.current_path)
            return paths

        def get_all_tab_view_modes(self) -> List[str]:
            modes: List[str] = []
            for i in range(self.tab_widget.count()):
                w = self.tab_widget.widget(i)
                if isinstance(w, DirectoryTab):
                    modes.append(w.view_mode)
            return modes

        def _refresh_all_tab_titles(self) -> None:
            all_paths = self.get_all_tab_paths()
            for i in range(self.tab_widget.count()):
                w = self.tab_widget.widget(i)
                if isinstance(w, DirectoryTab):
                    p_str = w.current_path
                    short_lbl = self._short_tab_name(p_str, all_paths)
                    ui = getattr(self.main_window, "workspace_ui", None)
                    if ui:
                        short_lbl = ui.tab_text(self, w, short_lbl)
                    self.tab_widget.setTabText(i, short_lbl)
                    self.tab_widget.setTabToolTip(i, ui.tab_tooltip(w, p_str) if ui else f"전체 경로: {p_str}")

        def _on_tab_changed(self, index: int) -> None:
            self._refresh_all_tab_titles()
            t = self.current_tab()
            if t:
                self.path_title_label.setText(t.current_path)
                self.path_title_label.setToolTip(f"전체 경로: {t.current_path}")
                if getattr(t, "_needs_auto_refresh", False):
                    t._needs_auto_refresh = False
                    t.refresh_preserving_view()
                t.update_status_summary()
            self.main_window.save_config()

        def _update_tab_title(self, tab: DirectoryTab, new_path: str) -> None:
            if hasattr(self.main_window, "file_work"):
                self.main_window.file_work.navigate(tab, new_path)
            self._refresh_all_tab_titles()
            if tab == self.current_tab():
                self.path_title_label.setText(new_path)
                self.path_title_label.setToolTip(f"전체 경로: {new_path}")
            self.main_window.save_config()

        def resizeEvent(self, event) -> None:
            super().resizeEvent(event)
            if hasattr(self, "btn_new_tab"):
                self._fit_tab_button(self.main_window.viewport_tier)

        def _fit_tab_button(self, tier: str) -> None:
            compact = tier == "mobile_portrait" or self.width() < 255
            self.btn_new_tab.setText("탭" if tier == "mobile_landscape" else "새 탭")
            self.btn_new_tab.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonIconOnly if compact
                                                else Qt.ToolButtonStyle.ToolButtonTextBesideIcon)

        def apply_responsive_mode(self, viewport_tier: str) -> None:
            size = {"mobile_portrait": (120, 90), "mobile_landscape": (140, 100)}
            self.setMinimumSize(*size.get(viewport_tier, (160, 120)))
            self._fit_tab_button(viewport_tier)

            for i in range(self.tab_widget.count()):
                w = self.tab_widget.widget(i)
                if isinstance(w, DirectoryTab):
                    w.apply_responsive_mode(viewport_tier)

        @staticmethod
        def _short_tab_name(path_str: str, peer_paths: Optional[List[str]] = None) -> str:
            p = Path(path_str)
            name = p.name or path_str
            if peer_paths:
                same_leaf = [
                    x for x in peer_paths
                    if x != path_str and (Path(x).name or x).casefold() == name.casefold()
                ]
                if same_leaf and p.parent and p.parent.name:
                    from pyquaddir_shared import shared_tab_label
                    name = shared_tab_label(path_str, peer_paths) or f"{p.parent.name}/{name}"
            return name

    # -----------------------------------------------------------------------
    # 5. 설정 다이얼로그 (색상 규칙 & 즐겨찾기 관리)
    # -----------------------------------------------------------------------
    class ColorRulesDialog(QDialog):
        def __init__(
            self,
            color_rules: Dict[str, Dict[str, object]],
            dark_mode: bool,
            parent: Optional[QWidget] = None,
        ):
            super().__init__(parent)
            self.setWindowTitle("PyQuadDir 확장자별 색상 필터 설정")
            self.resize(620, 420)
            self.dark_mode = dark_mode
            self.rules: Dict[str, Dict[str, object]] = json.loads(json.dumps(color_rules))
            self._build_ui()

        def _build_ui(self) -> None:
            layout = QVBoxLayout(self)
            desc = QLabel(
                "카테고리별 확장자 목록(쉼표로 구분)과 표시 색상을 자유롭게 변경할 수 있습니다."
            )
            layout.addWidget(desc)

            self.form_layout = QFormLayout()
            self.row_widgets: Dict[str, Tuple[QCheckBox, QLineEdit, QPushButton]] = {}

            for cat_name, rule in self.rules.items():
                row_w = QWidget()
                row_h = QHBoxLayout(row_w)
                row_h.setContentsMargins(0, 0, 0, 0)

                chk = QCheckBox(cat_name)
                chk.setChecked(bool(rule.get("enabled", True)))
                chk.setFixedWidth(185)

                exts = rule.get("extensions", [])
                ext_str = ", ".join(exts) if isinstance(exts, list) else str(exts)
                ext_edit = QLineEdit(ext_str)
                if cat_name.startswith("폴더"):
                    ext_edit.setReadOnly(True)

                color_key = "color_dark" if self.dark_mode else "color_light"
                hex_color = str(rule.get(color_key, "#38BDF8"))
                btn_color = QPushButton(hex_color)
                btn_color.setFixedWidth(90)
                btn_color.setStyleSheet(
                    f"background-color: {hex_color}; color: #111827; font-weight: bold; border-radius: 4px;"
                )
                btn_color.clicked.connect(
                    lambda checked=False, c=cat_name, b=btn_color: self._pick_color(c, b)
                )

                row_h.addWidget(chk)
                row_h.addWidget(ext_edit, stretch=1)
                row_h.addWidget(btn_color)

                self.form_layout.addRow(row_w)
                self.row_widgets[cat_name] = (chk, ext_edit, btn_color)

            layout.addLayout(self.form_layout)

            btn_reset = QPushButton("기본 색상 규칙으로 초기화")
            btn_reset.clicked.connect(self._reset_defaults)
            layout.addWidget(btn_reset)

            buttons = QDialogButtonBox(
                QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
            )
            buttons.accepted.connect(self._on_accept)
            buttons.rejected.connect(self.reject)
            layout.addWidget(buttons)

        def _pick_color(self, cat_name: str, btn: QPushButton) -> None:
            color_key = "color_dark" if self.dark_mode else "color_light"
            current_hex = str(self.rules[cat_name].get(color_key, "#38BDF8"))
            chosen = QColorDialog.getColor(QColor(current_hex), self, f"{cat_name} 색상 선택")
            if chosen.isValid():
                hex_val = chosen.name().upper()
                self.rules[cat_name][color_key] = hex_val
                btn.setText(hex_val)
                btn.setStyleSheet(
                    f"background-color: {hex_val}; color: #111827; font-weight: bold; border-radius: 4px;"
                )

        def _reset_defaults(self) -> None:
            self.rules = json.loads(json.dumps(DEFAULT_COLOR_RULES))
            color_key = "color_dark" if self.dark_mode else "color_light"
            for cat_name, (chk, ext_edit, btn) in self.row_widgets.items():
                rule = self.rules[cat_name]
                chk.setChecked(True)
                ext_edit.setText(", ".join(rule["extensions"]))  # type: ignore[arg-type]
                hex_val = str(rule[color_key])
                btn.setText(hex_val)
                btn.setStyleSheet(
                    f"background-color: {hex_val}; color: #111827; font-weight: bold; border-radius: 4px;"
                )

        def _on_accept(self) -> None:
            for cat_name, (chk, ext_edit, _) in self.row_widgets.items():
                self.rules[cat_name]["enabled"] = chk.isChecked()
                if not cat_name.startswith("폴더"):
                    raw_exts = [e.strip().lower() for e in ext_edit.text().split(",") if e.strip()]
                    norm_exts = [e if e.startswith(".") else f".{e}" for e in raw_exts]
                    self.rules[cat_name]["extensions"] = norm_exts
            self.accept()

    class FavoritesDialog(QDialog):
        def __init__(self, favorites: List[Dict[str, str]], parent: Optional[QWidget] = None):
            super().__init__(parent)
            self.setWindowTitle("즐겨찾기 관리 (폴더 · Google 시트)")
            self.resize(580, 390)
            self.favorites: List[Dict[str, str]] = [dict(item) for item in favorites]
            self._build_ui()

        def _build_ui(self) -> None:
            layout = QVBoxLayout(self)

            self.list_widget = QListWidget()
            self._refresh_list()
            layout.addWidget(self.list_widget, stretch=1)

            btn_row = QHBoxLayout()
            btn_add = QPushButton("경로 직접 추가")
            btn_add_sheet = QPushButton("Google 시트 추가")
            btn_rename = QPushButton("이름 수정")
            btn_del = QPushButton("선택 삭제")
            btn_up = QPushButton("▲ 위로")
            btn_down = QPushButton("▼ 아래로")

            btn_add.clicked.connect(self._add_item)
            btn_add_sheet.clicked.connect(self._add_gsheet_item)
            btn_rename.clicked.connect(self._rename_item)
            btn_del.clicked.connect(self._del_item)
            btn_up.clicked.connect(lambda: self._move_item(-1))
            btn_down.clicked.connect(lambda: self._move_item(1))

            for b in (btn_add, btn_add_sheet, btn_rename, btn_del, btn_up, btn_down):
                btn_row.addWidget(b)
            layout.addLayout(btn_row)

            box = QDialogButtonBox(
                QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
            )
            box.accepted.connect(self.accept)
            box.rejected.connect(self.reject)
            layout.addWidget(box)

        def _refresh_list(self) -> None:
            from pyquaddir_work import favorite_kind

            self.list_widget.clear()
            for fav in self.favorites:
                kind = favorite_kind(fav)
                prefix = "[시트] " if kind in ("url", "gsheet") else ""
                item = QListWidgetItem(f"{prefix}{fav.get('name', '항목')}   —   {fav.get('path', '')}")
                self.list_widget.addItem(item)

        def _add_item(self) -> None:
            from pyquaddir_work import parse_favorite_target

            path_str, ok1 = QInputDialog.getText(
                self, "즐겨찾기 추가", "폴더 경로, .gsheet 파일 경로 또는 https:// URL을 입력하세요:"
            )
            if not (ok1 and path_str.strip()):
                return
            raw = path_str.strip()
            candidate = raw if raw.lower().startswith(("https://", "http://")) else normalize_user_input_path(raw)
            try:
                kind, target, default_name = parse_favorite_target(candidate)
            except ValueError as exc:
                QMessageBox.warning(self, "경로 오류", str(exc))
                return
            name_str, ok2 = QInputDialog.getText(
                self, "즐겨찾기 이름", "표시할 이름을 입력하세요:", text=default_name
            )
            if ok2 and name_str.strip():
                self.favorites.append({"name": name_str.strip(), "path": target, "kind": kind})
                self._refresh_list()

        def _add_gsheet_item(self) -> None:
            from pyquaddir_work import parse_favorite_target

            raw_str, ok1 = QInputDialog.getText(
                self,
                "Google 시트 즐겨찾기 추가",
                "Google 시트 URL (https://docs.google.com/spreadsheets/d/...) 또는 .gsheet 파일 경로:",
            )
            if not (ok1 and raw_str.strip()):
                return
            raw = raw_str.strip()
            candidate = raw if raw.lower().startswith(("https://", "http://")) else normalize_user_input_path(raw)
            try:
                kind, target, default_name = parse_favorite_target(candidate)
                if kind not in ("url", "gsheet"):
                    raise ValueError("Google 시트 URL 또는 .gsheet 파일 경로를 입력하세요.")
            except ValueError as exc:
                QMessageBox.warning(self, "Google 시트 추가 오류", str(exc))
                return
            name_str, ok2 = QInputDialog.getText(
                self, "즐겨찾기 이름", "표시할 이름을 입력하세요:", text=default_name
            )
            if ok2 and name_str.strip():
                self.favorites.append({"name": name_str.strip(), "path": target, "kind": kind})
                self._refresh_list()

        def _rename_item(self) -> None:
            idx = self.list_widget.currentRow()
            if 0 <= idx < len(self.favorites):
                curr_name = self.favorites[idx].get("name", "")
                new_name, ok = QInputDialog.getText(self, "이름 수정", "새 표시 이름:", text=curr_name)
                if ok and new_name.strip():
                    self.favorites[idx]["name"] = new_name.strip()
                    self._refresh_list()

        def _del_item(self) -> None:
            idx = self.list_widget.currentRow()
            if 0 <= idx < len(self.favorites):
                self.favorites.pop(idx)
                self._refresh_list()

        def _move_item(self, delta: int) -> None:
            idx = self.list_widget.currentRow()
            new_idx = idx + delta
            if 0 <= idx < len(self.favorites) and 0 <= new_idx < len(self.favorites):
                self.favorites[idx], self.favorites[new_idx] = (
                    self.favorites[new_idx],
                    self.favorites[idx],
                )
                self._refresh_list()
                self.list_widget.setCurrentRow(new_idx)

    # -----------------------------------------------------------------------
    # 6. 메인 PyQuadDir 윈도우
    # -----------------------------------------------------------------------
    class QDirMainWindow(QMainWindow):
        def __init__(self):
            super().__init__()
            self._is_initializing: bool = True
            self._syncing_splitters: bool = False
            self.panes: List[ExplorerPane] = []

            self.setWindowTitle(f"{APP_NAME} v{APP_VERSION}")
            self.setMinimumSize(320, 420)

            self.config = load_app_config()
            geom = self.config.get("window_geometry")
            try:
                if not isinstance(geom, list) or len(geom) < 4:
                    raise ValueError("Invalid window geometry")
                x, y, w, h = (int(value) for value in geom[:4])
                w, h = max(320, w), max(420, h)
                # Retain valid coordinates on all monitors, including negative X.
                screens = [screen.availableGeometry() for screen in QApplication.screens()]
                title_area = QRect(x, y, min(w, 160), 32)
                if screens and not any(rect.intersects(title_area) for rect in screens):
                    rect = min(screens, key=lambda r: (r.center().x() - x) ** 2 + (r.center().y() - y) ** 2)
                    x = max(rect.left(), min(x, rect.right() - min(w, rect.width()) + 1))
                    y = max(rect.top(), min(y, rect.bottom() - min(h, rect.height()) + 1))
                geom = [x, y, w, h, bool(geom[4]) if len(geom) > 4 else False]
            except (TypeError, ValueError, OverflowError):
                geom = [80, 60, 1520, 940, False]
            self.config["window_geometry"] = geom
            self.setGeometry(*geom[:4])

            self.dark_mode: bool = bool(self.config.get("dark_mode", True))
            self.favorites_visible: bool = bool(self.config.get("favorites_visible", True))
            self.config["favorites_visible"] = self.favorites_visible
            self.color_filter_enabled: bool = bool(self.config.get("color_filter_enabled", True))
            self.color_rules: Dict[str, Dict[str, object]] = self.config.get(  # type: ignore[assignment]
                "color_rules", json.loads(json.dumps(DEFAULT_COLOR_RULES))
            )
            self.favorites: List[Dict[str, str]] = self.config.get(  # type: ignore[assignment]
                "favorites", get_default_favorites()
            )
            self.MAX_PANES: int = 8
            self._extra_pane_specs: List[Dict[str, object]] = []
            saved_pref_layout = str(self.config.get("preferred_desktop_layout", self.config.get("layout_mode", "quad")))
            self.current_layout_mode: str = (
                saved_pref_layout
                if saved_pref_layout in ("quad", "4h", "2h", "2v", "3_left", "3_top", "single", "3x2", "4x2")
                else "quad"
            )
            self.preferred_desktop_layout: str = self.current_layout_mode
            saved_board = int(self.config.get("viewport_board", 0) or 0) if str(self.config.get("viewport_board", 0)).lstrip("-").isdigit() else 0
            self.active_board: int = 1 if saved_board == 1 else (0 if saved_board == 0 else -1)
            raw_slots = self.config.get("viewport_slot_map")
            valid_slots = (
                isinstance(raw_slots, list)
                and len(raw_slots) == 4
                and len(set(raw_slots)) == 4
                and all(type(x) is int and 0 <= x < self.MAX_PANES for x in raw_slots)
            )
            raw_grid = self.config.get("viewport_grid_order")
            if (
                isinstance(raw_grid, list)
                and len(raw_grid) == self.MAX_PANES
                and set(raw_grid) == set(range(self.MAX_PANES))
                and all(type(x) is int for x in raw_grid)
            ):
                self.grid_order: List[int] = list(raw_grid)
            elif valid_slots:
                rest = [i for i in range(self.MAX_PANES) if i not in raw_slots]
                self.grid_order = (rest + list(raw_slots)) if self.active_board == 1 else (list(raw_slots) + rest)
            else:
                self.grid_order = list(range(self.MAX_PANES))
            self.slot_map: List[int] = (
                list(self.grid_order[4:8]) if self.active_board == 1 else list(self.grid_order[0:4])
            )
            widths = self.config.get("four_column_widths")
            self.four_column_widths = (
                widths if isinstance(widths, list) and len(widths) == 4
                and all(type(w) is int and 0 < w <= 100000 for w in widths) else [1000] * 4
            )
            self.desktop_splits = self.config.get("desktop_splits", {})
            self.preferred_desktop_geometry: List[object] = (
                list(geom) if isinstance(geom, list) and len(geom) >= 4 and int(geom[2]) > 860
                else [80, 60, 1520, 940, False]
            )
            self.viewport_tier: str = "desktop"
            self.landscape_pair_index: int = 0

            self.default_view_mode: str = str(self.config.get("default_view_mode", "details"))
            self.show_icons: bool = bool(self.config.get("show_icons", True))
            self.show_file_extensions: bool = bool(self.config.get("show_file_extensions", True))
            self.show_hidden_files: bool = bool(self.config.get("show_hidden_files", False))

            saved_active_raw = self.config.get("active_pane_v2", self.config.get("active_pane_index", 0))
            try:
                saved_active_pane = int(saved_active_raw)  # type: ignore[arg-type]
            except Exception:
                saved_active_pane = 0
            self.active_pane_index: int = saved_active_pane if 0 <= saved_active_pane < self.MAX_PANES else 0
            self.clipboard_paths: List[str] = []
            self.clipboard_mode: str = "copy"

            self._config_dirty: bool = False
            if hasattr(self, "metaObject"):
                from pyquaddir_jobs import Jobs
                self.jobs = Jobs(self)
            self._build_ui()
            self._apply_theme()
            self._refresh_toolbar_icons()
            self.set_layout_mode(self.current_layout_mode)
            if self.active_pane_index >= len(self.panes):
                self.active_pane_index = self.slot_map[0] if self.slot_map else 0
            self._set_active_pane(self.active_pane_index)
            self._update_board_buttons()
            try:
                from pyquaddir_addons import install_pyquaddir_addons
                controller = install_pyquaddir_addons(self)
                if hasattr(self, "menuBar"):
                    self.tools_access_menu = self.menuBar().addMenu("도구(&T)")
                    self.tools_access_menu.aboutToShow.connect(
                        lambda: controller.populate_tools_menu(self.tools_access_menu)
                    )
                    self.help_access_menu = self.menuBar().addMenu("도움말(&H)")
                    self.help_access_menu.addAction("버전정보").triggered.connect(self.show_version_info)
                    self._apply_theme()
            except Exception:
                pass
            if hasattr(self, "metaObject"):
                from pyquaddir_workspace_ui import install_workspace_ui
                install_workspace_ui(self)
                from pyquaddir_presets import Presets
                self.presets = Presets(self, load_app_config, VIEW_MODE_LABELS)
                from pyquaddir_controls import install
                install(self, create_ui_icon)
                from pyquaddir_work_ui import Work
                profile = get_config_candidate_paths()[0].parent if is_isolated_profile_active() else Path.home() / ".pyquaddir"
                try:
                    self.file_work = Work(self, globals(), profile)
                    if self.file_work.data.get("delivery"):
                        for pane in self.panes:
                            self.workspace_ui._update_header(pane)
                except (OSError, ValueError, TypeError) as exc:
                    QMessageBox.warning(self, "파일 작업 설정 오류", f"기존 설정을 보존했습니다. 휴지통과 파일 작업을 사용할 수 없습니다.\n{exc}")
            self._apply_responsive_viewport(self.width(), force=True)
            self.autorefresh = None
            if hasattr(self, "metaObject"):
                from pyquaddir_autorefresh import AutoRefreshCoordinator
                self.autorefresh = AutoRefreshCoordinator(self)
                if getattr(self, "inspector_pane", None) is not None:
                    self.autorefresh.register_inspector(self.inspector_pane)

            self._config_dirty = False
            self._session_closed = False
            self._exit_snapshot = None
            atexit.register(self._save_config_on_exit)

        def _finish_initial_startup(self) -> None:
            self._is_initializing = False

        def _save_config_on_exit(self) -> None:
            # Qt widgets may already be destroyed; persist only plain data.
            if self._config_dirty and self._exit_snapshot is not None:
                save_app_config(self._exit_snapshot)
                self._config_dirty = False

        def showEvent(self, event) -> None:
            super().showEvent(event)
            if getattr(self, "autorefresh", None) is not None:
                self.autorefresh.on_window_shown()
            if not getattr(self, "_initial_equalized", False):
                self._initial_equalized = True
                QTimer.singleShot(0, self._restore_splitter_sizes)
                QTimer.singleShot(60, self._restore_splitter_sizes)
                QTimer.singleShot(80, self._finish_initial_startup)

        def show_status_message(self, msg: str, timeout: int = 0) -> None:
            """상태 표시줄 텍스트가 길어져도 메인 창 폭이 절대 늘어나지 않도록 말줄임 처리합니다."""
            sb = self.statusBar()
            if sb is None:
                return
            metrics = QFontMetrics(sb.font())
            avail_w = max(250, self.width() - 40)
            elided = metrics.elidedText(msg, Qt.TextElideMode.ElideMiddle, avail_w)
            sb.showMessage(elided, timeout)

        def _export_extra_panes(self) -> List[Dict[str, object]]:
            ws = getattr(self, "workspace_ui", None)
            extra: List[Dict[str, object]] = []
            for idx in range(4, self.MAX_PANES):
                if idx < len(self.panes):
                    pane = self.panes[idx]
                    active_idx = max(
                        0,
                        sum(
                            isinstance(pane.tab_widget.widget(i), DirectoryTab)
                            for i in range(pane.tab_widget.currentIndex() + 1)
                        ) - 1,
                    )
                    tab_names = []
                    for i in range(pane.tab_widget.count()):
                        w = pane.tab_widget.widget(i)
                        if isinstance(w, DirectoryTab):
                            t_alias = ws._tab_alias(w) if ws else ""
                            tab_names.append({"path": w.current_path, "name": t_alias})
                    extra.append({
                        "tabs": pane.get_all_tab_paths(),
                        "active_tab": active_idx,
                        "view_modes": pane.get_all_tab_view_modes(),
                        "name": ws.pane_alias(idx) if ws else "",
                        "compact": bool(idx in ws.compact) if ws else False,
                        "tab_names": tab_names,
                    })
                else:
                    spec_pos = idx - 4
                    if 0 <= spec_pos < len(self._extra_pane_specs):
                        extra.append(json.loads(json.dumps(self._extra_pane_specs[spec_pos])))
                    else:
                        extra.append({"tabs": [str(Path.home())], "active_tab": 0, "view_modes": [], "name": "", "compact": False, "tab_names": []})
            return extra

        def all_pane_tab_paths(self, include_dormant: bool = True) -> List[str]:
            paths: List[str] = []
            for pane in self.panes:
                paths.extend(pane.get_all_tab_paths())
            if include_dormant:
                for idx in range(len(self.panes), self.MAX_PANES):
                    spec_pos = idx - 4
                    if 0 <= spec_pos < len(self._extra_pane_specs):
                        for p in self._extra_pane_specs[spec_pos].get("tabs", ()):  # type: ignore[union-attr]
                            if p:
                                paths.append(str(p))
            return paths

        def ensure_pane(self, pane_index: int) -> ExplorerPane:
            target = max(0, min(self.MAX_PANES - 1, int(pane_index)))
            while len(self.panes) <= target:
                i = len(self.panes)
                spec: Dict[str, object] = {}
                if i >= 4 and 0 <= i - 4 < len(self._extra_pane_specs):
                    spec = self._extra_pane_specs[i - 4]
                init_tabs: List[str] = []
                raw_tabs = spec.get("tabs")
                if isinstance(raw_tabs, list):
                    for p_item in raw_tabs:
                        restored = resolve_restorable_dir(str(p_item))
                        if restored:
                            init_tabs.append(restored)
                if not init_tabs:
                    init_tabs = [str(Path.home())]
                try:
                    act_tab_idx = int(spec.get("active_tab", 0))  # type: ignore[arg-type]
                except Exception:
                    act_tab_idx = 0
                raw_views = spec.get("view_modes")
                v_modes = [str(m) for m in raw_views] if isinstance(raw_views, list) else None
                pane = ExplorerPane(
                    i,
                    self,
                    initial_tabs=init_tabs,
                    initial_active_tab=act_tab_idx,
                    initial_view_modes=v_modes,
                )
                host = getattr(self, "_dormant_host", None)
                if host is not None:
                    pane.setParent(host)
                pane.hide()
                pane.paneActivated.connect(self._set_active_pane)
                self.panes.append(pane)
                addons = getattr(self, "_addons_controller", None)
                if addons is not None and hasattr(addons, "_hook_pane"):
                    addons._hook_pane(pane)
                fw = getattr(self, "file_work", None)
                if fw is not None and hasattr(fw, "register_pane"):
                    fw.register_pane(pane)
                ws = getattr(self, "workspace_ui", None)
                if ws is not None and hasattr(ws, "register_pane"):
                    ws.register_pane(pane, spec)
            return self.panes[target]

        def _update_board_buttons(self) -> None:
            b1 = getattr(self, "btn_board_1", None)
            b2 = getattr(self, "btn_board_2", None)
            if b1 is None or b2 is None:
                return
            wide = self.current_layout_mode in ("3x2", "4x2")
            b1.setVisible(not wide)
            b2.setVisible(not wide)
            if wide:
                return
            slots = list(getattr(self, "slot_map", [0, 1, 2, 3]))
            is_b1 = slots == [0, 1, 2, 3]
            is_b2 = slots == [4, 5, 6, 7]
            b1.setChecked(is_b1)
            b2.setChecked(is_b2)
            if not is_b1 and not is_b2:
                nums = "·".join(str(x + 1) for x in slots)
                b1.setText(f"보드1({nums})")
                b2.setText("보드2")
            else:
                b1.setText("보드1 (#1~4)")
                b2.setText("보드2 (#5~8)")

        def _visible_pane_indices(self) -> List[int]:
            mode = self.current_layout_mode
            if mode == "quad":
                return list(self.slot_map)
            if mode == "4h":
                return list(self.slot_map)
            if mode == "3x2":
                return list(self.grid_order[:6])
            if mode == "4x2":
                return list(self.grid_order[:8])
            if mode == "2h":
                v_tier = getattr(self, "viewport_tier", "desktop")
                idx_a = 2 if (v_tier == "mobile_landscape" and getattr(self, "landscape_pair_index", 0) == 1) else 0
                return list(self.grid_order[idx_a : idx_a + 2])
            if mode == "2v":
                return list(self.grid_order[:2])
            if mode in ("3_left", "3_top"):
                return list(self.grid_order[:3])
            return [self.active_pane_index]

        def _sync_slot_map_from_grid(self) -> None:
            self.slot_map = (
                list(self.grid_order[4:8]) if self.active_board == 1 else list(self.grid_order[0:4])
            )

        def _enforce_active_pane_visible(self, prev_slots: Optional[List[int]] = None) -> None:
            visible = self._visible_pane_indices()
            if not visible or self.active_pane_index in visible:
                return
            if 0 <= self.active_pane_index < len(self.panes):
                old_pane = self.panes[self.active_pane_index]
                if hasattr(old_pane, "clearFocus"):
                    old_pane.clearFocus()
            fallback = visible[0]
            if prev_slots and self.active_pane_index in prev_slots:
                pos = prev_slots.index(self.active_pane_index)
                if 0 <= pos < len(visible):
                    fallback = visible[pos]
            self.ensure_pane(fallback)
            self._set_active_pane(fallback)

        def set_board(self, board_index: int) -> None:
            board = 1 if int(board_index) == 1 else 0
            prev_slots = list(self._visible_pane_indices())
            self.active_board = board
            self._sync_slot_map_from_grid()
            if max(self.slot_map) >= len(self.panes):
                self.ensure_pane(max(self.slot_map))
            if self.current_layout_mode in ("quad", "4h"):
                self.set_layout_mode(self.current_layout_mode, remember_desktop=False, prev_slots=prev_slots)
            elif self.current_layout_mode == "single":
                self._set_active_pane(self.slot_map[0])
                self.set_layout_mode("single", remember_desktop=False, prev_slots=prev_slots)
            else:
                # 2h/2v/3_left/3_top/3x2/4x2에서 보드 전환 시 해당 4패널 보드를 즉시 표시
                self.set_layout_mode("quad", remember_desktop=True, prev_slots=prev_slots)
            self._enforce_active_pane_visible(prev_slots)
            self._update_board_buttons()
            self.save_config()

        def reset_grid_order(self) -> None:
            self.grid_order = list(range(self.MAX_PANES))
            self.active_board = 0
            self._sync_slot_map_from_grid()
            if self.current_layout_mode in ("quad", "4h", "3x2", "4x2", "2h", "2v", "3_left", "3_top"):
                self.set_layout_mode(self.current_layout_mode, remember_desktop=False)
            self._update_board_buttons()
            self.save_config()

        def swap_pane_into_slot(self, current_pane_index: int, target_pane_index: int) -> None:
            if not (0 <= target_pane_index < self.MAX_PANES) or current_pane_index == target_pane_index:
                return
            prev_slots = list(self._visible_pane_indices())
            self.ensure_pane(max(current_pane_index, target_pane_index))
            if self.current_layout_mode in ("quad", "4h", "3x2", "4x2"):
                order = list(self.grid_order)
                if current_pane_index in order and target_pane_index in order:
                    cur_pos = order.index(current_pane_index)
                    tgt_pos = order.index(target_pane_index)
                    order[cur_pos], order[tgt_pos] = order[tgt_pos], order[cur_pos]
                    self.grid_order = order
                self._sync_slot_map_from_grid()
                if self.current_layout_mode in ("quad", "4h") and self.active_board != 1:
                    if self.slot_map == [0, 1, 2, 3]:
                        self.active_board = 0
                    elif self.slot_map == [4, 5, 6, 7]:
                        self.active_board = 1
                    else:
                        self.active_board = -1
                self.set_layout_mode(self.current_layout_mode, remember_desktop=False, prev_slots=prev_slots)
                if self.current_layout_mode in ("quad", "4h"):
                    self._set_active_pane(target_pane_index)
                else:
                    visible = self._visible_pane_indices()
                    if current_pane_index in visible:
                        self._set_active_pane(current_pane_index)
                    elif target_pane_index in visible:
                        self._set_active_pane(target_pane_index)
                self._enforce_active_pane_visible(prev_slots)
                self._update_board_buttons()
                self.save_config()
            elif self.current_layout_mode == "single":
                self._set_active_pane(target_pane_index)
                self.set_layout_mode("single", remember_desktop=False, prev_slots=prev_slots)
            else:
                visible = self._visible_pane_indices()
                if target_pane_index in visible:
                    self._set_active_pane(target_pane_index)
                else:
                    self.set_board(1 if target_pane_index >= 4 else 0)
                    self._set_active_pane(target_pane_index)

        def focus_logical_pane(self, pane_index: int) -> None:
            if not (0 <= pane_index < self.MAX_PANES):
                return
            self.ensure_pane(pane_index)
            if self.current_layout_mode == "single":
                self._set_active_pane(pane_index)
                self.set_layout_mode("single", remember_desktop=False)
                return
            visible = self._visible_pane_indices()
            if pane_index not in visible:
                self.set_board(1 if pane_index >= 4 else 0)
            self._set_active_pane(pane_index)

        def save_config(self, *, preset_records=None) -> None:
            if getattr(self, "_session_closed", False) or getattr(self, "_is_initializing", False) or len(self.panes) < 4:
                return
            self._config_dirty = True
            core_panes = self.panes[:4]
            pane_tabs = [pane.get_all_tab_paths() for pane in core_panes]
            pane_active_tab_indices = [
                max(0, sum(isinstance(pane.tab_widget.widget(i), DirectoryTab)
                           for i in range(pane.tab_widget.currentIndex() + 1)) - 1)
                for pane in core_panes
            ]
            pane_tab_view_modes = [pane.get_all_tab_view_modes() for pane in core_panes]
            extra_panes = self._export_extra_panes()
            compat_active = self.active_pane_index if self.active_pane_index < 4 else (self.active_pane_index % 4)
            geom_rect = self.normalGeometry() if self.isMaximized() else self.geometry()
            v_tier = getattr(self, "viewport_tier", "desktop")
            if v_tier == "desktop" and geom_rect.width() > 860:
                self.preferred_desktop_geometry = [
                    geom_rect.x(),
                    geom_rect.y(),
                    geom_rect.width(),
                    geom_rect.height(),
                    self.isMaximized(),
                ]
            saved_layout = self.preferred_desktop_layout if v_tier != "desktop" else self.current_layout_mode
            saved_geom = (
                self.preferred_desktop_geometry
                if v_tier != "desktop"
                else [
                    geom_rect.x(),
                    geom_rect.y(),
                    geom_rect.width(),
                    geom_rect.height(),
                    self.isMaximized(),
                ]
            )
            self._exit_snapshot = json.loads(json.dumps({
                "dark_mode": self.dark_mode,
                "color_filter_enabled": self.color_filter_enabled,
                "color_rules": self.color_rules,
                "favorites": self.favorites,
                "layout_mode": saved_layout,
                "preferred_desktop_layout": self.preferred_desktop_layout,
                "four_column_widths": self.four_column_widths,
                "desktop_splits": self.desktop_splits,
                **({"workspace_presets": preset_records} if preset_records is not None else {}),
                "default_view_mode": self.default_view_mode,
                "show_icons": self.show_icons,
                "show_file_extensions": self.show_file_extensions,
                "show_hidden_files": self.show_hidden_files,
                "active_pane_index": compat_active,
                "active_pane_v2": self.active_pane_index,
                "viewport_board": self.active_board,
                "viewport_slot_map": list(self.slot_map),
                "viewport_grid_order": list(self.grid_order),
                **({"workspace_ui": self.workspace_ui.snapshot()} if getattr(self, "workspace_ui", None) else {}),
                **{k: self.config[k] for k in ("search_options", "search_history", "columns", "name_column_width", "folders_first") if k in self.config},
                "favorites_visible": bool(self.favorites_visible),
                "pane_tabs": pane_tabs,
                "pane_active_tab_indices": pane_active_tab_indices,
                "pane_tab_view_modes": pane_tab_view_modes,
                "extra_panes": extra_panes,
                "window_geometry": saved_geom,
            }))
            save_app_config(self._exit_snapshot)

        def closeEvent(self, event) -> None:
            inspector = getattr(self, "inspector_pane", None)
            editor = getattr(inspector, "doc_editor", None)
            if editor is not None and not editor.request_leave():
                event.ignore()
                return
            if not self._session_closed:
                if hasattr(self, "file_work") and not self.file_work.close_session():
                    event.ignore()
                    return
                self._is_initializing = False
                self.save_config()
                self._session_closed = True
                self._config_dirty = False
                atexit.unregister(self._save_config_on_exit)
            if getattr(self, "autorefresh", None) is not None:
                try:
                    self.autorefresh.shutdown()
                except Exception:
                    pass
            if hasattr(self, "jobs"):
                self.jobs.shutdown()
            addons_ctrl = getattr(self, "_addons_controller", None)
            if addons_ctrl is not None and hasattr(addons_ctrl, "cleanup"):
                try:
                    addons_ctrl.cleanup()
                except Exception:
                    pass
            if hasattr(self, "inspector_pane") and hasattr(self.inspector_pane, "cleanup"):
                try:
                    self.inspector_pane.cleanup()
                except Exception:
                    pass
            super().closeEvent(event)

        def _build_ui(self) -> None:
            cmd_tb = QToolBar("탐색기 명령 바")
            cmd_tb.setObjectName("CommandToolbar")
            cmd_tb.setMovable(False)
            cmd_tb.setIconSize(QSize(20, 20))
            self.addToolBar(Qt.ToolBarArea.TopToolBarArea, cmd_tb)
            self.cmd_tb = cmd_tb

            self.btn_new = QToolButton()
            self.btn_new.setText("새로 만들기 ▼")
            self.btn_new.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
            self.btn_new.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
            menu_new = QMenu(self.btn_new)
            populate_new_menu(menu_new, lambda: self.active_pane().current_tab())
            self.btn_new.setMenu(menu_new)
            cmd_tb.addWidget(self.btn_new)

            cmd_tb.addSeparator()

            self.act_cut = QToolButton()
            self.act_cut.setText("잘라내기")
            self.act_cut.setToolTip("선택 항목 잘라내기 (Ctrl+X)")
            self.act_cut.clicked.connect(self._shortcut_cut)
            cmd_tb.addWidget(self.act_cut)

            self.act_copy = QToolButton()
            self.act_copy.setText("복사")
            self.act_copy.setToolTip("선택 항목 복사 (Ctrl+C)")
            self.act_copy.clicked.connect(self._shortcut_copy)
            cmd_tb.addWidget(self.act_copy)

            self.act_paste = QToolButton()
            self.act_paste.setText("붙여넣기")
            self.act_paste.setToolTip("현재 활성 탭에 붙여넣기 (Ctrl+V)")
            self.act_paste.clicked.connect(self._shortcut_paste)
            cmd_tb.addWidget(self.act_paste)

            self.act_rename = QToolButton()
            self.act_rename.setText("이름 바꾸기")
            self.act_rename.setToolTip("선택 항목 이름 바꾸기 (F2)")
            self.act_rename.clicked.connect(self._shortcut_rename)
            cmd_tb.addWidget(self.act_rename)

            self.btn_send = QToolButton()
            self.btn_send.setText("다른 패널로 전송 ▼")
            self.btn_send.setToolTip("선택한 항목을 다른 패널(1~4번 창)로 즉시 복사하거나 이동합니다")
            self.btn_send.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
            self.send_menu = QMenu(self)
            self.send_menu.aboutToShow.connect(self._populate_send_menu)
            self.btn_send.setMenu(self.send_menu)
            cmd_tb.addWidget(self.btn_send)

            self.btn_archive = QToolButton()
            self.btn_archive.setText("압축/해제 ▼")
            self.btn_archive.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
            self.btn_archive.setToolTip("선택한 파일/폴더 압축(Alt+F5) 또는 압축 파일 풀기(Alt+F6)")
            self.btn_archive.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
            self.archive_menu = QMenu(self)
            self.archive_menu.aboutToShow.connect(self._populate_archive_menu)
            self.btn_archive.setMenu(self.archive_menu)
            cmd_tb.addWidget(self.btn_archive)

            self.btn_del = QToolButton()
            self.btn_del.setText("휴지통으로 이동…")
            self.btn_del.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
            self.btn_del.setToolTip("PyQuadDir 휴지통으로 이동 (Delete)")
            self.btn_del.clicked.connect(self._shortcut_delete)
            cmd_tb.addWidget(self.btn_del)

            for tb_btn in (
                self.act_cut,
                self.act_copy,
                self.act_paste,
                self.act_rename,
                self.btn_send,
                self.btn_archive,
                self.btn_del,
            ):
                tb_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)

            cmd_tb.addSeparator()

            self.btn_sort = QToolButton()
            self.btn_sort.setText("정렬 ▼")
            self.btn_sort.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
            self.btn_sort.setToolTip("현재 활성 탭의 정렬 기준·방향 및 분류(그룹화) 방법을 설정합니다")
            self.btn_sort.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
            self.sort_menu = QMenu(self)
            self.sort_menu.aboutToShow.connect(self._populate_sort_menu)
            self.btn_sort.setMenu(self.sort_menu)
            cmd_tb.addWidget(self.btn_sort)

            self.btn_view = QToolButton()
            self.btn_view.setText("보기 ▼")
            self.btn_view.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
            self.btn_view.setToolTip("다크·라이트 모드, 아이콘 크기와 목록 표시 설정")
            self.btn_view.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
            self.view_menu = QMenu(self)
            self.view_menu.aboutToShow.connect(self._populate_view_menu)
            self.btn_view.setMenu(self.view_menu)
            cmd_tb.addWidget(self.btn_view)

            cmd_tb.addSeparator()

            self.btn_layout_menu = QToolButton()
            self.btn_layout_menu.setText("레이아웃: 4분할 ▼")
            self.btn_layout_menu.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
            self.btn_layout_menu.setToolTip("화면 분할 레이아웃 전환 및 창 비율 균등화")
            self.btn_layout_menu.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
            self.layout_menu = QMenu(self)
            self._populate_layout_menu()
            self.btn_layout_menu.setMenu(self.layout_menu)
            cmd_tb.addWidget(self.btn_layout_menu)

            self.btn_board_1 = QToolButton()
            self.btn_board_1.setText("보드1 (#1~4)")
            self.btn_board_1.setCheckable(True)
            self.btn_board_1.setToolTip("보드 1 (#1~#4) 패널 보기 (Ctrl+`)")
            self.btn_board_1.clicked.connect(lambda: self.set_board(0))
            cmd_tb.addWidget(self.btn_board_1)

            self.btn_board_2 = QToolButton()
            self.btn_board_2.setText("보드2 (#5~8)")
            self.btn_board_2.setCheckable(True)
            self.btn_board_2.setToolTip("보드 2 (#5~#8) 패널 보기 (Ctrl+`)")
            self.btn_board_2.clicked.connect(lambda: self.set_board(1))
            cmd_tb.addWidget(self.btn_board_2)

            self.btn_drive_menu = QToolButton()
            self.btn_drive_menu.setText("드라이브 ▼")
            self.btn_drive_menu.setToolTip("연결된 모든 드라이브(C:, D:, G: 등) 목록과 남은 용량을 보고 이동합니다")
            self.btn_drive_menu.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
            self.drive_menu = QMenu(self)
            self.drive_menu.aboutToShow.connect(self._populate_drive_menu)
            self.btn_drive_menu.setMenu(self.drive_menu)
            cmd_tb.addWidget(self.btn_drive_menu)

            cmd_tb.addSeparator()

            self.btn_preview_toggle = QToolButton()
            self.btn_preview_toggle.setText("미리 보기")
            self.btn_preview_toggle.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
            self.btn_preview_toggle.setToolTip("우측 미리 보기 창 켜기/끄기 (이미지·HTML·Excel 표·문서 실시간 미리보기)")
            self.btn_preview_toggle.setCheckable(True)
            self.btn_preview_toggle.clicked.connect(lambda checked: self.toggle_inspector_pane("preview", checked))
            cmd_tb.addWidget(self.btn_preview_toggle)

            self.btn_details_toggle = QToolButton()
            self.btn_details_toggle.setText("세부 정보")
            self.btn_details_toggle.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
            self.btn_details_toggle.setToolTip("우측 세부 정보 창 켜기/끄기 (파일 상세 메타데이터 및 바이너리 헤더 진단)")
            self.btn_details_toggle.setCheckable(True)
            self.btn_details_toggle.clicked.connect(lambda checked: self.toggle_inspector_pane("details", checked))
            cmd_tb.addWidget(self.btn_details_toggle)

            self.btn_theme = QToolButton()
            self.btn_theme.setText("밝게" if self.dark_mode else "어둡게")
            self.btn_theme.setToolTip("다크 / 라이트 테마 전환")
            self.btn_theme.clicked.connect(self._toggle_theme)
            cmd_tb.addWidget(self.btn_theme)

            self.btn_version = QToolButton()
            self.btn_version.setText("버전정보")
            self.btn_version.setToolTip("현재 버전 및 공식 업데이트 확인")
            self.btn_version.clicked.connect(self.show_version_info)
            cmd_tb.addWidget(self.btn_version)

            self.addToolBarBreak(Qt.ToolBarArea.TopToolBarArea)
            self.fav_tb = QToolBar("즐겨찾기 전용 바")
            self.fav_tb.setObjectName("FavToolbar")
            self.fav_tb.setMovable(False)
            self.addToolBar(Qt.ToolBarArea.TopToolBarArea, self.fav_tb)
            self._rebuild_favorites_bar()

            central = QWidget()
            central_layout = QHBoxLayout(central)
            central_layout.setContentsMargins(6, 6, 6, 6)
            central_layout.setSpacing(6)
            self.setCentralWidget(central)

            self.main_splitter = QSplitter(Qt.Orientation.Vertical)
            self.top_splitter = QSplitter(Qt.Orientation.Horizontal)
            self.bottom_splitter = QSplitter(Qt.Orientation.Horizontal)
            for sp in (self.main_splitter, self.top_splitter, self.bottom_splitter):
                sp.setChildrenCollapsible(False)
                sp.setHandleWidth(5)

            # 4분할(Quad) 모드에서 위쪽(1·2번)과 아래쪽(3·4번) 좌우 분할선을 항상 동일 너비로 동기화
            self.main_splitter.splitterMoved.connect(self._remember_column_widths)
            self.top_splitter.splitterMoved.connect(self._on_top_splitter_moved)
            self.bottom_splitter.splitterMoved.connect(self._on_bottom_splitter_moved)
            for splitter in (self.main_splitter, self.top_splitter, self.bottom_splitter):
                splitter.splitterMoved.connect(self._remember_desktop_splits)

            central_layout.addWidget(self.main_splitter, stretch=1)

            self.inspector_pane = InspectorPane(self)
            self.inspector_pane.hide()
            central_layout.addWidget(self.inspector_pane)

            saved_pane_tabs = self.config.get("pane_tabs", [])
            saved_active_tabs = self.config.get("pane_active_tab_indices", [])
            saved_view_modes = self.config.get("pane_tab_view_modes", [])
            default_starts = get_initial_4_paths()

            self._dormant_host = QWidget(self)
            if hasattr(self._dormant_host, "hide"):
                self._dormant_host.hide()
            saved_extra = self.config.get("extra_panes", [])
            self._extra_pane_specs = []
            for extra_i in range(4):
                raw = saved_extra[extra_i] if isinstance(saved_extra, list) and extra_i < len(saved_extra) else None
                if isinstance(raw, dict):
                    raw_tabs = raw.get("tabs")
                    clean_tabs = [str(p) for p in raw_tabs if p] if isinstance(raw_tabs, list) else []
                    raw_tab_names = raw.get("tab_names")
                    self._extra_pane_specs.append({
                        "tabs": clean_tabs or [default_starts[extra_i]],
                        "active_tab": int(raw.get("active_tab", 0)) if str(raw.get("active_tab", 0)).lstrip("-").isdigit() else 0,
                        "view_modes": list(raw.get("view_modes", [])) if isinstance(raw.get("view_modes"), list) else [],
                        "name": str(raw.get("name", "") or ""),
                        "compact": bool(raw.get("compact", False)),
                        "tab_names": list(raw_tab_names) if isinstance(raw_tab_names, list) else [],
                    })
                else:
                    self._extra_pane_specs.append({
                        "tabs": [default_starts[extra_i]],
                        "active_tab": 0,
                        "view_modes": [],
                        "name": "",
                        "compact": False,
                        "tab_names": [],
                    })

            self.panes = []
            for i in range(4):
                init_tabs: List[str] = []
                if isinstance(saved_pane_tabs, list) and i < len(saved_pane_tabs):
                    candidate_list = saved_pane_tabs[i]
                    if isinstance(candidate_list, list):
                        for p_item in candidate_list:
                            restored = resolve_restorable_dir(str(p_item))
                            if restored:
                                init_tabs.append(restored)
                if not init_tabs:
                    init_tabs = [default_starts[i]]

                act_tab_idx = 0
                if isinstance(saved_active_tabs, list) and i < len(saved_active_tabs):
                    try:
                        act_tab_idx = int(saved_active_tabs[i])
                    except Exception:
                        act_tab_idx = 0

                v_modes: Optional[List[str]] = None
                if isinstance(saved_view_modes, list) and i < len(saved_view_modes):
                    if isinstance(saved_view_modes[i], list):
                        v_modes = [str(m) for m in saved_view_modes[i]]

                pane = ExplorerPane(
                    i,
                    self,
                    initial_tabs=init_tabs,
                    initial_active_tab=act_tab_idx,
                    initial_view_modes=v_modes,
                )
                pane.paneActivated.connect(self._set_active_pane)
                self.panes.append(pane)

            sb = QStatusBar()
            sb.setMinimumWidth(0)
            sb.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
            self.setStatusBar(sb)
            self.show_status_message(
                "준비 완료 — 종료 전 열어둔 모든 디렉터리와 탭 상태가 실시간으로 자동 저장 및 복원됩니다."
            )
            self._register_shortcuts()

        def check_for_updates(self) -> None:
            # User action only: open official release notes, never download/install.
            if not QDesktopServices.openUrl(QUrl(RELEASES_URL)):
                QMessageBox.warning(self, "업데이트 확인", "공식 릴리스 페이지를 열 수 없습니다.")

        def show_version_info(self) -> None:
            dialog = QDialog(self)
            dialog.setWindowTitle("버전정보")
            layout = QVBoxLayout(dialog)
            layout.addWidget(QLabel(f"{APP_NAME}\n현재 버전: {APP_VERSION}\n앱 소스 라이선스: MIT License", dialog))
            update_button = QPushButton("업데이트 확인", dialog)
            update_button.setToolTip("공식 GitHub 릴리스 페이지 열기 (자동 다운로드·설치 없음)")
            update_button.clicked.connect(self.check_for_updates)
            layout.addWidget(update_button)
            buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close, dialog)
            buttons.rejected.connect(dialog.reject)
            layout.addWidget(buttons)
            dialog.exec()

        def _refresh_toolbar_icons(self) -> None:
            dm = self.dark_mode
            if hasattr(self, "btn_find"):
                self.btn_find.setIcon(create_ui_icon("search", dm))
            if hasattr(self, "btn_stash"):
                self.btn_stash.setIcon(create_ui_icon("copy", dm))
            if hasattr(self, "metaObject"):
                self.btn_theme.setIcon(create_ui_icon("light" if dm else "dark", dm))
                for button, name in ((self.act_cut, "cut"), (self.act_copy, "copy"),
                                     (self.act_paste, "paste"), (self.act_rename, "rename")):
                    button.setIcon(create_ui_icon(name, dm))
            self.btn_new.setIcon(create_ui_icon("new", dm, 20))
            self.btn_archive.setIcon(create_ui_icon("archive", dm, 20))
            self.btn_del.setIcon(create_ui_icon("delete", dm, 20))
            self.btn_sort.setIcon(create_ui_icon("sort", dm, 20))
            self.btn_view.setIcon(create_ui_icon("view", dm, 20))
            self.btn_layout_menu.setIcon(create_ui_icon("4h" if self.current_layout_mode == "4h" else "layout", dm))
            self._populate_layout_menu()
            self.btn_preview_toggle.setIcon(create_ui_icon("preview", dm, 20))
            self.btn_details_toggle.setIcon(create_ui_icon("details", dm, 20))

        def _populate_archive_menu(self) -> None:
            self.archive_menu.clear()
            t = self.active_pane().current_tab()
            sel = t.selected_file_paths() if t else []
            if not sel or t is None:
                act_empty = self.archive_menu.addAction("먼저 압축하거나 해제할 파일/폴더를 선택하세요")
                act_empty.setEnabled(False)
                return

            first_name = Path(sel[0]).stem or Path(sel[0]).name or "archive"
            quick_zip = f"{first_name}.zip" if len(sel) == 1 else f"{Path(t.current_path).name or '묶음압축'}.zip"
            self.archive_menu.addSection(f"선택 항목 ({len(sel)}개) 압축하기")
            act_qzip = self.archive_menu.addAction(f"'{quick_zip}'(으)로 즉시 압축")
            act_qzip.triggered.connect(lambda: t.quick_compress_selected("zip"))
            act_qtgz = self.archive_menu.addAction(f"'{Path(quick_zip).stem}.tar.gz'(으)로 즉시 압축")
            act_qtgz.triggered.connect(lambda: t.quick_compress_selected("tar.gz"))
            act_cdlg = self.archive_menu.addAction("압축 파일 이름/포맷 지정하여 압축... (Alt+F5)")
            act_cdlg.triggered.connect(t.compress_selected_interactive)

            archives = [p for p in sel if is_archive_file(p)]
            if archives:
                self.archive_menu.addSeparator()
                self.archive_menu.addSection(f"압축 파일 ({len(archives)}개) 풀기")
                stem_sub = strip_archive_stem(archives[0])
                act_ex_sub = self.archive_menu.addAction(f"'{stem_sub}/' 하위 폴더에 압축 풀기 (권장, Alt+F6)")
                act_ex_sub.triggered.connect(lambda: t.extract_selected_archive(create_subfolder=True))
                act_ex_here = self.archive_menu.addAction("현재 폴더에 바로 압축 풀기")
                act_ex_here.triggered.connect(lambda: t.extract_selected_archive(create_subfolder=False))

                destinations = t._panel_destinations()
                if destinations:
                    sub = self.archive_menu.addMenu("다른 패널에 풀기")
                    for label, dest in destinations:
                        menu_action(sub, label, lambda path: t.extract_selected_archive(
                            dest_override=path, create_subfolder=True), dest)

        def _populate_send_menu(self) -> None:
            self.send_menu.clear()
            t = self.active_pane().current_tab()
            sel = list(t.selected_file_paths()) if t else []
            if not sel or t is None:
                act_empty = self.send_menu.addAction("먼저 전송할 파일이나 폴더를 선택하세요")
                act_empty.setEnabled(False)
                return

            destinations = t._panel_destinations()
            sibling_destinations = t._sibling_tab_destinations()
            if destinations or sibling_destinations:
                t._add_transfer_actions(
                    self.send_menu, sel, destinations, sibling_destinations=sibling_destinations
                )
            else:
                self.send_menu.addAction("전송할 수 있는 다른 탭이나 패널이 없습니다").setEnabled(False)

        def _populate_sort_menu(self) -> None:
            self.sort_menu.clear()
            t = self.active_pane().current_tab()
            curr_sort = t.sort_by if t else "name"
            curr_asc = t.sort_asc if t else True
            curr_group = t.group_by if t else "none"

            main_sorts = [
                ("name", "이름"),
                ("modified", "수정한 날짜"),
                ("type", "유형"),
                ("size", "크기"),
            ]
            for s_key, s_label in main_sorts:
                prefix = "● " if curr_sort == s_key else "    "
                act = self.sort_menu.addAction(f"{prefix}{s_label}")
                act.triggered.connect(lambda checked=False, k=s_key: self._set_active_sort(sort_by=k))

            more_menu = self.sort_menu.addMenu("    기타")
            for s_key, s_label in [("ext", "확장자"), ("created", "만든 날짜")]:
                prefix = "● " if curr_sort == s_key else "    "
                act = more_menu.addAction(f"{prefix}{s_label}")
                act.triggered.connect(lambda checked=False, k=s_key: self._set_active_sort(sort_by=k))

            self.sort_menu.addSeparator()
            act_asc = self.sort_menu.addAction(f"{'● ' if curr_asc else '    '}오름차순")
            act_desc = self.sort_menu.addAction(f"{'● ' if not curr_asc else '    '}내림차순")
            act_asc.triggered.connect(lambda: self._set_active_sort(ascending=True))
            act_desc.triggered.connect(lambda: self._set_active_sort(ascending=False))

            self.sort_menu.addSeparator()
            grp_menu = self.sort_menu.addMenu("    분류 방법")
            for g_key, g_label in [
                ("none", "없음 (기본)"),
                ("type", "유형별 그룹화"),
                ("modified", "수정한 날짜별 그룹화"),
                ("size", "크기별 그룹화"),
            ]:
                prefix = "● " if curr_group == g_key else "    "
                act_g = grp_menu.addAction(f"{prefix}{g_label}")
                act_g.triggered.connect(lambda checked=False, gk=g_key: self._set_active_group(gk))

        def _populate_view_menu(self) -> None:
            self.view_menu.clear()
            if hasattr(self, "metaObject"):
                from pyquaddir_controls import theme_choices
                theme_choices(self.view_menu, self, create_ui_icon)
            t = self.active_pane().current_tab()
            curr_mode = t.view_mode if t else self.default_view_mode

            for v_key, v_label, _ in VIEW_MODES_META:
                prefix = "● " if curr_mode == v_key else "    "
                act = self.view_menu.addAction(f"{prefix}{v_label}")
                act.triggered.connect(lambda checked=False, k=v_key: self._set_view_mode_From_menu(k))

            act_apply_all = self.view_menu.addAction("    현재 보기를 모든 패널에 적용")
            act_apply_all.triggered.connect(lambda: self._apply_view_mode_all_panes(curr_mode))

            self.view_menu.addSeparator()
            is_det = self.inspector_pane.isVisible() and self.inspector_pane.mode == "details"
            is_prv = self.inspector_pane.isVisible() and self.inspector_pane.mode == "preview"

            act_det_pane = self.view_menu.addAction(f"{'● ' if is_det else '    '}세부 정보 창")
            act_prv_pane = self.view_menu.addAction(f"{'● ' if is_prv else '    '}미리 보기 창")
            act_det_pane.triggered.connect(lambda: self.toggle_inspector_pane("details", not is_det))
            act_prv_pane.triggered.connect(lambda: self.toggle_inspector_pane("preview", not is_prv))

            act_fav_bar = self.view_menu.addAction("즐겨찾기 바 표시\tCtrl+Shift+B")
            act_fav_bar.setCheckable(True)
            act_fav_bar.setChecked(bool(self.favorites_visible))
            act_fav_bar.triggered.connect(
                lambda checked: self.toggle_favorites_bar(checked)
                if hasattr(self, "toggle_favorites_bar") else self._set_favorites_visible(checked)
            )

            self.view_menu.addSeparator()
            show_sub = self.view_menu.addMenu("    표시")

            act_icons = show_sub.addAction(f"{'● ' if self.show_icons else '    '}아이콘 및 썸네일 표시")
            act_icons.triggered.connect(self._toggle_show_icons)

            act_exts = show_sub.addAction(f"{'● ' if self.show_file_extensions else '    '}파일 확장명 표시")
            act_exts.triggered.connect(self._toggle_show_extensions)

            act_hidden = show_sub.addAction(f"{'● ' if self.show_hidden_files else '    '}숨긴 항목 표시")
            act_hidden.triggered.connect(self._toggle_hidden_files)

            show_sub.addSeparator()
            act_color = show_sub.addAction(f"{'● ' if self.color_filter_enabled else '    '}확장자별 색상 필터 켜기")
            act_color.triggered.connect(self._toggle_color_filter)

            act_color_cfg = show_sub.addAction("    확장자 색상 규칙 편집...")
            act_color_cfg.triggered.connect(self._open_color_rules_dialog)

        def _populate_layout_menu(self) -> None:
            self.layout_menu.clear()
            if hasattr(self, "presets"):
                self.layout_menu.addMenu(self.presets.menu)
                self.layout_menu.addSeparator()
            layouts_meta = [
                ("quad", "4분할 (2×2 격자)", "Ctrl+1"),
                ("4h", "4분할 (가로 한 줄)", ""),
                ("2h", "2분할 (좌/우)", "Ctrl+2"),
                ("2v", "2분할 (상/하)", "Ctrl+3"),
                ("3_left", "3분할 (좌1·우2)", "Ctrl+4"),
                ("3_top", "3분할 (상1·하2)", "Ctrl+5"),
                ("single", "1분할 (단일 최대화)", "Ctrl+6"),
                ("3x2", "6분할 (3×2 격자)", "Ctrl+7"),
                ("4x2", "8분할 (4×2 격자)", "Ctrl+8"),
            ]
            for mode_key, text_lbl, shortcut_str in layouts_meta:
                prefix = "● " if getattr(self, "current_layout_mode", "quad") == mode_key else "    "
                label = prefix + text_lbl
                act = self.layout_menu.addAction(f"{label}\t{shortcut_str}" if shortcut_str else label)
                if mode_key in ("quad", "4h") and hasattr(act, "setIcon"):
                    act.setIcon(create_ui_icon("4h" if mode_key == "4h" else "layout", self.dark_mode))
                if mode_key in ("4h", "3x2", "4x2"):
                    act.setEnabled(self.viewport_tier == "desktop")
                act.triggered.connect(lambda checked=False, m=mode_key: self.set_layout_mode(m, remember_desktop=True))

            self.layout_menu.addSeparator()
            act_eq = self.layout_menu.addAction("분할 창 비율 균등 정렬")
            act_eq.triggered.connect(self.equalize_splitters)

            self.layout_menu.addSeparator()
            self.layout_menu.addSection("창 크기")
            act_p360 = self.layout_menu.addAction("작은 창 (360×680)")
            act_p360.triggered.connect(lambda: self.apply_viewport_preset("mobile_360"))
            act_p780 = self.layout_menu.addAction("중간 창 (780×520)")
            act_p780.triggered.connect(lambda: self.apply_viewport_preset("mobile_780"))
            act_p1520 = self.layout_menu.addAction("큰 창 (1520×940)")
            act_p1520.triggered.connect(lambda: self.apply_viewport_preset("desktop_1520"))

        def _populate_drive_menu(self) -> None:
            self.drive_menu.clear()
            if hasattr(self, "jobs"):
                self.drive_menu.addAction("드라이브 읽는 중…").setEnabled(False)
                self.jobs.start(self, "drives", lambda stop, emit: get_mounted_drives(), None,
                                self._show_drives)
                return
            self._show_drives(get_mounted_drives())

        def _show_drives(self, drives):
            self.drive_menu.clear()
            if not drives:
                act = self.drive_menu.addAction("감지된 드라이브 없음")
                act.setEnabled(False)
                return

            for drv in drives:
                root = str(drv["root"])
                label = str(drv["label"])
                free_b = int(drv["free"])  # type: ignore[arg-type]
                total_b = int(drv["total"])  # type: ignore[arg-type]

                if total_b > 0:
                    pct_used = int(((total_b - free_b) / total_b) * 100)
                    text = f"{root} ({label})  —  여유 {format_size(free_b)} / {format_size(total_b)} ({pct_used}%)"
                else:
                    text = f"{root} ({label})"

                act = self.drive_menu.addAction(text)
                act.triggered.connect(lambda checked=False, r=root: self.active_pane().navigate_current_tab(r))

            self.drive_menu.addSeparator()
            new_tab_sub = self.drive_menu.addMenu("새 탭에서 드라이브 열기")
            for drv in drives:
                root = str(drv["root"])
                label = str(drv["label"])
                act_nt = new_tab_sub.addAction(f"{root} ({label})")
                act_nt.triggered.connect(lambda checked=False, r=root: self.active_pane().add_new_tab(r))

        def _rebuild_favorites_bar(self) -> None:
            self.fav_tb.clear()
            self.fav_tb.setObjectName("FavToolbar")

            if self.dark_mode:
                tb_style = (
                    "QToolBar#FavToolbar { background-color: #1E293B; border-bottom: 1px solid #334155; "
                    "spacing: 6px; padding: 4px 8px; }"
                )
                lbl_style = (
                    "color: #FBBF24; background: transparent; font-weight: 700; font-size: 12px; padding: 2px 6px;"
                )
                item_btn_style = (
                    "QToolButton { background-color: #0F172A; color: #F8FAFC; border: 1px solid #334155; "
                    "border-radius: 6px; padding: 4px 10px; font-weight: 600; font-size: 12px; } "
                    "QToolButton:hover { background-color: #2563EB; color: #FFFFFF; border: 1px solid #3B82F6; } "
                    "QToolButton:pressed { background-color: #1D4ED8; color: #FFFFFF; }"
                )
                act_btn_style = (
                    "QToolButton { background-color: #1E3A8A; color: #F8FAFC; border: 1px solid #3B82F6; "
                    "border-radius: 6px; padding: 4px 10px; font-weight: 700; font-size: 12px; } "
                    "QToolButton:hover { background-color: #2563EB; color: #FFFFFF; border: 1px solid #60A5FA; }"
                )
                sheet_btn_style = (
                    "QToolButton { background-color: #064E3B; color: #ECFDF5; border: 1px solid #059669; "
                    "border-radius: 6px; padding: 4px 10px; font-weight: 600; font-size: 12px; } "
                    "QToolButton:hover { background-color: #059669; color: #FFFFFF; border: 1px solid #34D399; }"
                )
            else:
                tb_style = (
                    "QToolBar#FavToolbar { background-color: #F1F5F9; border-bottom: 1px solid #CBD5E1; "
                    "spacing: 6px; padding: 4px 8px; }"
                )
                lbl_style = (
                    "color: #0F172A; background: transparent; font-weight: 700; font-size: 12px; padding: 2px 6px;"
                )
                item_btn_style = (
                    "QToolButton { background-color: #FFFFFF; color: #0F172A; border: 1px solid #CBD5E1; "
                    "border-radius: 6px; padding: 4px 10px; font-weight: 600; font-size: 12px; } "
                    "QToolButton:hover { background-color: #2563EB; color: #FFFFFF; border: 1px solid #1D4ED8; } "
                    "QToolButton:pressed { background-color: #1E40AF; color: #FFFFFF; }"
                )
                act_btn_style = (
                    "QToolButton { background-color: #EFF6FF; color: #1D4ED8; border: 1px solid #93C5FD; "
                    "border-radius: 6px; padding: 4px 10px; font-weight: 700; font-size: 12px; } "
                    "QToolButton:hover { background-color: #2563EB; color: #FFFFFF; border: 1px solid #1D4ED8; }"
                )
                sheet_btn_style = (
                    "QToolButton { background-color: #ECFDF5; color: #065F46; border: 1px solid #6EE7B7; "
                    "border-radius: 6px; padding: 4px 10px; font-weight: 600; font-size: 12px; } "
                    "QToolButton:hover { background-color: #059669; color: #FFFFFF; border: 1px solid #047857; }"
                )

            self.fav_tb.setStyleSheet(tb_style)

            lbl_fav = QLabel("  즐겨찾기: ")
            lbl_fav.setObjectName("FavTitleLabel")
            lbl_fav.setStyleSheet(lbl_style)
            self.fav_tb.addWidget(lbl_fav)
            if hasattr(self, "jobs"):
                shared = QToolButton()
                shared.setText("공유 문서함")
                shared.setToolTip("Google Drive 공유 문서함")
                shared.setStyleSheet(act_btn_style)
                shared.clicked.connect(lambda: self.open_shared())
                self.fav_tb.addWidget(shared)

            if not self.favorites:
                lbl_empty = QLabel("★ 자주 쓰는 폴더를 추가하거나 고정하세요")
                lbl_empty.setStyleSheet(
                    f"color: {'#94A3B8' if self.dark_mode else '#64748B'}; background: transparent; "
                    "font-size: 11.5px; padding: 2px 8px;"
                )
                self.fav_tb.addWidget(lbl_empty)
            from pyquaddir_work import favorite_kind

            for idx, fav in enumerate(self.favorites):
                name = fav.get("name", "폴더")
                path = fav.get("path", "")
                kind = favorite_kind(fav)
                is_sheet = kind in ("url", "gsheet")
                btn = QToolButton()
                btn.setObjectName("FavSheetButton" if is_sheet else "FavItemButton")
                btn.setText(name)
                btn.setCursor(Qt.CursorShape.PointingHandCursor)
                btn.setStyleSheet(sheet_btn_style if is_sheet else item_btn_style)
                if is_sheet:
                    btn.setToolTip(
                        f"{path}\n• 좌클릭: 기본 브라우저에서 열기\n• 우클릭: 브라우저 열기 · 링크 복사 · 즐겨찾기 삭제"
                    )
                else:
                    btn.setToolTip(
                        f"{path}\n• 좌클릭: 현재 활성 탭에서 이동\n• 우클릭: 새 탭으로 열기 또는 즐겨찾기 삭제"
                    )
                btn.clicked.connect(lambda checked=False, f=dict(fav): self.open_favorite(f))
                btn.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
                btn.customContextMenuRequested.connect(
                    lambda pos, i=idx, p=path, b=btn: self._show_fav_button_menu(b.mapToGlobal(pos), i, p)
                )
                self.fav_tb.addWidget(btn)

            self.fav_tb.addSeparator()
            btn_add_curr = QToolButton()
            btn_add_curr.setObjectName("FavActionBtn")
            btn_add_curr.setText("현재 폴더 추가")
            btn_add_curr.setCursor(Qt.CursorShape.PointingHandCursor)
            btn_add_curr.setStyleSheet(act_btn_style)
            btn_add_curr.setToolTip("현재 활성 패널의 폴더를 즐겨찾기 바에 즉시 추가합니다")
            btn_add_curr.clicked.connect(lambda: self.add_favorite(self.active_pane().current_path()))
            self.fav_tb.addWidget(btn_add_curr)

            btn_add_sheet = QToolButton()
            btn_add_sheet.setObjectName("FavAddSheetBtn")
            btn_add_sheet.setText("시트 추가")
            btn_add_sheet.setCursor(Qt.CursorShape.PointingHandCursor)
            btn_add_sheet.setStyleSheet(sheet_btn_style)
            btn_add_sheet.setToolTip("Google 시트 URL 또는 .gsheet 파일을 즐겨찾기 바에 추가합니다")
            btn_add_sheet.clicked.connect(self.add_gsheet_favorite)
            self.fav_tb.addWidget(btn_add_sheet)

            btn_manage_fav = QToolButton()
            btn_manage_fav.setObjectName("FavActionBtn")
            btn_manage_fav.setText("즐겨찾기 편집")
            btn_manage_fav.setCursor(Qt.CursorShape.PointingHandCursor)
            btn_manage_fav.setStyleSheet(act_btn_style)
            btn_manage_fav.setToolTip("즐겨찾기 폴더·Google 시트 목록을 추가·이름변경·순서조정·삭제합니다")
            btn_manage_fav.clicked.connect(self._open_favorites_dialog)
            self.fav_tb.addWidget(btn_manage_fav)

        def _show_fav_button_menu(self, global_pos: QPoint, fav_idx: int, path_str: str) -> None:
            from pyquaddir_work import favorite_kind, resolve_gsheet_url

            fav = self.favorites[fav_idx] if 0 <= fav_idx < len(self.favorites) else {"path": path_str}
            kind = favorite_kind(fav)
            menu = QMenu(self)
            if kind in ("url", "gsheet"):
                act_open = menu.addAction("기본 브라우저에서 열기")
                act_copy = menu.addAction("링크/경로 복사")
                act_folder = menu.addAction("파일 위치 폴더 열기") if kind == "gsheet" else None
                menu.addSeparator()
                act_remove = menu.addAction("이 즐겨찾기 삭제")

                chosen = menu.exec(global_pos)
                if chosen == act_open:
                    self.open_favorite(fav)
                elif chosen == act_copy:
                    copied = (resolve_gsheet_url(path_str) or path_str) if kind == "gsheet" else path_str
                    self.copy_paths([copied])
                elif act_folder is not None and chosen == act_folder:
                    self.active_pane().navigate_current_tab(str(Path(path_str).parent))
                elif chosen == act_remove and 0 <= fav_idx < len(self.favorites):
                    self.favorites.pop(fav_idx)
                    self._rebuild_favorites_bar()
                    self.save_config()
                return

            act_open = menu.addAction("현재 활성 탭에서 열기")
            act_new_tab = menu.addAction("활성 패널의 새 탭으로 열기")
            menu.addSeparator()
            act_remove = menu.addAction("이 즐겨찾기 삭제")

            chosen = menu.exec(global_pos)
            if chosen == act_open:
                self.active_pane().navigate_current_tab(path_str)
            elif chosen == act_new_tab:
                self.active_pane().add_new_tab(path_str)
            elif chosen == act_remove and 0 <= fav_idx < len(self.favorites):
                self.favorites.pop(fav_idx)
                self._rebuild_favorites_bar()
                self.save_config()

        def _fit_inspector_surface(self) -> None:
            # Preserve the explorer widgets, including selection and scroll.
            layout = self.centralWidget().layout()
            margins = layout.contentsMargins()
            available = self.centralWidget().contentsRect().width() - margins.left() - margins.right()
            narrow = self.width() < 760
            max_sidebar = available
            if self.current_layout_mode == "4h":
                visible_4h = [self.panes[i] for i in self.slot_map if 0 <= i < len(self.panes)]
                min_row = sum(p.minimumWidth() for p in visible_4h) + max(0, len(visible_4h) - 1) * self.main_splitter.handleWidth()
                max_sidebar = available - min_row - layout.spacing()
                narrow = max_sidebar < 320
            self.main_splitter.setVisible(self.inspector_pane.isHidden() or not narrow)
            button = getattr(self.inspector_pane, "wide_button", None)
            wide = button is not None and button.isChecked()
            if button is not None:
                button.setVisible(not narrow)
                button.setText("폭 줄이기" if wide else "넓게 보기")
            panel_width = min(760, max(360, available // 2)) if wide else 320
            self.inspector_pane.setFixedWidth(max(1, available) if narrow else min(max_sidebar, panel_width))

        def toggle_inspector_pane(self, mode: str, show: bool) -> None:
            if show:
                editor = getattr(self.inspector_pane, "doc_editor", None)
                if mode != self.inspector_pane.mode and editor is not None and not editor.request_leave():
                    self.btn_preview_toggle.setChecked(self.inspector_pane.mode == "preview")
                    self.btn_details_toggle.setChecked(self.inspector_pane.mode == "details")
                    return
                if hasattr(self.inspector_pane, "pin"):
                    self.inspector_pane.pin.setVisible(mode == "preview")
                    if mode != "preview":
                        self.inspector_pane.pin.setChecked(False)
                self.inspector_pane.set_mode(mode)
                self.inspector_pane.show()
                self._fit_inspector_surface()
                self.btn_preview_toggle.setChecked(mode == "preview")
                self.btn_details_toggle.setChecked(mode == "details")
                t = self.active_pane().current_tab()
                sel = t.selected_file_paths() if t else []
                self.inspector_pane.inspect_path(sel[0] if sel else (t.current_path if t else ""))
            else:
                self.close_inspector_pane()

        def close_inspector_pane(self) -> None:
            editor = getattr(self.inspector_pane, "doc_editor", None)
            if editor is not None and not editor.request_leave():
                self.btn_preview_toggle.setChecked(self.inspector_pane.mode == "preview")
                self.btn_details_toggle.setChecked(self.inspector_pane.mode == "details")
                return
            if hasattr(self.inspector_pane, "clear_document"):
                self.inspector_pane.clear_document()
                if hasattr(self, "jobs"):
                    self.jobs.cancel(self.inspector_pane, "preview")
            self.inspector_pane.hide()
            if hasattr(self.inspector_pane, "pin"):
                self.inspector_pane.pin.setChecked(False)
            self._fit_inspector_surface()
            self.btn_preview_toggle.setChecked(False)
            self.btn_details_toggle.setChecked(False)

        def on_active_selection_changed(self, first_selected_path: str) -> None:
            pin = getattr(self.inspector_pane, "pin", None)
            if self.inspector_pane.isVisible() and not (pin and pin.isChecked()):
                target = first_selected_path or self.active_pane().current_path()
                self.inspector_pane.inspect_path(target)

        def _set_active_sort(
            self, sort_by: Optional[str] = None, ascending: Optional[bool] = None
        ) -> None:
            t = self.active_pane().current_tab()
            if t:
                t.set_sort(sort_by=sort_by, ascending=ascending)

        def _set_active_group(self, group_by: str) -> None:
            t = self.active_pane().current_tab()
            if t:
                t.set_group_by(group_by)

        def _set_view_mode_From_menu(self, mode: str) -> None:
            self.default_view_mode = mode
            t = self.active_pane().current_tab()
            if t:
                t.set_view_mode(mode)
            self.save_config()

        def _apply_view_mode_all_panes(self, mode: str) -> None:
            self.default_view_mode = mode
            for pane in self.panes:
                for i in range(pane.tab_widget.count()):
                    w = pane.tab_widget.widget(i)
                    if isinstance(w, DirectoryTab):
                        w.set_view_mode(mode)
            self.save_config()

        def _toggle_show_icons(self) -> None:
            self.show_icons = not self.show_icons
            self.refresh_all_panes()
            self.save_config()

        def _toggle_show_extensions(self) -> None:
            self.show_file_extensions = not self.show_file_extensions
            self.refresh_all_panes()
            self.save_config()

        def _toggle_hidden_files(self) -> None:
            self.show_hidden_files = not self.show_hidden_files
            self.refresh_all_panes()
            self.save_config()

        def _toggle_color_filter(self) -> None:
            self.color_filter_enabled = not self.color_filter_enabled
            self.refresh_all_panes()
            self.save_config()

        def _create_file_in_active(self, default_name: str) -> None:
            t = self.active_pane().current_tab()
            if t:
                t.create_new_text_file(default_name)

        def _document_focused(self):
            pane = self.inspector_pane
            focus = QApplication.focusWidget()
            return (pane.isVisible() and focus and pane.isAncestorOf(focus)
                    and (not pane.replace_button.isHidden() or
                         Path(pane.current_target_path or "").suffix.lower() == ".pdf"))

        def open_replace(self, paths=None):
            from pyquaddir_replace_ui import ReplaceDialog
            if not paths:
                if self._document_focused():
                    self.inspector_pane.find_document()
                    return
                tab = self.active_pane().tab_widget.currentWidget()
                paths = tab.selected_file_paths() or [tab.current_path]
            dialog = ReplaceDialog(self, self, paths)
            dialog.exec()
            if dialog.changed:
                self.refresh_all_panes()
            dialog.deleteLater()

        def open_search(self):
            if self._document_focused():
                self.inspector_pane.find_document(False)
                return
            from pyquaddir_search import prompt
            prompt(self, globals())

        def step_search(self, amount):
            page = self.active_pane().tab_widget.currentWidget()
            if hasattr(page, "step"):
                page.step(amount)

        def cancel_current(self):
            if self.jobs.is_active(self, "preset"):
                self.jobs.cancel(self, "preset")
                self.show_status_message("프리셋 전환을 취소했습니다.", 4000)
                return
            page = self.active_pane().tab_widget.currentWidget()
            if hasattr(page, "filter_edit") and page.filter_edit.hasFocus() and page.filter_edit.text():
                page._on_filter_escaped()
                return
            if hasattr(page, "cancel_search"):
                page.cancel_search()
            else:
                self.jobs.cancel(page)
                self.jobs.cancel(self.inspector_pane)
                page._loading = False
                page._after_load = []
                self.show_status_message("작업 취소 · 지금까지 읽은 항목만 표시합니다.")

        def _register_shortcuts(self) -> None:
            if hasattr(self, "jobs"):
                QShortcut(QKeySequence("Esc"), self, activated=self.cancel_current)
                QShortcut(QKeySequence("Ctrl+F"), self, activated=self.open_search)
                QShortcut(QKeySequence("Ctrl+H"), self, activated=self.open_replace)
                QShortcut(QKeySequence("F3"), self, activated=lambda: self.step_search(1))
                QShortcut(QKeySequence("Shift+F3"), self, activated=lambda: self.step_search(-1))
            QShortcut(QKeySequence("Ctrl+1"), self, activated=lambda: self.set_layout_mode("quad"))
            QShortcut(QKeySequence("Ctrl+2"), self, activated=lambda: self.set_layout_mode("2h"))
            QShortcut(QKeySequence("Ctrl+3"), self, activated=lambda: self.set_layout_mode("2v"))
            QShortcut(QKeySequence("Ctrl+4"), self, activated=lambda: self.set_layout_mode("3_left"))
            QShortcut(QKeySequence("Ctrl+5"), self, activated=lambda: self.set_layout_mode("3_top"))
            QShortcut(QKeySequence("Ctrl+6"), self, activated=lambda: self.set_layout_mode("single"))
            QShortcut(QKeySequence("Ctrl+7"), self, activated=lambda: self.set_layout_mode("3x2"))
            QShortcut(QKeySequence("Ctrl+8"), self, activated=lambda: self.set_layout_mode("4x2"))
            QShortcut(QKeySequence("Ctrl+`"), self, activated=lambda: self.set_board(0 if self.active_board == 1 else 1))
            for _pi in range(8):
                QShortcut(QKeySequence(f"Ctrl+Alt+{_pi + 1}"), self, activated=lambda i=_pi: self.focus_logical_pane(i))

            QShortcut(QKeySequence("Ctrl+T"), self, activated=self._shortcut_new_tab)
            QShortcut(QKeySequence("Ctrl+W"), self, activated=self._shortcut_close_tab)
            QShortcut(QKeySequence("F5"), self, activated=self.refresh_all_panes)
            QShortcut(QKeySequence("F2"), self, activated=self._shortcut_rename)
            QShortcut(QKeySequence("Delete"), self, activated=self._shortcut_delete)
            QShortcut(QKeySequence("Shift+Delete"), self, activated=lambda: self._shortcut_delete(True))
            QShortcut(QKeySequence("Ctrl+Shift+N"), self, activated=self._shortcut_new_folder)
            QShortcut(QKeySequence("Ctrl+C"), self, activated=self._shortcut_copy)
            QShortcut(QKeySequence("Ctrl+X"), self, activated=self._shortcut_cut)
            QShortcut(QKeySequence("Ctrl+V"), self, activated=self._shortcut_paste)
            QShortcut(QKeySequence("Backspace"), self, activated=self._shortcut_up)
            QShortcut(QKeySequence("Alt+Left"), self, activated=self._shortcut_back)
            QShortcut(QKeySequence("Alt+Right"), self, activated=self._shortcut_forward)
            QShortcut(QKeySequence("Alt+Up"), self, activated=self._shortcut_up)
            QShortcut(QKeySequence("Alt+F5"), self, activated=self._shortcut_compress)
            QShortcut(QKeySequence("Alt+F6"), self, activated=self._shortcut_extract)

        def active_pane(self) -> ExplorerPane:
            return self.panes[self.active_pane_index]

        def _set_active_pane(self, index: int) -> None:
            if 0 <= index < len(self.panes):
                changed = index != self.active_pane_index
                self.active_pane_index = index
                for i, p in enumerate(self.panes):
                    p.set_active_visual(i == index)
                t = self.panes[index].current_tab()
                if t and self.inspector_pane.isVisible():
                    sel = t.selected_file_paths()
                    self.on_active_selection_changed(sel[0] if sel else t.current_path)
                if changed:
                    self.save_config()

        def _on_top_splitter_moved(self, pos: int, index: int) -> None:
            if self._syncing_splitters or self.current_layout_mode not in ("quad", "3x2", "4x2"):
                return
            self._syncing_splitters = True
            try:
                sizes = self.top_splitter.sizes()
                if len(sizes) >= 2 and self.bottom_splitter.count() == len(sizes):
                    self.bottom_splitter.setSizes(sizes)
            finally:
                self._syncing_splitters = False

        def _on_bottom_splitter_moved(self, pos: int, index: int) -> None:
            if self._syncing_splitters or self.current_layout_mode not in ("quad", "3x2", "4x2"):
                return
            self._syncing_splitters = True
            try:
                sizes = self.bottom_splitter.sizes()
                if len(sizes) >= 2 and self.top_splitter.count() == len(sizes):
                    self.top_splitter.setSizes(sizes)
            finally:
                self._syncing_splitters = False

        def resizeEvent(self, event) -> None:
            super().resizeEvent(event)
            if not getattr(self, "_is_initializing", False):
                self._apply_responsive_viewport(self.width())
                self._fit_inspector_surface()

        def _classify_viewport_tier(self, width_px: int) -> str:
            if width_px <= 520:
                return "mobile_portrait"
            if width_px <= 860:
                return "mobile_landscape"
            return "desktop"

        def _apply_responsive_viewport(self, width_px: int, force: bool = False) -> None:
            new_tier = self._classify_viewport_tier(width_px)
            tier_changed = (new_tier != self.viewport_tier) or force
            self.viewport_tier = new_tier
            if not tier_changed:
                return

            central_lay = self.centralWidget().layout() if self.centralWidget() else None
            if central_lay is not None:
                if new_tier == "mobile_portrait":
                    central_lay.setContentsMargins(2, 2, 2, 2)
                    central_lay.setSpacing(2)
                elif new_tier == "mobile_landscape":
                    central_lay.setContentsMargins(3, 3, 3, 3)
                    central_lay.setSpacing(4)
                else:
                    central_lay.setContentsMargins(6, 6, 6, 6)
                    central_lay.setSpacing(6)

            prev_init = self._is_initializing
            self._is_initializing = True
            try:
                if new_tier == "mobile_portrait":
                    if self.inspector_pane.isVisible():
                        self.close_inspector_pane()
                    self.fav_tb.hide()
                    self._set_toolbar_compact_mode("mobile_portrait")
                    self.set_layout_mode("single", remember_desktop=False)
                elif new_tier == "mobile_landscape":
                    if self.inspector_pane.isVisible() and width_px < 760:
                        self.close_inspector_pane()
                    self.fav_tb.hide()
                    self._set_toolbar_compact_mode("mobile_landscape")
                    self.landscape_pair_index = 1 if self.active_pane_index >= 2 else 0
                    self.set_layout_mode("2h", remember_desktop=False)
                else:
                    self.fav_tb.setVisible(bool(self.favorites_visible))
                    self._set_toolbar_compact_mode("desktop")
                    restore_mode = self.preferred_desktop_layout or "quad"
                    self.set_layout_mode(restore_mode, remember_desktop=False)
            finally:
                self._is_initializing = prev_init

            for pane in self.panes:
                pane.apply_responsive_mode(new_tier)

        def _set_toolbar_compact_mode(self, tier: str) -> None:
            style = (Qt.ToolButtonStyle.ToolButtonTextBesideIcon if tier == "desktop"
                     else Qt.ToolButtonStyle.ToolButtonIconOnly)
            if hasattr(self, "metaObject"):
                for button in (self.act_cut, self.act_copy, self.act_paste, self.act_rename):
                    button.setToolButtonStyle(style)
            if tier == "mobile_portrait":
                self.cmd_tb.setIconSize(QSize(16, 16))
                self.btn_new.setText("+")
                self.btn_new.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonIconOnly)
                self.act_cut.setText("잘라내기")
                self.act_copy.setText("복사")
                self.act_paste.setText("붙여넣기")
                self.act_rename.setText("이름")
                self.btn_send.setText("전송")
                self.btn_archive.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonIconOnly)
                self.btn_del.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonIconOnly)
                self.btn_sort.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonIconOnly)
                self.btn_view.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonIconOnly)
                self.btn_layout_menu.setText("분할")
                self.btn_layout_menu.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonIconOnly)
                self.btn_drive_menu.setText("드라이브")
                self.btn_preview_toggle.hide()
                self.btn_details_toggle.hide()
                self.btn_theme.setText("어둡게" if self.dark_mode else "밝게")
            elif tier == "mobile_landscape":
                self.cmd_tb.setIconSize(QSize(18, 18))
                self.btn_new.setText("생성▼")
                self.btn_new.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
                self.act_cut.setText("잘라내기")
                self.act_copy.setText("복사")
                self.act_paste.setText("붙임")
                self.act_rename.setText("이름")
                self.btn_send.setText("전송▼")
                self.btn_archive.setText("압축▼")
                self.btn_archive.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
                self.btn_del.setText("휴지통으로 이동…")
                self.btn_del.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonIconOnly)
                self.btn_sort.setText("정렬▼")
                self.btn_sort.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
                self.btn_view.setText("보기▼")
                self.btn_view.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
                self.btn_layout_menu.setText("화면▼")
                self.btn_layout_menu.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
                self.btn_drive_menu.setText("▼")
                self.btn_preview_toggle.show()
                self.btn_details_toggle.show()
                self.btn_preview_toggle.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonIconOnly)
                self.btn_details_toggle.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonIconOnly)
                self.btn_theme.setText("어둡게" if self.dark_mode else "밝게")
            else:
                self.cmd_tb.setIconSize(QSize(20, 20))
                self.btn_new.setText("새로 만들기 ▼")
                self.btn_new.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
                self.act_cut.setText("잘라내기")
                self.act_copy.setText("복사")
                self.act_paste.setText("붙여넣기")
                self.act_rename.setText("이름 바꾸기")
                self.btn_send.setText("다른 패널로 전송 ▼")
                self.btn_archive.setText("압축/해제 ▼")
                self.btn_archive.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
                self.btn_del.setText("휴지통으로 이동…")
                self.btn_del.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
                self.btn_sort.setText("정렬 ▼")
                self.btn_sort.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
                self.btn_view.setText("보기 ▼")
                self.btn_view.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
                self.btn_layout_menu.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
                self.btn_drive_menu.setText("드라이브 ▼")
                self.btn_preview_toggle.show()
                self.btn_details_toggle.show()
                self.btn_preview_toggle.setText("미리 보기")
                self.btn_preview_toggle.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
                self.btn_details_toggle.setText("세부 정보")
                self.btn_details_toggle.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
                self.btn_theme.setText("밝게" if self.dark_mode else "어둡게")

        def _switch_mobile_single_pane(self, pane_idx: int) -> None:
            self._set_active_pane(pane_idx)
            self.set_layout_mode("single", remember_desktop=False)

        def _switch_landscape_pane_pair(self, pair_idx: int) -> None:
            self.landscape_pair_index = pair_idx
            self._set_active_pane(pair_idx * 2)
            self.set_layout_mode("2h", remember_desktop=False)

        def apply_viewport_preset(self, preset_key: str) -> None:
            if self.isMaximized():
                self.showNormal()
            width, height = {"mobile_360": (360, 680), "mobile_780": (780, 520)}.get(preset_key, (1520, 940))
            self.resize(width, height)
            self._apply_responsive_viewport(self.width(), force=True)

        def set_layout_mode(
            self,
            mode: str,
            remember_desktop: bool = True,
            prev_slots: Optional[List[int]] = None,
        ) -> None:
            if getattr(self, "workspace_ui", None):
                self.workspace_ui.restore_focus()
            self.current_layout_mode = mode
            if remember_desktop and getattr(self, "viewport_tier", "desktop") == "desktop":
                if mode != self.preferred_desktop_layout:
                    self.desktop_splits = {}
                self.preferred_desktop_layout = mode
            short_names = {
                "quad": "4분할(2×2)",
                "4h": "가로 한 줄",
                "2h": "2분할(좌/우)",
                "2v": "2분할(상/하)",
                "3_left": "3분할(좌1·우2)",
                "3_top": "3분할(상1·하2)",
                "single": "1분할(단일)",
                "3x2": "6분할(3×2)",
                "4x2": "8분할(4×2)",
            }
            v_tier = getattr(self, "viewport_tier", "desktop")
            if v_tier == "mobile_portrait":
                self.btn_layout_menu.setText("분할")
            elif v_tier == "mobile_landscape":
                self.btn_layout_menu.setText("화면▼")
            else:
                self.btn_layout_menu.setText(f"레이아웃: {short_names.get(mode, '4분할')} ▼")
            self.btn_layout_menu.setIcon(create_ui_icon("4h" if mode == "4h" else "layout", self.dark_mode))
            self._populate_layout_menu()

            dormant = getattr(self, "_dormant_host", None)
            if hasattr(self, "setUpdatesEnabled"):
                self.setUpdatesEnabled(False)
            try:
                for p in self.panes:
                    p.setParent(dormant)
                    p.hide()
                self.top_splitter.setParent(dormant)
                self.bottom_splitter.setParent(dormant)

                if mode == "quad":
                    slots = list(getattr(self, "slot_map", [0, 1, 2, 3]))
                    if max(slots) >= len(self.panes):
                        self.ensure_pane(max(slots))
                    self.main_splitter.setOrientation(Qt.Orientation.Vertical)
                    self.top_splitter.setOrientation(Qt.Orientation.Horizontal)
                    self.bottom_splitter.setOrientation(Qt.Orientation.Horizontal)

                    self.top_splitter.addWidget(self.panes[slots[0]])
                    self.top_splitter.addWidget(self.panes[slots[1]])
                    self.bottom_splitter.addWidget(self.panes[slots[2]])
                    self.bottom_splitter.addWidget(self.panes[slots[3]])

                    self.main_splitter.addWidget(self.top_splitter)
                    self.main_splitter.addWidget(self.bottom_splitter)
                    self.top_splitter.show()
                    self.bottom_splitter.show()
                    for idx in slots:
                        self.panes[idx].show()

                elif mode == "3x2":
                    order = list(self.grid_order[:6])
                    self.ensure_pane(max(order))
                    self.main_splitter.setOrientation(Qt.Orientation.Vertical)
                    self.top_splitter.setOrientation(Qt.Orientation.Horizontal)
                    self.bottom_splitter.setOrientation(Qt.Orientation.Horizontal)
                    for idx in order[:3]:
                        self.top_splitter.addWidget(self.panes[idx])
                        self.panes[idx].show()
                    for idx in order[3:6]:
                        self.bottom_splitter.addWidget(self.panes[idx])
                        self.panes[idx].show()
                    self.main_splitter.addWidget(self.top_splitter)
                    self.main_splitter.addWidget(self.bottom_splitter)
                    self.top_splitter.show()
                    self.bottom_splitter.show()

                elif mode == "4x2":
                    order = list(self.grid_order[:8])
                    self.ensure_pane(7)
                    self.main_splitter.setOrientation(Qt.Orientation.Vertical)
                    self.top_splitter.setOrientation(Qt.Orientation.Horizontal)
                    self.bottom_splitter.setOrientation(Qt.Orientation.Horizontal)
                    for idx in order[:4]:
                        self.top_splitter.addWidget(self.panes[idx])
                        self.panes[idx].show()
                    for idx in order[4:8]:
                        self.bottom_splitter.addWidget(self.panes[idx])
                        self.panes[idx].show()
                    self.main_splitter.addWidget(self.top_splitter)
                    self.main_splitter.addWidget(self.bottom_splitter)
                    self.top_splitter.show()
                    self.bottom_splitter.show()

                elif mode == "4h":
                    slots = list(getattr(self, "slot_map", [0, 1, 2, 3]))
                    if max(slots) >= len(self.panes):
                        self.ensure_pane(max(slots))
                    self.main_splitter.setOrientation(Qt.Orientation.Horizontal)
                    for idx in slots:
                        self.main_splitter.addWidget(self.panes[idx])
                        self.panes[idx].show()

                elif mode == "2h":
                    self.main_splitter.setOrientation(Qt.Orientation.Horizontal)
                    idx_a = 2 if (v_tier == "mobile_landscape" and getattr(self, "landscape_pair_index", 0) == 1) else 0
                    pair = list(self.grid_order[idx_a : idx_a + 2])
                    if max(pair) >= len(self.panes):
                        self.ensure_pane(max(pair))
                    for idx in pair:
                        self.main_splitter.addWidget(self.panes[idx])
                        self.panes[idx].show()

                elif mode == "2v":
                    self.main_splitter.setOrientation(Qt.Orientation.Vertical)
                    pair = list(self.grid_order[:2])
                    if max(pair) >= len(self.panes):
                        self.ensure_pane(max(pair))
                    for idx in pair:
                        self.main_splitter.addWidget(self.panes[idx])
                        self.panes[idx].show()

                elif mode == "3_left":
                    self.main_splitter.setOrientation(Qt.Orientation.Horizontal)
                    self.bottom_splitter.setOrientation(Qt.Orientation.Vertical)
                    trio = list(self.grid_order[:3])
                    if max(trio) >= len(self.panes):
                        self.ensure_pane(max(trio))
                    self.bottom_splitter.addWidget(self.panes[trio[1]])
                    self.bottom_splitter.addWidget(self.panes[trio[2]])
                    self.main_splitter.addWidget(self.panes[trio[0]])
                    self.main_splitter.addWidget(self.bottom_splitter)
                    self.bottom_splitter.show()
                    for idx in trio:
                        self.panes[idx].show()

                elif mode == "3_top":
                    self.main_splitter.setOrientation(Qt.Orientation.Vertical)
                    self.bottom_splitter.setOrientation(Qt.Orientation.Horizontal)
                    trio = list(self.grid_order[:3])
                    if max(trio) >= len(self.panes):
                        self.ensure_pane(max(trio))
                    self.bottom_splitter.addWidget(self.panes[trio[1]])
                    self.bottom_splitter.addWidget(self.panes[trio[2]])
                    self.main_splitter.addWidget(self.panes[trio[0]])
                    self.main_splitter.addWidget(self.bottom_splitter)
                    self.bottom_splitter.show()
                    for idx in trio:
                        self.panes[idx].show()

                elif mode == "single":
                    self.main_splitter.setOrientation(Qt.Orientation.Horizontal)
                    self.ensure_pane(self.active_pane_index)
                    target_pane = self.panes[self.active_pane_index]
                    self.main_splitter.addWidget(target_pane)
                    target_pane.show()
            finally:
                if hasattr(self, "setUpdatesEnabled"):
                    self.setUpdatesEnabled(True)

            self._enforce_active_pane_visible(prev_slots)
            self._update_board_buttons()
            if self.inspector_pane.isVisible():
                self._fit_inspector_surface()
            self._restore_splitter_sizes()
            QTimer.singleShot(0, self._restore_splitter_sizes)
            self.save_config()

        def _remember_column_widths(self, pos: int, index: int) -> None:
            if self.current_layout_mode == "4h":
                widths = self.main_splitter.sizes()
                if len(widths) == 4 and min(widths) > 0:
                    # Store in memory during a drag. The normal session save writes it on exit.
                    self.four_column_widths = widths

        def _remember_desktop_splits(self, *_):
            if self.viewport_tier == "desktop" and self.current_layout_mode != "4h":
                self.desktop_splits = {
                    name: sp.sizes() for name, sp in self._splitters()
                    if sp.count() >= 2 and min(sp.sizes()) > 0
                }

        def _splitters(self):
            return (("main", self.main_splitter), ("top", self.top_splitter),
                    ("bottom", self.bottom_splitter))

        def _restore_splitter_sizes(self) -> None:
            if self.current_layout_mode == "4h":
                for i in range(4):
                    self.main_splitter.setStretchFactor(i, 1)
                self.main_splitter.setSizes(self.four_column_widths)
                return
            self._set_equal_sizes()
            if self.viewport_tier == "desktop" and isinstance(self.desktop_splits, dict):
                for name, sp in self._splitters():
                    sizes = self.desktop_splits.get(name)
                    if (sp.count() >= 2 and isinstance(sizes, list) and len(sizes) == sp.count()
                            and all(type(n) is int and 0 < n <= 100000 for n in sizes)):
                        sp.setSizes(sizes)

        def equalize_splitters(self) -> None:
            if getattr(self, "workspace_ui", None):
                self.workspace_ui.restore_focus()
            if self.current_layout_mode == "4h":
                self.four_column_widths = [1000] * 4
            elif self.viewport_tier == "desktop":
                self.desktop_splits = {}
            self._restore_splitter_sizes()
            self.save_config()

        def _set_equal_sizes(self) -> None:
            self._syncing_splitters = True
            try:
                total_w = max(1000, self.main_splitter.width())
                total_h = max(800, self.main_splitter.height())

                for sp in (self.main_splitter, self.top_splitter, self.bottom_splitter):
                    cnt = sp.count()
                    if cnt >= 2:
                        for idx in range(cnt):
                            sp.setStretchFactor(idx, 1)
                        total = total_h if sp.orientation() == Qt.Orientation.Vertical else total_w
                        base = total // cnt
                        parts = [base] * cnt
                        parts[-1] += total - base * cnt
                        sp.setSizes(parts)
            finally:
                self._syncing_splitters = False

        def open_favorite(self, fav: Dict[str, str]) -> None:
            from pyquaddir_work import favorite_kind, resolve_gsheet_url

            kind = favorite_kind(fav)
            target = str(fav.get("path") or "").strip()
            name = fav.get("name") or target
            if kind == "url":
                if QDesktopServices.openUrl(QUrl(target)):
                    self.show_status_message(f"브라우저에서 열기 · {name}", 3500)
                else:
                    QMessageBox.warning(self, "즐겨찾기", f"브라우저에서 열 수 없습니다.\n{target}")
            elif kind == "gsheet":
                url = resolve_gsheet_url(target)
                if url:
                    if QDesktopServices.openUrl(QUrl(url)):
                        self.show_status_message(f"Google 시트 열기 · {name}", 3500)
                    else:
                        QMessageBox.warning(self, "즐겨찾기", f"브라우저에서 열 수 없습니다.\n{url}")
                elif Path(target).exists():
                    open_path_with_os(target)
                    self.show_status_message(f"연결 앱에서 열기 · {name}", 3500)
                else:
                    QMessageBox.warning(self, "즐겨찾기", f"파일을 찾을 수 없습니다.\n{target}")
            else:
                self.active_pane().navigate_current_tab(target)

        def add_gsheet_favorite(self) -> None:
            from pyquaddir_work import parse_favorite_target

            raw_str, ok = QInputDialog.getText(
                self,
                "Google 시트 즐겨찾기 추가",
                "Google 시트 URL (https://docs.google.com/spreadsheets/d/...) 또는 .gsheet 파일 경로:",
            )
            if not (ok and raw_str.strip()):
                return
            raw = raw_str.strip()
            candidate = raw if raw.lower().startswith(("https://", "http://")) else normalize_user_input_path(raw)
            try:
                kind, _target, _name = parse_favorite_target(candidate)
                if kind not in ("url", "gsheet"):
                    raise ValueError("Google 시트 URL 또는 .gsheet 파일 경로를 입력하세요.")
            except ValueError as exc:
                QMessageBox.warning(self, "Google 시트 추가 오류", str(exc))
                return
            self.add_favorite(candidate)

        def add_favorite(self, path_str: str) -> None:
            from pyquaddir_work import favorite_kind, parse_favorite_target

            try:
                kind, norm, default_name = parse_favorite_target(path_str)
            except ValueError as exc:
                QMessageBox.warning(self, "즐겨찾기", str(exc))
                return
            dedup_key = norm.casefold() if kind == "url" else os.path.normcase(safe_norm_path(norm))
            for fav in self.favorites:
                f_kind = favorite_kind(fav)
                f_path = str(fav.get("path") or "")
                f_key = f_path.casefold() if f_kind == "url" else os.path.normcase(safe_norm_path(f_path))
                if f_key == dedup_key:
                    QMessageBox.information(self, "즐겨찾기", "이미 즐겨찾기에 등록된 항목입니다.")
                    return
            name, ok = QInputDialog.getText(
                self, "즐겨찾기 추가", "상단 즐겨찾기 바에 표시할 이름:", text=default_name
            )
            if ok and name.strip():
                self.favorites.append({"name": name.strip(), "path": norm, "kind": kind})
                self._rebuild_favorites_bar()
                self.save_config()

        def _open_favorites_dialog(self) -> None:
            dlg = FavoritesDialog(self.favorites, self)
            if dlg.exec() == QDialog.DialogCode.Accepted:
                self.favorites = dlg.favorites
                self._rebuild_favorites_bar()
                self.save_config()

        def get_color_for_entry(self, is_dir: bool, ext: str) -> Optional[QColor]:
            hex_c = match_color_hex(
                self.color_rules, self.dark_mode, self.color_filter_enabled, is_dir, ext
            )
            return QColor(hex_c) if hex_c else None

        def _open_color_rules_dialog(self) -> None:
            dlg = ColorRulesDialog(self.color_rules, self.dark_mode, self)
            if dlg.exec() == QDialog.DialogCode.Accepted:
                self.color_rules = dlg.rules
                self.refresh_all_panes()
                self.save_config()

        def set_clipboard_files(self, paths: List[str], mode: str) -> None:
            cleaned: List[str] = []
            seen: set[str] = set()
            for raw_p in list(paths):
                if not raw_p:
                    continue
                norm_p = safe_norm_path(str(raw_p))
                norm_key = os.path.normcase(norm_p)
                if norm_key not in seen:
                    seen.add(norm_key)
                    cleaned.append(norm_p)
            self.clipboard_paths = cleaned
            self.clipboard_mode = mode
            action_kr = "잘라내기(이동 대기)" if mode == "move" else "복사 대기"
            self.show_status_message(
                f"{len(cleaned)}개 항목 {action_kr} 설정됨 (Ctrl+V로 붙여넣기)", 4000
            )

        def refresh_all_panes(self) -> None:
            self._rebuild_favorites_bar()
            for pane in self.panes:
                pane.refresh_all_tabs()

        def _set_favorites_visible(self, visible: bool) -> None:
            self.favorites_visible = bool(visible)
            self.config["favorites_visible"] = self.favorites_visible
            self.fav_tb.setVisible(self.favorites_visible)
            self.save_config()

        @staticmethod
        def _build_app_palette(dark_mode: bool) -> QPalette:
            pal = QPalette()
            if dark_mode:
                bg, base, alt, surface = QColor("#0B1120"), QColor("#0F172A"), QColor("#131C31"), QColor("#1E293B")
                fg, dim, accent, link = QColor("#F8FAFC"), QColor("#94A3B8"), QColor("#2563EB"), QColor("#38BDF8")
            else:
                bg, base, alt, surface = QColor("#E2E8F0"), QColor("#FFFFFF"), QColor("#F8FAFC"), QColor("#F1F5F9")
                fg, dim, accent, link = QColor("#0F172A"), QColor("#64748B"), QColor("#2563EB"), QColor("#1D4ED8")
            pal.setColor(QPalette.ColorRole.Window, bg)
            pal.setColor(QPalette.ColorRole.WindowText, fg)
            pal.setColor(QPalette.ColorRole.Base, base)
            pal.setColor(QPalette.ColorRole.AlternateBase, alt)
            pal.setColor(QPalette.ColorRole.ToolTipBase, surface)
            pal.setColor(QPalette.ColorRole.ToolTipText, fg)
            pal.setColor(QPalette.ColorRole.Text, fg)
            pal.setColor(QPalette.ColorRole.Button, surface)
            pal.setColor(QPalette.ColorRole.ButtonText, fg)
            pal.setColor(QPalette.ColorRole.BrightText, QColor("#FFFFFF"))
            pal.setColor(QPalette.ColorRole.Highlight, accent)
            pal.setColor(QPalette.ColorRole.HighlightedText, QColor("#FFFFFF"))
            pal.setColor(QPalette.ColorRole.Link, link)
            pal.setColor(QPalette.ColorRole.PlaceholderText, dim)
            pal.setColor(QPalette.ColorGroup.Disabled, QPalette.ColorRole.Text, dim)
            pal.setColor(QPalette.ColorGroup.Disabled, QPalette.ColorRole.ButtonText, dim)
            pal.setColor(QPalette.ColorGroup.Disabled, QPalette.ColorRole.WindowText, dim)
            return pal

        def _apply_native_titlebar(self, widget: QWidget) -> None:
            if sys.platform != "win32" or widget is None or not hasattr(widget, "winId"):
                return
            try:
                import ctypes
                hwnd = int(widget.winId())
                val = ctypes.c_int(1 if self.dark_mode else 0)
                dwmapi = ctypes.windll.dwmapi
                for attr in (20, 19):  # DWMWA_USE_IMMERSIVE_DARK_MODE (Win11/Win10)
                    if dwmapi.DwmSetWindowAttribute(hwnd, attr, ctypes.byref(val), ctypes.sizeof(val)) == 0:
                        break
            except Exception:
                pass

        def apply_theme(self, mode: str) -> None:
            target = (mode == "dark")
            if target != self.dark_mode:
                self._toggle_theme()
            else:
                self._apply_theme()

        def _toggle_theme(self) -> None:
            self.dark_mode = not self.dark_mode
            self.btn_theme.setText("밝게" if self.dark_mode else "어둡게")
            self._apply_theme()
            self._refresh_toolbar_icons()
            self.refresh_all_panes()
            self.save_config()

        def copy_paths(self, paths):
            if not paths or not all(paths):
                return
            # Plain text replaces any pending file transfer, including a cut
            # started in a different tab. A subsequent paste must not move it.
            self.clipboard_paths.clear()
            self.clipboard_mode = "copy"
            QApplication.clipboard().setText("\n".join(paths))
            self.show_status_message(f"경로 {len(paths)}개를 복사했습니다.", 2500)

        def _shortcut_new_tab(self) -> None:
            p = self.active_pane()
            p.add_new_tab(p.current_path())

        def _shortcut_close_tab(self) -> None:
            p = self.active_pane()
            p.close_tab(p.tab_widget.currentIndex())

        def _is_text_input_focused(self) -> bool:
            fw = QApplication.focusWidget() if hasattr(QApplication, 'focusWidget') else None
            if fw is not None and isinstance(fw, (QLineEdit, QPlainTextEdit, QTextBrowser)):
                return True
            for pane in self.panes:
                tab = pane.current_tab()
                if tab is not None and (
                    tab.address_edit.hasFocus()
                    or tab.filter_edit.hasFocus()
                    or getattr(tab, "_handling_address_enter", False)
                ):
                    return True
            return False

        def _shortcut_rename(self) -> None:
            if self._is_text_input_focused():
                return
            t = self.active_pane().current_tab()
            if t:
                controller = getattr(self, "_addons_controller", None)
                if controller is not None and len(t.selected_file_paths()) >= 2:
                    controller.open_multi_rename()
                    return
                t.rename_selected_item()

        def _shortcut_delete(self, permanent=False) -> None:
            if self._is_text_input_focused():
                return
            t = self.active_pane().current_tab()
            if t:
                t.delete_selected_items(permanent)

        def _shortcut_new_folder(self) -> None:
            t = self.active_pane().current_tab()
            if t:
                t.create_new_folder()

        def _shortcut_copy(self) -> None:
            if self._is_text_input_focused():
                return
            t = self.active_pane().current_tab()
            if t:
                sel = t.selected_file_paths()
                if sel:
                    self.set_clipboard_files(sel, "copy")

        def _shortcut_cut(self) -> None:
            if self._is_text_input_focused():
                return
            t = self.active_pane().current_tab()
            if t:
                sel = t.selected_file_paths()
                if sel:
                    self.set_clipboard_files(sel, "move")

        def _shortcut_paste(self) -> None:
            if self._is_text_input_focused():
                return
            t = self.active_pane().current_tab()
            if t:
                t.paste_files_here()

        def _shortcut_up(self) -> None:
            if self._is_text_input_focused():
                return
            t = self.active_pane().current_tab()
            if t:
                t.go_up()

        def _shortcut_back(self) -> None:
            if self._is_text_input_focused():
                return
            t = self.active_pane().current_tab()
            if t:
                t.go_back()

        def _shortcut_forward(self) -> None:
            if self._is_text_input_focused():
                return
            t = self.active_pane().current_tab()
            if t:
                t.go_forward()

        def _shortcut_compress(self) -> None:
            t = self.active_pane().current_tab()
            if t:
                t.compress_selected_interactive()

        def _shortcut_extract(self) -> None:
            t = self.active_pane().current_tab()
            if t:
                t.extract_selected_archive(create_subfolder=True)

        def keyPressEvent(self, event) -> None:
            if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
                if self._is_text_input_focused():
                    event.accept()
                    return
                t = self.active_pane().current_tab()
                if t and not getattr(t, "_handling_address_enter", False):
                    t.activate_selected_or_current()
                    event.accept()
                    return
            super().keyPressEvent(event)

        def _apply_theme(self) -> None:
            if self.dark_mode:
                qss = """
                QMainWindow, QDialog { background-color: #0B1120; color: #F8FAFC; }
                QMenuBar { background-color: #1E293B; color: #F8FAFC; }
                QMenuBar::item:selected { background-color: #2563EB; color: #FFFFFF; }
                QLabel, QCheckBox, QRadioButton { color: #F8FAFC; background: transparent; }
                QToolBar { background-color: #1E293B; border-bottom: 1px solid #334155; spacing: 4px; padding: 2px 5px; }
                QToolBar#FavToolbar QLabel#FavTitleLabel { color: #FBBF24; font-weight: 700; font-size: 12px; }
                QToolBar#FavToolbar QToolButton#FavItemButton { background-color: #0F172A; color: #F8FAFC; border: 1px solid #334155; border-radius: 6px; padding: 4px 10px; font-weight: 600; font-size: 12px; }
                QToolBar#FavToolbar QToolButton#FavItemButton:hover { background-color: #2563EB; color: #FFFFFF; border: 1px solid #3B82F6; }
                QToolBar#FavToolbar QToolButton#FavActionBtn { background-color: #1E3A8A; color: #F8FAFC; border: 1px solid #3B82F6; border-radius: 6px; padding: 4px 10px; font-weight: 700; font-size: 12px; }
                QToolButton { background-color: transparent; color: #F8FAFC; border: 1px solid transparent; border-radius: 6px; padding: 3px 7px; font-size: 12px; font-weight: 600; }
                QToolButton:hover { background-color: #334155; border: 1px solid #475569; color: #FFFFFF; }
                QToolButton:checked { background-color: #2563EB; color: #FFFFFF; font-weight: bold; }
                QToolButton#StashToolbarBtn[hasItems="true"] { background-color: #1E3A8A; color: #FFFFFF; border: 1px solid #38BDF8; font-weight: 700; }
                QToolButton::menu-indicator { image: none; width: 0px; }
                QFrame#ExplorerPane, QFrame#InspectorPane { background-color: #1E293B; color: #F8FAFC; border: 1px solid #334155; border-radius: 8px; }
                QFrame#ExplorerPane[activePane="true"] { border: 2px solid #38BDF8; background-color: #1E293B; }
                QFrame#InspectorPane QLabel#InspectorTitleLabel { color: #38BDF8; font-weight: 700; font-size: 13px; background: transparent; }
                QFrame#InspectorPane QLabel#InspectorPreviewLabel { color: #E2E8F0; background-color: #0F172A; border: 1px solid #334155; border-radius: 6px; padding: 6px; }
                QFrame#InspectorPane QLabel#InspectorMetaLabel { color: #F8FAFC; background-color: #0F172A; border: 1px solid #334155; border-radius: 6px; padding: 8px; font-size: 12px; }
                QLabel#PaneBadge { background-color: #2563EB; color: #FFFFFF; font-weight: bold; border-radius: 4px; padding: 1px 6px; }
                QLabel#PaneTitlePath, QLabel#PaneSummaryLabel { color: #E2E8F0; font-size: 11px; padding: 2px 4px; background: transparent; }
                QLineEdit, QPlainTextEdit, QTextBrowser { placeholder-text-color: #A8B8CE; background-color: #0F172A; color: #F8FAFC; border: 1px solid #475569; border-radius: 6px; padding: 4px 8px; selection-background-color: #2563EB; selection-color: #FFFFFF; font-size: 12px; }
                QLineEdit:focus { border: 1px solid #38BDF8; background-color: #0B1120; color: #FFFFFF; }
                QTabWidget, QTabWidget::tab-bar, QTabBar { background-color: #0F172A; border: none; }
                QTabWidget::pane { border: 1px solid #334155; background-color: #0F172A; border-radius: 4px; }
                QTabBar::tab { background-color: #0F172A; color: #CBD5E1; border: 1px solid #334155; border-bottom: none; border-top-left-radius: 6px; border-top-right-radius: 6px; min-height: 28px; padding: 4px 10px 4px 12px; margin-right: 2px; font-size: 12.5px; font-weight: 600; }
                QTabBar::tab:hover { background-color: #1E293B; color: #FFFFFF; }
                QTabBar::tab:selected { background-color: #1E3A8A; color: #FFFFFF; border: 1px solid #38BDF8; border-top: 3px solid #38BDF8; border-bottom: 2px solid #38BDF8; font-weight: 700; }
                QTabBar::close-button { subcontrol-position: right; margin: 2px 4px 2px 2px; width: 16px; height: 16px; }
                QTabBar::scroller { width: 44px; }
                QTabBar QToolButton { padding: 0; margin: 0; background-color: #1E293B; color: #F8FAFC; border: 1px solid #475569; border-radius: 3px; }
                QTableView, QListWidget { background-color: #0F172A; alternate-background-color: #131C31; color: #F8FAFC; border: none; selection-background-color: #2563EB; selection-color: #FFFFFF; font-size: 12px; outline: none; }
                QTableWidget::item { padding: 4px 6px; }
                QTableWidget::item:hover, QListWidget::item:hover { background-color: #1E293B; border-radius: 5px; }
                QTableWidget::item:selected, QListWidget::item:selected { background-color: #2563EB; color: #FFFFFF; border-radius: 5px; }
                QHeaderView::section { background-color: #1E293B; color: #E2E8F0; border: none; border-right: 1px solid #334155; border-bottom: 1px solid #334155; padding: 2px 6px; font-weight: bold; font-size: 12px; }
                QSplitter::handle { background-color: #334155; }
                QSplitter::handle:hover { background-color: #38BDF8; }
                QScrollBar:vertical { background: #0F172A; width: 8px; margin: 2px 1px; }
                QScrollBar::handle:vertical { background: #475569; min-height: 28px; border-radius: 4px; }
                QScrollBar::handle:vertical:hover { background: #64748B; }
                QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0px; }
                QScrollBar:horizontal { background: #0F172A; height: 8px; margin: 1px 2px; }
                QScrollBar::handle:horizontal { background: #475569; min-width: 28px; border-radius: 4px; }
                QScrollBar::handle:horizontal:hover { background: #64748B; }
                QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal { width: 0px; }
                QStatusBar { background-color: #1E293B; color: #F8FAFC; border-top: 1px solid #334155; }
                QMenu { background-color: #1E293B; color: #F8FAFC; border: 1px solid #475569; padding: 4px; font-size: 12px; }
                QMenu::item { padding: 5px 22px 5px 12px; border-radius: 4px; }
                QMenu::item:selected { background-color: #2563EB; color: #FFFFFF; }
                """
            else:
                qss = """
                QMainWindow, QDialog { background-color: #E2E8F0; color: #0F172A; }
                QMenuBar { background-color: #FFFFFF; color: #0F172A; }
                QMenuBar::item:selected { background-color: #2563EB; color: #FFFFFF; }
                QLabel, QCheckBox, QRadioButton { color: #0F172A; background: transparent; }
                QToolBar { background-color: #FFFFFF; border-bottom: 1px solid #CBD5E1; spacing: 4px; padding: 2px 5px; }
                QToolBar#FavToolbar QLabel#FavTitleLabel { color: #0F172A; font-weight: 700; font-size: 12px; }
                QToolBar#FavToolbar QToolButton#FavItemButton { background-color: #FFFFFF; color: #0F172A; border: 1px solid #CBD5E1; border-radius: 6px; padding: 4px 10px; font-weight: 600; font-size: 12px; }
                QToolBar#FavToolbar QToolButton#FavItemButton:hover { background-color: #2563EB; color: #FFFFFF; border: 1px solid #1D4ED8; }
                QToolBar#FavToolbar QToolButton#FavActionBtn { background-color: #EFF6FF; color: #1E3A8A; border: 1px solid #93C5FD; border-radius: 6px; padding: 4px 10px; font-weight: 700; font-size: 12px; }
                QToolButton { background-color: transparent; color: #0F172A; border: 1px solid transparent; border-radius: 6px; padding: 3px 7px; font-size: 12px; font-weight: 600; }
                QToolButton:hover { background-color: #E2E8F0; border: 1px solid #CBD5E1; }
                QToolButton:checked { background-color: #2563EB; color: #FFFFFF; font-weight: bold; }
                QToolButton#StashToolbarBtn[hasItems="true"] { background-color: #1E3A8A; color: #FFFFFF; border: 1px solid #38BDF8; font-weight: 700; }
                QToolButton::menu-indicator { image: none; width: 0px; }
                QFrame#ExplorerPane, QFrame#InspectorPane { background-color: #FFFFFF; color: #0F172A; border: 1px solid #CBD5E1; border-radius: 8px; }
                QFrame#ExplorerPane[activePane="true"] { border: 2px solid #2563EB; background-color: #FFFFFF; }
                QFrame#InspectorPane QLabel#InspectorTitleLabel { color: #1E3A8A; font-weight: 700; font-size: 13px; background: transparent; }
                QFrame#InspectorPane QLabel#InspectorPreviewLabel { color: #1E293B; background-color: #F8FAFC; border: 1px solid #CBD5E1; border-radius: 6px; padding: 6px; }
                QFrame#InspectorPane QLabel#InspectorMetaLabel { color: #0F172A; background-color: #F8FAFC; border: 1px solid #CBD5E1; border-radius: 6px; padding: 8px; font-size: 12px; }
                QLabel#PaneBadge { background-color: #2563EB; color: #FFFFFF; font-weight: bold; border-radius: 4px; padding: 1px 6px; }
                QLabel#PaneTitlePath, QLabel#PaneSummaryLabel { color: #1E293B; font-size: 11px; padding: 2px 4px; background: transparent; }
                QLineEdit, QPlainTextEdit, QTextBrowser { placeholder-text-color: #52637A; background-color: #FFFFFF; color: #0F172A; border: 1px solid #94A3B8; border-radius: 6px; padding: 4px 8px; selection-background-color: #2563EB; selection-color: #FFFFFF; font-size: 12px; }
                QLineEdit:focus { border: 1px solid #2563EB; background-color: #FFFFFF; color: #0F172A; }
                QTabWidget, QTabWidget::tab-bar, QTabBar { background-color: #E2E8F0; border: none; }
                QTabWidget::pane { border: 1px solid #CBD5E1; background-color: #FFFFFF; border-radius: 4px; }
                QTabBar::tab { background-color: #E2E8F0; color: #334155; border: 1px solid #CBD5E1; border-bottom: none; border-top-left-radius: 6px; border-top-right-radius: 6px; min-height: 28px; padding: 4px 10px 4px 12px; margin-right: 2px; font-size: 12.5px; font-weight: 600; }
                QTabBar::tab:hover { background-color: #F1F5F9; color: #0F172A; }
                QTabBar::tab:selected { background-color: #FFFFFF; color: #1E3A8A; border: 1px solid #2563EB; border-top: 3px solid #2563EB; border-bottom: 2px solid #2563EB; font-weight: 700; }
                QTabBar::close-button { subcontrol-position: right; margin: 2px 4px 2px 2px; width: 16px; height: 16px; }
                QTabBar::scroller { width: 44px; }
                QTabBar QToolButton { padding: 0; margin: 0; background-color: #FFFFFF; color: #0F172A; border: 1px solid #CBD5E1; border-radius: 3px; }
                QTableView, QListWidget { background-color: #FFFFFF; alternate-background-color: #F8FAFC; color: #0F172A; border: none; selection-background-color: #2563EB; selection-color: #FFFFFF; font-size: 12px; outline: none; }
                QTableWidget::item { padding: 4px 6px; }
                QTableWidget::item:hover, QListWidget::item:hover { background-color: #EFF6FF; border-radius: 5px; }
                QTableWidget::item:selected, QListWidget::item:selected { background-color: #2563EB; color: #FFFFFF; border-radius: 5px; }
                QHeaderView::section { background-color: #F1F5F9; color: #1E293B; border: none; border-right: 1px solid #CBD5E1; border-bottom: 1px solid #CBD5E1; padding: 2px 6px; font-weight: bold; font-size: 12px; }
                QSplitter::handle { background-color: #CBD5E1; }
                QSplitter::handle:hover { background-color: #2563EB; }
                QScrollBar:vertical { background: #F1F5F9; width: 8px; margin: 2px 1px; }
                QScrollBar::handle:vertical { background: #CBD5E1; min-height: 28px; border-radius: 4px; }
                QScrollBar::handle:vertical:hover { background: #94A3B8; }
                QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0px; }
                QScrollBar:horizontal { background: #F1F5F9; height: 8px; margin: 1px 2px; }
                QScrollBar::handle:horizontal { background: #CBD5E1; min-width: 28px; border-radius: 4px; }
                QScrollBar::handle:horizontal:hover { background: #94A3B8; }
                QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal { width: 0px; }
                QStatusBar { background-color: #FFFFFF; color: #1E293B; border-top: 1px solid #CBD5E1; }
                QMenu { background-color: #FFFFFF; color: #0F172A; border: 1px solid #CBD5E1; padding: 4px; font-size: 12px; }
                QMenu::item { padding: 5px 22px 5px 12px; border-radius: 4px; }
                QMenu::item:selected { background-color: #2563EB; color: #FFFFFF; }
                """
            inst = QApplication.instance() if hasattr(QApplication, "instance") else None
            if inst is not None and hasattr(inst, "setPalette"):
                inst.setPalette(self._build_app_palette(self.dark_mode))
            self.setStyleSheet(qss + "QToolBar QToolButton { min-height: 22px; }")
            self._apply_native_titlebar(self)
            if hasattr(self, "inspector_pane"):
                self.inspector_pane.apply_theme(self.dark_mode)
            self._rebuild_favorites_bar()

    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    app.setApplicationName("PyQuadDir Desktop Explorer")
    font = QFont("Malgun Gothic", 9) if platform.system() == "Windows" else QFont("Sans Serif", 10)
    app.setFont(font)

    win = QDirMainWindow()
    restore_without_focus = os.environ.pop("QDIR_RESTORE_NO_ACTIVATE", "") == "1"
    if restore_without_focus:
        win.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
    geom = win.config.get("window_geometry")
    if isinstance(geom, list) and len(geom) >= 5 and bool(geom[4]):
        win.showMaximized()
    else:
        win.show()
    if restore_without_focus:
        QTimer.singleShot(0, lambda: win.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, False))
    if getattr(sys, "_qdir_self_test_gui", False):
        def _finish_self_test() -> None:
            win._restore_splitter_sizes()
            win._is_initializing = False
            status = 0
            if is_isolated_profile_active():
                win.save_config()
                if hasattr(win, "metaObject"):
                    try:
                        from pyquaddir_addons import CompareOptions, compare_directories
                        from pyquaddir_folder_compare import open_pair_diff

                        with tempfile.TemporaryDirectory(prefix="pyquaddir-gui-") as folder:
                            root = Path(folder)
                            left, right = root / "left", root / "right"
                            left.mkdir()
                            right.mkdir()
                            if getattr(sys, "_qdir_self_test_menu", False):
                                from pyquaddir_menu_selftest import verify_menu_actions

                                profile = get_active_profile_dir()
                                report = verify_menu_actions(win, root, snapshot=profile / "menu-context.png")
                                (profile / "menu-selftest.json").write_text(
                                    json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
                                )
                            viewer_sample = getattr(sys, "_qdir_viewer_sample", None)
                            if viewer_sample:
                                from pyquaddir_menu_selftest import wait_for_jobs
                                from PyQt6.QtCore import QEventLoop
                                from PyQt6.QtGui import QFontDatabase
                                profile = get_active_profile_dir()
                                for font in ("malgun", "malgunbd", "segoeui", "seguisym"):
                                    file = Path(os.environ.get("WINDIR", ".")) / "Fonts" / (font + ".ttf")
                                    if file.is_file():
                                        QFontDatabase.addApplicationFont(str(file))
                                dialog = BuiltinFileViewerDialog(viewer_sample, win.active_pane().current_tab())
                                dialog.show()
                                try:
                                    wait_for_jobs(win, 150)
                                    surface = dialog.viewer.rich
                                    if surface is None:
                                        raise RuntimeError(dialog.viewer.img_label.text())
                                    loop = QEventLoop()
                                    QTimer.singleShot(350, loop.quit)
                                    loop.exec()
                                    if not dialog.grab().save(str(profile / "viewer.png")):
                                        raise RuntimeError("뷰어 화면을 기록할 수 없습니다.")
                                    pages = surface.doc.pageCount() if surface.doc else 0
                                    info = dict(kind=surface.kind, pages=pages, message=surface.note.text())
                                    (profile / "viewer.json").write_text(json.dumps(info, ensure_ascii=False), encoding="utf8")
                                    if surface.ext in (".pptx", ".docx", ".pdf", ".html", ".css") and not pages:
                                        raise RuntimeError(surface.note.text())
                                finally:
                                    dialog.reject()
                            note = left / "문서.txt"
                            note.write_text("원문", encoding="utf-8")
                            (right / note.name).write_text("대조", encoding="utf-8")
                            inspector = win.inspector_pane
                            inspector.inspect_path(str(note))
                            editor = inspector.doc_editor
                            editor.edit_button.click()
                            editor.editor.setPlainText("수정")
                            editor.save_button.click()
                            if note.read_text(encoding="utf-8") != "수정":
                                raise RuntimeError("문서 저장 확인 실패")
                            from pyquaddir_replace_ui import ReplaceDialog
                            from pyquaddir_menu_selftest import wait_for_jobs
                            batch = ReplaceDialog(win, win, [note])
                            batch.find.setText("수정")
                            batch.to.setText("변경")
                            batch.run()
                            wait_for_jobs(win)
                            batch.apply(False)
                            wait_for_jobs(win)
                            checked_copy = left / "문서_수정.txt"
                            if checked_copy.read_text(encoding="utf8") != "변경" or note.read_text(encoding="utf8") != "수정":
                                raise RuntimeError("문서 바꾸기 사본 확인 실패")
                            checked_copy.unlink()
                            batch.deleteLater()
                            from pyquaddir_review import Collections, Comparison
                            work = win.file_work
                            work.add([note, right / note.name])
                            basket = Collections(work, 0)
                            basket.show()
                            if basket.tree.topLevelItemCount() < 2:
                                raise RuntimeError("작업 바구니 확인 실패")
                            basket.reject()
                            diff = Comparison(win, win, [note, right / note.name])
                            diff.show()
                            wait_for_jobs(win)
                            if [side.toPlainText().splitlines()[-1] for side in diff.sides] != ["수정", "대조"]:
                                raise RuntimeError("문서 본문 비교 확인 실패")
                            diff.reject()
                            stage = root / "copies"
                            stage.mkdir()
                            work.queue.enqueue([note], stage, "copy")
                            wait_for_jobs(win)
                            work.queue.hide()
                            record = work.store.trash(stage / note.name)
                            work.recover(record)
                            wait_for_jobs(win)
                            if not record.get("done") or (stage / note.name).read_bytes() != note.read_bytes():
                                raise RuntimeError("전송 및 휴지통 복구 확인 실패")
                            result = compare_directories(str(left), str(right), CompareOptions(verify_sha256=True))
                            dialog = open_pair_diff(win, result, result.entries[0], dark_mode=win.dark_mode)
                            patch = dialog.diff_bundle.get("unified_diff_text", "")
                            dialog.close()
                            if "-수정" not in patch or "+대조" not in patch:
                                raise RuntimeError("파일 변경점 확인 실패")
                            sample = getattr(sys, "_qdir_hwp_sample", None)
                            if sample:
                                from pyquaddir_hwp_preview import save_legacy_replacement_copy
                                source, old, new = sample
                                copy_path = save_legacy_replacement_copy(source, root / "수정 사본.hwp", old, new)
                                inspector.inspect_path(str(copy_path))
                                from pyquaddir_menu_selftest import wait_for_jobs
                                wait_for_jobs(win)
                                if new not in inspector.text_preview.toPlainText():
                                    raise RuntimeError("HWP 사본 미리 보기 확인 실패")
                            if len(win.workspace_ui.snapshot()["panes"]) != len(win.panes):
                                raise RuntimeError("패널 세션 확인 실패")
                    except Exception:
                        import traceback
                        if sys.stderr is not None:
                            traceback.print_exc(file=sys.stderr)
                        status = 1
            win.close()
            app.exit(status)
        QTimer.singleShot(180, _finish_self_test)
    status = app.exec()
    # Tear down the widget tree while the QApplication and its platform
    # integration still exist, before SystemExit releases the Python frames.
    if hasattr(win, "metaObject"):
        from PyQt6 import sip
        if not sip.isdeleted(win):
            sip.delete(win)
    sys.exit(status)


# ===========================================================================
# 2. 내장 Tkinter (ttk) 폴백 엔진 (Google Drive G: 및 file:/// 호환)
# ===========================================================================
def run_tkinter_app() -> None:
    import tkinter as tk
    from tkinter import messagebox, simpledialog, ttk

    class TkDirectoryTab(ttk.Frame):
        def __init__(self, parent_notebook: ttk.Notebook, app: "TkQDirApp", pane_idx: int, initial_path: str):
            super().__init__(parent_notebook)
            self.app = app
            self.pane_idx = pane_idx
            self.current_path = safe_norm_path(initial_path) if os.path.isdir(initial_path) else str(Path.home())
            self.history: List[str] = [self.current_path]
            self.history_idx: int = 0

            self._build_ui()
            self.refresh()

        def _build_ui(self) -> None:
            nav = ttk.Frame(self)
            nav.pack(fill=tk.X, padx=3, pady=3)

            ttk.Button(nav, text="←", width=3, command=self.go_back).pack(side=tk.LEFT, padx=1)
            ttk.Button(nav, text="→", width=3, command=self.go_forward).pack(side=tk.LEFT, padx=1)
            ttk.Button(nav, text="↑", width=3, command=self.go_up).pack(side=tk.LEFT, padx=1)
            ttk.Button(nav, text="새로", width=4, command=self.refresh).pack(side=tk.LEFT, padx=1)

            self.addr_var = tk.StringVar(value=self.current_path)
            self.addr_entry = ttk.Entry(nav, textvariable=self.addr_var)
            self.addr_entry.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=3)
            self.addr_entry.bind("<FocusIn>", lambda e: self.app.set_active_pane(self.pane_idx))
            self.addr_entry.bind("<Return>", self._on_address_return)
            self.addr_entry.bind("<KP_Enter>", self._on_address_return)
            self.addr_entry.bind("<Escape>", self._on_address_escape)

            ttk.Button(nav, text="추가", width=3, command=lambda: self.app.add_favorite(self.current_path)).pack(side=tk.LEFT, padx=1)

            self.filter_var = tk.StringVar()
            self.filter_var.trace_add("write", lambda *_: self.refresh())
            self.filter_entry = ttk.Entry(nav, textvariable=self.filter_var, width=14)
            self.filter_entry.pack(side=tk.LEFT, padx=2)
            self.filter_entry.bind("<FocusIn>", lambda e: self.app.set_active_pane(self.pane_idx))
            self.filter_entry.bind("<Return>", self._on_filter_return)
            self.filter_entry.bind("<KP_Enter>", self._on_filter_return)

            tree_frame = ttk.Frame(self)
            tree_frame.pack(fill=tk.BOTH, expand=True, padx=3, pady=1)

            cols = ("name", "size", "type", "modified")
            self.tree = ttk.Treeview(tree_frame, columns=cols, show="headings", selectmode="extended")
            self.tree.heading("name", text="이름")
            self.tree.heading("size", text="크기")
            self.tree.heading("type", text="유형")
            self.tree.heading("modified", text="수정한 날짜")

            self.tree.column("name", width=220, stretch=True)
            self.tree.column("size", width=85, anchor=tk.E, stretch=False)
            self.tree.column("type", width=90, stretch=False)
            self.tree.column("modified", width=130, stretch=False)

            vsb = ttk.Scrollbar(tree_frame, orient="vertical", command=self.tree.yview)
            self.tree.configure(yscrollcommand=vsb.set)
            self.tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
            vsb.pack(side=tk.RIGHT, fill=tk.Y)

            self.summary_var = tk.StringVar(value="")
            ttk.Label(self, textvariable=self.summary_var, width=1, anchor="w").pack(fill=tk.X, padx=4, pady=2)

            self.tree.bind("<FocusIn>", lambda e: self.app.set_active_pane(self.pane_idx))
            self.tree.bind("<Double-1>", self._on_double_click)
            self.tree.bind("<Return>", self._on_enter_key)
            self.tree.bind("<KP_Enter>", self._on_enter_key)
            self.tree.bind("<BackSpace>", lambda e: self.go_up())
            self._sweep_anchor_iid: Optional[str] = None
            self._drag_mode_tk: str = "none"
            self._drag_paths_tk: List[str] = []
            self._press_pos_tk: Optional[Tuple[int, int]] = None
            self._pressed_iid_tk: Optional[str] = None
            self._did_drag_tk: bool = False
            self.tree.bind("<ButtonPress-1>", self._on_drag_start)
            self.tree.bind("<B1-Motion>", self._on_drag_motion)
            self.tree.bind("<ButtonRelease-1>", self._on_drag_drop)
            self.tree.bind("<Button-3>", self._on_right_click)
            self.tree.bind("<Control-a>", self._on_select_all)
            self.tree.bind("<Control-A>", self._on_select_all)
            self.tree.bind("<Control-MouseWheel>", self._on_ctrl_wheel)
            self.tree.bind("<<TreeviewSelect>>", self._unselect_parent_if_multi)

        def _on_ctrl_wheel(self, event) -> str:
            step = 1 if event.delta > 0 else -1
            self.app.step_font_zoom(step)
            return "break"

        def _on_select_all(self, event) -> str:
            items = [i for i in self.tree.get_children() if i != "..parent.."]
            self.tree.selection_set(items)
            return "break"

        def _unselect_parent_if_multi(self, event) -> None:
            sel = list(self.tree.selection())
            if len(sel) > 1 and "..parent.." in sel:
                sel.remove("..parent..")
                self.tree.selection_set(sel)

        def _on_address_return(self, event=None) -> str:
            self.app.set_active_pane(self.pane_idx)
            raw_text = self.addr_var.get()
            if not _clean_raw_path_text(raw_text):
                self.addr_var.set(self.current_path)
                return "break"
            if self.navigate_to(raw_text, record=True, activate_file=False):
                self.tree.focus_set()
            return "break"

        def _on_address_escape(self, event=None) -> str:
            self.addr_var.set(self.current_path)
            self.tree.focus_set()
            return "break"

        def _on_filter_return(self, event=None) -> str:
            self.tree.focus_set()
            return "break"

        def select_specific_file(self, target_file_path: str) -> bool:
            norm_target = safe_norm_path(target_file_path).casefold()
            if self.filter_var.get().strip():
                target_name_cf = Path(target_file_path).name.casefold()
                if self.filter_var.get().strip().casefold() not in target_name_cf:
                    self.filter_var.set("")
            for iid in self.tree.get_children():
                if iid != "..parent.." and safe_norm_path(str(iid)).casefold() == norm_target:
                    self.tree.selection_set([iid])
                    self.tree.focus(iid)
                    self.tree.see(iid)
                    return True
            return False

        def navigate_to(
            self,
            path_str: str,
            record: bool = True,
            activate_file: bool = False,
            allow_missing_file_parent: bool = True,
        ) -> bool:
            resolved = resolve_address_bar_target(
                path_str,
                allow_missing_file_parent=allow_missing_file_parent,
            )
            kind = str(resolved["kind"])
            decoded_str = str(resolved["normalized_input"])

            if kind == "empty":
                self.addr_var.set(self.current_path)
                return False

            if kind == "existing_file":
                parent_norm = str(resolved["target_dir"])
                file_norm = str(resolved["select_file"])
                if self.navigate_to(
                    parent_norm,
                    record=record,
                    activate_file=False,
                    allow_missing_file_parent=False,
                ):
                    self.select_specific_file(file_norm)
                    if activate_file:
                        self._activate_file(file_norm)
                    return True
                return False

            if kind == "missing_file_in_existing_dir":
                parent_norm = str(resolved["target_dir"])
                missing_name = str(resolved["missing_leaf_name"])
                if self.navigate_to(
                    parent_norm,
                    record=record,
                    activate_file=False,
                    allow_missing_file_parent=False,
                ):
                    self.summary_var.set(
                        f"'{missing_name}' 파일이 아직 없어 상위 폴더('{parent_norm}')로 이동했습니다."
                    )
                    return True
                return False

            if kind != "dir":
                messagebox.showwarning("경로 오류", f"폴더나 파일을 찾을 수 없습니다:\n{decoded_str}")
                self.addr_var.set(self.current_path)
                return False

            self.current_path = str(resolved["target_dir"])
            self.addr_var.set(self.current_path)
            if record:
                self.history = self.history[: self.history_idx + 1]
                if not self.history or self.history[-1] != self.current_path:
                    self.history.append(self.current_path)
                self.history_idx = len(self.history) - 1
            self.refresh()
            self.app.update_tab_title(self.pane_idx, self)
            self.app.save_config()
            return True

        def _activate_file(self, file_path: str) -> None:
            diag = diagnose_file_health(file_path)
            if diag["status"] != "ok":
                messagebox.showwarning(str(diag["title"]), str(diag["detail"]))
                return
            open_path_with_os(file_path)

        def go_back(self) -> None:
            if self.history_idx > 0:
                self.history_idx -= 1
                self.navigate_to(self.history[self.history_idx], record=False)

        def go_forward(self) -> None:
            if self.history_idx < len(self.history) - 1:
                self.history_idx += 1
                self.navigate_to(self.history[self.history_idx], record=False)

        def go_up(self) -> None:
            p = Path(self.current_path)
            parent_norm = safe_norm_path(str(p.parent))
            if parent_norm != self.current_path:
                self.navigate_to(parent_norm)

        def refresh(self) -> None:
            for item in self.tree.get_children():
                self.tree.delete(item)

            p = Path(self.current_path)
            kw = self.filter_var.get().strip().lower()

            if safe_norm_path(str(p.parent)) != self.current_path:
                self.tree.insert("", tk.END, iid="..parent..", values=(".. (상위 폴더)", "", "상위 폴더", ""), tags=("parent",))

            entries: List[os.DirEntry] = []
            try:
                with os.scandir(p) as it:
                    for e in it:
                        if kw and kw not in e.name.lower():
                            continue
                        entries.append(e)
            except Exception as exc:
                self.summary_var.set(f"접근 불가: {exc}")
                return

            entries.sort(key=lambda x: (not x.is_dir(follow_symlinks=False), x.name.lower()))
            dir_cnt, file_cnt, total_b = 0, 0, 0

            for e in entries:
                is_dir = e.is_dir(follow_symlinks=False)
                ext = "" if is_dir else Path(e.name).suffix.lower()
                try:
                    st = e.stat(follow_symlinks=False)
                    sz = 0 if is_dir else st.st_size
                    dt = datetime.datetime.fromtimestamp(st.st_mtime).strftime("%Y-%m-%d %H:%M")
                except Exception:
                    sz, dt = 0, "-"

                if is_dir:
                    dir_cnt += 1
                    disp_name = f"{e.name}"
                    sz_str, tp_str = "<DIR>", "폴더"
                else:
                    file_cnt += 1
                    total_b += sz
                    disp_name = f"{e.name}"
                    sz_str = format_size(sz)
                    tp_str = f"{ext[1:].upper()} 파일" if ext else "파일"

                hex_c = match_color_hex(
                    self.app.color_rules,
                    self.app.dark_mode,
                    self.app.color_filter_enabled,
                    is_dir,
                    ext,
                )
                tag_name = f"color_{hex_c}" if hex_c else ""
                if hex_c:
                    self.tree.tag_configure(tag_name, foreground=hex_c)

                norm_e = safe_norm_path(e.path)
                self.tree.insert(
                    "",
                    tk.END,
                    iid=norm_e,
                    values=(disp_name, sz_str, tp_str, dt),
                    tags=(tag_name,) if tag_name else (),
                )

            real_children = [iid for iid in self.tree.get_children() if iid != "..parent.."]
            self.tree.selection_set(())
            self.tree.focus(real_children[0] if real_children else "")

            free_b, _ = _safe_disk_usage(self.current_path)
            self.summary_var.set(
                f"폴더 {dir_cnt}개, 파일 {file_cnt}개 ({format_size(total_b)}) | 여유 {format_size(free_b)}"
            )

        def selected_paths(self) -> List[str]:
            return [iid for iid in self.tree.selection() if iid != "..parent.." and os.path.exists(iid)]

        def _on_enter_key(self, event) -> str:
            sel = self.tree.selection()
            if not sel:
                focus_id = self.tree.focus()
                if focus_id:
                    sel = (focus_id,)
            if not sel:
                return "break"
            first = sel[0]
            if first == "..parent..":
                self.go_up()
            elif os.path.isdir(first):
                self.navigate_to(first)
            else:
                for iid in sel:
                    if iid != "..parent.." and os.path.isfile(iid):
                        self._activate_file(iid)
            return "break"

        def _on_double_click(self, event) -> None:
            item_id = self.tree.identify_row(event.y)
            if item_id == "..parent..":
                self.go_up()
                return
            sel = self.tree.selection()
            if not sel:
                return
            iid = sel[0]
            if iid == "..parent..":
                self.go_up()
            elif os.path.isdir(iid):
                self.navigate_to(iid)
            elif os.path.exists(iid):
                self._activate_file(iid)

        def _on_drag_start(self, event) -> Optional[str]:
            self.app.set_active_pane(self.pane_idx)
            clicked_iid = self.tree.identify_row(event.y)
            state_bits = int(getattr(event, "state", 0) or 0)
            has_modifier = bool(state_bits & 0x0005)  # Shift(0x0001) | Control(0x0004)
            if has_modifier:
                self._drag_mode_tk = "none"
                self._drag_paths_tk = []
                self._press_pos_tk = None
                self._pressed_iid_tk = None
                self._did_drag_tk = False
                self.app.drag_source_tab = None
                return None

            current_sel = set(self.tree.selection())
            if clicked_iid and clicked_iid != "..parent.." and clicked_iid in current_sel:
                self._drag_mode_tk = "transfer"
                self._drag_paths_tk = self.selected_paths()
                self._press_pos_tk = (int(event.x), int(event.y))
                self._pressed_iid_tk = clicked_iid
                self._did_drag_tk = False
                self.app.drag_source_tab = self
                self.tree.focus(clicked_iid)
                self.tree.focus_set()
                return "break"

            self._drag_mode_tk = "sweep"
            self._drag_paths_tk = []
            self._press_pos_tk = (int(event.x), int(event.y))
            self._pressed_iid_tk = clicked_iid or None
            self._did_drag_tk = False
            self.app.drag_source_tab = None
            all_items = [i for i in self.tree.get_children() if i != "..parent.."]
            if clicked_iid and clicked_iid != "..parent..":
                self._sweep_anchor_iid = clicked_iid
            elif all_items:
                self._sweep_anchor_iid = all_items[-1] if event.y > 30 else all_items[0]
            else:
                self._sweep_anchor_iid = None
            return None

        def _on_drag_motion(self, event) -> Optional[str]:
            if self._drag_mode_tk == "transfer":
                if self._press_pos_tk is not None:
                    dist = abs(int(event.x) - self._press_pos_tk[0]) + abs(int(event.y) - self._press_pos_tk[1])
                    if dist >= 5:
                        self._did_drag_tk = True
                return "break"
            if self._drag_mode_tk != "sweep" or not self._sweep_anchor_iid:
                return None
            all_items = [i for i in self.tree.get_children() if i != "..parent.."]
            if self._sweep_anchor_iid not in all_items:
                return None
            curr_iid = self.tree.identify_row(event.y)
            if not curr_iid or curr_iid == "..parent..":
                curr_iid = all_items[0] if (event.y <= 24 and all_items) else (all_items[-1] if all_items else "")
            if not curr_iid or curr_iid not in all_items:
                return None
            i1, i2 = all_items.index(self._sweep_anchor_iid), all_items.index(curr_iid)
            lo, hi = min(i1, i2), max(i1, i2)
            self.tree.selection_set(all_items[lo : hi + 1])
            self.tree.see(curr_iid)
            return "break"

        def _on_drag_drop(self, event) -> Optional[str]:
            mode = getattr(self, "_drag_mode_tk", "none")
            did_drag = bool(getattr(self, "_did_drag_tk", False))
            pressed_iid = getattr(self, "_pressed_iid_tk", None)
            drag_paths = list(getattr(self, "_drag_paths_tk", []))

            self._drag_mode_tk = "none"
            self._sweep_anchor_iid = None
            self._drag_paths_tk = []
            self._press_pos_tk = None
            self._pressed_iid_tk = None
            self._did_drag_tk = False

            src_tab = self.app.drag_source_tab
            self.app.drag_source_tab = None

            if mode != "transfer":
                return None

            if not did_drag:
                if pressed_iid and pressed_iid != "..parent.." and pressed_iid in self.tree.get_children():
                    self.tree.selection_set([pressed_iid])
                    self.tree.focus(pressed_iid)
                return "break"

            if not src_tab:
                return "break"

            w = self.winfo_containing(event.x_root, event.y_root)
            if w is None:
                return "break"
            target_tab: Optional[TkDirectoryTab] = None
            curr = w
            while curr is not None:
                if isinstance(curr, TkDirectoryTab):
                    target_tab = curr
                    break
                curr = getattr(curr, "master", None)

            if target_tab is not None and target_tab is not src_tab:
                raw_paths = drag_paths if drag_paths else src_tab.selected_paths()
                paths = [p for p in raw_paths if os.path.exists(p)]
                if paths:
                    self.app.transfer_files_tk(paths, target_tab.current_path)
            return "break"

        def _copy_paths_clipboard_tk(self, items: List[str]) -> None:
            text = "\n".join(items)
            self.clipboard_clear()
            self.clipboard_append(text)
            self.update_idletasks()

        def _on_right_click(self, event) -> str:
            self.app.set_active_pane(self.pane_idx)
            clicked_iid = self.tree.identify_row(event.y)
            current_sel = set(self.tree.selection())
            if clicked_iid and clicked_iid != "..parent..":
                if clicked_iid not in current_sel:
                    self.tree.selection_set([clicked_iid])
                self.tree.focus(clicked_iid)
            elif current_sel:
                self.tree.selection_set([])

            paths = list(self.selected_paths())
            menu = tk.Menu(self, tearoff=0)
            if len(paths) == 1 and os.path.isdir(paths[0]):
                target_folder = paths[0]
                menu.add_command(
                    label="새 탭에서 폴더 열기",
                    command=lambda p=target_folder: self.app.add_tab(self.pane_idx, p),
                )
            copy_label = "경로 복사" if paths else "현재 폴더 경로 복사"
            if len(paths) > 1:
                copy_label += f" ({len(paths)}개)"
            menu.add_command(
                label=copy_label,
                command=lambda s=list(paths), curr=self.current_path: self._copy_paths_clipboard_tk(
                    s if s else [curr]
                ),
            )
            if paths:
                menu.add_command(
                    label="선택 항목 ZIP 압축하기",
                    command=lambda s=list(paths): self._compress_paths_tk(s),
                )
                if len(paths) == 1 and is_archive_file(paths[0]):
                    arc_file = paths[0]
                    menu.add_command(
                        label="하위 폴더에 압축 풀기",
                        command=lambda p=arc_file: self._extract_path_tk(p, True),
                    )
                    menu.add_command(
                        label="여기에 바로 압축 풀기",
                        command=lambda p=arc_file: self._extract_path_tk(p, False),
                    )
                menu.add_separator()
                for i in range(4):
                    dest = self.app.get_pane_current_path(i)
                    menu.add_command(
                        label=f"[{i+1}번 창]으로 복사 ({Path(dest).name or dest})",
                        command=lambda s=list(paths), d=dest: self.app.transfer_files_tk(s, d, "copy"),
                    )
                    menu.add_command(
                        label=f"[{i+1}번 창]으로 이동 ({Path(dest).name or dest})",
                        command=lambda s=list(paths), d=dest: self.app.transfer_files_tk(s, d, "move"),
                    )
                menu.add_separator()
                menu.add_command(
                    label="선택 항목 영구 삭제…",
                    command=lambda s=list(paths): self._delete_paths(s),
                )
            menu.add_separator()
            menu.add_command(label="새 폴더 만들기", command=self._new_folder)
            menu.tk_popup(event.x_root, event.y_root)
            return "break"

        def _compress_paths_tk(self, paths: List[str]) -> None:
            stem = Path(paths[0]).stem if len(paths) == 1 else (Path(self.current_path).name or "Archive")
            name = simpledialog.askstring("압축하기", "생성할 압축 파일 이름:", initialvalue=f"{stem}.zip")
            if not name:
                return
            out_p = Path(self.current_path) / name.strip()
            ok, msg, _ = compress_items_to_archive(paths, str(out_p), "zip")
            self.app.refresh_all()
            if not ok:
                messagebox.showwarning("압축 오류", msg)

        def _extract_path_tk(self, arc_path: str, sub: bool) -> None:
            ok, msg, _ = extract_archive_smart(arc_path, self.current_path, create_subfolder=sub)
            self.app.refresh_all()
            if not ok:
                messagebox.showwarning("압축 해제 오류", msg)

        def _new_folder(self) -> None:
            name = simpledialog.askstring("새 폴더", "새 폴더 이름:", initialvalue="새 폴더")
            if name and name.strip():
                try:
                    (Path(self.current_path) / name.strip()).mkdir()
                    self.refresh()
                except Exception as exc:
                    messagebox.showwarning("오류", str(exc))

        def _delete_paths(self, paths: List[str]) -> None:
            if not messagebox.askyesno("영구 삭제 확인", f"{len(paths)}개 항목을 휴지통을 거치지 않고 영구 삭제하시겠습니까?", default="no"):
                return
            errors: List[str] = []
            for p_str in paths:
                ok_del, err_msg = safe_delete_path(p_str)
                if not ok_del and err_msg:
                    errors.append(err_msg)
            self.app.refresh_all()
            if errors:
                messagebox.showwarning("삭제 안내", "\n\n".join(errors[:5]))

    class TkQDirApp:
        def __init__(self) -> None:
            self._is_initializing = True
            self.root = tk.Tk()
            self.root.title(f"{APP_NAME} v{APP_VERSION} (Tkinter Engine)")
            self.root.geometry("1440x880")
            self.root.minsize(320, 420)

            self.config = load_app_config()
            self.dark_mode = bool(self.config.get("dark_mode", False))
            self.color_filter_enabled = bool(self.config.get("color_filter_enabled", True))
            self.color_rules: Dict[str, Dict[str, object]] = self.config.get(  # type: ignore[assignment]
                "color_rules", json.loads(json.dumps(DEFAULT_COLOR_RULES))
            )
            self.favorites: List[Dict[str, str]] = self.config.get(  # type: ignore[assignment]
                "favorites", get_default_favorites()
            )
            self.current_layout_mode = str(self.config.get("layout_mode", "quad"))
            self.active_pane_idx = int(self.config.get("active_pane_index", 0))  # type: ignore[arg-type]
            if not (0 <= self.active_pane_idx < 4):
                self.active_pane_idx = 0
            self.drag_source_tab: Optional[TkDirectoryTab] = None
            self.font_size = 10
            self.style = ttk.Style(self.root)

            self._config_dirty = False
            self._build_ui()
            self.root.after_idle(self._finish_initial_startup)
            self.root.protocol("WM_DELETE_WINDOW", self._on_close)
            atexit.register(self._save_config_on_exit)

        def _finish_initial_startup(self) -> None:
            self._is_initializing = False

        def _save_config_on_exit(self) -> None:
            if getattr(self, "_config_dirty", False):
                self.save_config()

        def _on_close(self) -> None:
            self._is_initializing = False
            if getattr(self, "_config_dirty", False):
                self.save_config()
            tk_cleanup = getattr(self, "_tk_addons_cleanup", None)
            if callable(tk_cleanup):
                try:
                    tk_cleanup()
                except Exception:
                    pass
            self.root.destroy()

        def save_config(self) -> None:
            if getattr(self, "_is_initializing", False) or len(getattr(self, "notebooks", [])) < 4:
                return
            self._config_dirty = True
            pane_tabs: List[List[str]] = []
            pane_active_indices: List[int] = []
            for nb in self.notebooks:
                tabs_list: List[str] = []
                sel_id = nb.select()
                act_idx = 0
                for t_i, tab_id in enumerate(nb.tabs()):
                    w = nb.nametowidget(tab_id)
                    if isinstance(w, TkDirectoryTab) and w.current_path:
                        tabs_list.append(w.current_path)
                    if tab_id == sel_id:
                        act_idx = t_i
                pane_tabs.append(tabs_list)
                pane_active_indices.append(act_idx)

            save_app_config(
                {
                    "dark_mode": self.dark_mode,
                    "color_filter_enabled": self.color_filter_enabled,
                    "color_rules": self.color_rules,
                    "favorites": self.favorites,
                    "layout_mode": self.current_layout_mode,
                    "active_pane_index": self.active_pane_idx,
                    "pane_tabs": pane_tabs,
                    "pane_active_tab_indices": pane_active_indices,
                },
                engine="tk",
            )

        def step_font_zoom(self, step: int) -> None:
            self.font_size = max(9, min(18, self.font_size + step))
            self.style.configure("Treeview", font=("Malgun Gothic", self.font_size), rowheight=self.font_size * 2 + 8)

        def _build_ui(self) -> None:
            top_bar = ttk.Frame(self.root)
            top_bar.pack(fill=tk.X, padx=4, pady=3)

            mb_layout = ttk.Menubutton(top_bar, text="레이아웃 ▼")
            m_layout = tk.Menu(mb_layout, tearoff=0)
            for key, label in [
                ("quad", "4분할 (2×2)"),
                ("2h", "2분할 (좌/우)"),
                ("2v", "2분할 (상/하)"),
                ("single", "1분할 (단일)"),
            ]:
                m_layout.add_command(label=label, command=lambda m=key: self.set_layout(m))
            mb_layout["menu"] = m_layout
            mb_layout.pack(side=tk.LEFT, padx=3)

            mb_drive = ttk.Menubutton(top_bar, text="드라이브 ▼")
            m_drive = tk.Menu(mb_drive, tearoff=0)
            for d in get_mounted_drives():
                r = str(d["root"])
                lbl = str(d["label"])
                free_b = int(d["free"])  # type: ignore[arg-type]
                m_drive.add_command(
                    label=f"{r} ({lbl}) — 여유 {format_size(free_b)}",
                    command=lambda p=r: self.navigate_active(p),
                )
            mb_drive["menu"] = m_drive
            mb_drive.pack(side=tk.LEFT, padx=3)

            ttk.Button(top_bar, text="색상 필터 토글", command=self._toggle_color).pack(side=tk.LEFT, padx=6)

            mb_tools = ttk.Menubutton(top_bar, text="도구 ▼")
            m_tools = tk.Menu(mb_tools, tearoff=0)
            self.m_tools = m_tools
            m_tools.add_command(label="현재 창 폴더 실제 용량 계산", command=self._tk_calc_folder_sizes)
            m_tools.add_command(label="선택 파일 SHA-256 해시 확인", command=self._tk_show_hashes)
            m_tools.add_command(label="현재 파일 목록 CSV 내보내기", command=self._tk_export_csv)
            try:
                from pyquaddir_addons import install_tk_addons
                install_tk_addons(self, m_tools, messagebox_mod=messagebox)
            except Exception:
                pass
            mb_tools["menu"] = m_tools
            mb_tools.pack(side=tk.LEFT, padx=3)

            self.fav_bar = ttk.Frame(self.root)
            self.fav_bar.pack(fill=tk.X, padx=4, pady=2)
            self._rebuild_fav_bar()

            self.grid_frame = ttk.Frame(self.root)
            self.grid_frame.pack(fill=tk.BOTH, expand=True, padx=4, pady=4)
            for r in range(2):
                self.grid_frame.rowconfigure(r, weight=1, uniform="quad_row")
            for c in range(2):
                self.grid_frame.columnconfigure(c, weight=1, uniform="quad_col")

            self.pane_frames: List[ttk.LabelFrame] = []
            self.notebooks: List[ttk.Notebook] = []
            saved_pane_tabs = self.config.get("pane_tabs", [])
            saved_active_tabs = self.config.get("pane_active_tab_indices", [])
            starts = get_initial_4_paths()

            for i in range(4):
                lf = ttk.LabelFrame(self.grid_frame, text=f" 패널 #{i+1} ")
                lf.grid_propagate(False)
                hdr = ttk.Frame(lf)
                hdr.pack(fill=tk.X, padx=2, pady=1)
                ttk.Button(hdr, text="새 탭", command=lambda idx=i: self.add_tab(idx, self.get_pane_current_path(idx))).pack(side=tk.RIGHT)

                nb = ttk.Notebook(lf)
                nb.pack(fill=tk.BOTH, expand=True)
                nb.bind("<<NotebookTabChanged>>", lambda e: self.save_config())
                self.pane_frames.append(lf)
                self.notebooks.append(nb)

                init_tabs: List[str] = []
                if isinstance(saved_pane_tabs, list) and i < len(saved_pane_tabs):
                    if isinstance(saved_pane_tabs[i], list):
                        for p_item in saved_pane_tabs[i]:
                            restored = resolve_restorable_dir(str(p_item))
                            if restored:
                                init_tabs.append(restored)
                if not init_tabs:
                    init_tabs = [starts[i]]

                for t_path in init_tabs:
                    self.add_tab(i, t_path)

                if isinstance(saved_active_tabs, list) and i < len(saved_active_tabs):
                    try:
                        act_i = int(saved_active_tabs[i])
                        if 0 <= act_i < len(nb.tabs()):
                            nb.select(nb.tabs()[act_i])
                    except Exception:
                        pass

            self.set_layout(self.current_layout_mode if self.current_layout_mode in ("quad", "2h", "2v", "single") else "quad")

        def _rebuild_fav_bar(self) -> None:
            for w in self.fav_bar.winfo_children():
                w.destroy()
            ttk.Label(self.fav_bar, text="즐겨찾기:").pack(side=tk.LEFT, padx=4)
            for f in self.favorites:
                ttk.Button(
                    self.fav_bar,
                    text=f.get("name", "폴더"),
                    command=lambda p=f.get("path", ""): self.navigate_active(p),
                ).pack(side=tk.LEFT, padx=2)

        def set_layout(self, mode: str) -> None:
            self.current_layout_mode = mode
            for lf in self.pane_frames:
                lf.grid_forget()
            if mode == "quad":
                self.pane_frames[0].grid(row=0, column=0, sticky="nsew", padx=2, pady=2)
                self.pane_frames[1].grid(row=0, column=1, sticky="nsew", padx=2, pady=2)
                self.pane_frames[2].grid(row=1, column=0, sticky="nsew", padx=2, pady=2)
                self.pane_frames[3].grid(row=1, column=1, sticky="nsew", padx=2, pady=2)
            elif mode == "2h":
                self.pane_frames[0].grid(row=0, column=0, rowspan=2, sticky="nsew", padx=2, pady=2)
                self.pane_frames[1].grid(row=0, column=1, rowspan=2, sticky="nsew", padx=2, pady=2)
            elif mode == "2v":
                self.pane_frames[0].grid(row=0, column=0, columnspan=2, sticky="nsew", padx=2, pady=2)
                self.pane_frames[1].grid(row=1, column=0, columnspan=2, sticky="nsew", padx=2, pady=2)
            elif mode == "single":
                self.pane_frames[self.active_pane_idx].grid(row=0, column=0, rowspan=2, columnspan=2, sticky="nsew", padx=2, pady=2)

        def set_active_pane(self, idx: int) -> None:
            self.active_pane_idx = idx

        def add_tab(self, pane_idx: int, path_str: str) -> None:
            nb = self.notebooks[pane_idx]
            tab = TkDirectoryTab(nb, self, pane_idx, path_str)
            short = Path(tab.current_path).name or tab.current_path
            nb.add(tab, text=short[:16])
            nb.select(tab)

        def update_tab_title(self, pane_idx: int, tab: TkDirectoryTab) -> None:
            nb = self.notebooks[pane_idx]
            short = Path(tab.current_path).name or tab.current_path
            nb.tab(tab, text=short[:16])

        def get_pane_current_path(self, pane_idx: int) -> str:
            nb = self.notebooks[pane_idx]
            sel = nb.select()
            if sel:
                w = nb.nametowidget(sel)
                if isinstance(w, TkDirectoryTab):
                    return w.current_path
            return str(Path.home())

        def navigate_active(self, path_str: str) -> None:
            nb = self.notebooks[self.active_pane_idx]
            sel = nb.select()
            if sel:
                w = nb.nametowidget(sel)
                if isinstance(w, TkDirectoryTab):
                    w.navigate_to(path_str)

        def add_favorite(self, path_str: str) -> None:
            name = simpledialog.askstring("즐겨찾기 추가", "즐겨찾기 표시 이름:", initialvalue=f"{Path(path_str).name or path_str}")
            if name:
                self.favorites.append({"name": name, "path": path_str})
                self._rebuild_fav_bar()

        def _active_tk_tab(self) -> Optional[TkDirectoryTab]:
            if 0 <= self.active_pane_idx < len(self.notebooks):
                nb = self.notebooks[self.active_pane_idx]
                sel = nb.select()
                if sel:
                    w = nb.nametowidget(sel)
                    if isinstance(w, TkDirectoryTab):
                        return w
            return None

        def _tk_calc_folder_sizes(self) -> None:
            tab = self._active_tk_tab()
            if tab is None:
                return
            try:
                from pyquaddir_addons import calculate_immediate_subfolders_sizes, format_bytes
                sizes = calculate_immediate_subfolders_sizes(tab.current_path)
                for folder_path, summary in sizes.items():
                    if folder_path in tab.tree.get_children():
                        vals = list(tab.tree.item(folder_path, "values"))
                        if len(vals) >= 2:
                            vals[1] = f"{summary.formatted_size} ({summary.file_count}파일)"
                            tab.tree.item(folder_path, values=vals)
                total_b = sum(s.total_bytes for s in sizes.values())
                tab.summary_var.set(f"폴더 {len(sizes)}개 실용량 합계: {format_bytes(total_b)}")
            except Exception as exc:
                messagebox.showwarning("폴더 용량 계산 오류", str(exc))

        def _tk_show_hashes(self) -> None:
            tab = self._active_tk_tab()
            if tab is None:
                return
            sel = [p for p in tab.selected_paths() if os.path.isfile(p)]
            if not sel:
                messagebox.showinfo("파일 해시 확인", "먼저 해시를 계산할 파일을 선택하세요.")
                return
            try:
                from pyquaddir_addons import compute_file_hashes
                recs = [compute_file_hashes(path) for path in sel[:10]]
                lines = [f"{r.file_name}\n  SHA-256: {r.sha256}\n  MD5:     {r.md5}" for r in recs]
                messagebox.showinfo("파일 해시 (SHA-256 / MD5)", "\n\n".join(lines))
            except Exception as exc:
                messagebox.showwarning("해시 계산 오류", str(exc))

        def _tk_export_csv(self) -> None:
            tab = self._active_tk_tab()
            if tab is None:
                return
            try:
                from pyquaddir_addons import ExportFormat, ExportOptions, export_file_list_safe
                stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
                out_csv = os.path.join(tab.current_path, f"file_list_{stamp}.csv")
                export_file_list_safe(tab.current_path, out_csv, ExportOptions(fmt=ExportFormat.CSV))
                tab.refresh()
                messagebox.showinfo("목록 내보내기 완료", f"CSV 파일로 저장했습니다:\n{out_csv}")
            except Exception as exc:
                messagebox.showwarning("내보내기 오류", str(exc))

        def _tk_save_snapshot(self) -> None:
            tab = self._active_tk_tab()
            if tab is None or not getattr(tab, "current_path", ""):
                return
            try:
                from pyquaddir_addons import save_tk_directory_snapshot
                meta_msg = save_tk_directory_snapshot(tab.current_path, owner=self)
                if hasattr(tab, "summary_var"):
                    tab.summary_var.set(f"기준선 저장 완료: {tab.current_path}")
                if hasattr(messagebox, "showinfo"):
                    messagebox.showinfo("현재 폴더 기준선 저장", meta_msg)
            except Exception as exc:
                messagebox.showwarning("기준선 스냅샷 오류", str(exc))

        def _tk_show_change_summary(self) -> None:
            tab = self._active_tk_tab()
            if tab is None or not getattr(tab, "current_path", ""):
                return
            try:
                from pyquaddir_addons import format_tk_directory_change_summary
                summary_line, report_body = format_tk_directory_change_summary(tab.current_path, owner=self)
                if hasattr(tab, "summary_var"):
                    tab.summary_var.set(summary_line)
                if hasattr(messagebox, "showinfo"):
                    messagebox.showinfo("변경 항목 요약 보기", report_body)
            except Exception as exc:
                messagebox.showwarning("변경 항목 요약 오류", str(exc))

        def _toggle_color(self) -> None:
            self.color_filter_enabled = not self.color_filter_enabled
            self.refresh_all()

        def refresh_all(self) -> None:
            for nb in self.notebooks:
                for tab_id in nb.tabs():
                    w = nb.nametowidget(tab_id)
                    if isinstance(w, TkDirectoryTab):
                        w.refresh()

        def transfer_files_tk(self, src_paths: List[str], dest_dir: str, mode: Optional[str] = None) -> None:
            if mode is None:
                ans = messagebox.askyesnocancel(
                    "드래그 앤 드롭 파일 작업",
                    f"선택한 {len(src_paths)}개 항목을 '{dest_dir}'(으)로:\n\n"
                    "• [예(Yes)]: 복사(Copy)\n"
                    "• [아니오(No)]: 이동(Move)\n"
                    "• [취소(Cancel)]: 작업 취소",
                )
                if ans is None:
                    return
                mode = "copy" if ans else "move"

            dest_norm = safe_norm_path(dest_dir)
            dest = Path(dest_norm)
            if not dest.exists() or not dest.is_dir():
                return
            seen_sources: set[str] = set()
            for raw_s in list(src_paths):
                if not raw_s:
                    continue
                src_norm = safe_norm_path(str(raw_s))
                norm_key = os.path.normcase(src_norm)
                if norm_key in seen_sources:
                    continue
                seen_sources.add(norm_key)
                src = Path(src_norm)
                try:
                    source_identity = _transfer_identity(src)
                    if src.is_dir() and _contains_transfer_path(source_identity, dest):
                        messagebox.showwarning(
                            "파일 작업 오류",
                            f"폴더를 자기 자신의 하위 폴더로 {('이동' if mode == 'move' else '복사')}할 수 없습니다: {src.name}",
                        )
                        continue
                    target_identity = _transfer_target_identity(dest / src.name)
                    if source_identity == target_identity:
                        if mode == "move":
                            continue
                        target = get_unique_target_path(dest, f"{src.stem} - 복사본{src.suffix}")
                    else:
                        target = get_unique_target_path(dest, src.name)
                    if os.path.lexists(target):
                        raise FileExistsError(f"대상에 이미 항목이 있습니다: {target}")
                    if mode == "move":
                        shutil.move(str(src), str(target))
                    else:
                        if src.is_dir():
                            shutil.copytree(str(src), str(target))
                        else:
                            shutil.copy2(str(src), str(target))
                except Exception as exc:
                    messagebox.showwarning("파일 작업 오류", str(exc))
            self.refresh_all()

        def _finish_self_test_tk(self) -> None:
            self._is_initializing = False
            if is_isolated_profile_active():
                self.save_config()
            self._on_close()

        def run(self) -> None:
            if getattr(sys, "_qdir_self_test_gui", False):
                self.root.after(150, self._finish_self_test_tk)
            self.root.mainloop()

    TkQDirApp().run()


def parse_cli_args(argv: Optional[List[str]] = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="q_dir.py",
        description="PyQuadDir Desktop Explorer (Quad-View File Manager for Windows)",
        add_help=True,
    )
    parser.add_argument(
        "--profile-dir",
        "--profile",
        dest="profile_dir",
        default=None,
        help="테스트 또는 독립 실행용 전용 프로필 폴더 경로 (지정 시 홈/실행 폴더 설정을 건드리지 않음)",
    )
    parser.add_argument(
        "--config",
        "--config-path",
        dest="config_path",
        default=None,
        help="단일 설정 JSON 파일 경로 (지정 시 홈/실행 폴더 설정을 건드리지 않음)",
    )
    parser.add_argument(
        "--engine",
        choices=("auto", "qt", "tk"),
        default="auto",
        help="실행할 GUI 엔진 선택 (기본값: auto)",
    )
    parser.add_argument(
        "--self-test-gui",
        action="store_true",
        help="실제 Qt/Tk GUI 창 초기화를 검증한 뒤 즉시 종료 (GUI 예외 시 실패 반환)",
    )
    parser.add_argument(
        "--self-test-profile",
        action="store_true",
        help="GUI 없이 격리 프로필·4분할 세션·엔진 호환 설정 병합만 단위 검증",
    )
    parser.add_argument(
        "--self-test-hwp-sample", nargs=3, metavar=("FILE", "OLD", "NEW"),
        help="격리된 Qt GUI 자체검사에서 제공한 HWP의 한 문구를 임시 사본으로 수정하고 다시 읽습니다.",
    )
    parser.add_argument(
        "--self-test-menu", action="store_true",
        help="격리된 Qt GUI에서 상단과 우클릭의 새로 만들기 명령을 검사합니다.",
    )
    parser.add_argument("--self-test-viewer", metavar="FILE",
                        help="격리된 Qt 프로필에 내장 뷰어의 첫 화면과 쪽 수를 기록합니다.")
    args, remaining = parser.parse_known_args(argv)
    if args.self_test_viewer and not (args.self_test_gui and args.profile_dir and args.engine == "qt"):
        parser.error("--self-test-viewer에는 --self-test-gui --engine qt --profile-dir 옵션이 필요합니다.")
    sys._qdir_viewer_sample = args.self_test_viewer
    if args.self_test_menu and not (args.self_test_gui and args.profile_dir and args.engine == "qt"):
        parser.error("--self-test-menu에는 --self-test-gui --engine qt --profile-dir 옵션이 필요합니다.")
    sys._qdir_self_test_menu = args.self_test_menu
    if args.self_test_hwp_sample and not (args.self_test_gui and args.profile_dir and args.engine == "qt"):
        parser.error("--self-test-hwp-sample에는 --self-test-gui --engine qt --profile-dir 옵션이 필요합니다.")
    sys._qdir_hwp_sample = args.self_test_hwp_sample
    if args.profile_dir or args.config_path:
        set_active_profile(profile_dir=args.profile_dir, config_path=args.config_path)
    sys._qdir_self_test_gui = bool(args.self_test_gui)  # type: ignore[attr-defined]
    sys.argv = [sys.argv[0]] + remaining
    return args


def run_headless_self_test(preferred_engine: str = "qt") -> None:
    """디스플레이 서버나 GUI 바인딩이 없는 헤드리스 환경에서 4분할·탭·즐겨찾기·뷰모드·설정 저장을 자가 검증합니다."""
    cfg = load_app_config()
    starts = get_initial_4_paths()
    saved_pane_tabs = cfg.get("pane_tabs", [])
    pane_tabs: List[List[str]] = []
    for i in range(4):
        restored_list: List[str] = []
        if isinstance(saved_pane_tabs, list) and i < len(saved_pane_tabs) and isinstance(saved_pane_tabs[i], list):
            for p_str in saved_pane_tabs[i]:
                r_dir = resolve_restorable_dir(str(p_str))
                if r_dir:
                    restored_list.append(r_dir)
        if not restored_list:
            restored_list = [starts[i]]
        pane_tabs.append(restored_list)

    favs = cfg.get("favorites")
    if not isinstance(favs, list) or not favs:
        favs = get_default_favorites()

    default_vm = str(cfg.get("default_view_mode", "details"))
    if default_vm not in ZOOM_WHEEL_ORDER:
        default_vm = "details"

    save_app_config(
        {
            "dark_mode": bool(cfg.get("dark_mode", True)),
            "color_filter_enabled": bool(cfg.get("color_filter_enabled", True)),
            "color_rules": cfg.get("color_rules", json.loads(json.dumps(DEFAULT_COLOR_RULES))),
            "favorites": favs,
            "layout_mode": str(cfg.get("layout_mode", "quad")),
            "default_view_mode": default_vm,
            "show_icons": bool(cfg.get("show_icons", True)),
            "show_file_extensions": bool(cfg.get("show_file_extensions", True)),
            "show_hidden_files": bool(cfg.get("show_hidden_files", False)),
            "active_pane_index": int(cfg.get("active_pane_index", 0)),
            "pane_tabs": pane_tabs,
            "pane_active_tab_indices": [0, 0, 0, 0],
            "pane_tab_view_modes": [[default_vm for _ in row] for row in pane_tabs],
            "window_geometry": cfg.get("window_geometry", [80, 60, 1520, 940, False]),
        },
        engine=preferred_engine if preferred_engine in ("qt", "tk") else "qt",
    )


def main(argv: Optional[List[str]] = None) -> None:
    args = parse_cli_args(argv)
    if getattr(sys, "frozen", False) and os.name == "nt" and args.engine != "tk":
        from msvc_runtime_policy import check_runtime
        if not check_runtime():
            raise SystemExit(2)
    if getattr(args, "self_test_profile", False):
        run_headless_self_test(preferred_engine=args.engine)
        return
    if args.engine == "tk":
        run_tkinter_app()
    elif args.engine == "qt":
        run_pyqt6_app()
    else:
        if _check_or_install_pyqt6():
            run_pyqt6_app()
        else:
            run_tkinter_app()


if __name__ == "__main__":
    main()
