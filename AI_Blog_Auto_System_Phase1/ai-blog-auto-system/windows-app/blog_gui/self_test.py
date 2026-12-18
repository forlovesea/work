"""Offline frozen-EXE smoke; writes only below an explicitly provided directory."""
import base64
import io
import json
import zipfile
from pathlib import Path

import httpx
from PIL import Image
from PySide6.QtWidgets import QApplication
from .storage import Store, Settings
from .services import Services
from .manual import ManualHandoff, AUTO_PUBLISH_ENABLED
from .window import MainWindow
from .workflow import VERSION, author_locally
from .chatgpt import ChatGPT
from .writing import WRITING_VERSION


def _self_test_transport(request):
    if request.url.path.endswith("/responses"):
        article = {
            "title_candidates": ["점검 제목 1", "점검 제목 2", "점검 제목 3"],
            "title": "실행 파일 자체 점검",
            "summary": "AI 응답 처리 경로를 확인합니다.",
            "sections": [{"heading": "검증", "body": "실행 파일 점검용 테스트 응답입니다."}],
            "tags": ["점검"],
            "seo_keywords": ["점검"],
        }
        return httpx.Response(200, json={
            "status": "completed",
            "output": [{"content": [{"type": "output_text", "text": json.dumps(article, ensure_ascii=False)}]}],
        })
    if request.url.path.endswith("/images/generations"):
        buffer = io.BytesIO()
        Image.new("RGB", (8, 8), "teal").save(buffer, format="PNG")
        encoded = base64.b64encode(buffer.getvalue()).decode("ascii")
        return httpx.Response(200, json={"data": [{"b64_json": encoded}]})
    raise AssertionError("Unexpected self-test request: " + str(request.url))


def run(directory):
    directory = Path(directory).resolve()
    directory.mkdir(parents=True, exist_ok=True)
    class EmptyVault:
        def __init__(self):
            self.values = {}
        def get(self, name):
            return self.values.get(name, "")
        def set(self, name, value):
            self.values[name] = value
    app = QApplication.instance() or QApplication([])
    store = Store(directory / "desktop")
    config = Settings(initialized=True, writer_provider="openai")
    store.save_settings(config)
    service = Services(store, lambda: httpx.Client(transport=httpx.MockTransport(_self_test_transport)))
    api_key = "self-test-api-key"
    session = ChatGPT(Store(directory / "credential-smoke"), EmptyVault())
    session.save({"accounts": {}, "active": "", "test": "frozen-encryption-check"})
    assert session.records()["test"] == "frozen-encryption-check"
    assert b"frozen-encryption-check" not in session.path.read_bytes()
    news_draft = service.write_news_draft(config, api_key, {
        "title": "EXE 뉴스 작성 점검", "url": "https://n.news.naver.com/article/001/0000000001",
        "summary": "오프라인 자체 점검 입력",
    })
    assert len(news_draft["article"]["images"]) == 1
    assert Path(news_draft["article"]["images"][0]["path"]).is_file()
    automatic = author_locally(service, Settings(writer_provider="openai", scheduled_image=True), api_key)
    assert Path(automatic["path"]).is_file()
    assert len(automatic["article"]["images"]) == 1
    article = service.write_article(config, api_key, "EXE 통합 시험")
    image = service.generate_image(config, api_key, "EXE image")
    article["images"] = [{**image, "id": "test", "caption": "EXE image"}]
    store.save_article(article)
    path = ManualHandoff(service).prepare(config, article, failed=True)
    with zipfile.ZipFile(path) as archive:
        assert {"index.html", "article.docx", "article.txt", "manifest.json"} <= set(archive.namelist())
        manifest = json.loads(archive.read("manifest.json"))
        assert len(manifest["image_order"]) == 1
    window = MainWindow(store, EmptyVault())
    assert [window.nav.item(i).text() for i in range(window.nav.count()) if not window.nav.item(i).isHidden()] == [
        "대시보드", "설정", "뉴스 수집", "AI 글쓰기", "로그 관리", "콘텐츠 출력"]
    assert not window.config.schedule_enabled
    assert "write_news_draft" in window.buttons
    window.nav.setCurrentRow(1)
    window.show()
    app.processEvents()
    window.grab().save(str(directory / "settings.png"))
    window.display_article(article)
    window.nav.setCurrentRow(5)
    assert window.writing_profile.findData("travel") >= 0
    assert window.writing_profile.findData("essay") >= 0
    window.author_notes.setPlainText("직접 경험과 참고 자료 입력 시험")
    assert window.author_notes.toPlainText() == "직접 경험과 참고 자료 입력 시험"
    assert article["writing_version"] == WRITING_VERSION
    app.processEvents()
    window.grab().save(str(directory / "writer.png"))
    window.login_state.setCurrentText("만료")
    window.record_login()
    assert store.get("naver_status")["state"] == "만료"
    window.close()
    app.processEvents()
    assert not AUTO_PUBLISH_ENABLED
    (directory / "result.json").write_text(json.dumps({"passed": True, "version": VERSION, "writing_version": WRITING_VERSION,
        "checks": ["encrypted ChatGPT credential roundtrip (test-only vault)", "local automatic authoring without server",
                   "selected news source to article and attached image", "automatic image attachment and ZIP",
                   "Qt GUI initialization", "AI request/response path via local fixture", "DOCX/ZIP/manifest", "login recording",
                   "auto publish disabled"]}, indent=2), encoding="utf-8")
    return 0
