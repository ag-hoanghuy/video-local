import pytest


@pytest.fixture(autouse=True)
def khong_co_nhac(tmp_path, monkeypatch):
    """Kho nhạc trên máy không được làm đổi kết quả test: mặc định coi như chưa tải bài nào."""
    monkeypatch.setenv("STUDIO_NHAC", str(tmp_path / "nhac"))
