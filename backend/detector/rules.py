"""Offline analysis. All descriptions are fixed and contain no submitted data."""

import ipaddress
import re
import unicodedata
from urllib.parse import urlsplit

import idna

VERSION = "rules-2"
HIGH_RISK_POINTS = 3
REVIEW_RISK_POINTS = 1
SHORTENERS = {"bit.ly", "tinyurl.com", "t.co", "is.gd", "ow.ly"}
MESSAGE_RULES = (
    (
        "urgency",
        r"\b(act now|urgent|immediately|final warning|within 24 hours)\b",
        "The message uses time pressure.",
        1,
    ),
    (
        "impersonation",
        r"\b(this is your|on behalf of|from the) (bank|support|police|tax office)\b",
        "The message claims to represent an authority. The sender is unverified.",
        1,
    ),
    (
        "payment",
        r"\b(gift cards?|wire transfer|pay in (crypto|bitcoin))\b",
        "The message mentions a payment method that can be difficult to reverse.",
        2,
    ),
    (
        "credentials",
        (
            r"\b(verify your account|enter your password|send (your|the) code|"
            r"share your otp|confirm your pin)\b"
        ),
        "The message asks for account verification or credentials.",
        2,
    ),
    (
        "link_prompt",
        r"\b(click (here|the link)|follow this link)\b",
        "The message directs you to a link.",
        1,
    ),
)
LINK = re.compile(r"https?://[^\s<>\"']{1,2048}", re.IGNORECASE)


def indicator(code, explanation, weight):
    return {"code": code, "explanation": explanation, "weight": weight}


def url_signals(value):
    if any(c.isspace() or unicodedata.category(c) in {"Cc", "Cf"} for c in value):
        raise ValueError("Whitespace and control characters are invalid in URLs.")
    if "\\" in value:
        raise ValueError("Backslashes are invalid in URLs.")
    explicit_scheme = re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]*://", value)
    parsed = urlsplit(value if explicit_scheme else f"https://{value}")
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        raise ValueError("Enter an HTTP or HTTPS URL or a domain.")
    if parsed.netloc.count("@") > 1 or (parsed.username is not None and not explicit_scheme):
        raise ValueError("Invalid URL authority.")
    authority = parsed.netloc.rsplit("@", 1)[-1]
    if ("[" in authority or "]" in authority) and not re.fullmatch(
        r"\[[0-9a-fA-F:.]+\](?::[0-9]+)?", authority
    ):
        raise ValueError("Invalid IPv6 authority.")
    port = parsed.port
    if authority.endswith(":") or port == 0:
        raise ValueError("Invalid port.")
    raw_host = parsed.hostname.removesuffix(".")
    if raw_host.endswith("."):
        raise ValueError("Invalid empty domain label.")
    findings = []
    try:
        ipaddress.ip_address(raw_host)
    except ValueError:
        host = idna.encode(raw_host, uts46=True, std3_rules=True).decode("ascii").removesuffix(".")
        if "." not in host or re.fullmatch(r"(?:[0-9]+|0x[0-9a-f]*)", host.split(".")[-1]):
            raise ValueError("Enter a fully qualified domain or IP address.") from None
        if any(label.startswith("xn--") for label in host.split(".")):
            findings.append(
                indicator(
                    "international_domain",
                    "This uses an internationalized domain name. Check its spelling.",
                    1,
                )
            )
        if host in SHORTENERS:
            findings.append(indicator("short_link", "A shortened link hides the destination.", 1))
        if host.count(".") >= 4:
            findings.append(indicator("deep_domain", "The hostname has several nested labels.", 1))
    else:
        findings.append(
            indicator("ip_address", "The link uses an IP address instead of a name.", 2)
        )
    if parsed.username is not None:
        findings.append(indicator("url_userinfo", "Text before @ can disguise the actual host.", 3))
    if parsed.scheme == "http":
        findings.append(indicator("plain_http", "The URL explicitly uses unencrypted HTTP.", 1))
    if port is not None and port != {"http": 80, "https": 443}[parsed.scheme]:
        findings.append(indicator("unusual_port", "The URL specifies a nonstandard port.", 1))
    return findings


def text_signals(value):
    normalized = unicodedata.normalize("NFKC", value).casefold()
    findings = [
        indicator(code, explanation, weight)
        for code, pattern, explanation, weight in MESSAGE_RULES
        if re.search(pattern, normalized)
    ]
    seen = {item["code"] for item in findings}
    for link in list(LINK.finditer(value))[:10]:
        try:
            signals = url_signals(link.group().rstrip(").,;!?"))
        except ValueError:
            continue
        for signal in signals:
            if signal["code"] not in seen:
                findings.append(signal)
                seen.add(signal["code"])
    return findings


def risk_band(indicators):
    points = sum(item["weight"] for item in indicators)
    if points >= HIGH_RISK_POINTS:
        return "high"
    return "review" if points >= REVIEW_RISK_POINTS else "low"
