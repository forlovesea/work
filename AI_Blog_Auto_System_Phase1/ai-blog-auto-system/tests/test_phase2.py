import base64
import io
import json
import os
import sys
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "windows-app"))

import httpx
import pytest
from PIL import Image
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QFileDialog, QWizard

from blog_gui.scheduling import ScheduleEngine, missed_schedule, triggers
from blog_gui.services import ServiceError, Services, safe_error
from blog_gui.storage import Settings, Store
from blog_gui.window import MainWindow, SetupWizard
from ai_fixture import handler as ai_handler


class MemoryVault:
    def __init__(self):
        self.values = {}

    def get(self, name):
        return self.values.get(name, "")

    def set(self, name, value):
        self.values[name] = value


@pytest.fixture
def store(tmp_path):
    return Store(tmp_path / "desktop")


def test_settings_have_no_mock_mode(tmp_path):
    assert not hasattr(Store(tmp_path / "desktop").settings(), "mock")


def service_with_transport(store, handler):
    return Services(store, lambda: httpx.Client(transport=httpx.MockTransport(handler)))


def ai_service(store):
    return service_with_transport(store, ai_handler)


def naver_ranking_page(entries):
    cards = []
    for publisher, rank, title, url, published in entries:
        cards.append(
            f'<div class="_officeCard"><strong class="rankingnews_name">{publisher}</strong>'
            f'<ul class="rankingnews_list"><li><em class="list_ranking_num">{rank}<span>위</span></em>'
            f'<div><a class="list_title" href="{url}">{title}</a>'
            f'<span class="list_time">{published}</span></div></li></ul></div>'
        )
    return ("<!doctype html><html><body>" + "".join(cards) + "</body></html>").encode()


def test_ai_article_dedup_and_png_with_test_transport(store):
    service = ai_service(store)
    config = Settings()
    article = service.write_article(config, "test-api-key", "테스트 주제")
    again = service.write_article(config, "test-api-key", "테스트 주제")
    assert article["id"] == again["id"]
    assert len(store.articles()) == 1
    assert len(article["title_candidates"]) == 3
    result = service.generate_image(config, "test-api-key", "도시 일러스트", "1536x1024")
    with Image.open(result["path"]) as image:
        assert image.format == "PNG"
    assert Path(result["path"]).with_suffix(".json").exists()


def test_legacy_mock_news_is_removed_from_local_history(store):
    store.save_news([{
        "title": "[MOCK] 테스트 뉴스", "url": "https://example.com/mock/1",
        "summary": "테스트 데이터", "published": "now", "mock": True,
    }])

    assert store.news() == []
    db = store.connect()
    try:
        assert db.execute("SELECT COUNT(*) FROM news").fetchone()[0] == 0
    finally:
        db.close()


def test_legacy_mock_article_is_removed_from_local_history(store):
    store.save_article({
        "id": "legacy-test-draft", "created_at": "2026-01-01T00:00:00+00:00",
        "title": "[MOCK] legacy draft", "mock": True,
    })

    assert store.articles() == []
    with store.connect() as db:
        assert db.execute("SELECT COUNT(*) FROM articles").fetchone()[0] == 0


def test_dedup_beyond_history_limit_and_after_restart(store):
    service = ai_service(store)
    original = service.write_article(Settings(), "test-api-key", "original")
    for i in range(101):
        store.save_article({"id": str(i), "created_at": "2099", "signature": f"different-{i}"})
    reopened = Store(store.directory)
    again = ai_service(reopened).write_article(Settings(), "test-api-key", "original")
    assert again["id"] == original["id"]


def test_real_naver_news_deduplicates_ai_article(store):
    page = naver_ranking_page([
        ("언론사", 1, "인기 뉴스", "https://n.news.naver.com/article/001/0000000001", "3시간전"),
    ])
    def handler(request):
        if request.url.host == "news.naver.com":
            return httpx.Response(200, content=page)
        return ai_handler(request)
    service = service_with_transport(store, handler)
    config = Settings()
    news = service.collect_news()
    assert news[0]["title"] == "인기 뉴스"
    first = service.write_article(config, "test-api-key", "topic", news)
    second = service.write_article(config, "test-api-key", "topic", service.collect_news())
    assert first["id"] == second["id"]


