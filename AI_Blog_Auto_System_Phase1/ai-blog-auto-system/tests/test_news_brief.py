import sys
from pathlib import Path

import httpx
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "windows-app"))
from blog_gui.news_brief import fetch_brief

SOURCE = {"title": "선택 뉴스", "url": "https://n.news.naver.com/article/001/123"}


def factory(text, status=200):
    return lambda: httpx.Client(transport=httpx.MockTransport(lambda request: httpx.Response(status, text=text)))


def test_extracts_article_only_with_attribution():
    text = '<nav>관련 없는 메뉴</nav><div id="dic_area"><span class="end_photo_org">사진 설명 제외</span><p>새 도서관은 시민들이 책을 읽고 다양한 문화 활동을 즐길 수 있는 공간이다.</p><script>비밀 스크립트</script><p>개관 일정과 이용 방법은 도서관 홈페이지에서 확인할 수 있다.</p></div><footer>다른 기사</footer>'
    result = fetch_brief(SOURCE, factory(text))
    assert "새 도서관" in result and "개관 일정" in result and SOURCE["url"] in result
    assert all(s not in result for s in ["관련 없는 메뉴", "사진 설명 제외", "비밀 스크립트", "다른 기사"])
    assert "AI 요약·사실 검증 아님" in result


@pytest.mark.parametrize("text,status", [("denied", 403), ("redirect", 302), ("<body>기사 없음</body>", 200)])
def test_failure_never_invents_notes(text, status):
    with pytest.raises(ValueError):
        fetch_brief(SOURCE, factory(text, status))


def test_rejects_untrusted_host_before_network():
    with pytest.raises(ValueError):
        fetch_brief({"title": "x", "url": "https://localhost/article"}, lambda: pytest.fail("network"))


def test_long_article_is_bounded():
    text = '<div id="dic_area">' + ''.join('<p>' + str(i) + '기사에 담긴 사실과 배경을 자세하게 설명하는 긴 문장입니다. ' * 100 + '</p>' for i in range(30)) + '</div>'
    assert len(fetch_brief(SOURCE, factory(text))) < 2500
