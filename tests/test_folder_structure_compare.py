from pyquaddir_addons import CompareOptions, CompareStatus, compare_directories, execute_selective_sync_copy


def test_recursive_structure_includes_empty_folders_and_distinguishes_types(tmp_path):
    left, right = tmp_path / "기준", tmp_path / "작업"
    for root in (left, right):
        (root / "공통").mkdir(parents=True)
    (left / "공통" / "빈 폴더").mkdir()
    (left / "자료").mkdir()
    (right / "자료").write_text("자료", encoding="utf-8", newline="\n")
    options = CompareOptions(recursive=True, verify_sha256=True)
    for a, b, missing_side in ((left, right, CompareStatus.LEFT_ONLY),
                               (right, left, CompareStatus.RIGHT_ONLY)):
        result = compare_directories(str(a), str(b), options)
        rows = {e.rel_display: e for e in result.entries}
        assert rows["공통"].status == CompareStatus.IDENTICAL
        assert rows["공통/빈 폴더"].status == missing_side
        assert rows["자료"].status == CompareStatus.DIFF_TYPE
        sync = execute_selective_sync_copy([rows["자료"]], "left_to_right", str(a), str(b))
        assert sync.copied_count == 0 and sync.skipped_conflicts
    assert (left / "자료").is_dir()
    assert (right / "자료").read_text(encoding="utf-8") == "자료"


def test_compare_dialog_follows_visible_tabs_and_keeps_manually_picked_folder(tmp_path, monkeypatch):
    import pytest
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    widgets = pytest.importorskip("PyQt6.QtWidgets")
    from PyQt6.QtTest import QTest
    from pyquaddir_addons import _open_compare_panes_dialog

    app = widgets.QApplication.instance() or widgets.QApplication([])
    window = widgets.QMainWindow()
    paths = []
    for index in range(4):
        folder = tmp_path / str(index)
        folder.mkdir()
        (folder / f"{index}.txt").write_text(str(index), newline="\n")
        paths.append(str(folder))
    panes = [(str(i), path) for i, path in enumerate(paths[:3])]
    active = 1

    def open_dialog():
        return _open_compare_panes_dialog(
            window, panes, active, False, False, lambda: None,
            current_panes=lambda: (panes, active, [0, 1]),
        )

    dialog = open_dialog()
    try:
        left, right = dialog.findChildren(widgets.QComboBox)[:2]
        assert (left.currentData(), right.currentData()) == (paths[1], paths[0])
        panes[0] = ("0", paths[3])
        active = 0
        assert open_dialog() is dialog
        assert (left.currentData(), right.currentData()) == (paths[3], paths[1])
        right.setCurrentIndex(2)
        panes[2] = ("2", paths[0])
        open_dialog()
        assert right.currentData() == paths[2]
        table = dialog.findChild(widgets.QTableWidget)
        for _ in range(100):
            if table.rowCount() == 2:
                break
            QTest.qWait(20)
        assert {table.item(r, 1).text() for r in range(table.rowCount())} == {"2.txt", "3.txt"}
    finally:
        dialog.close()
        window.close()
        app.processEvents()