def test_naver_ranking_parsing_deduplicates_and_rejects_non_naver_links(store):
    page = naver_ranking_page([
        ("언론사A", 1, "뉴스 &amp; 속보", "https://n.news.naver.com/article/001/0000000001", "3시간전"),
        ("언론사B", 1, "중복", "https://n.news.naver.com/article/001/0000000001?ntype=RANKING", "2시간전"),
        ("언론사C", 1, "외부 링크", "https://example.com/story", "1시간전"),
    ]) + b"<script>window.executed = true;</script>"
    service = service_with_transport(store, lambda request: httpx.Response(200, content=page))

    items = service.collect_news()

    assert len(items) == 1
    assert items[0]["title"] == "뉴스 & 속보"
    assert items[0]["published"] == "3시간전"
    assert "언론사A 1위" in items[0]["summary"]
    assert items[0]["url"] == "https://n.news.naver.com/article/001/0000000001"
    assert "mock" not in items[0]
    assert len(store.news()) == 1


def test_naver_news_collection_caps_list_at_ten_in_page_order(store):
    entries = [
        (f"언론사{number}", 1, f"인기 뉴스 {number}",
         f"https://n.news.naver.com/article/001/{number:010d}", f"{number}시간전")
        for number in range(1, 13)
    ]
    page = naver_ranking_page(entries)
    service = service_with_transport(store, lambda request: httpx.Response(200, content=page))

    items = service.collect_news()

    assert len(items) == 10
    assert [item["title"] for item in items] == [f"인기 뉴스 {number}" for number in range(1, 11)]


def test_naver_news_rejects_oversized_or_empty_ranking_page(store):
    service = service_with_transport(store, lambda request: httpx.Response(200, content=b"x" * (2 * 1024 * 1024 + 1)))
    with pytest.raises(ServiceError, match="2 MiB"):
        service.collect_news()

    service = service_with_transport(store, lambda request: httpx.Response(200, content=b"<html>no ranking entries</html>"))
    with pytest.raises(ServiceError, match="랭킹을 찾지 못했습니다"):
        service.collect_news()


def test_naver_news_http_error_is_not_treated_as_mock_content(store):
    service = service_with_transport(store, lambda request: httpx.Response(503, content=b"unavailable"))
    with pytest.raises(httpx.HTTPStatusError):
        service.collect_news()


def test_naver_news_uses_fixed_ranking_page(store):
    page = naver_ranking_page([
        ("언론사", 1, "네이버 뉴스", "https://n.news.naver.com/article/001/0000000001", "방금전"),
    ])
    requests = []
    def handler(request):
        requests.append(request)
        return httpx.Response(200, content=page)
    service = service_with_transport(store, handler)

    service.collect_news()

    assert len(requests) == 1
    assert str(requests[0].url) == "https://news.naver.com/main/ranking/popularDay.naver?mid=etc&sid1=111"


def test_openai_text_and_image_contract(store):
    content = {"title_candidates": ["a", "b", "c"], "title": "title", "summary": "summary",
               "sections": [{"heading": "head", "body": "body"}], "tags": ["tag"], "seo_keywords": ["key"]}
    buffer = io.BytesIO()
    Image.new("RGB", (8, 8)).save(buffer, format="PNG")
    calls = []
    def handler(request):
        calls.append(request)
        body = json.loads(request.content)
        assert request.headers["Authorization"] == "Bearer test-api-key"
        if request.url.path.endswith("responses"):
            assert body["store"] is False and body["text"]["format"]["type"] == "json_object"
            return httpx.Response(200, json={"status": "completed", "output": [{"content": [{"type": "output_text", "text": json.dumps(content)}]}]})
        assert body["size"] == "1024x1024" and body["n"] == 1
        return httpx.Response(200, json={"data": [{"b64_json": base64.b64encode(buffer.getvalue()).decode()}]})
    service = service_with_transport(store, handler)
    config = Settings()
    article = service.write_article(config, "test-api-key", "topic")
    result = service.generate_image(config, "test-api-key", "illustration")
    assert "mock" not in article and "mock" not in result and len(calls) == 2
    assert "test-api-key" not in store.path.read_bytes().decode(errors="ignore")


