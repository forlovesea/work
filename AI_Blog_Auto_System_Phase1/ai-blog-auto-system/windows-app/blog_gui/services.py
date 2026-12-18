import base64
import hashlib
import html
from html.parser import HTMLParser
import io
import json
import re
import ssl
import uuid
from urllib.parse import urljoin, urlsplit

import httpx
from PIL import Image

from event_outbox import Outbox, create_event, validate_url
from .storage import utcnow
from .chatgpt import ChatGPT, ChatGPTError
from .writing import WRITING_PROFILES, WRITING_VERSION, review_draft, writing_instructions


class ServiceError(Exception):
    pass


def safe_error(exc):
    if isinstance(exc, (ServiceError, ChatGPTError)):
        return str(exc)
    if isinstance(exc, httpx.HTTPStatusError):
        if exc.request.url.host == "api.openai.com":
            hints = {401: "OpenAI API 키를 확인하고 다시 저장하세요.",
                     403: "API 키의 프로젝트 및 모델 사용 권한을 확인하세요.",
                     404: "설정한 모델 이름과 계정의 모델 사용 가능 여부를 확인하세요.",
                     429: "사용량 한도 또는 요청 빈도를 확인하고 잠시 후 재시도하세요."}
            return f"OpenAI API 응답 오류 HTTP {exc.response.status_code}. " + hints.get(exc.response.status_code, "모델 설정과 서비스 상태를 확인하세요.")
        if exc.response.status_code in {301, 302, 303, 307, 308}:
            return "서버가 다른 주소로 이동을 요구했습니다. 설정에 최종 HTTPS 서버 주소를 직접 입력하세요."
        if exc.response.status_code in {502, 503, 504}:
            return "서버 응답 오류 HTTP %s. Ubuntu의 ai-blog 서비스와 Nginx의 내부 포트 연결을 확인하세요." % exc.response.status_code
        return f"서버 응답 오류 HTTP {exc.response.status_code}. 설정 및 권한을 확인하세요."
    if isinstance(exc, httpx.TimeoutException):
        return "요청 시간이 초과되었습니다. 다시 시도하세요."
    if isinstance(exc, httpx.ConnectError):
        cause, seen = exc, set()
        while cause is not None and id(cause) not in seen:
            seen.add(id(cause))
            detail = str(cause).upper()
            if isinstance(cause, ssl.SSLCertVerificationError) or "CERTIFICATE_VERIFY_FAILED" in detail:
                return "TLS 인증서 검증에 실패했습니다. 접속 주소와 인증서의 도메인/IP SAN 일치 여부, 만료·체인, PC 시간을 확인하세요."
            if "WRONG_VERSION_NUMBER" in detail or "UNKNOWN_PROTOCOL" in detail:
                return "HTTPS 요청이 HTTP 포트에 도착했습니다. 원격 서버의 Nginx HTTPS 포트와 주소를 확인하세요. Uvicorn 포트는 기본적으로 HTTP입니다."
            cause = cause.__cause__ or cause.__context__
        return "서버에 연결하지 못했습니다. 서버 주소, DNS, 방화벽, 설정한 Nginx HTTPS 포트와 서비스 실행 상태를 확인하세요. 같은 PC 시험은 http://127.0.0.1:8000을 사용합니다."
    if isinstance(exc, httpx.HTTPError):
        return "네트워크 연결 또는 인증서 검증에 실패했습니다."
    return f"작업 실패 ({type(exc).__name__}). 입력값과 설정을 확인하세요."


def clean_text(value):
    return html.unescape(re.sub(r"<[^>]*>", "", str(value)))[:4000]


def web_url(value):
    p = urlsplit(value)
    return p.scheme in {"https", "http"} and bool(p.hostname) and not p.username and not p.password


NAVER_RANKING_URL = "https://news.naver.com/main/ranking/popularDay.naver?mid=etc&sid1=111"
MAX_NEWS_ITEMS = 10


