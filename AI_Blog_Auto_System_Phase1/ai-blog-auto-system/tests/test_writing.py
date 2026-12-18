import json
import sys
from pathlib import Path

import httpx
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "windows-app"))
from blog_gui.services import Services, ServiceError
from blog_gui.storage import Settings, Store
from blog_gui.writing import WRITING_VERSION, review_draft, review_label


def draft():
    return {"title_candidates": ["제목", "다른 제목", "세 번째 제목"], "title": "제목",
            "summary": "요약", "sections": [{"heading": "확인할 기준", "body": "짧은 설명"}],
            "tags": [], "seo_keywords": []}


def test_review_detects_short_duplicate_and_long_paragraphs():
    content = draft()
    paragraph = "구체적인 판단 기준을 확인하는 예시 문장입니다. " * 20
    content["sections"][0]["body"] = paragraph + "\n\n" + paragraph
    review = review_draft(content, [])
    assert review["body_characters"] == len(content["sections"][0]["body"].strip())
    assert len(review["warnings"]) == 5
    assert review_label(draft()).startswith("초안 점검")


@pytest.mark.parametrize("provider", ["openai", "chatgpt"])
def test_writer_policy_shared_cached_and_review_saved(tmp_path, provider, monkeypatch):
    calls = []
    def result(instructions, prompt):
        calls.append((instructions, json.loads(prompt)))
        return {"status": "completed", "output": [{"content": [
            {"type": "output_text", "text": json.dumps(draft())}]}]}
    def handler(request):
        body = json.loads(request.content)
        assert body["max_output_tokens"] == 6500
        return httpx.Response(200, json=result(body["instructions"], body["input"]))
    store = Store(tmp_path)
    service = Services(store, lambda: httpx.Client(transport=httpx.MockTransport(handler)))
    monkeypatch.setattr(service.chatgpt, "respond", lambda model, instructions, prompt: result(instructions, prompt))
    config = Settings(writer_provider=provider, chatgpt_model="test")
    sources = [{"title": "자료", "url": "https://example.com", "summary": "요약", "published": "2026-11-27", "private_extra": "omit"}]
    article = service.write_article(config, "test", "주제", sources)
    again = service.write_article(config, "test", "주제", sources)
    assert article["id"] == again["id"] and len(calls) == 1
    assert article["quality_review"]["warnings"] and article["writing_version"] == WRITING_VERSION
    assert store.articles()[0]["quality_review"] == article["quality_review"]
    instructions, prompt = calls[0]
    assert prompt["topic"] == "주제"
    assert "직접 방문/구매/사용한 경험" in instructions and "최종 자체 편집" in instructions
    assert prompt["sources"][0]["published"] == "2026-11-27"
    assert "private_extra" not in prompt["sources"][0]
    notes = "직접 경험: 기본 푸딩을 먹었다. 메뉴판 가격: 450엔."
    enriched = service.write_article(config, "test", "주제", sources, writing_profile="travel", author_notes=notes)
    assert enriched["id"] != article["id"]
    assert calls[-1][1]["author_notes"] == notes
    assert calls[-1][1]["writing_profile"] == "travel"
    assert enriched["author_notes"] == notes
    assert service.write_article(config, "test", "주제", sources, writing_profile="travel", author_notes=notes)["id"] == enriched["id"]
    essay = service.write_article(config, "test", "주제", sources, writing_profile="essay", author_notes=notes)
    assert essay["id"] != enriched["id"]
    monkeypatch.setattr("blog_gui.services.WRITING_VERSION", "future-version")
    assert service.write_article(config, "test", "주제", sources)["id"] != article["id"]


@pytest.mark.parametrize("field", ["heading", "body"])
def test_empty_section_rejected(field):
    content = draft()
    content["sections"][0][field] = " \n "
    with pytest.raises(ServiceError):
        Services.validate_article(content)


def test_essay_review_does_not_require_news_or_travel_length():
    content = draft()
    content["sections"] = [{"heading": f"생각 {i}", "body": (str(i) + "한 걸음씩 나아가도 괜찮아요. " * 16)} for i in range(5)]
    review = review_draft(content, [], "essay")
    assert 1200 <= review["body_characters"] < 1800
    assert review["warnings"] == []


@pytest.mark.parametrize("kwargs", [{"writing_profile": "unknown"}, {"author_notes": "x" * 12001}])
def test_invalid_brief_not_saved(tmp_path, kwargs):
    service = Services(Store(tmp_path))
    with pytest.raises(ServiceError):
        service.write_article(Settings(), "", "주제", **kwargs)
    assert service.store.articles() == []


def test_selected_news_magazine_uses_plus_without_api_or_stale_notes(tmp_path, monkeypatch):
    from types import SimpleNamespace
    from blog_gui.window import MainWindow

    service = Services(Store(tmp_path))
    calls = []
    def respond(model, instructions, prompt):
        calls.append(json.loads(prompt))
        return {"status": "completed", "output": [{"content": [
            {"type": "output_text", "text": json.dumps(draft())}]}]}
    monkeypatch.setattr(service.chatgpt, "respond", respond)
    source = {"title": "선택한 뉴스 제목", "url": "https://example.com/news", "summary": "언론사별 랭킹 1위"}
    articles = []
    window = SimpleNamespace(
        config=Settings(writer_provider="chatgpt", chatgpt_model="test"),
        source=source, services=service, selected_news=lambda: source,
        writing_profile=SimpleNamespace(findData=lambda key: 0, setCurrentIndex=lambda i: None),
        topic=SimpleNamespace(setText=lambda text: None),
        source_label=SimpleNamespace(setText=lambda text: None),
        source_summary=SimpleNamespace(setPlainText=lambda text: None),
        review_source=SimpleNamespace(setChecked=lambda checked: None),
        author_notes=SimpleNamespace(clear=lambda: None, setPlainText=lambda text: None),
        nav=SimpleNamespace(setCurrentRow=lambda row: None),
        free_photos=SimpleNamespace(isChecked=lambda: False),
        writer_status=SimpleNamespace(setText=lambda text: None),
        run_task=lambda name, work, done, failed=None: done(work()), display_article=articles.append,
    )
    monkeypatch.setattr(service, "news_brief", lambda selected: "자동 기사 발췌 자료")
    window.use_news = lambda **kwargs: MainWindow.use_news(window, **kwargs)
    MainWindow.write_news_magazine(window)
    assert calls[0]["topic"] == source["title"]
    assert calls[0]["sources"][0]["url"] == source["url"]
    assert calls[0]["writing_profile"] == "news_magazine"
    assert calls[0]["author_notes"] == "자동 기사 발췌 자료"
    assert articles[0]["writing_profile"] == "news_magazine"
    window.config.writer_provider = "openai"
    with pytest.raises(ValueError, match="ChatGPT 구독"):
        MainWindow.write_news_magazine(window)
    assert len(calls) == 1