@pytest.mark.parametrize("body", [
    {"status": "incomplete", "output": []},
    {"status": "completed", "output": [{"content": [{"type": "output_text", "text": "not JSON"}]}]},
    {"status": "completed", "output": [{"content": [{"type": "output_text", "text": "{}"}]}]},
])
def test_invalid_ai_response_is_not_saved(store, body):
    service = service_with_transport(store, lambda r: httpx.Response(200, json=body))
    with pytest.raises(ServiceError):
        service.write_article(Settings(), "test-key", "topic")
    assert store.articles() == []


def test_secrets_not_in_errors_or_config(store):
    request = httpx.Request("POST", "https://api.openai.com/v1/responses", headers={"Authorization": "Bearer SECRET"})
    response = httpx.Response(401, request=request, text="SECRET")
    with pytest.raises(httpx.HTTPStatusError) as caught:
        response.raise_for_status()
    assert "SECRET" not in safe_error(caught.value)
    store.save_settings(Settings())
    assert "key" not in store.get("config") and "token" not in store.get("config")


def test_schedule_timezone_weekdays_resume_and_toggle():
    config = Settings(schedule_enabled=True, times=["08:00"], weekdays=[0])
    before = datetime(2026, 11, 15, 23, 0, tzinfo=timezone.utc)  # Monday 08:00 Seoul
    trigger = list(triggers(config))[0]
    assert trigger.get_next_fire_time(None, before).hour == 8
    assert str(trigger.timezone) == "Asia/Seoul"
    assert missed_schedule(config, (before - timedelta(minutes=1)).isoformat(), before)
    engine = ScheduleEngine(lambda: None)
    try:
        engine.apply(config)
        assert len(engine.next_runs()) == 1
        config.schedule_enabled = False
        engine.apply(config)
        assert engine.next_runs() == []
    finally:
        engine.stop()


def test_scheduler_actually_dispatches():
    from apscheduler.events import EVENT_JOB_SUBMITTED
    fired = threading.Event()
    submitted = threading.Event()
    engine = ScheduleEngine(fired.set)
    try:
        engine.scheduler.add_listener(lambda event: submitted.set(), EVENT_JOB_SUBMITTED)
        engine.scheduler.add_job(fired.set, "date", run_date=datetime.now(timezone.utc) + timedelta(milliseconds=100))
        engine.scheduler.resume()
        assert fired.wait(3)
        # Wait for the scheduler to remove its one-shot job before shutting down
        # its job store; the callback can run before that bookkeeping completes.
        assert submitted.wait(3)
    finally:
        engine.stop()


def test_missed_schedule_warning_is_delivered():
    from apscheduler.events import JobExecutionEvent, EVENT_JOB_MISSED
    messages = []
    engine = ScheduleEngine(lambda: None, messages.append)
    try:
        engine.on_event(JobExecutionEvent(EVENT_JOB_MISSED, "test", "default", datetime.now(timezone.utc)))
        assert "놓쳐" in messages[0]
    finally:
        engine.stop()


@pytest.mark.parametrize("changes", [dict(times=["25:00"]), dict(times=["08:00", "08:00"]), dict(weekdays=[]), dict(server_url="http://evil.com")])
def test_invalid_settings_rejected(changes):
    with pytest.raises(ValueError):
        Settings(**changes).validate()