class _NaverRankingParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.items = []
        self.publisher = ""
        self.in_ranking_list = False
        self.current_item = None
        self.capture_tag = None
        self.capture_field = None
        self.capture_text = []

    def handle_starttag(self, tag, attrs):
        attributes = dict(attrs)
        classes = set(attributes.get("class", "").split())
        if "rankingnews_name" in classes:
            self._start_capture(tag, "publisher")
        if tag == "ul" and "rankingnews_list" in classes:
            self.in_ranking_list = True
        elif tag == "li" and self.in_ranking_list:
            self.current_item = {"title": "", "url": "", "published": "", "rank": "", "publisher": self.publisher}
        elif self.current_item is not None:
            if tag == "em" and "list_ranking_num" in classes:
                self._start_capture(tag, "rank")
            elif tag == "a" and "list_title" in classes:
                self.current_item["url"] = attributes.get("href", "")
                self._start_capture(tag, "title")
            elif tag == "span" and "list_time" in classes:
                self._start_capture(tag, "published")

    def handle_data(self, data):
        if self.capture_field:
            self.capture_text.append(data)

    def handle_endtag(self, tag):
        if self.capture_tag == tag:
            value = clean_text("".join(self.capture_text)).strip()
            if self.capture_field == "publisher":
                self.publisher = value
            elif self.current_item is not None:
                self.current_item[self.capture_field] = value
            self.capture_tag = self.capture_field = None
            self.capture_text = []
        if tag == "li" and self.current_item is not None:
            self.items.append(self.current_item)
            self.current_item = None
        elif tag == "ul" and self.in_ranking_list:
            self.in_ranking_list = False

    def _start_capture(self, tag, field):
        self.capture_tag = tag
        self.capture_field = field
        self.capture_text = []


