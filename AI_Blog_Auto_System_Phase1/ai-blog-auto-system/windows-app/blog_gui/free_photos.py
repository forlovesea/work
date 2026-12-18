"""Bounded Openverse photo search with explicit license attribution."""
import html
import io
import re
import uuid
from urllib.parse import urlsplit

import httpx
from PIL import Image

API = "https://api.openverse.org/v1/images/"
LIMIT = 8 * 1024 * 1024
HEADERS = {"User-Agent": "AI-Blog-Auto-System/1.4.4 (Openverse photo attribution client)"}


def subject_tokens(text):
    stop = {"and", "the", "with", "for", "of", "in", "on", "a", "an", "photo", "photograph", "image"}
    words = re.findall(r"[a-z0-9]+|[가-힣]+", plain(text).lower())
    return {w[:-1] if len(w) > 4 and w.endswith("s") and not w.endswith("ss") else w
            for w in words if w not in stop and len(w) > 1}


def photo_plans(article):
    if article.get("photo_plan"):
        return article["photo_plan"][:8]
    # Old drafts have no section plan. Keep the full original query and original
    # slot; never weaken it to a single word to fill the image quota.
    legacy = [{"query": q.strip()[:120], "required_terms": [q.strip()[:120]], "section_index": i - 1}
            for i, q in enumerate(article.get("photo_queries", [])[:8])
            if isinstance(q, str) and q.strip() and i - 1 < len(article.get("sections", []))]
    if legacy:
        return legacy
    # Empty plans must not prevent all searches. Use a narrow, non-person
    # illustration of the explicitly discussed setting, not a patient photo.
    context = article.get("title", "") + " " + article.get("summary", "")
    if re.search(r"정신과|정신건강|심리\s*상담|psychotherapy|mental health", context, re.I):
        return [{"query": query, "required_terms": [query], "section_index": -1,
                 "context_note": "심리상담 공간의 자료 사진 · 기사 속 병원이나 인물과 무관"}
                for query in ("counselling room", "counseling room", "psychotherapy office")]
    return []


def relevance_score(page, plan):
    title = subject_tokens(page.get("title", ""))
    required = set().union(*(subject_tokens(t) for t in plan["required_terms"]))
    query = subject_tokens(plan["query"])
    # Album tags alone are not evidence of what is visible in a photograph.
    # Every essential subject must occur in the title as a whole word.
    if not required or not required <= title or not required <= query:
        return 0
    coverage = len(query & title) / max(1, len(query))
    return coverage if coverage >= .6 else 0


def photo_url(url):
    p = urlsplit(url)
    host = p.hostname or ""
    return (host in {"upload.wikimedia.org", "live.staticflickr.com", "cdn.stocksnap.io"} or
            bool(re.fullmatch(r"farm\d+\.staticflickr\.com", host))) and allowed_url(url, host)


def openverse_pages(payload):
    for index, item in enumerate(payload.get("results", [])):
        if item.get("mature") or item.get("category") not in {None, "photograph"}:
            continue
        license_code = item.get("license")
        name = "CC0" if license_code == "cc0" else "CC BY " + str(item.get("license_version", "")) if license_code == "by" else "unsupported"
        yield {"title": item.get("title", "자료 사진"), "index": index,
            "tags": [t.get("name", "") for t in item.get("tags", []) if isinstance(t, dict)], "imageinfo": [{
            "mime": "image/jpeg", "url": item.get("url", ""),
            "descriptionurl": item.get("foreign_landing_url", ""),
            "extmetadata": {key: {"value": value} for key, value in {
                "Artist": item.get("creator") or "", "LicenseShortName": name,
                "LicenseUrl": item.get("license_url") or ""}.items()}}]}


def plain(value):
    return html.unescape(re.sub(r"<[^>]*>", "", str(value))).strip()


def allowed_url(url, host):
    parsed = urlsplit(url)
    return parsed.scheme == "https" and parsed.hostname == host and not parsed.username and parsed.port in (None, 443)


def normalized_license(url):
    """Commons metadata also uses http and protocol-relative CC links."""
    if url.startswith("//"):
        url = "https:" + url
    p = urlsplit(url)
    if p.scheme in {"http", "https"} and p.hostname == "creativecommons.org" and not p.username and not p.password:
        return "https://creativecommons.org" + p.path.rstrip("/") + "/"
    return url


def download_photo(client, url, directory):
    data = bytearray()
    with client.stream("GET", url, headers=HEADERS, timeout=20, follow_redirects=False) as download:
        if download.status_code != 200:
            raise ValueError(f"사진 다운로드 HTTP {download.status_code}")
        for chunk in download.iter_bytes():
            data.extend(chunk)
            if len(data) > LIMIT:
                raise ValueError("사진 다운로드 크기 초과")
    with Image.open(io.BytesIO(data)) as photo:
        if photo.width * photo.height > 12_000_000 or min(photo.size) < 300:
            raise ValueError("사진 크기 조건 미충족")
        photo = photo.convert("RGB")
        target_dir = directory / "images"
        target_dir.mkdir(parents=True, exist_ok=True)
        image_id = str(uuid.uuid4())
        target = target_dir / (image_id + ".png")
        photo.save(target, "PNG")
    return image_id, target