@pytest.fixture
def window(qtbot, store):
    vault = MemoryVault()
    vault.set("server", "test-token")
    ranking = naver_ranking_page([
        (f"언론사{number}", 1, f"인기 뉴스 {number}",
         f"https://n.news.naver.com/article/001/{number:010d}", f"{number}시간전")
        for number in range(1, 11)
    ])
    def handler(request):
        if request.url.host == "news.naver.com":
            return httpx.Response(200, content=ranking)
        if request.url.host == "api.openai.com":
            return ai_handler(request)
        assert request.headers.get("X-Device-Token") == "test-token" or request.url.path.endswith("health")
        if request.method == "POST":
            event = json.loads(request.content)
            return httpx.Response(200, json={"event_id": event["event_id"], "accepted": True, "new": True})
        return httpx.Response(200, json={"status": "ok"} if request.url.path.endswith("health") else [])
    window = MainWindow(store, vault, service_with_transport(store, handler), browser=lambda url: True)
    qtbot.addWidget(window)
    window.show()
    yield window
    qtbot.waitUntil(lambda: not window.busy, timeout=10000)
    window.close()


def click(qtbot, window, key, page=None):
    if page is not None:
        window.nav.setCurrentRow(page)
    window.buttons[key].click()
    qtbot.waitUntil(lambda: not window.busy, timeout=15000)


def test_gui_news_writer_image_exports_and_logs(qtbot, window, tmp_path, monkeypatch):
    assert window.windowTitle().endswith("v1.3.4")
    click(qtbot, window, "collect_news", 4)
    assert window.news_table.rowCount() == 10
    click(qtbot, window, "open_source")
    click(qtbot, window, "use_news")
    click(qtbot, window, "write_article")
    assert window.article is None  # review gate
    assert "확인란" in window.writer_status.text()
    window.writing_profile.setCurrentIndex(window.writing_profile.findData("travel"))
    window.author_notes.setPlainText("직접 경험: 산책하며 가게를 구경했습니다.")
    window.review_source.setChecked(True)
    window.config.writer_provider = "openai"
    window.vault.set("openai", "test-api-key")
    click(qtbot, window, "write_article")
    assert window.article["writing_profile"] == "travel"
    assert window.article["author_notes"] == "직접 경험: 산책하며 가게를 구경했습니다."
    assert "통합 테스트 초안" in window.article_view.toPlainText()
    click(qtbot, window, "copy_article")
    assert QApplication.clipboard().text() == window.article_view.toPlainText()
    assert "복사했습니다" in window.writer_status.text()
    article_path = tmp_path / "article.txt"
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *a: (str(article_path), ""))
    click(qtbot, window, "export_article")
    assert "통합 테스트 초안" in article_path.read_text(encoding="utf-8")
    assert "저장 완료" in window.writer_status.text()
    click(qtbot, window, "clear_source")
    assert window.source is None
    assert "출처 선택을 해제" in window.writer_status.text()
    click(qtbot, window, "generate_image", 6)
    assert window.image_label.pixmap() and not window.image_label.pixmap().isNull()
    image_path = tmp_path / "export.png"
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *a: (str(image_path), ""))
    click(qtbot, window, "save_image")
    assert image_path.exists()
    click(qtbot, window, "refresh_logs", 8)
    assert "완료" in window.log_view.toPlainText()
    log_path = tmp_path / "logs.txt"
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *a: (str(log_path), ""))
    click(qtbot, window, "export_logs")
    assert log_path.stat().st_size > 0
    window.log_level.setCurrentText("ERROR")
    assert "[INFO]" not in window.log_view.toPlainText()
    click(qtbot, window, "clear_logs")
    assert window.store.logs() == []