class Services:
    def __init__(self, store, client_factory=None):
        self.store = store
        self.client_factory = client_factory or (lambda: httpx.Client(timeout=90, follow_redirects=False))
        self.outbox = Outbox(store.directory / "gui-outbox.sqlite3")
        self.chatgpt = ChatGPT(store, client_factory=self.client_factory)

    def connect(self, config, token):
        if not token:
            raise ServiceError("서버 토큰을 설정하세요.")
        url = validate_url(config.server_url)
        stage = "1/2 서버 health 접속 (토큰 전송 전)"
        try:
            with self.client_factory() as client:
                health = client.get(url + "/api/v1/health", timeout=10)
                if health.status_code == 404:
                    raise ServiceError("HTTPS/HTTP 서버에는 도달했지만 /api/v1/health 경로가 없습니다. 기존 WebConference HTTPS를 사용하는 경우 Nginx의 /api/v1/ 경로를 AI Blog 내부 8001로 연결하세요.")
                health.raise_for_status()
                if not isinstance(health.json(), dict) or health.json().get("status") != "ok":
                    raise ServiceError("health 응답이 올바르지 않습니다. AI Blog 서버 주소인지 확인하세요.")
                stage = "2/2 토큰 인증 · 이벤트 조회 (health 접속 성공)"
                events = client.get(url + "/api/v1/events", headers={"X-Device-Token": token}, timeout=10)
                events.raise_for_status()
                if not isinstance(events.json(), list):
                    raise ServiceError("이벤트 응답 형식이 올바르지 않습니다.")
                return events.json()
        except httpx.HTTPError as exc:
            parsed = urlsplit(url)
            port = parsed.port or (443 if parsed.scheme == "https" else 80)
            raise ServiceError(f"{stage} 실패\n대상: {parsed.hostname}:{port} ({parsed.scheme.upper()})\n" + safe_error(exc)) from None
        except ValueError:
            raise ServiceError(stage + " 실패: JSON 응답이 아닙니다. 프록시/서버 주소를 확인하세요.") from None

    def flush_events(self, config, token):
        if not token:
            raise ServiceError("서버 토큰을 설정하세요.")
        with self.client_factory() as client:
            return self.outbox.flush(client, validate_url(config.server_url), token)

    def event(self, config, kind, payload):
        try:
            self.outbox.enqueue(create_event(config.device_id, kind, payload))
        except Exception:
            # Telemetry must never turn a successfully saved draft into a failure.
            self.store.log("WARNING", "서버 이벤트 대기열 저장 실패. 로컬 콘텐츠 작성은 계속합니다.")

    def record_login(self, config, state):
        kinds = {"성공": "NAVER_LOGIN_SUCCESS", "실패": "NAVER_LOGIN_FAILED", "만료": "NAVER_LOGIN_EXPIRED"}
        self.store.put("naver_status", {"state": state, "at": utcnow(), "source": "사용자 신고 / 자동 검증 아님"})
        if state in kinds:
            self.event(config, kinds[state], {"source": "user_report", "verified": False})

    def collect_news(self):
        with self.client_factory() as client:
            with client.stream(
                "GET",
                NAVER_RANKING_URL,
                headers={"User-Agent": "Mozilla/5.0 (compatible; AI-Blog-Auto/1.3.4)", "Accept-Language": "ko-KR,ko;q=0.9"},
                timeout=15,
            ) as response:
                response.raise_for_status()
                data = bytearray()
                for chunk in response.iter_bytes():
                    data.extend(chunk)
                    if len(data) > 2 * 1024 * 1024:
                        raise ServiceError("네이버 뉴스 랭킹 페이지가 2 MiB를 초과합니다.")
                encoding = response.encoding or "utf-8"
        try:
            page = bytes(data).decode(encoding)
        except (LookupError, UnicodeDecodeError):
            raise ServiceError("네이버 뉴스 랭킹 페이지의 문자 인코딩을 읽을 수 없습니다.") from None
        parser = _NaverRankingParser()
        parser.feed(page)
        items = []
        seen_urls = set()
        for entry in parser.items:
            title = entry["title"]
            url = urljoin(NAVER_RANKING_URL, entry["url"])
            parsed_url = urlsplit(url)
            article_key = (parsed_url.hostname, parsed_url.path)
            if (not title or not web_url(url) or parsed_url.scheme != "https"
                    or parsed_url.hostname not in {"n.news.naver.com", "news.naver.com", "m.news.naver.com"}
                    or article_key in seen_urls):
                continue
            seen_urls.add(article_key)
            rank = re.search(r"\d+", entry["rank"])
            rank_label = f"{rank.group()}위" if rank else "랭킹"
            publisher = entry["publisher"] or "네이버 뉴스"
            items.append({
                "title": title,
                "url": url,
                "summary": f"네이버 뉴스 언론사별 많이 본 뉴스 · {publisher} {rank_label}",
                "published": entry["published"] or "시각 미제공",
            })
            if len(items) == MAX_NEWS_ITEMS:
                break
        if not items:
            raise ServiceError("네이버 뉴스 인기 랭킹을 찾지 못했습니다. 잠시 후 다시 시도하세요.")
        self.store.save_news(items)
        return items

    def news_brief(self, source):
        from .news_brief import fetch_brief
        try:
            return fetch_brief(source, self.client_factory)
        except ValueError as exc:
            raise ServiceError(str(exc)) from None

    def write_news_draft(self, config, api_key, source, *, writing_profile="auto", author_notes=""):
        if not isinstance(source, dict) or not isinstance(source.get("title"), str) or not isinstance(source.get("url"), str):
            raise ServiceError("제목과 출처 주소가 있는 뉴스를 선택하세요.")
        if not 1 <= len(source["title"].strip()) <= 500 or not web_url(source["url"]):
            raise ServiceError("선택한 뉴스의 제목 또는 출처 주소가 올바르지 않습니다.")
        if writing_profile not in WRITING_PROFILES:
            raise ServiceError("지원하지 않는 글 유형입니다.")
        if not isinstance(author_notes, str) or len(author_notes) > 12000:
            raise ServiceError("경험·참고 자료는 12,000자 이내로 입력하세요.")
        if config.writer_provider == "chatgpt":
            raise ServiceError("ChatGPT 구독 글쓰기는 이미지 자동 생성을 지원하지 않습니다. 뉴스 글은 AI 글 생성으로 작성하고, 이미지는 별도로 첨부하세요.")
        if not api_key:
            raise ServiceError("뉴스 글과 이미지를 함께 만들려면 실제 OpenAI API 키를 설정에 저장하세요.")
        prompt = (
            f"뉴스 주제: {source['title']}\n"
            f"네이버 뉴스 랭킹 정보 (기사 본문이 아님): {source.get('summary', '')}\n"
            "네이버 블로그용 대표 편집 일러스트. 기사에 나온 실제 장면을 재현하거나 "
            "뉴스 사진처럼 보이게 하지 말고, 주제를 상징적으로 표현하세요. "
            "이미지 안에 글자, 로고, 인물의 실제 묘사를 넣지 마세요."
        )
        image = self.generate_image(config, api_key, prompt)
        article = self.write_article(
            config, api_key, source["title"], [source],
            writing_profile=writing_profile, author_notes=author_notes,
        )
        article["images"] = [{
            **image, "id": str(uuid.uuid4()), "caption": article["title"],
        }]
        self.store.save_article(article)
        return {"article": article, "image": image}

    def write_article(self, config, api_key, topic, sources=None, *, run_id=None, writing_profile="auto", author_notes="", free_photos=False):
        topic = topic.strip()
        if not topic or len(topic) > 500:
            raise ServiceError("주제는 1~500자로 입력하세요.")
        if writing_profile not in WRITING_PROFILES:
            raise ServiceError("지원하지 않는 글 유형입니다.")
        if not isinstance(author_notes, str) or len(author_notes) > 12000:
            raise ServiceError("경험·참고 자료는 12,000자 이내로 입력하세요.")
        author_notes = author_notes.strip()
        sources = sources or []
        if config.writer_provider == "openai" and not api_key:
            raise ServiceError("실제 AI 글쓰기에는 API 키가 필요합니다. 설정 → OpenAI API 키 입력 → 설정 저장을 완료하세요.")
        evidence = [{k: source.get(k) for k in ("title", "url", "summary", "published")} for source in sources]
        signature = hashlib.sha256(json.dumps([WRITING_VERSION, topic, evidence, config.style, config.text_model,
                                              config.writer_provider, config.chatgpt_model, writing_profile, author_notes],
                                              sort_keys=True, ensure_ascii=False).encode()).hexdigest()
        if run_id is not None:
            signature = hashlib.sha256((signature + str(run_id)).encode()).hexdigest()
        prior = self.store.article_by_signature(signature)
        if prior:
            return self.add_free_photos(prior) if free_photos else prior
        instructions = writing_instructions()
        prompt = json.dumps({"topic": topic, "style": config.style, "sources": evidence,
                             "writing_profile": writing_profile, "author_notes": author_notes}, ensure_ascii=False)
        if config.writer_provider == "chatgpt":
            data = self.chatgpt.respond(config.chatgpt_model, instructions, prompt)
        else:
            with self.client_factory() as client:
                response = client.post("https://api.openai.com/v1/responses", headers={"Authorization": f"Bearer {api_key}"},
                    json={"model": config.text_model, "instructions": instructions, "input": prompt,
                          "text": {"format": {"type": "json_object"}}, "max_output_tokens": 6500, "store": False})
                response.raise_for_status()
                data = response.json()
        if data.get("status") != "completed":
            raise ServiceError("AI 응답이 완료되지 않았습니다. 모델과 출력 한도를 확인하세요.")
        raw = "".join(part.get("text", "") for output in data.get("output", [])
                      for part in output.get("content", []) if part.get("type") == "output_text")
        try:
            content = json.loads(raw)
        except (ValueError, TypeError):
            raise ServiceError("AI 응답이 올바른 JSON 초안이 아닙니다.") from None
        self.validate_article(content)
        article = {**content, "id": str(uuid.uuid4()), "created_at": utcnow(),
                   "sources": [{"title": s["title"], "url": s["url"]} for s in sources],
                   "signature": signature, "status": "DRAFT_REVIEW_REQUIRED",
                   "writing_version": WRITING_VERSION, "writing_profile": writing_profile,
                   "author_notes": author_notes,
                   "quality_review": review_draft(content, sources, writing_profile, author_notes)}
        self.store.save_article(article)
        self.event(config, "CONTENT_GENERATED", {"content_id": article["id"]})
        return self.add_free_photos(article) if free_photos else article

    def add_free_photos(self, article):
        from .free_photos import attach_photos
        article = attach_photos(article, self.store.directory, self.client_factory)
        self.store.save_article(article)
        return article

    @staticmethod
    def validate_article(content):
        if not isinstance(content, dict):
            raise ServiceError("AI 초안 형식이 올바르지 않습니다.")
        if "photo_queries" in content and (not isinstance(content["photo_queries"], list) or
                len(content["photo_queries"]) > 8 or not all(isinstance(q, str) and len(q) <= 120 for q in content["photo_queries"])):
            raise ServiceError("사진 검색어 형식이 올바르지 않습니다.")
        for field in ("title", "summary"):
            if not isinstance(content.get(field), str) or not content[field].strip():
                raise ServiceError("AI 초안에 제목 또는 요약이 없습니다.")
        for field in ("title_candidates", "tags", "seo_keywords"):
            if not isinstance(content.get(field), list) or not all(isinstance(v, str) for v in content[field]):
                raise ServiceError("AI 초안 목록 형식이 올바르지 않습니다.")
        if len(content["title_candidates"]) != 3 or not isinstance(content.get("sections"), list) or not content["sections"]:
            raise ServiceError("AI 초안은 제목 후보 3개와 본문이 필요합니다.")
        if not all(isinstance(s, dict) and all(isinstance(s.get(k), str) and s[k].strip() for k in ("heading", "body")) for s in content["sections"]):
            raise ServiceError("AI 본문 형식이 올바르지 않습니다.")
        if "photo_plan" in content:
            from .free_photos import subject_tokens
            plans = content["photo_plan"]
            if not isinstance(plans, list) or len(plans) > 8:
                raise ServiceError("사진 배치 계획 형식이 올바르지 않습니다.")
            slots = set()
            for plan in plans:
                if not isinstance(plan, dict):
                    raise ServiceError("사진 배치 계획 형식이 올바르지 않습니다.")
                slot, query, terms = plan.get("section_index"), plan.get("query"), plan.get("required_terms")
                if (type(slot) is not int or not -1 <= slot < len(content["sections"]) or slot in slots or
                    not isinstance(query, str) or not 1 <= len(query) <= 120 or
                    not isinstance(terms, list) or not 1 <= len(terms) <= 4 or
                    not all(isinstance(t, str) and 1 <= len(t) <= 50 and subject_tokens(t) and
                            subject_tokens(t) <= subject_tokens(query) for t in terms)):
                    raise ServiceError("사진 검색어·필수 피사체·문단 위치를 확인할 수 없습니다. 다시 생성하세요.")
                slots.add(slot)

    def generate_image(self, config, api_key, prompt, size="1024x1024"):
        if config.writer_provider == "chatgpt":
            raise ServiceError("ChatGPT 구독 연결은 이미지 생성을 지원하지 않습니다. ChatGPT에서 만든 이미지를 저장한 후 글에 첨부하세요. API로 자동 전환하지 않습니다.")
        if not prompt.strip() or len(prompt) > 4000:
            raise ServiceError("이미지 설명은 1~4000자로 입력하세요.")
        if size not in {"1024x1024", "1536x1024", "1024x1536"}:
            raise ServiceError("지원하지 않는 이미지 크기입니다.")
        if not api_key:
            raise ServiceError("실제 이미지 생성에는 API 키가 필요합니다. 설정에 OpenAI API 키를 저장하세요.")
        with self.client_factory() as client:
            response = client.post("https://api.openai.com/v1/images/generations", timeout=180,
                headers={"Authorization": f"Bearer {api_key}"},
                json={"model": config.image_model, "prompt": "Editorial illustration, not a documentary news photograph. " + prompt,
                      "n": 1, "size": size, "output_format": "png"})
            response.raise_for_status()
            raw = base64.b64decode(response.json()["data"][0]["b64_json"], validate=True)
        image = Image.open(io.BytesIO(raw))
        image.load()
        image = image.convert("RGB")
        directory = self.store.directory / "images"
        directory.mkdir(exist_ok=True)
        path = directory / f"{uuid.uuid4()}.png"
        image.save(path, format="PNG")
        result = {"path": str(path), "prompt": prompt, "size": size, "created_at": utcnow(),
                  "disclosure": "AI 생성 일러스트 — 실제 뉴스 사진 아님"}
        path.with_suffix(".json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
        self.store.put("last_image", result)
        self.event(config, "IMAGE_GENERATED", {})
        return result


def article_text(article):
    parts = [article["title"], "[AI 초안 · 검토 필요]",
             article["summary"], "제목 후보: " + " / ".join(article["title_candidates"])]
    for section in article["sections"]:
        parts.extend([section["heading"], section["body"]])
    parts += ["태그: " + ", ".join(article["tags"]), "SEO: " + ", ".join(article["seo_keywords"]), "출처:"]
    parts += [s["title"] + " — " + s["url"] for s in article["sources"]]
    parts.append("작성 시각: " + article["created_at"])
    return "\n\n".join(parts)
