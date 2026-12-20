import base64
import json
import os
import re
import time
import urllib.parse
import urllib.request
import urllib.error


def required_env(name):
    value = os.environ.get(name, "").strip()
    if not value:
        raise RuntimeError(f"Missing required environment variable: {name}")
    return value


GEMINI_API_KEY = required_env("GEMINI_API_KEY")
GEMINI_MODEL = os.environ.get("GEMINI_MODEL", "").strip()
WP_URL = required_env("WP_URL").rstrip("/")
WP_USERNAME = required_env("WP_USERNAME")
WP_APP_PASSWORD = required_env("WP_APP_PASSWORD")
TOPICS = os.environ.get(
    "AI_TOPICS",
    "Broadcast, 12G-SDI, NDI, Lumantek, Libec, remote production, AI in broadcast, IBC, NAB, BCA",
)
COUNT = max(1, min(10, int(os.environ.get("AI_ARTICLE_COUNT", "6"))))


def request_json(url, payload=None, headers=None, method=None):
    data = None if payload is None else json.dumps(payload).encode("utf-8")
    for attempt in range(3):
        req = urllib.request.Request(
            url,
            data=data,
            headers=headers or {},
            method=method or ("POST" if data is not None else "GET"),
        )
        try:
            with urllib.request.urlopen(req, timeout=120) as response:
                return json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as error:
            body = error.read().decode("utf-8", errors="replace")
            raise RuntimeError(f"HTTP {error.code} from {urllib.parse.urlsplit(url).netloc}: {body[:1000]}") from error
        except (TimeoutError, urllib.error.URLError, ConnectionError) as error:
            if attempt == 2:
                raise RuntimeError(
                    f"Network timeout/connection error from {urllib.parse.urlsplit(url).netloc} "
                    f"after 3 attempts: {error}"
                ) from error
            time.sleep(5 * (attempt + 1))


def resolve_gemini_model():
    if GEMINI_MODEL:
        return GEMINI_MODEL.lower().removeprefix("models/")

    models_url = (
        "https://generativelanguage.googleapis.com/v1beta/models"
        f"?key={urllib.parse.quote(GEMINI_API_KEY)}"
    )
    models = request_json(models_url)
    compatible = []
    for model in models.get("models", []):
        methods = model.get("supportedGenerationMethods", [])
        name = str(model.get("name", "")).removeprefix("models/").lower()
        if "generateContent" not in methods or not name:
            continue
        if any(marker in name for marker in ("tts", "audio", "image", "imagen", "veo")):
            continue
        if "gemini" in name:
            compatible.append(name)

    if not compatible:
        raise RuntimeError(
            "No text-generation Gemini model is available for this API key "
            "(TTS/audio/image/video models were excluded)."
        )

    preferred = (
        "gemini-3.5-flash-lite",
        "gemini-3.5-flash",
        "gemini-2.5-flash",
        "gemini-2.0-flash",
        "gemini-2.5-pro",
        "gemini-1.5-flash",
        "gemini-1.5-pro",
    )
    for exact_name in preferred:
        for name in compatible:
            if name == exact_name or name.startswith(exact_name + "-"):
                return name

    flash_models = [name for name in compatible if "flash" in name]
    if flash_models:
        return flash_models[0]
    return compatible[0]


GEMINI_MODEL = resolve_gemini_model()
print(f"Using Gemini model: {GEMINI_MODEL}")

prompt = (
    f"Bạn là biên tập viên công nghệ broadcast. Tạo đúng {COUNT} bài nháp tiếng Việt. "
    f"Chủ đề: {TOPICS}. Không bịa số liệu/tin nóng chưa xác minh. "
    "Mỗi bài 700-1200 chữ, có title, excerpt và content HTML đơn giản (<h2>, <p>, <ul>, <li>). "
    "Trả đúng JSON array, không markdown."
)
gemini_url = (
    f"https://generativelanguage.googleapis.com/v1beta/models/{urllib.parse.quote(GEMINI_MODEL)}"
    f":generateContent?key={urllib.parse.quote(GEMINI_API_KEY)}"
)
gemini = request_json(
    gemini_url,
    {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {"temperature": 0.5, "responseMimeType": "application/json"},
    },
    {"Content-Type": "application/json"},
)
text = gemini["candidates"][0]["content"]["parts"][0]["text"]
text = re.sub(r"^```(?:json)?\s*", "", text.strip(), flags=re.I)
text = re.sub(r"\s*```$", "", text)
articles = json.loads(text)

auth = base64.b64encode(f"{WP_USERNAME}:{WP_APP_PASSWORD}".encode()).decode()
headers = {
    "Authorization": f"Basic {auth}",
    "Content-Type": "application/json",
}
created = []
for article in articles[:COUNT]:
    title = str(article.get("title", "")).strip()
    if not title:
        continue
    post = request_json(
        f"{WP_URL}/wp-json/wp/v2/seetech_article",
        {
            "title": title,
            "excerpt": str(article.get("excerpt", "")),
            "content": str(article.get("content", "")),
            "status": "draft",
        },
        headers,
    )
    created.append(post["id"])

posts = request_json(
    f"{WP_URL}/wp-json/wp/v2/seetech_article?status=draft,publish,pending,future&per_page=100&_fields=id,date",
    headers=headers,
)
posts = sorted(posts, key=lambda item: item.get("date", ""), reverse=True)
for post in posts[20:]:
    req = urllib.request.Request(
        f"{WP_URL}/wp-json/wp/v2/seetech_article/{post['id']}?force=true",
        headers=headers,
        method="DELETE",
    )
    with urllib.request.urlopen(req, timeout=30):
        pass

print(f"Created {len(created)} draft posts; retained newest 20.")
