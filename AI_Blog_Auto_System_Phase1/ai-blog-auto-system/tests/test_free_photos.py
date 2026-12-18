import io
import sys
from pathlib import Path

import httpx
from PIL import Image
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "windows-app"))
from blog_gui.free_photos import attach_photos
from blog_gui.exports import Publication


def entry(license_name="CC BY 4.0", host="upload.wikimedia.org"):
    return {"title": "File:Library.jpg", "url": f"https://{host}/photo.jpg",
            "foreign_landing_url": "https://commons.wikimedia.org/wiki/File:Library.jpg",
            "creator": "Photographer", "license": "by" if license_name == "CC BY 4.0" else "by-nc",
            "license_version": "4.0", "license_url": "https://creativecommons.org/licenses/by/4.0/",
            "category": "photograph", "mature": False}


def article():
    return {"title": "독서", "summary": "책 읽기", "sections": [{"heading": "독서", "body": "도서관"}],
            "created_at": "2026-12-13", "photo_queries": ["library", "books"]}


def test_photo_download_dedup_and_attribution_in_exports(tmp_path):
    buf = io.BytesIO()
    Image.new("RGB", (400, 300)).save(buf, "JPEG")
    downloads = []
    def handler(request):
        if request.url.host == "api.openverse.org":
            return httpx.Response(200, json={"results": [entry()]})
        downloads.append(request.url)
        return httpx.Response(200, content=buf.getvalue())
    result = attach_photos(article(), tmp_path, lambda: httpx.Client(transport=httpx.MockTransport(handler)))
    assert len(result["images"]) == len(downloads) == 1
    publication = Publication(result)
    for output in [publication.text(), publication.html()]:
        assert "Photographer" in output and "creativecommons.org/licenses/by/4.0/" in output
        assert "commons.wikimedia.org/wiki/File:Library.jpg" in output
        assert "실제 보도 현장 사진 아님" in output
    document = publication.docx()
    assert document


@pytest.mark.parametrize("license_name,host", [("CC BY-NC 4.0", "upload.wikimedia.org"), ("CC BY 4.0", "localhost")])
def test_excludes_noncommercial_and_untrusted_downloads(tmp_path, license_name, host):
    def handler(request):
        assert request.url.host == "api.openverse.org"
        return httpx.Response(200, json={"results": [entry(license_name, host)]})
    result = attach_photos(article(), tmp_path, lambda: httpx.Client(transport=httpx.MockTransport(handler)))
    assert not result["images"] and "글은 저장" in result["photo_status"]


def test_search_failure_preserves_article(tmp_path):
    result = attach_photos(article(), tmp_path, lambda: httpx.Client(transport=httpx.MockTransport(
        lambda request: httpx.Response(503))))
    assert result["title"] == "독서" and result["images"] == []
    assert "HTTP 503" in result["photo_status"]


def test_http_license_and_failed_candidate_continue(tmp_path):
    buf = io.BytesIO()
    Image.new("RGB", (400, 300)).save(buf, "JPEG")
    first, second = entry(), entry()
    first["url"] = "https://upload.wikimedia.org/broken.jpg"
    second["license_url"] = "http://creativecommons.org/licenses/by/4.0"
    def handler(request):
        if request.url.host == "api.openverse.org":
            return httpx.Response(200, json={"results": [first, second]})
        assert "AI-Blog" in request.headers["User-Agent"]
        return httpx.Response(404) if "broken" in str(request.url) else httpx.Response(200, content=buf.getvalue())
    a = article()
    a["photo_queries"] = ["library"]
    result = attach_photos(a, tmp_path, lambda: httpx.Client(transport=httpx.MockTransport(handler)))
    assert len(result["images"]) == 1
    assert result["images"][0]["license_url"].startswith("https://")
    assert "HTTP 404" in result["photo_status"]


def test_forbidden_search_stops_repeated_requests(tmp_path):
    calls = []
    def handler(request):
        calls.append(request)
        return httpx.Response(403)
    result = attach_photos(article(), tmp_path, lambda: httpx.Client(transport=httpx.MockTransport(handler)))
    assert len(calls) == 1
    assert "HTTP 403" in result["photo_status"]


def test_no_broad_fallback_or_tag_only_photo(tmp_path):
    buf = io.BytesIO()
    Image.new("RGB", (400, 300)).save(buf, "JPEG")
    calls = []
    def handler(request):
        if request.url.host == "api.openverse.org":
            q = request.url.params["q"]
            calls.append(q)
            assert "category" not in request.url.params
            item = entry()
            item.update(title="Launch 123", tags=[{"name": "SpaceX"}], category=None)
            return httpx.Response(200, json={"results": [item] if q == "SpaceX" else []})
        return httpx.Response(200, content=buf.getvalue())
    a = article()
    a["photo_queries"] = ["SpaceX stock ownership"]
    result = attach_photos(a, tmp_path, lambda: httpx.Client(transport=httpx.MockTransport(handler)))
    assert calls == ["SpaceX stock ownership"]
    assert len(result["images"]) == 0


@pytest.mark.parametrize("title,tags", [
    ("SpaceX software recruiting", ["stock", "ownership"]),
    ("Antares rocket launch", ["spacex"]),
    ("SpaceX launch party", ["rocket"]),
    ("SpaceX rocketship poster", []),
])
def test_rejects_partial_tag_and_substring_matches(title, tags):
    from blog_gui.free_photos import relevance_score
    assert relevance_score({"title": title, "tags": tags},
        {"query": "SpaceX rocket", "required_terms": ["SpaceX", "rocket"]}) == 0


def test_relevance_and_placement_survive_missing_cover(tmp_path):
    buf = io.BytesIO()
    Image.new("RGB", (400, 300)).save(buf, "JPEG")
    def handler(request):
        if request.url.host == "api.openverse.org":
            item = entry()
            item["title"] = "SpaceX rockets"
            return httpx.Response(200, json={"results": [item]})
        return httpx.Response(200, content=buf.getvalue())
    a = article()
    a["sections"] = [{"heading": "첫 절", "body": "첫 본문"}, {"heading": "둘째 절", "body": "둘째 본문"}]
    a["photo_plan"] = [
        {"query": "stock certificates", "required_terms": ["stock", "certificates"], "section_index": -1},
        {"query": "SpaceX rocket", "required_terms": ["SpaceX", "rocket"], "section_index": 1}]
    result = attach_photos(a, tmp_path, lambda: httpx.Client(transport=httpx.MockTransport(handler)))
    assert len(result["images"]) == 1 and result["images"][0]["section_index"] == 1
    blocks = list(Publication(result).blocks())
    index = next(i for i, block in enumerate(blocks) if block[0] == "image")
    assert blocks[index-1] == ("paragraph", "둘째 본문")
