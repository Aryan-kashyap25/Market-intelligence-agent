import csv
import http.client
import ipaddress
import re
import socket
import ssl
from io import BytesIO, StringIO
from pathlib import PurePath
from typing import Protocol
from urllib.parse import urljoin, urlsplit, urlunsplit
from zipfile import ZipFile

from bs4 import BeautifulSoup
from defusedxml import ElementTree
from pypdf import PdfReader
import requests

MAX_UPLOAD = 8 * 1024 * 1024
MAX_WEB = 4 * 1024 * 1024
MAX_TEXT = 32_000


def normalize_url(value: str) -> str:
    parts = urlsplit(value.strip())
    if parts.scheme not in {"http", "https"} or not parts.hostname or parts.username or parts.password:
        raise ValueError("Use an HTTP or HTTPS URL for a public website.")
    if parts.port not in {None, 80 if parts.scheme == "http" else 443}:
        raise ValueError("Custom URLs must use the standard HTTP or HTTPS port.")
    if any(character.isspace() or ord(character) < 32 for character in value.strip()):
        raise ValueError("URLs cannot contain whitespace.")
    host = parts.hostname.encode("idna").decode("ascii").lower()
    if ":" in host:
        host = f"[{host}]"
    return urlunsplit((parts.scheme, host, parts.path or "/", parts.query, ""))


class PinnedHTTP(http.client.HTTPConnection):
    def __init__(self, host, port, address, secure):
        super().__init__(host, port, timeout=8)
        self.address, self.secure = address, secure

    def connect(self):
        connection = socket.create_connection((self.address, self.port), self.timeout)
        try:
            self.sock = ssl.create_default_context().wrap_socket(connection, server_hostname=self.host) if self.secure else connection
        except Exception:
            connection.close()
            raise


def fetch_public(url: str) -> tuple[str, str, bytes]:
    for _ in range(4):
        url = normalize_url(url)
        parts = urlsplit(url)
        host = parts.hostname
        secure = parts.scheme == "https"
        port = 443 if secure else 80
        addresses = list(dict.fromkeys(entry[4][0] for entry in socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)))
        if not addresses or any(not ipaddress.ip_address(address).is_global or ipaddress.ip_address(address).is_multicast for address in addresses):
            raise ValueError("Only public website addresses are allowed.")
        address = next((address for address in addresses if ":" not in address), addresses[0])
        connection = PinnedHTTP(host, port, address, secure)
        try:
            path = parts.path + (f"?{parts.query}" if parts.query else "")
            connection.request("GET", path, headers={"User-Agent": "Mozilla/5.0 (compatible; SignalResearch/1.0)", "Accept": "*/*"})
            response = connection.getresponse()
            if response.status in {301, 302, 303, 307, 308}:
                location = response.getheader("Location")
                if not location:
                    raise ValueError("Source redirect is missing a location.")
                url = urljoin(url, location)
                continue
            if response.status != 200:
                raise ValueError(f"Source returned HTTP {response.status}.")
            encoding = response.getheader("Content-Encoding", "identity").lower()
            if encoding not in {"", "identity"}:
                raise ValueError("Unsupported response encoding.")
            data = response.read(MAX_WEB + 1)
            if len(data) > MAX_WEB:
                raise ValueError("Source is too large.")
            return url, response.getheader("Content-Type", ""), data
        finally:
            connection.close()
    raise ValueError("Source redirected too many times.")


