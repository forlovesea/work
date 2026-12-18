"""Fetch public Naver article text and extract a short, attributed lead brief."""
import re
from html.parser import HTMLParser
from urllib.parse import urlsplit

import httpx


class ArticleParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.stack = []
        self.parts = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        active, ignored = self.stack[-1][1:] if self.stack else (False, False)
        active = active or attrs.get("id") in {"dic_area", "articleBodyContents", "newsct_article"}
        ignored = ignored or tag in {"script", "style", "figcaption"} or bool(
            set(attrs.get("class", "").split()) & {"end_photo_org", "img_desc", "caption"})
        if active and tag in {"p", "div", "br"}:
            self.parts.append("\n")
        if tag not in {"br", "img", "meta", "link", "input", "hr", "source", "wbr", "area", "base", "embed", "param", "track", "col"}:
            self.stack.append((tag, active, ignored))

    def handle_endtag(self, tag):
        for index in range(len(self.stack) - 1, -1, -1):
            if self.stack[index][0] == tag:
                if self.stack[index][1] and tag in {"p", "div"}:
                    self.parts.append("\n")
                del self.stack[index:]
                break

    def handle_data(self, data):
        if self.stack and self.stack[-1][1] and not self.stack[-1][2]:
            self.parts.append(data)


def fetch_brief(source, client_factory):
    url = source.get("url", "")
    parsed = urlsplit(url)
    if (parsed.scheme != "https" or parsed.hostname not in {"n.news.naver.com", "news.naver.com", "m.news.naver.com"}
            or parsed.username or parsed.password or parsed.port not in (None, 443)):
        raise ValueError("자동 자료 수집은 네이버 뉴스 HTTPS 주소만 지원합니다.")
    try:
        with client_factory() as client:
            with client.stream("GET", url, timeout=20, follow_redirects=False,
                               headers={"User-Agent": "Mozilla/5.0 (compatible; AI-Blog-Auto/1.3.4)"}) as response:
                if response.status_code != 200:
                    raise ValueError(f"기사 본문을 가져오지 못했습니다 (HTTP {response.status_code}). 출처를 직접 확인하거나 잠시 후 다시 시도하세요.")
                data = bytearray()
                for chunk in response.iter_bytes():
                    data.extend(chunk)
                    if len(data) > 2 * 1024 * 1024:
                        raise ValueError("기사 페이지가 수집 크기 제한을 초과했습니다.")
                text = bytes(data).decode(response.encoding or "utf-8", errors="replace")
    except httpx.HTTPError:
        raise ValueError("기사 본문 연결에 실패했습니다. 인터넷 연결을 확인하거나 출처 내용을 직접 입력하세요.") from None
    parser = ArticleParser()
    parser.feed(text)
    text = "".join(parser.parts)
    candidates = re.split(r"\n+|(?<=[.!?])\s+", text)
    selected, size = [], 0
    for sentence in candidates:
        sentence = re.sub(r"\s+", " ", sentence).strip()
        if len(sentence) < 25 or re.search(r"무단\s*전재|재배포\s*금지|copyright|ⓒ", sentence, re.I):
            continue
        if sentence in selected:
            continue
        remaining = 1800 - size
        if remaining < 25:
            break
        selected.append(sentence[:min(500, remaining)])
        size += len(selected[-1])
        if len(selected) == 6:
            break
    if not selected:
        raise ValueError("기사 본문 영역을 찾지 못했습니다. 제목만으로 핵심 내용을 만들지 않았습니다. 출처를 확인하고 자료를 직접 입력하세요.")
    return (f"[기사 자동 참고 자료]\n기사 제목: {source['title']}\n출처 URL: {url}\n"
            "[본문 앞부분의 주요 문장 자동 발췌 — AI 요약·사실 검증 아님]\n" +
            "\n".join(f"{i}. {s}" for i, s in enumerate(selected, 1)) +
            "\n\n기사 전체를 대표하지 않을 수 있습니다. 원문을 확인하고 필요한 내용을 보완하세요. "
            "블로그에는 발췌문을 그대로 전재하지 말고 출처를 밝히며 자신의 문장으로 설명하세요.")