def test_selected_source_button_falls_back_to_browser_and_reports_success(qtbot, window, monkeypatch):
    click(qtbot, window, "collect_news", 4)
    requested = []
    window.browser = lambda url: False
    monkeypatch.setattr(
        "blog_gui.window.webbrowser.open_new_tab",
        lambda url: requested.append(url) or True,
    )

    click(qtbot, window, "open_source")

    assert requested == [window.news_items[0]["url"]]
    assert "기본 브라우저에서 열었습니다" in window.statusBar().currentMessage()


def test_selected_source_button_reports_when_both_browsers_fail(qtbot, window, monkeypatch):
    click(qtbot, window, "collect_news", 4)
    window.browser = lambda url: False
    monkeypatch.setattr("blog_gui.window.webbrowser.open_new_tab", lambda url: False)

    click(qtbot, window, "open_source")

    assert "Windows 기본 브라우저 설정" in window.statusBar().currentMessage()


def test_gui_selected_news_generates_draft_with_attached_image(qtbot, window, monkeypatch):
    window.config.writer_provider = "openai"
    window.vault.set("openai", "test-api-key")
    click(qtbot, window, "collect_news", 4)
    click(qtbot, window, "use_news")
    assert window.source_summary.toPlainText() == window.source["summary"]
    window.review_source.setChecked(True)

    click(qtbot, window, "write_news_draft")

    assert "생성 완료" in window.writer_status.text()
    assert window.article["sources"][0]["title"] == window.source["title"]
    assert len(window.article["images"]) == 1
    assert Path(window.article["images"][0]["path"]).is_file()
    assert window.image["path"] == window.article["images"][0]["path"]


def test_missing_api_key_errors_are_visible_and_test_writing_is_absent(qtbot, window):
    assert "check_local" not in window.buttons
    window.config.writer_provider = "openai"
    window.vault.set("openai", "")
    click(qtbot, window, "write_article", 5)
    assert window.article is None
    assert "API 키" in window.writer_status.text()

    click(qtbot, window, "copy_article")
    assert "글을 먼저 생성하세요" in window.writer_status.text()

    click(qtbot, window, "export_article")
    assert "글을 먼저 생성하세요" in window.writer_status.text()


def test_visible_connection_and_writer_failure(qtbot, window, monkeypatch):
    def unavailable(request):
        raise httpx.ConnectError("private details SECRET", request=request)
    window.services.client_factory = lambda: httpx.Client(transport=httpx.MockTransport(unavailable))
    window.config.server_url = "https://example.com:8001"
    click(qtbot, window, "connect", 2)
    assert "1/2" in window.connection.text() and "8001" in window.connection.text()
    assert "SECRET" not in window.connection.text()
    window.config.writer_provider = "openai"
    window.vault.set("openai", "test-api-key")
    click(qtbot, window, "write_article", 5)
    assert "실패" in window.writer_status.text()
    window.server_url.setText("https://example.com:8001")
    click(qtbot, window, "diagnose_settings", 1)
    assert "8001" in window.settings_diagnosis.toPlainText()


def test_dedicated_https_preset_requires_explicit_save(qtbot, window):
    original = window.config.server_url
    click(qtbot, window, "use_shared_https", 1)
    assert window.server_url.text() == "https://61.105.141.21:8001"
    assert window.config.server_url == original
    click(qtbot, window, "save_settings")
    assert window.store.settings().server_url == "https://61.105.141.21:8001"


def test_chatgpt_settings_model_selection_and_save(qtbot, window, monkeypatch):
    monkeypatch.setattr(window.services.chatgpt, "select", lambda selected: None)
    monkeypatch.setattr(window.services.chatgpt, "models", lambda: [("account-model", "Account Model")])
    monkeypatch.setattr(window.services.chatgpt, "connected", lambda: True)
    assert window.writer_provider.currentData() == "chatgpt"
    click(qtbot, window, "chatgpt_models", 1)
    assert window.chatgpt_model.currentText() == "Account Model"
    click(qtbot, window, "save_settings")
    assert window.store.settings().chatgpt_model == "account-model"
    assert window.store.settings().writer_provider == "chatgpt"
    assert "ChatGPT" in window.summary.text() and "로그인됨" in window.summary.text()
    assert "API 키가 없습니다" not in window.settings_diagnosis.toPlainText()


