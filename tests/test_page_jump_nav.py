"""Regressions for PageJumpSpinBox P0 viewer navigation UX."""
from PyQt6.QtCore import QPoint, QPointF, Qt
from PyQt6.QtGui import QWheelEvent
from PyQt6.QtWidgets import QAbstractSpinBox, QApplication

from pyquaddir_viewer import DocumentView, PageJumpSpinBox


class _FakeJobs:
    def cancel(self, *args, **kwargs):
        pass

    def start(self, *args, **kwargs):
        pass


class _FakeMainWindow:
    def __init__(self):
        self.jobs = _FakeJobs()
        self.dark_mode = False


class _FakeHost:
    def __init__(self):
        self.main_window = _FakeMainWindow()
        self.last_page = 1


def _qapp():
    return QApplication.instance() or QApplication([])


def test_page_jump_spinbox_blocks_arrows_and_wheel_jumps():
    app = _qapp()
    spin = PageJumpSpinBox()
    spin.setRange(1, 38)
    spin.setValue(4)

    assert spin.buttonSymbols() == QAbstractSpinBox.ButtonSymbols.NoButtons
    assert spin.keyboardTracking() is False
    assert spin.suffix() == ""

    wheel = QWheelEvent(
        QPointF(10, 10),
        QPointF(10, 10),
        QPoint(0, 120),
        QPoint(0, 120),
        Qt.MouseButton.NoButton,
        Qt.KeyboardModifier.NoModifier,
        Qt.ScrollPhase.NoScrollPhase,
        False,
    )
    wheel.accept()
    spin.wheelEvent(wheel)
    app.processEvents()
    assert wheel.isAccepted() is False
    assert spin.value() == 4
    spin.deleteLater()


def test_document_view_uses_external_total_label_and_steps_pages(tmp_path):
    app = _qapp()
    from PyQt6.QtWidgets import QWidget

    parent = QWidget()
    parent.main_window = _FakeMainWindow()
    parent.last_page = 1

    fake_file = tmp_path / "sample.docx"
    fake_file.write_bytes(b"")
    view = DocumentView(parent, fake_file, ("pages", (b"", ["p1", "p2", "p3", "p4"])))
    app.processEvents()

    assert isinstance(view.page, PageJumpSpinBox)
    assert view.page.suffix() == ""
    assert view.page_total.text() == "/ 4"
    assert view.page.value() == 1

    view.page.stepUp()
    assert view.page.value() == 2
    view.page.setValue(4)
    assert view.page.value() == 4
    view.page.stepDown()
    assert view.page.value() == 3

    view.deleteLater()
    parent.deleteLater()
