"""Codex làm phần xem hình, viết lời; hỏng thì Qwen làm tiếp. Dùng Codex giả, không gọi Codex thật."""

import base64
import json
import os
import sys
import time

import pytest
import requests

from test_studio import cho, den_ke_hoach, moi_truong  # noqa: F401
from studio import cai_dat, cau_noi, codex, dieu_phoi, may

GIA = r'''
import json, os, sys, time, urllib.request
from pathlib import Path
goc = Path(__file__).parent
dk = json.loads((goc / "dk.json").read_text(encoding="utf-8"))
a = sys.argv[1:]
if a[:2] == ["login", "status"]:
    sys.exit(0 if dk.get("vao", True) else 1)
if a[:2] == ["debug", "models"]:
    print(json.dumps({"models": [{"slug": "gpt-a", "display_name": "GPT A", "visibility": "list"}, {"slug": "an", "visibility": "hide"}]})); sys.exit(0)
lay = lambda k: a[a.index(k) + 1] if k in a else ""
cau = sys.stdin.buffer.read().decode("utf-8")
he = next(x for x in a if x.startswith("model_instructions_file=")).split("'")[1]
with (goc / "hoi.jsonl").open("a", encoding="utf-8") as f:
    f.write(json.dumps({"cau": cau, "he": Path(he).read_text(encoding="utf-8"), "model": lay("-m"), "anh": a.count("-i"), "a": a}) + "\n")
n = len((goc / "hoi.jsonl").read_text(encoding="utf-8").splitlines())
def hong(chu):
    print(json.dumps({"type": "error", "message": chu})); print(json.dumps({"type": "turn.failed", "error": {"message": chu}})); sys.exit(1)
if dk.get("ngu"):
    time.sleep(dk["ngu"])
if lay("-m") in dk.get("model_sai", []):
    hong(f"The '{lay('-m')}' model is not supported when using Codex with a ChatGPT account.")
if n > dk.get("het_sau", 10 ** 9):
    hong(dk.get("loi", "You've hit your usage limit. Try again later."))
if "tra" in dk:
    tra = dk["tra"][min(n, len(dk["tra"])) - 1]
else:
    k = json.loads(Path(lay("--output-schema")).read_text(encoding="utf-8"))
    r = urllib.request.Request(os.environ["STUDIO_OLLAMA_URL"] + "/api/chat", data=json.dumps({"format": k, "messages": [{"role": "system", "content": ""}, {"role": "user", "content": cau}]}).encode())
    tra = json.loads(urllib.request.urlopen(r).read())["message"]["content"]
Path(lay("-o")).write_text(tra, encoding="utf-8")
print(json.dumps({"type": "turn.completed", "usage": {"input_tokens": 100, "output_tokens": 10}}))
'''


class CodexGia:
    def __init__(self, tm):
        self.tm = tm
        tm.mkdir()
        (tm / "gia.py").write_text(GIA, encoding="utf-8")
        self.dat()

    def dat(self, **dk):
        (self.tm / "dk.json").write_text(json.dumps(dk), encoding="utf-8")
        codex._nho.clear()
        codex.model_hong.clear()

    @property
    def hoi(self):
        f = self.tm / "hoi.jsonl"
        return [json.loads(x) for x in f.read_text(encoding="utf-8").splitlines()] if f.is_file() else []


@pytest.fixture()
def cx(tmp_path, monkeypatch):
    g = CodexGia(tmp_path / "codex")
    if os.name == "nt":
        lenh = g.tm / "codex.cmd"
        lenh.write_text(f'@"{sys.executable}" "%~dp0gia.py" %*\n', encoding="utf-8")
    else:
        lenh = g.tm / "codex"
        lenh.write_text(f'#!/bin/sh\nexec "{sys.executable}" "{g.tm / "gia.py"}" "$@"\n', encoding="utf-8")
        lenh.chmod(0o755)
    monkeypatch.setenv("STUDIO_CODEX", str(lenh))
    monkeypatch.setenv("STUDIO_OUT", str(tmp_path / "kho"))
    yield g
    may._codex_hong.clear()
    codex._nho.clear()
    codex.model_hong.clear()


KHUON = {"type": "object", "properties": {"a": {"type": "string"}, "b": {"type": "array", "items": {"type": "object", "properties": {"c": {"type": "integer"}}}}}, "required": ["a"]}


def test_khuon_theo_luat_openai():
    k = codex.khuon_chat(KHUON)
    assert k["required"] == ["a", "b"] and k["additionalProperties"] is False
    assert k["properties"]["b"]["items"]["required"] == ["c"] and k["properties"]["b"]["items"]["additionalProperties"] is False


def test_mot_cau(cx):
    cx.dat(tra=['{"a": "chào", "b": []}'])
    may.bat_dau_codex()
    truoc = dict(codex.da_dung)
    assert may.viet_qwen("Bạn viết lời.", "Viết 'đi' & \"về\" 100%", KHUON) == {"a": "chào", "b": []}
    x = cx.hoi[0]
    assert x["cau"] == "Viết 'đi' & \"về\" 100%" and x["he"] == "Bạn viết lời." and x["model"] == "gpt-6.2-sol"
    assert "model_reasoning_effort=medium" in x["a"] and x["a"][x["a"].index("-s") + 1] == "read-only" and "shell_tool" in x["a"]
    assert codex.da_dung["luot"] - truoc["luot"] == 1 and codex.da_dung["gui"] - truoc["gui"] == 100


