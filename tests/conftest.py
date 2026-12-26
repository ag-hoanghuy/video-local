import pytest


@pytest.fixture(autouse=True)
def khong_co_nhac(tmp_path, monkeypatch):
    """Kho nhạc trên máy không được làm đổi kết quả test: mặc định coi như chưa tải bài nào."""
    monkeypatch.setenv("STUDIO_NHAC", str(tmp_path / "nhac"))


@pytest.fixture(autouse=True)
def khong_goi_codex(monkeypatch):
    """Test không bao giờ gọi Codex thật (tốn lượt của người dùng). Bài nào cần thì thay bằng Codex giả, xem test_codex.py."""
    monkeypatch.setenv("STUDIO_CODEX", "tat")
