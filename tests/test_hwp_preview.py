"""Coverage of protected previews, paragraph boundaries, and real HWP 5 editing."""

import io
import os
from pathlib import Path
import shutil
import struct
import zlib

import pytest

import pyquaddir_hwp_preview as hwp


@pytest.mark.parametrize("bit", [1, 2, 4, 8, 10, 13, "copy_restricted"])
def test_protected_preview_does_not_read_text(monkeypatch, bit):
    olefile = pytest.importorskip("olefile")
    header = bytearray(b"HWP Document File".ljust(32, b"\0") + b"\0\0\0\5" + b"\0" * 12)
    offset = 40 if bit == "copy_restricted" else 36
    struct.pack_into("<I", header, offset, 2 if bit == "copy_restricted" else 1 << bit)

    class Package:
        def __enter__(self):
            return self

        def __exit__(self, *exc):
            pass

        def get_size(self, name):
            assert name == "FileHeader"
            return len(header)

        def exists(self, name):
            assert name == "FileHeader"
            return True

        def openstream(self, name):
            assert name == "FileHeader"
            return io.BytesIO(header)

    monkeypatch.setattr(olefile, "OleFileIO", lambda path: Package())
    assert "보호된 문서" in hwp.legacy_preview("보호.hwp")


def test_search_skips_control_payloads_automatic_fields_and_nontext_records():
    phrase = "abc".encode("utf-16-le")

    def record(tag, data):
        return struct.pack("<I", (len(data) << 20) | tag) + data

    def control(code):
        word = struct.pack("<H", code)
        return word + phrase + b"\0" * 6 + word

    text = control(11) + control(3) + phrase + control(4) + phrase + b"\r\0"
    body = record(66, phrase) + record(67, text)
    assert list(hwp._text_matches(body, phrase)) == [len(body) - len(phrase) - 2]


def test_checked_section_checksum_and_budget():
    data = "문단 텍스트".encode("utf-16-le")
    encoder = zlib.compressobj(wbits=-15)
    raw = encoder.compress(data) + encoder.flush()
    trailer = struct.pack("<II", zlib.crc32(data), len(data))
    assert hwp._section_content(raw + trailer, True, len(data)) == (data, True)
    with pytest.raises(ValueError):
        hwp._section_content(raw, True, len(data) - 1)
    with pytest.raises(ValueError):
        hwp._section_content(raw + b"bad", True, len(data))


def test_hancom_table_template_copy_reopen(tmp_path):
    if os.name != "nt":
        pytest.skip("Windows Structured Storage")
    olefile = pytest.importorskip("olefile")
    pytest.importorskip("pythoncom")
    template = (Path(os.environ.get("ProgramFiles(x86)", "C:/Program Files (x86)"))
                / "Hnc/Office 2024/HOffice130/Bin/HncPrivacy/Summary_Report_Template.hwp")
    if not template.is_file():
        pytest.skip("Requires the Hancom Office 2024 sample template")
    source, output = tmp_path / "원본.hwp", tmp_path / "수정.hwp"
    shutil.copyfile(template, source)
    old, new = "검사 기간", "작업 기간"
    original = source.read_bytes()
    with pytest.raises(FileExistsError):
        hwp.save_legacy_replacement_copy(source, source, old, new)
    with pytest.raises(ValueError):
        hwp.save_legacy_replacement_copy(source, output, old, new * 30)
    assert not output.exists()
    assert hwp.save_legacy_replacement_copy(source, output, old, new) == output
    assert source.read_bytes() == original
    assert new in hwp.legacy_preview(output) and old not in hwp.legacy_preview(output)
    with olefile.OleFileIO(str(source)) as before, olefile.OleFileIO(str(output)) as after:
        names = {tuple(p) for p in before.listdir()}
        assert {tuple(p) for p in after.listdir()} == names - {("PrvImage",)}
        for path in names - {("PrvImage",)}:
            first, second = before.openstream(path).read(), after.openstream(path).read()
            if path == ("BodyText", "Section0"):
                first, second = zlib.decompress(first, -15), zlib.decompress(second, -15)
            if path in (("BodyText", "Section0"), ("PrvText",)):
                assert first.count(old.encode("utf-16-le")) == 1
                first = first.replace(old.encode("utf-16-le"), new.encode("utf-16-le"))
            assert first == second
    saved = output.read_bytes()
    with pytest.raises(FileExistsError):
        hwp.save_legacy_replacement_copy(source, output, old, new)
    assert output.read_bytes() == saved


@pytest.mark.parametrize("new", ["검사 예정 기간", "기간"])
def test_plain_paragraph_resize_preserves_records(tmp_path, new):
    if os.name != "nt":
        pytest.skip("Windows Structured Storage")
    olefile = pytest.importorskip("olefile")
    template = (Path(os.environ.get("ProgramFiles(x86)", "C:/Program Files (x86)"))
                / "Hnc/Office 2024/HOffice130/Bin/HncPrivacy/Summary_Report_Template.hwp")
    if not template.is_file():
        pytest.skip("Hancom Office 2024 sample")
    src, dst = tmp_path / "읽기전용.hwp", tmp_path / "사본.hwp"
    shutil.copyfile(template, src)
    src.chmod(0o444)
    try:
        hwp.save_legacy_replacement_copy(src, dst, "검사 기간", new)
        assert src.read_bytes() == template.read_bytes()
        assert new in hwp.legacy_preview(dst)
        records = []
        for file in (src, dst):
            with olefile.OleFileIO(str(file)) as pkg:
                data, _ = hwp._section_content(pkg.openstream("BodyText/Section0").read(), True, hwp._BODY_LIMIT)
                records.append([(tag, level, data[start:end]) for tag, level, _, start, end in hwp._records(data)])
        before, after = records
        assert len(before) == len(after)
        changed = [i for i in range(len(before)) if before[i] != after[i]]
        assert len(changed) == 2
        para, text = changed
        assert before[para][:2] == after[para][:2] and before[para][0] == 66
        assert before[para][2][4:] == after[para][2][4:]
        assert (int.from_bytes(after[para][2][:4], "little") & 0x7fffffff) == len(new) + 1
        assert before[text][0] == 67 and after[text][2].decode("utf-16-le") == new + "\r"
    finally:
        src.chmod(0o666)


def test_length_change_leaves_a_mixed_style_paragraph_to_the_layout_editor():
    def record(tag, level, payload):
        return struct.pack("<I", tag | (level << 10) | (len(payload) << 20)) + payload

    header = bytearray(22)
    struct.pack_into("<I", header, 0, 5)
    struct.pack_into("<HHH", header, 12, 2, 0, 1)
    original = "계약기간\r".encode("utf-16-le")
    body = (record(66, 0, header) + record(67, 1, original)
            + record(68, 1, struct.pack("<IIII", 0, 1, 2, 2))
            + record(69, 1, bytes(36)))
    with pytest.raises(ValueError, match="여러 서식"):
        hwp._resize_plain_paragraph(body, body.index(original), original[:-2], "기간".encode("utf-16-le"))