def test_tra_sai_thi_hoi_lai_kem_ly_do(cx):
    cx.dat(tra=["không phải json", '{"a": "xấu", "b": []}', '{"a": "tốt", "b": []}'])
    may.bat_dau_codex()

    def kiem(d):
        if d["a"] == "xấu":
            raise ValueError("chữ chưa đạt")
    assert may.viet_qwen("h", "c", KHUON, kiem)["a"] == "tốt"
    assert len(cx.hoi) == 3 and "chữ chưa đạt" in cx.hoi[2]["cau"]


def test_model_khong_co_thi_dung_mac_dinh(cx):
    cx.dat(model_sai=["gpt-6.2-sol"], tra=['{"a": "x", "b": []}'] * 4)
    may.bat_dau_codex()
    may.viet_qwen("h", "c", KHUON)
    may.viet_qwen("h", "c2", KHUON)
    assert [x["model"] for x in cx.hoi] == ["gpt-6.2-sol", "", ""] and codex.model_hong == {"gpt-6.2-sol"}


@pytest.mark.parametrize("loi, chu", [("You've hit your usage limit.", "hết lượt"), ("401 Unauthorized", "đăng xuất"), ("stream disconnected", "Codex lỗi")])
def test_hong_ma_khong_co_ollama_thi_bao(cx, monkeypatch, loi, chu):
    monkeypatch.setenv("STUDIO_OLLAMA_URL", "http://127.0.0.1:9")
    monkeypatch.setattr(codex.time, "sleep", lambda s, ngu=time.sleep: ngu(min(s, 0.2)))
    cx.dat(het_sau=0, loi=loi)
    may.bat_dau_codex()
    with pytest.raises(may.LoiStudio, match=chu):
        may.viet_qwen("h", "c", KHUON)


def test_dung_giua_chung(cx):
    cx.dat(ngu=30, tra=["{}"])
    may.bat_dau_codex()
    t = time.time()
    with pytest.raises(may.DaDung):
        may.viet_qwen("h", "c", KHUON, dung=lambda: time.time() - t > 1)
    assert time.time() - t < 10


def test_trang_thai(cx):
    assert codex.trang_thai() == {"co": True, "dang_nhap": True, "models": [{"id": "gpt-a", "ten": "GPT A"}]}
    cx.dat(vao=False)
    assert codex.vuong() == "chưa đăng nhập Codex"


def test_cai_dat(cx):
    assert cai_dat.doc()["bo_nao"] == "codex"
    assert cai_dat.luu({"codex_viet": "gpt-9", "codex_viet_muc": "xhigh"})["codex_viet"] == "gpt-9"
    for sai in ({"codex_viet": "a b"}, {"codex_viet": "--evil"}, {"codex_viet_muc": "ultra"}, {"bo_nao": "gemini"}):
        with pytest.raises(ValueError):
            cai_dat.luu(sai)
    cai_dat.luu({"bo_nao": "qwen"})
    may.bat_dau_codex()
    assert not may.dung_codex() and not may.codex_hong()


def test_cau_noi(cx, tmp_path, monkeypatch):
    cx.dat(tra=['{"ok": 1}'])
    may.bat_dau_codex()
    hoi = lambda dc, model="codex": requests.post(dc + "/api/chat", json={"model": model, "messages": [{"role": "user", "content": "xem", "images": [base64.b64encode(b"x").decode()]}]}, timeout=20)
    with cau_noi.mo(tmp_path) as dc:
        assert hoi(dc).json()["message"]["content"] == '{"ok": 1}' and cx.hoi[0]["anh"] == 1 and cx.hoi[0]["model"] == "gpt-6.1-terra"
        assert hoi(dc.rsplit("/", 1)[0] + "/sai").status_code == 404
        cx.dat(het_sau=0)
        assert hoi(dc).status_code == 403 and "hết lượt" in may.codex_hong()
        n = len(cx.hoi)
        assert hoi(dc).status_code == 403 and len(cx.hoi) == n  # đã hỏng thì không gọi lại


def test_ca_luong_bang_codex(cx, moi_truong):  # noqa: F811
    web, q, cf, tmp = moi_truong
    d = den_ke_hoach(web, tmp)
    assert cx.hoi and len(cx.hoi) >= len(q.hoi) and not any(x.startswith(dieu_phoi.QWEN_THAY) for x in d["chu_y"])
    nk = next((tmp / "kho").glob("*/nhat_ky.txt")).read_text(encoding="utf-8")
    assert "Codex, viết lời:" in nk and "kịch bản viết bằng codex gpt-6.2-sol medium" in nk


def test_het_luot_giua_chung_qwen_lam_tiep(cx, moi_truong):  # noqa: F811
    web, q, cf, tmp = moi_truong
    cx.dat(het_sau=6)
    d = den_ke_hoach(web, tmp)
    bao = [x for x in d["chu_y"] if x.startswith(dieu_phoi.QWEN_THAY)]
    assert len(cx.hoi) == 7 and any("messages" in x and "options" in x for x in q.hoi)
    assert len(bao) == 1 and "viết lời" in bao[0] and "hết lượt" in bao[0]


def test_chua_dang_nhap_qwen_lam_het(cx, moi_truong):  # noqa: F811
    web, q, cf, tmp = moi_truong
    cx.dat(vao=False)
    d = den_ke_hoach(web, tmp)
    assert not cx.hoi and [x for x in d["chu_y"] if "chưa đăng nhập Codex" in x]


def test_khong_ollama_van_chay(cx, moi_truong, monkeypatch):  # noqa: F811
    monkeypatch.setattr(may, "ollama_chay", lambda: False)
    web, q, cf, tmp = moi_truong
    assert den_ke_hoach(web, tmp)["trang_thai"] == "ke_hoach"
    assert web.get("/api/codex").json()["dang_nhap"] is True