def test_gui_server_settings_schedule_account(qtbot, window, monkeypatch):
    click(qtbot, window, "connect", 2)
    assert "ONLINE" in window.connection.text()
    click(qtbot, window, "flush")
    assert "0건" in window.connection.text()
    window.api_key.setText("test-api-key")
    window.server_token.setText("test-token")
    click(qtbot, window, "save_settings", 1)
    assert window.vault.get("openai") == "test-api-key" and not window.api_key.text()
    assert b"test-api-key" not in window.store.path.read_bytes()
    click(qtbot, window, "delete_key")
    assert not window.vault.get("openai")
    click(qtbot, window, "delete_token")
    assert not window.vault.get("server")
    click(qtbot, window, "connect", 2)
    assert "실패" in window.connection.text()
    window.schedule_times.setText("09:15, 17:45")
    window.schedule_images.setChecked(True)
    click(qtbot, window, "save_schedule", 3)
    assert window.config.times == ["09:15", "17:45"]
    click(qtbot, window, "toggle_schedule")
    assert window.config.schedule_enabled and len(window.engine.next_runs()) == 2
    window.login_state.setCurrentText("성공")
    click(qtbot, window, "record_login", 7)
    window.vault.set("server", "test-token")
    click(qtbot, window, "flush", 2)
    assert "1건" in window.connection.text()
    window.config.writer_provider = "openai"
    window.vault.set("openai", "test-api-key")
    click(qtbot, window, "run_schedule")
    assert window.article is not None
    click(qtbot, window, "toggle_schedule")
    assert not window.config.schedule_enabled
    opened = []
    window.browser = lambda url: opened.append(url.toString()) or True
    click(qtbot, window, "naver_login", 7)
    assert opened == ["https://nid.naver.com/nidlogin.login"]
    window.login_state.setCurrentText("성공")
    click(qtbot, window, "record_login")
    assert "사용자 신고" in window.login_label.text()
    click(qtbot, window, "reset_login")
    assert window.store.get("naver_status")["state"] == "확인 불가"
    monkeypatch.setattr(SetupWizard, "exec", lambda self: QWizard.DialogCode.Accepted)
    click(qtbot, window, "wizard", 1)
    click(qtbot, window, "refresh", 0)


def test_setup_wizard_completion_persists_no_plaintext_secrets(qtbot, store):
    vault = MemoryVault()
    wizard = SetupWizard(store, vault)
    qtbot.addWidget(wizard)
    wizard.show()
    qtbot.mouseClick(wizard.button(QWizard.WizardButton.NextButton), Qt.MouseButton.LeftButton)
    wizard.token.setText("server-secret")
    qtbot.mouseClick(wizard.button(QWizard.WizardButton.NextButton), Qt.MouseButton.LeftButton)
    wizard.key.setText("openai-secret")
    qtbot.mouseClick(wizard.button(QWizard.WizardButton.FinishButton), Qt.MouseButton.LeftButton)
    assert store.settings().initialized
    assert vault.get("openai") == "openai-secret"
    assert b"secret" not in store.path.read_bytes()


def test_gui_remains_responsive_and_prevents_close_during_task(qtbot, window):
    release = threading.Event()
    window.run_task("test", lambda: release.wait(3), lambda _: None)
    assert window.busy and not window.buttons["write_article"].isEnabled()
    window.nav.setCurrentRow(8)
    assert window.pages.currentIndex() == 8
    window.close()
    assert window.isVisible()
    release.set()
    qtbot.waitUntil(lambda: not window.busy)


def test_gui_screenshot(qtbot, window):
    window.nav.setCurrentRow(0)
    qtbot.wait(100)
    path = Path(__file__).resolve().parents[1] / ".pytest-tmp" / "gui-dashboard.png"
    assert window.grab().save(str(path))