def attach_photos(article, directory, client_factory):
    if article.get("images"):
        return article
    plans = photo_plans(article)
    images, used, issues, filled_slots = [], set(), [], set()
    counts = {"검색어": len(plans), "후보": 0, "조건 제외": 0, "다운로드 실패": 0}
    with client_factory() as client:
        for plan in plans:
            if plan["section_index"] in filled_slots:
                continue
            query = plan["query"]
            if len(images) >= 8:
                break
            try:
                response = client.get(API, params={
                    "q": query, "license": "cc0,by", "page_size": 20,
                    "mature": "false",
                }, headers=HEADERS, timeout=15)
                if response.status_code != 200:
                    issues.append(f"Openverse 사진 검색 HTTP {response.status_code}")
                    if response.status_code in {401, 403, 429}:
                        break
                    continue
                payload = response.json()
                if "error" in payload:
                    issues.append("사진 서비스 검색 요청 오류")
                    continue
                # Search metadata can match unrelated album tags. Prefer titles
                # that actually name a query subject, and omit zero-overlap hits.
                def relevance(page):
                    return relevance_score(page, plan)
                pages = sorted(openverse_pages(payload), key=relevance, reverse=True)
                for page in pages:
                    counts["후보"] += 1
                    if not relevance(page):
                        counts["조건 제외"] += 1
                        issues.append("필수 피사체·제목 관련성 기준 미달 (무관한 사진 제외)")
                        continue
                    info = (page.get("imageinfo") or [{}])[0]
                    meta = info.get("extmetadata", {})
                    value = lambda key: plain(meta.get(key, {}).get("value", ""))
                    license_name, license_url = value("LicenseShortName"), normalized_license(value("LicenseUrl"))
                    # Narrow allowlist: no share-alike, noncommercial or unknown terms.
                    valid_license = (
                        (license_name == "CC0" and license_url == "https://creativecommons.org/publicdomain/zero/1.0/") or
                        (license_name in {"CC BY 2.0", "CC BY 3.0", "CC BY 4.0"} and
                         license_url == "https://creativecommons.org/licenses/by/" + license_name.split()[-1] + "/")
                    )
                    url, source = info.get("thumburl") or info.get("url", ""), info.get("descriptionurl", "")
                    artist = value("Artist")
                    if (not valid_license or not artist or len(artist) > 1000 or value("Restrictions") or
                            info.get("mime") not in {"image/jpeg", "image/png", "image/webp"} or
                            source in used or not photo_url(url) or
                            not source.startswith("https://") or not urlsplit(source).hostname or urlsplit(source).username):
                        counts["조건 제외"] += 1
                        reason = ("허용 라이선스 미확인" if not valid_license else
                                  "작성자 정보 미확인" if not artist else
                                  "중복 사진" if source in used else
                                  "지원하지 않는 다운로드 호스트" if not photo_url(url) else "사진 메타데이터 조건 미충족")
                        issues.append(reason)
                        continue
                    try:
                        image_id, target = download_photo(client, url, directory)
                    except (httpx.HTTPError, ValueError, OSError, Image.DecompressionBombError) as exc:
                        counts["다운로드 실패"] += 1
                        issues.append(str(exc) if isinstance(exc, ValueError) else "사진 다운로드 연결/파일 오류")
                        continue
                    title = plain(page.get("title", ""))[:250]
                    images.append({"id": image_id, "path": str(target), "caption": plan.get("context_note", "관련 자료 사진") + " · " + title,
                        "disclosure": f"실제 보도 현장 사진 아님 · 검색어: {query}\n사진: {artist} / {license_name}\n출처: {source}\n라이선스: {license_url}\n크기 조정 및 PNG 변환",
                        "source_url": source, "license_url": license_url, "artist": artist,
                        "license": license_name, "search_query": query,
                        "section_index": plan["section_index"], "required_terms": plan["required_terms"],
                        "relevance_score": relevance(page), "selection_method": "strict-title-v1"})
                    used.add(source)
                    filled_slots.add(plan["section_index"])
                    break
            except (httpx.HTTPError, ValueError, KeyError, TypeError, OSError, Image.DecompressionBombError):
                issues.append("사진 검색 연결 또는 응답 오류")
                continue
    article["images"] = images
    article["photo_status"] = (f"무료 자료 사진 {len(images)}장 추가 · 내용과 사진의 관련성을 미리보기에서 확인하세요."
                               if images else "조건에 맞는 무료 사진을 가져오지 못했습니다. 글은 저장되었습니다. 네트워크·검색어를 확인하거나 사진을 직접 추가하세요.")
    if not plans:
        issues.append("사진 검색어 없음")
    article["photo_diagnostics"] = {"provider": "Openverse", "counts": counts, "issues": list(dict.fromkeys(issues))[:8]}
    article["photo_status"] += "\n" + " / ".join(f"{k} {v}" for k, v in counts.items())
    if issues:
        article["photo_status"] += "\n" + " · ".join(article["photo_diagnostics"]["issues"])
    return article
