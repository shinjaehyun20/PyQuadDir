"""Qt commands for file work. File lists retain the original path in UserRole."""
from datetime import datetime
from pathlib import Path
import os

from PyQt6 import sip
from PyQt6.QtCore import QObject, QEvent, QPoint, QRect, Qt, QTimer, QItemSelectionModel, QSignalBlocker
from PyQt6.QtGui import QColor
from PyQt6.QtWidgets import (QDialog, QFileDialog, QInputDialog, QMessageBox, QVBoxLayout,
                             QHBoxLayout, QLabel, QPushButton)

from pyquaddir_review import Collections, Comparison, SECTIONS, theme
from pyquaddir_transfers import Transfers
from pyquaddir_work import Store, next_name, path_key, restore_record


class Work(QObject):
    colors = {"검토": "#CB7D10", "진행": "#3488DD", "완료": "#16976A", "중요": "#DC5065"}

    def __init__(self, win, api, profile):
        super().__init__(win)
        self.win, self.api = win, api
        self.store = Store(profile)
        self.data = self.store.data
        self.queue = Transfers(win)
        self.writes = set()
        self.links = {}
        self.syncing = False
        self.detached = {}
        self.drag = None
        self.bars = {p.tab_widget.tabBar(): p for p in win.panes}
        for bar in self.bars:
            bar.installEventFilter(self)
        for key, tab in self.tabs():
            self.restore_position(tab, self.data["positions"].get(key))
        win.inspector_pane.pin.toggled.connect(self.pin_changed)
        self.update_stash_badge()

    def register_pane(self, pane):
        """지연 생성된 패널(#5~#8)의 탭 바 이벤트 필터와 위치 복원을 등록한다."""
        bar = pane.tab_widget.tabBar()
        if bar not in self.bars:
            self.bars[bar] = pane
            bar.installEventFilter(self)
        p_idx = pane.pane_index
        n = 0
        for i in range(pane.tab_widget.count()):
            tab = pane.tab_widget.widget(i)
            if hasattr(tab, "stack"):
                key = f"{p_idx}/{n}/{path_key(tab.current_path)}"
                self.restore_position(tab, self.data["positions"].get(key))
                n += 1

    def update_stash_badge(self):
        btn = getattr(self.win, "btn_stash", None)
        if btn is None or sip.isdeleted(btn):
            return
        cur = self.data.get("current", "기본")
        count = len(self.data.get("baskets", {}).get(cur, []))
        btn.setText(f"임시 보관함 ({count})" if count else "임시 보관함")
        btn.setToolTip(
            f"임시 보관함 · ‘{cur}’ ({count}개)\n"
            "파일을 여기로 끌어 놓거나 우클릭 ‘임시 보관함에 담기’로 모아\n"
            "일괄 복사·압축·비교·치환합니다. (기존 파일 위치 유지)"
        )
        btn.setProperty("hasItems", "true" if count else "false")
        btn.style().unpolish(btn)
        btn.style().polish(btn)

    def page(self):
        return self.win.active_pane().tab_widget.currentWidget()

    def guard(self, callback):
        try:
            return callback()
        except Exception as exc:
            QMessageBox.warning(self.win, "파일 작업", str(exc))
            return None

    def save(self):
        self.guard(self.store.save)

    def open(self, section=0):
        dialog = Collections(self, section)
        dialog.exec()
        dialog.deleteLater()
        self.update_stash_badge()

    def command(self, menu, label, callback):
        menu.addAction(label).triggered.connect(lambda: self.guard(callback))

    def pin_delivery(self, pane):
        old = self.data["delivery"]
        target = {}
        if pane is not None:
            tab = pane.current_tab()
            if not tab or hasattr(tab, "cancel_search") or not os.path.isabs(tab.current_path):
                raise ValueError("납품할 폴더를 먼저 여세요.")
            target = {"panel": pane.pane_index, "path": tab.current_path}
        self.data["delivery"] = target
        try:
            self.store.save()
        except Exception:
            self.data["delivery"] = old
            raise
        for item in self.win.panes:
            self.win.workspace_ui._update_header(item)
        self.win.show_status_message("납품 폴더 지정 · " + target["path"] if target else "납품 패널 지정 해제")

    def delivery_menu(self, menu, pane):
        pin = self.data["delivery"]
        if pin.get("panel") == pane.pane_index:
            self.command(menu, "납품 패널 지정 해제", lambda: self.pin_delivery(None))
            if pin.get("path") == pane.current_path():
                return
        self.command(menu, "현재 폴더를 납품 패널로 지정", lambda: self.pin_delivery(pane))
        if pin and pin.get("panel") != pane.pane_index:
            self.command(menu, "납품 비교·전송…", lambda: self.delivery(pane))

    def delivery(self, pane):
        from pyquaddir_delivery_ui import Delivery
        pin = self.data["delivery"]
        index = pin.get("panel")
        if type(index) is not int or not 0 <= index < len(self.win.panes) or not pin.get("path"):
            raise ValueError("대상 패널 왼쪽 위의 ▼ 메뉴에서 ‘현재 폴더를 납품 패널로 지정’을 선택하세요.")
        tab = pane.current_tab()
        if not tab or hasattr(tab, "cancel_search") or pane.pane_index == index:
            raise ValueError("납품 패널과 다른 패널에서 작업 폴더를 여세요.")
        dialog = Delivery(self, pane, index, pin["path"])
        dialog.open()

    def menu(self, menu):
        self.command(menu, "납품 비교·전송…", lambda: self.delivery(self.win.active_pane()))
        sub = menu.addMenu("파일 작업")
        for i, title in enumerate(SECTIONS):
            self.command(sub, title + "…", lambda n=i: self.open(n))
        sub.addSeparator()
        self.command(sub, "전송 대기열…", self.queue.show)
        sync = sub.addMenu("폴더 이동 연결")
        tab = self.win.active_pane().current_tab()
        if tab:
            for pane in self.win.panes:
                other = pane.current_tab()
                if other and other is not tab:
                    label = f"패널 {pane.pane_index + 1} · {other.current_path}"
                    self.command(sync, label, lambda t=other: self.link(tab, t))
        if self.links:
            self.command(sync, "연결 해제", self.unlink)
        sync.setEnabled(bool(sync.actions()))

    def context(self, menu, paths):
        paths = list(map(str, paths))
        if not paths:
            return
        self.command(menu, f"임시 보관함에 담기 · {self.data['current']}", lambda: self.add(paths))
        if len(paths) == 2:
            self.command(menu, "두 문서 비교…", lambda: self.compare(paths, self.win))
        sub = menu.addMenu("파일 작업")
        tags = sub.addMenu("태그 지정")
        for tag in [*self.colors, "지우기"]:
            self.command(tags, tag, lambda t=tag: self.tag(paths, t))
        if len(paths) == 1:
            if Path(paths[0]).is_dir():
                self.command(sub, "폴더 구조만 복제…", lambda: self.send(paths, "tree"))
            else:
                self.command(sub, "다음 버전 사본…", lambda: self.next_version(paths[0], self.win))
        self.command(sub, "대기열로 복사…", lambda: self.send(paths, "copy"))
        self.command(sub, "대기열로 이동…", lambda: self.send(paths, "move"))
        self.command(sub, "임시 보관함 열기…", self.open)
        self.command(sub, "이 폴더의 문서 버전…", lambda: self.open(1))

    def add(self, paths):
        count = self.store.add(paths)
        self.update_stash_badge()
        self.win.show_status_message(f"임시 보관함 ‘{self.data['current']}’에 {count}개 추가 (기존 파일 위치 유지)")

    def tag(self, paths, tag):
        for path in paths:
            if tag in self.colors:
                self.data["tags"][str(path)] = tag
            else:
                self.data["tags"].pop(str(path), None)
        self.store.save()
        self.win.refresh_all_panes()

    def decorate(self, item, path):
        tag = self.data["tags"].get(path)
        if tag in self.colors:
            item.setForeground(QColor(self.colors[tag]))
            item.setToolTip(f"{tag}  ·  {path}")

    def recent(self, path):
        name = str(path)
        paths = [name] + [p for p in self.data["recent"] if p != name][:99]
        self.data["recent"] = paths
        self.data["used"] = {p: self.data["used"].get(p, "") for p in paths}
        self.data["used"][name] = datetime.now().strftime("%Y-%m-%d %H:%M")

    def start_search(self, name):
        from pyquaddir_search import start
        entry = self.data["searches"][name]
        return start(self.win, self.win.active_pane(), entry["root"], entry["selected"],
                     entry["options"], self.api)

    def save_search(self, name, root, selected, options):
        searches = self.data["searches"]
        if name in searches and not self.ask("검색 조건 저장", f"‘{name}’ 검색 조건을 바꿀까요?"):
            return False
        searches[name] = dict(root=str(root), selected=list(map(str, selected)) if options["scope"] == 2 else [],
                              options=dict(options, hidden=self.win.show_hidden_files))
        self.store.save()
        return True

    def reveal(self, path):
        p = Path(path)
        if not p.exists():
            raise ValueError(f"파일을 찾을 수 없습니다.\n{p}")
        self.win.active_pane().add_new_tab(str(p.parent)).select_specific_file(str(p))

    def compare(self, paths, parent):
        if len(paths) != 2:
            raise ValueError("비교할 파일을 두 개 선택하세요.")
        dialog = Comparison(parent, self.win, paths)
        dialog.exec()
        dialog.deleteLater()

    def next_version(self, path, parent):
        src = Path(path)
        if not src.is_file():
            raise ValueError("파일 하나를 선택하세요.")
        name, ok = QInputDialog.getText(parent, "다음 버전 사본", "새 파일 이름", text=next_name(path))
        if not ok:
            return
        name = name.strip()
        from pyquaddir_addons import validate_safe_filename_segment
        if (validate_safe_filename_segment(name) or Path(name).name != name or ":" in name or
                Path(name).suffix.lower() != src.suffix.lower() or name.endswith(".")):
            raise ValueError("경로 없이 같은 확장자의 파일 이름을 입력하세요.")
        if parent is not self.win:
            parent.accept()
        self.queue.enqueue([src], src.parent, "copy", target=src.with_name(name))

    def send(self, paths, mode):
        if mode == "tree" and not Path(paths[0]).is_dir():
            raise ValueError("폴더를 선택하세요.")
        folder = QFileDialog.getExistingDirectory(self.win, "대상 폴더 선택 · 기존 항목은 덮어쓰지 않습니다")
        if folder:
            self.queue.enqueue(paths, folder, mode)

    def queue_if_needed(self, paths, directory, mode):
        if not paths:
            return False
        if len(paths) == 1:
            try:
                p = Path(paths[0])
                if p.is_file() and p.stat().st_size < 8 * 1024**2:
                    return False
            except OSError:
                pass
        self.queue.enqueue(paths, directory, mode)
        return True

    def run_write(self, key, operation, complete):
        if key in self.writes:
            raise ValueError("이미 처리 중입니다.")
        self.writes.add(key)

        def finish(result):
            self.writes.discard(key)
            self.win.refresh_all_panes()
            self.guard(lambda: complete(result))

        def error(reason):
            self.writes.discard(key)
            QMessageBox.warning(self.win, "파일 작업", reason)
        self.win.jobs.start(self, key, lambda stop, emit: operation(), None, finish, error)

    def archive(self, paths, filename):
        compress = self.api["compress_items_to_archive"]
        def done(result):
            ok, message, count = result
            if not ok:
                raise ValueError(message)
            self.win.show_status_message(f"압축 완료 · {count}개 · {message}")
        self.run_write("zip:" + path_key(filename), lambda: compress(paths, filename, "zip"), done)

    def ask(self, title, text):
        return QMessageBox.question(self.win, title, text, QMessageBox.StandardButton.Yes |
                                    QMessageBox.StandardButton.No,
                                    QMessageBox.StandardButton.No) == QMessageBox.StandardButton.Yes

    def trash(self, paths):
        detail = "\n".join(map(str, paths[:6]))
        if not self.ask("PyQuadDir 휴지통",
                        f"{len(paths)}개를 원래 폴더의 .pyquaddir-trash에 보관할까요?\n"
                        f"디스크 공간을 사용하며 파일 작업 → 이력·휴지통에서 복구합니다.\n\n{detail}"):
            return
        failures = []
        for path in paths:
            try:
                self.store.trash(path)
            except Exception as exc:
                failures.append(f"{path} · {exc}")
        self.win.refresh_all_panes()
        self.win.show_status_message(f"휴지통으로 {len(paths)-len(failures)}개 이동")
        if failures:
            QMessageBox.warning(self.win, "보관 실패", "\n".join(failures[:6]))

    def track_content(self, saved, undo):
        for item in saved:
            self.recent(item.path if undo else item.output)
            if not item.backup:
                continue
            if undo:
                for row in self.data["history"]:
                    if row.get("backup") == str(item.backup):
                        self.store.finish(row)
                        break
            else:
                self.store.content(item)

    def confirm_rename(self, batch):
        for row in self.data["history"]:
            if row.get("batch") == batch and not row.get("done"):
                self.guard(lambda: self.store.finish(row))
                break

    def recover(self, record):
        def done(_):
            ctrl = getattr(self.win, "_addons_controller", None)
            if ctrl and record.get("batch"):
                ctrl.undo_stack[:] = [b for b in ctrl.undo_stack if b.batch_id != record["batch"]]
            self.store.finish(record)
            self.win.show_status_message("복구 완료 · " + record["kind"])
        self.run_write("recover", lambda: restore_record(record), done)

    def pin_changed(self, checked):
        inspector = self.win.inspector_pane
        if not checked and inspector.isVisible() and inspector.mode == "preview":
            paths = self.page().selected_file_paths()
            self.win.on_active_selection_changed(paths[0] if paths else "")

    def remember_page(self, pane):
        if pane.rich and pane.current_target_path and pane.rich.page.maximum() > 1:
            pages = self.data["pages"]
            pages[path_key(pane.current_target_path)] = pane.rich.page.value()
            if len(pages) > 500:
                pages.pop(next(iter(pages)))

    def tabs(self):
        for pane in self.win.panes:
            n = 0
            for i in range(pane.tab_widget.count()):
                tab = pane.tab_widget.widget(i)
                if hasattr(tab, "stack"):
                    yield f"{pane.pane_index}/{n}/{path_key(tab.current_path)}", tab
                    n += 1

    def restore_position(self, tab, state):
        if not state:
            return
        def apply():
            view = tab.stack.currentWidget()
            selection = view.selectionModel()
            wanted = set(state["selected"])
            with QSignalBlocker(view):
                for row in range(view.model().rowCount()) if wanted else ():
                    index = view.model().index(row, 0)
                    name = index.data(Qt.ItemDataRole.UserRole)
                    if name in wanted:
                        selection.select(index, QItemSelectionModel.SelectionFlag.Select |
                                         QItemSelectionModel.SelectionFlag.Rows)
                        wanted.remove(name)
                        if not wanted:
                            break
                view.verticalScrollBar().setValue(state["scroll"])
                view.horizontalScrollBar().setValue(state["horizontal"])
            tab.update_status_summary()
        if getattr(tab, "_loading", False):
            tab._after_load.append(apply)
        else:
            apply()

    def close_session(self):
        if self.writes or self.queue.active or self.queue.pending:
            self.win.show_status_message("파일 작업 완료 또는 취소 후 닫아주세요.")
            if self.queue.active:
                self.queue.show()
            return False
        for dialog in list(self.detached):
            dialog.close()
        self.remember_page(self.win.inspector_pane)
        live_pane_prefixes = {f"{p.pane_index}/" for p in self.win.panes}
        positions = {
            k: v for k, v in self.data["positions"].items()
            if not any(k.startswith(pref) for pref in live_pane_prefixes)
        }
        for key, tab in self.tabs():
            if getattr(tab, "_loading", False):
                if key in self.data["positions"]:
                    positions[key] = self.data["positions"][key]
                continue
            view = tab.stack.currentWidget()
            positions[key] = dict(selected=tab.selected_file_paths(),
                                  scroll=view.verticalScrollBar().value(),
                                  horizontal=view.horizontalScrollBar().value())
        self.data["positions"] = positions
        try:
            self.store.save()
        except Exception as exc:
            if not self.ask("작업 상태 저장 실패", f"{exc}\n작업 상태를 저장하지 않고 닫을까요?"):
                return False
        self.drag = None
        for bar in self.bars:
            if not sip.isdeleted(bar):
                bar.removeEventFilter(self)
        self.bars.clear()
        self.links.clear()
        return True

    def locked(self, tab):
        ctrl = getattr(self.win, "_addons_controller", None)
        return ctrl and ctrl.tab_locks.is_locked(tab)

    def unlink(self):
        self.win.jobs.cancel(self, "pair")
        self.links.clear()
        self.win.show_status_message("폴더 이동 연결 해제")

    def link(self, tab, other):
        if tab is other or self.locked(tab) or self.locked(other):
            raise ValueError("서로 다른 잠금 해제된 탭을 선택하세요.")
        self.unlink()
        a, b = Path(tab.current_path), Path(other.current_path)
        self.links = {tab: (a, other, b), other: (b, tab, a)}
        self.win.show_status_message(f"폴더 이동 연결 · {a} ↔ {b}")

    def navigate(self, tab, path):
        if self.syncing or tab not in self.links:
            return
        root, other, target = self.links[tab]
        if sip.isdeleted(other) or self.locked(other) or self.locked(tab) or not Path(path).is_relative_to(root):
            self.unlink()
            return
        dest = target / Path(path).relative_to(root)
        def apply(exists):
            if (sip.isdeleted(tab) or sip.isdeleted(other) or self.locked(other)
                    or tab.current_path != path or tab not in self.links):
                return
            if not exists:
                self.win.show_status_message(f"연결된 폴더에 경로가 없습니다 · {dest}")
                return
            if Path(other.current_path) != dest:
                self.syncing = True
                try:
                    other._enter_directory(str(dest), True)
                finally:
                    self.syncing = False
        self.win.jobs.start(self, "pair", lambda stop, emit: dest.is_dir() and
                            dest.resolve().is_relative_to(target.resolve()), None, apply)

    def _pane_at_global_pos(self, global_pos, exclude=None):
        for p in getattr(self.win, "panes", ()):
            if p is exclude or not p.isVisible() or p.width() <= 0 or p.height() <= 0:
                continue
            rect = QRect(p.mapToGlobal(QPoint(0, 0)), p.size())
            if rect.contains(global_pos):
                return p
        return None

    def move_tab_to_pane(self, src_pane, tab, dst_pane) -> bool:
        if src_pane is dst_pane or sip.isdeleted(tab) or not hasattr(tab, "stack"):
            return False
        src_tabs = src_pane.tab_widget
        if src_tabs.indexOf(tab) < 0:
            return False
        if self.locked(tab):
            raise ValueError("잠금을 해제한 뒤 이동하세요.")

        path = str(tab.current_path)
        view_mode = getattr(tab, "view_mode", None)
        sort_by = getattr(tab, "sort_by", None)
        sort_asc = getattr(tab, "sort_asc", None)
        group_by = getattr(tab, "group_by", None)
        history = list(getattr(tab, "history", [path]))
        history_index = getattr(tab, "history_index", max(0, len(history) - 1))
        filter_text = tab.filter_edit.text() if hasattr(tab, "filter_edit") else ""

        new_tab = dst_pane.add_new_tab(path)
        if view_mode and view_mode != getattr(new_tab, "view_mode", None) and hasattr(new_tab, "set_view_mode"):
            new_tab.set_view_mode(view_mode)
        changed_sort = False
        if sort_by is not None and getattr(new_tab, "sort_by", None) != sort_by:
            new_tab.sort_by = sort_by
            changed_sort = True
        if sort_asc is not None and getattr(new_tab, "sort_asc", None) != sort_asc:
            new_tab.sort_asc = sort_asc
            changed_sort = True
        if group_by is not None and getattr(new_tab, "group_by", None) != group_by:
            new_tab.group_by = group_by
            changed_sort = True
        if history:
            new_tab.history = history
            new_tab.history_index = min(max(0, history_index), len(history) - 1)
        if filter_text and hasattr(new_tab, "filter_edit"):
            new_tab.filter_edit.setText(filter_text)
        if changed_sort and hasattr(new_tab, "refresh_preserving_view"):
            new_tab.refresh_preserving_view()

        if len(src_pane.get_all_tab_paths()) <= 1:
            parent_dir = Path(path).parent
            fallback = str(parent_dir) if parent_dir.exists() else str(Path.home())
            src_pane.add_new_tab(fallback)
        cur_idx = src_tabs.indexOf(tab)
        if cur_idx >= 0:
            src_pane.close_tab(cur_idx)

        if dst_pane.isVisible() and hasattr(self.win, "_set_active_pane"):
            self.win._set_active_pane(dst_pane.pane_index)
        if hasattr(self.win, "save_config"):
            self.win.save_config()
        folder_name = Path(path).name or path
        if hasattr(self.win, "show_status_message"):
            self.win.show_status_message(
                f"'{folder_name}' 탭을 {dst_pane.pane_index + 1}번 패널로 이동했습니다.", 4000
            )
        return True

    def eventFilter(self, bar, event):
        if event.type() == QEvent.Type.MouseButtonPress and event.button() == Qt.MouseButton.LeftButton:
            index = bar.tabAt(event.position().toPoint())
            self.drag = (bar, self.bars[bar].tab_widget.widget(index)) if index >= 0 else None
        elif event.type() == QEvent.Type.MouseButtonRelease and self.drag:
            origin, tab = self.drag
            self.drag = None
            if (origin is bar and event.button() == Qt.MouseButton.LeftButton
                    and not bar.rect().adjusted(-28, -28, 28, 28).contains(event.position().toPoint())):
                pane = self.bars[bar]
                global_pos = (
                    event.globalPosition().toPoint()
                    if hasattr(event, "globalPosition")
                    else bar.mapToGlobal(event.position().toPoint())
                )
                target = self._pane_at_global_pos(global_pos, exclude=pane)
                if target is not None:
                    QTimer.singleShot(
                        0, lambda p=pane, t=tab, d=target: self.guard(lambda: self.move_tab_to_pane(p, t, d))
                    )
                else:
                    QTimer.singleShot(0, lambda p=pane, t=tab: self.guard(lambda: self.detach(p, t)))
        return False

    def detach(self, pane, tab):
        tabs = pane.tab_widget
        if sip.isdeleted(tab) or tabs.indexOf(tab) < 0 or not hasattr(tab, "stack"):
            return
        if self.locked(tab):
            raise ValueError("잠금을 해제한 뒤 분리하세요.")
        index = tabs.indexOf(tab)
        original = tab.current_path
        extra = pane.add_new_tab(original) if len(pane.get_all_tab_paths()) == 1 else None
        extra_view = extra.view_mode if extra else None
        tabs.removeTab(index)
        dialog = QDialog(self.win, Qt.WindowType.Window)
        dialog.setWindowTitle(f"PyQuadDir  ·  {original}")
        dialog.resize(900, 680)
        layout = QVBoxLayout(dialog)
        header = QHBoxLayout()
        label = QLabel(f"분리한 탭  ·  패널 {pane.pane_index + 1}", dialog)
        header.addWidget(label, 1)
        restore = QPushButton("원래 패널로 돌아가기", dialog)
        restore.setObjectName("ReturnDetachedTab")
        restore.setStyleSheet(theme(self.win))
        restore.setAutoDefault(False)
        restore.clicked.connect(dialog.close)
        header.addWidget(restore)
        layout.addLayout(header)
        layout.addWidget(tab, 1)
        # removeTab explicitly hides the page. Reparenting does not unhide it.
        tab.show()

        def title(path):
            dialog.setWindowTitle(f"PyQuadDir  ·  {path}")
        tab.pathChanged.connect(title)
        self.detached[dialog] = tab

        def attach():
            if self.detached.pop(dialog, None) is None:
                return
            tab.pathChanged.disconnect(title)
            layout.removeWidget(tab)
            tabs.insertTab(min(index, tabs.count()), tab, pane._short_tab_name(tab.current_path))
            tabs.setCurrentWidget(tab)
            if (extra and not sip.isdeleted(extra) and tabs.indexOf(extra) >= 0
                    and extra.current_path == original and len(extra.history) == 1 and not self.locked(extra)
                    and not extra.property("workspaceName") and not extra.filter_edit.text()
                    and extra.view_mode == extra_view and not extra.selected_file_paths() and extra not in self.links):
                pane.close_tab(tabs.indexOf(extra))
            pane._update_tab_title(tab, tab.current_path)
            if pane.isVisible():
                self.win._set_active_pane(pane.pane_index)
            dialog.deleteLater()
        dialog.finished.connect(attach)
        dialog.show()
