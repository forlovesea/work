"""HTTPX transport for exercising the real AI request path without external calls."""
import base64
import io
import json

import httpx
from PIL import Image


ARTICLE = {
    "title_candidates": ["첫 번째 제목", "두 번째 제목", "세 번째 제목"],
    "title": "통합 테스트 초안",
    "summary": "AI 응답 처리 경로를 확인하는 초안입니다.",
    "sections": [{"heading": "확인 결과", "body": "실제 서비스 호출 경로의 테스트 응답입니다."}],
    "tags": ["테스트"],
    "seo_keywords": ["테스트"],
}

_image = io.BytesIO()
Image.new("RGB", (8, 8), "teal").save(_image, format="PNG")
_IMAGE_DATA = base64.b64encode(_image.getvalue()).decode("ascii")


def handler(request):
    if request.url.path.endswith("/responses"):
        return httpx.Response(200, json={
            "status": "completed",
            "output": [{"content": [{"type": "output_text", "text": json.dumps(ARTICLE, ensure_ascii=False)}]}],
        })
    if request.url.path.endswith("/images/generations"):
        return httpx.Response(200, json={"data": [{"b64_json": _IMAGE_DATA}]})
    raise AssertionError("Unexpected external request: " + str(request.url))