def document_segments(filename: str, data: bytes) -> list[dict]:
    suffix = PurePath(filename).suffix.lower()
    if len(data) > MAX_UPLOAD:
        raise ValueError("Files must be 8 MB or smaller.")
    if suffix == ".pdf":
        if not data.startswith(b"%PDF"):
            raise ValueError("This file is not a PDF.")
        reader = PdfReader(BytesIO(data))
        if reader.is_encrypted:
            raise ValueError("Password-protected PDFs are unsupported.")
        segments = [(f"Page {index}", page.extract_text() or "") for index, page in enumerate(reader.pages[:30], 1)]
    elif suffix == ".pptx":
        segments = []
        with ZipFile(BytesIO(data)) as deck:
            slides = sorted(
                (item for item in deck.infolist() if re.fullmatch(r"ppt/slides/slide\d+\.xml", item.filename)),
                key=lambda item: int(re.search(r"(\d+)\.xml$", item.filename)[1]),
            )
            for index, slide in enumerate(slides[:30], 1):
                if slide.file_size > 1_000_000:
                    continue
                xml = ElementTree.fromstring(deck.read(slide))
                segments.append((f"Slide {index}", " ".join(element.text or "" for element in xml.iter() if element.tag.endswith("}t"))))
    elif suffix == ".csv":
        text = data.decode("utf-8-sig")
        try:
            dialect = csv.Sniffer().sniff(text[:4096], delimiters=",;	|")
        except csv.Error:
            dialect = "excel"
        segments = []
        rows = csv.reader(StringIO(text), dialect)
        header = next(rows, [])
        for index, row in enumerate(rows, 2):
            if index > 81:
                break
            content = "; ".join(f"{key}: {value}" for key, value in zip(header[:30], row[:30]))
            segments.append((f"Row {index}", content))
    else:
        raise ValueError("Upload a PDF, PowerPoint (.pptx), or UTF-8 CSV.")
    result = []
    remaining = MAX_TEXT
    for label, text in segments:
        cleaned = " ".join(text.split())[:min(3000, remaining)]
        if cleaned:
            result.append({"label": label, "text": cleaned})
            remaining -= len(cleaned)
        if remaining <= 0:
            break
    if not result:
        raise ValueError("No selectable text was found in the document.")
    return result


def scrape_source(candidate: dict) -> dict:
    final_url, content_type, data = fetch_public(candidate["url"])
    result = {**candidate, "url": final_url, "kind": "web", "status": "ready"}
    if "application/pdf" in content_type or data.startswith(b"%PDF"):
        result["segments"] = document_segments("source.pdf", data)
        return result
    if content_type and not any(kind in content_type.lower() for kind in ("html", "text/plain", "xhtml")):
        raise ValueError("Source content type is unsupported.")
    soup = BeautifulSoup(data, "html.parser")
    if soup.title and soup.title.get_text(strip=True):
        result["title"] = soup.title.get_text(" ", strip=True)[:180]
    for selector in ("meta[property='article:published_time']", "meta[name='datePublished']", "meta[itemprop='datePublished']"):
        node = soup.select_one(selector)
        if node and re.match(r"\d{4}-\d{2}-\d{2}", node.get("content", "")):
            result["date"] = node["content"][:10]
            break
    for node in soup(["script", "style", "nav", "footer", "header", "aside", "form"]):
        node.decompose()
    root = soup.find("article") or soup.find("main") or soup.body or soup
    text = " ".join(root.stripped_strings)[:MAX_TEXT]
    if len(text) < 80:
        raise ValueError("Source did not contain enough readable text.")
    words = text.split()
    result["segments"] = [
        {"label": f"Passage {index // 190 + 1}", "text": " ".join(words[index:index + 215])}
        for index in range(0, len(words), 190)
    ]
    return result


class SourceConnector(Protocol):
    def discover(self, query: str) -> list[dict]: ...


class SerperConnector:
    def __init__(self, key: str):
        self.key = key

    def discover(self, query: str) -> list[dict]:
        response = requests.post(
            "https://google.serper.dev/search",
            headers={"X-API-KEY": self.key}, json={"q": query, "num": 5}, timeout=20,
        )
        response.raise_for_status()
        return [
            {"url": row["link"], "title": row.get("title") or row["link"], "connector": "web",
             "snippet": row.get("snippet", "")[:360]}
            for row in response.json().get("organic", []) if row.get("link")
        ]


class RSSConnector:
    def __init__(self, feeds: list[str]):
        self.feeds = feeds

    def discover(self, query: str) -> list[dict]:
        results = []
        for feed in self.feeds:
            try:
                _, _, data = fetch_public(feed)
                root = ElementTree.fromstring(data)
                for entry in list(root.iter())[:180]:
                    if entry.tag.split("}")[-1] not in {"entry", "item"}:
                        continue
                    children = {child.tag.split("}")[-1]: child for child in entry}
                    title, link = children.get("title"), children.get("link")
                    if title is None or link is None:
                        continue
                    url = link.get("href") or link.text
                    label = " ".join(title.itertext()).strip()
                    if url and set(query.casefold().split()) & set(label.casefold().split()):
                        results.append({"url": url, "title": label, "connector": "rss"})
            except Exception:
                continue
        return results[:5]
