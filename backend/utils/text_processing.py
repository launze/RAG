import re


NOISE_PATTERNS = [
    r"打印本页",
    r"关闭窗口",
    r"浏览次数[:：]?\s*\d*",
    r"下载链接[:：]?.*",
]


def normalize_text(text: str) -> str:
    text = text.replace("\ufeff", "").replace("\r\n", "\n").replace("\r", "\n")
    for pattern in NOISE_PATTERNS:
        text = re.sub(pattern, "", text)
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def first_nonempty_line(text: str) -> str | None:
    for line in text.splitlines():
        line = line.strip("# 　\t")
        if line:
            return line[:500]
    return None


def extract_keywords(text: str, limit: int = 10) -> list[str]:
    candidates = re.findall(r"[\u4e00-\u9fffA-Za-z0-9（）()《》\-]{2,20}", text)
    stopwords = {"中华人民共和国", "海关", "规定", "办法", "通知", "公告", "可以", "应当", "有关"}
    scored: dict[str, int] = {}
    for token in candidates:
        if token in stopwords or token.isdigit():
            continue
        scored[token] = scored.get(token, 0) + 1
    return [word for word, _ in sorted(scored.items(), key=lambda item: (-item[1], len(item[0])))[:limit]]

