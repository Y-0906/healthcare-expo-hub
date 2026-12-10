import json
import re
import unicodedata
import urllib.request
import urllib.robotparser

from html.parser import HTMLParser
from datetime import datetime, date
from pathlib import Path
from zoneinfo import ZoneInfo
from urllib.parse import urljoin

ROOT = Path(__file__).resolve().parent.parent

DATA_FILE = ROOT / "exhibitions.json"
SOURCE_FILE = ROOT / "sources.json"

USER_AGENT = "HealthcareExpoHub"

KEYWORDS = {
    "輔具": [
        "輔具", "復健", "輪椅", "assistive",
        "rehabilitation", "wheelchair",
        "rehacare", "福祉機器"
    ],
    "長照": [
        "長照", "長期照護", "高齡", "銀髮",
        "elderly", "aged care", "senior care",
        "long-term care", "介護"
    ],
    "遠距醫療": [
        "遠距醫療", "遠距照護", "telemedicine",
        "telehealth", "remote patient monitoring",
        "遠隔医療"
    ],
    "智慧醫療": [
        "智慧醫療", "數位醫療", "醫療科技",
        "digital health", "smart healthcare",
        "health technology", "medical technology",
        "医療DX"
    ]
}


# =====================================
# JSON-LD 結構化資料解析
# =====================================

class EventParser(HTMLParser):

    def __init__(self):
        super().__init__()
        self.active = False
        self.buffer = []
        self.documents = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)

        if tag == "script":
            if attrs.get("type") == "application/ld+json":
                self.active = True
                self.buffer = []

    def handle_data(self, data):
        if self.active:
            self.buffer.append(data)

    def handle_endtag(self, tag):
        if tag == "script" and self.active:
            self.active = False

            try:
                self.documents.append(
                    json.loads("".join(self.buffer))
                )
            except ValueError:
                pass


# =====================================
# HTML 網頁文字解析
# =====================================

class VisibleTextParser(HTMLParser):

    def __init__(self):
        super().__init__()
        self.parts = []
        self.hidden = 0

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style", "template"):
            self.hidden += 1

    def handle_endtag(self, tag):
        if tag in ("script", "style", "template"):
            self.hidden = max(0, self.hidden - 1)

    def handle_data(self, data):
        if not self.hidden:
            if data.strip():
                self.parts.append(data.strip())


def extract_html_events(html, source):

    parser = VisibleTextParser()
    parser.feed(html)

    text = unicodedata.normalize(
        "NFKC",
        " ".join(parser.parts)
    )

    text = re.sub(r"\s+", " ", text)

    url = source["url"].lower()

    # 台灣輔具暨長期照護大展
    if "chanchao.com.tw/atlife" in url:

        pattern = (
            r"展覽日期\s*(?:日期\s*)?[:：]?\s*"
            r"(\d{4})\s*[/.-]\s*"
            r"(\d{1,2})\s*[/.-]\s*"
            r"(\d{1,2})"
            r"\s*(?:\([^)]*\))?\s*"
            r"[-–—~～至]\s*"
            r"(?:(\d{4})\s*[/.-]\s*)?"
            r"(\d{1,2})\s*[/.-]\s*"
            r"(\d{1,2})"
        )

        match = re.search(pattern, text)

        if not match:
            print("ATLife：未找到符合格式的展覽日期")
            return []

        y, m, d, ey, em, ed = match.groups()

        start = date(
            int(y),
            int(m),
            int(d)
        )

        end = date(
            int(ey or y),
            int(em),
            int(ed)
        )

        if end < start:
            raise ValueError("展覽日期異常")

        venue_match = re.search(
            r"展覽地點\s*[:：]?\s*(.*?)\s*地址",
            text
        )

        venue = (
            venue_match.group(1).strip()
            if venue_match else ""
        )

        print("ATLife HTML 解析成功")
        print("開始日期：", start)
        print("結束日期：", end)

        return [{
            "name": source["titleZh"],
            "startDate": start.isoformat(),
            "endDate": end.isoformat(),
            "url": source["url"],
            "location": {
                "name": venue
            }
        }]
    # 日本國際福祉機器展 HCR
    if "hcr.or.jp" in url:

        pattern = (
            r"Dates:\s*"
            r"([A-Za-z]+)\s+(\d{1,2})"
            r"\s*(?:\([^)]*\))?\s*"
            r"[-–—~]\s*"
            r"(\d{1,2})"
            r"\s*(?:\([^)]*\))?\s*,\s*"
            r"(\d{4})"
        )

        match = re.search(pattern, text, re.I)

        if match:
            month, sd, ed, year = match.groups()

            start = datetime.strptime(
                f"{month} {sd} {year}",
                "%B %d %Y"
            ).date()

            end = date(
                start.year,
                start.month,
                int(ed)
            )

            if end < start:
                raise ValueError("HCR 展覽日期異常")

            print("HCR HTML 解析成功")

            return [{
                "name": source["titleZh"],
                "startDate": start.isoformat(),
                "endDate": end.isoformat(),
                "url": source["url"],
                "location": {
                    "name": ""
                }
            }]
    # 德國輔具展 REHACARE
    if "rehacare.com" in url:
        pattern = (
            r"([A-Za-z]+)\s+(\d{1,2})"
            r"\s*[-–—]\s*(\d{1,2})"
            r"\s*,\s*(\d{4})"
        )

        match = re.search(pattern, text, re.I)

        if match:
            month, sd, ed, year = match.groups()

            start = datetime.strptime(
                f"{month} {sd} {year}",
                "%B %d %Y"
            ).date()

            end = date(
                start.year,
                start.month,
                int(ed)
            )

            if end < start:
                raise ValueError("REHACARE 展覽日期異常")

            print("REHACARE HTML 解析成功")
            print("開始日期：", start)
            print("結束日期：", end)

            return [{
                "name": source["titleZh"],
                "startDate": start.isoformat(),
                "endDate": end.isoformat(),
                "url": source["url"],
                "location": {
                    "name": ""
                }
            }] 
        # 其他官方展覽網站：暫時保留待確認資料
        # 通用中文及日文展覽日期辨識
    pattern = (
        r"(\d{4})\s*年\s*"
        r"(\d{1,2})\s*月\s*"
        r"(\d{1,2})\s*日?"
        r"\s*[-–—~～至到]\s*"
        r"(?:(\d{4})\s*年\s*)?"
        r"(?:(\d{1,2})\s*月\s*)?"
        r"(\d{1,2})\s*日"
    )

    # 日本 Care Show Japan
    if "care-show.com" in url:
        match = re.search(
            r"会\s*期\s*[:：]?\s*(\d{4})年\s*(\d{1,2})月\s*(\d{1,2})日\s*\([^)]*\)\s*[・、]\s*(?:\d{1,2}日\s*\([^)]*\)\s*[・、]\s*)*(\d{1,2})日",
            text
        )

        if match:
            y, m, sd, ed = map(int, match.groups())
            start = date(y, m, sd)
            end = date(y, m, ed)

            if end >= start:
                return [{
                    "name": source["titleZh"],
                    "startDate": start.isoformat(),
                    "endDate": end.isoformat(),
                    "url": source["url"],
                    "location": {
                        "name": "東京ビッグサイト 西ホール"
                    }
                }]

    # 新加坡 Medical Fair Asia
    if "medicalfair-asia.com" in url:
        match = re.search(
            r"Event Date\s*[:：]?\s*(\d{1,2})\s+([A-Za-z]+)\s*[-–—]\s*(\d{1,2})\s+([A-Za-z]+)\s+(\d{4})",
            text,
            re.I
        )

        if match:
            sd, sm, ed, em, y = match.groups()

            start = datetime.strptime(
                f"{sd} {sm[:3]} {y}", "%d %b %Y"
            ).date()

            end = datetime.strptime(
                f"{ed} {em[:3]} {y}", "%d %b %Y"
            ).date()

            if end >= start:
                return [{
                    "name": source["titleZh"],
                    "startDate": start.isoformat(),
                    "endDate": end.isoformat(),
                    "url": source["url"],
                    "location": {
                        "name": "Marina Bay Sands, Singapore"
                    }
                }]

    
    # 韓國 KIMES
    if "auma.de" in url:
        match = re.search(
            r"Date\s+(\d{1,2})\.(\d{1,2})\.\s*[-–—]\s*(\d{1,2})\.(\d{1,2})\.(\d{4})",
            text
        )

        if match:
            sd, sm, ed, em, y = map(int, match.groups())

            start = date(y, sm, sd)
            end = date(y, em, ed)

            venue_match = re.search(
                r"Fairgrounds\s+(.*?)\s+Seoul",
                text
            )

            if end >= start:
                print("KIMES 日期解析成功", start, end)

                return [{
                    "name": source["titleZh"],
                    "startDate": start.isoformat(),
                    "endDate": end.isoformat(),
                    "url": source["url"],
                    "location": {
                        "name": venue_match.group(1).strip() if venue_match else ""
                    }
                }]

    # 台灣高齡健康產業博覽會
    if "/hats/" in url:
        section = re.search(
            r"展覽時間\s*(.*?)\s*展覽地點",
            text
        )

        if section:
            matches = re.findall(
                r"(\d{4})\.(\d{1,2})\.(\d{1,2})",
                section.group(1)
            )

            dates = [
                date(int(y), int(m), int(d))
                for y, m, d in matches
            ]

            venue_match = re.search(
                r"展覽地點\s*(.*?)\s*\(",
                text
            )

            if dates:
                start = min(dates)
                end = max(dates)

                print("高齡健康產業博覽會解析成功", start, end)

                return [{
                    "name": source["titleZh"],
                    "startDate": start.isoformat(),
                    "endDate": end.isoformat(),
                    "url": source["url"],
                    "location": {
                        "name": venue_match.group(1).strip() if venue_match else ""
                    }
                }]

   
    # 台灣國際醫療暨健康照護展
    if "medicaex.com/events/medical-taiwan" in url:
        match = re.search(
            r"Live in-person:\s*([A-Za-z]+)\s+(\d{1,2})\s*[-–—]\s*([A-Za-z]+)\s+(\d{1,2}),?\s*(\d{4})",
            text,
            re.I
        )

        if match:
            sm, sd, em, ed, y = match.groups()

            start = datetime.strptime(
                f"{sm[:3]} {sd} {y}", "%b %d %Y"
            ).date()

            end = datetime.strptime(
                f"{em[:3]} {ed} {y}", "%b %d %Y"
            ).date()

            venue_match = re.search(
                r"Venue:\s*(.*?)\s*Organized by",
                text,
                re.I
            )

            if end >= start:
                return [{
                    "name": source["titleZh"],
                    "startDate": start.isoformat(),
                    "endDate": end.isoformat(),
                    "url": "https://www.medicaltaiwan.com.tw/",
                    "location": {
                        "name": venue_match.group(1).strip() if venue_match else ""
                    }
                }]

    # 台灣醫療科技展
    if "expo.taiwan-healthcare.org" in url:
        section = re.search(
            r"展覽時間\s*(.*?)\s*展覽地點",
            text
        )

        if section:
            matches = re.findall(
                r"(\d{4})\.(\d{1,2})\.(\d{1,2})",
                section.group(1)
            )

            dates = [
                date(int(y), int(m), int(d))
                for y, m, d in matches
            ]

            venue_match = re.search(
                r"展覽地點\s*(.*?)\s*\(",
                text
            )

            if dates and max(dates) >= date.today():
                return [{
                    "name": source["titleZh"],
                    "startDate": min(dates).isoformat(),
                    "endDate": max(dates).isoformat(),
                    "url": source["url"],
                    "location": {
                        "name": venue_match.group(1).strip() if venue_match else ""
                    }
                }]


    candidates = set()
    if "china-aid.com" in url:
        print("CHINA AID 網頁文字：", text[:10000])
    for match in re.finditer(pattern, text):
        y, m, d, ey, em, ed = match.groups()

        context = text[max(0, match.start() - 40):match.start()]

        if not re.search(
            r"展覽日期|展览日期|展会日期|展會日期|展会时间|展會時間|展覽時間|展览时间|開催期間|開催日程|会期|會期|展期|日期|時間|时间",
            context
        ):
            continue

        try:
            start = date(int(y), int(m), int(d))
            end = date(
                int(ey or y),
                int(em or m),
                int(ed)
            )

            if end >= start:
                candidates.add((start, end))

        except ValueError:
            continue

    if len(candidates) == 1:
        start, end = next(iter(candidates))

        print("通用中文及日文日期解析成功")
        print("開始日期：", start)
        print("結束日期：", end)

        return [{
            "name": source["titleZh"],
            "startDate": start.isoformat(),
            "endDate": end.isoformat(),
            "url": source["url"],
            "location": {
                "name": ""
            }
        }]
    print("尚未辨識展覽日期，列入待確認")
    
    return [{
        "name": source["titleZh"],
        "startDate": None,
        "endDate": None,
        "url": source["url"],
        "location": {
            "name": ""
        }
    }]


# =====================================
# 讀取 JSON
# =====================================

def read_json(path):

    return json.loads(
        path.read_text(encoding="utf-8")
    )


# =====================================
# 讀取官方網站
# =====================================

def fetch_page(url):

    robots = urllib.robotparser.RobotFileParser()

    robots.set_url(
        urljoin(url, "/robots.txt")
    )

    robots.read()

    if not robots.can_fetch(USER_AGENT, url):
        raise RuntimeError(
            "來源不允許自動擷取"
        )

    request = urllib.request.Request(
        url,
        headers={
            "User-Agent": USER_AGENT
        }
    )

    with urllib.request.urlopen(
        request,
        timeout=30
    ) as response:

        encoding = (
            response.headers.get_content_charset()
            or "utf-8"
        )

        return response.read().decode(
            encoding,
            errors="replace"
        )


# =====================================
# 尋找結構化展覽資料
# =====================================

def find_events(data):

    if isinstance(data, list):

        for item in data:
            yield from find_events(item)

    elif isinstance(data, dict):

        types = data.get("@type", [])

        if isinstance(types, str):
            types = [types]

        if any(
            str(t).split("/")[-1] in [
                "Event",
                "ExhibitionEvent",
                "BusinessEvent"
            ]
            for t in types
        ):
            yield data

        for value in data.values():

            if isinstance(value, (list, dict)):
                yield from find_events(value)


# =====================================
# 自動分類
# =====================================

def classify(text):

    text = text.lower()

    return [
        category
        for category, words in KEYWORDS.items()
        if any(
            word.lower() in text
            for word in words
        )
    ]


# =====================================
# 日期驗證
# =====================================

def valid_date(value):

    try:

        return date.fromisoformat(
            str(value)[:10]
        ).isoformat()

    except ValueError:

        return None


# =====================================
# 統一展覽資料格式
# =====================================

def normalize(event, source):

    name = event.get("name", "")

    if not isinstance(name, str):
        return None

    if not name.strip():
        return None

    description = str(
        event.get("description", "")
    )

    categories = sorted(set(
        classify(name + " " + description)
        + source.get("categories", [])
    ))

    if not categories:
        return None

    start = valid_date(
        event.get("startDate")
    )

    end = valid_date(
        event.get("endDate")
    )

    

    if start and end and end < start:
        raise ValueError("展覽日期異常")

    location = event.get("location", {})

    if isinstance(location, list):
        location = location[0] if location else {}

    if not isinstance(location, dict):
        location = {}

    address = location.get("address", {})

    if not isinstance(address, dict):
        address = {}

    country = source.get("country", "")

    website = event.get("url")

    if not isinstance(website, str):
        website = source["url"]

    website = urljoin(
        source["url"],
        website
    )

    status = str(
        event.get("eventStatus", "")
    )

    return {
        "title": source.get("titleZh") or name,
        "originalTitle": name,
        "country": country,
        "city": source.get("city")
            or address.get("addressLocality", ""),
        "venue": location.get("name", ""),
        "region": (
            "domestic"
            if country == "台灣"
            else "international"
        ),
        "startDate": start,
        "endDate": end,
        "categories": categories,
        "website": website,
        "sourceUrl": source["url"],
        "cancelled": "EventCancelled" in status
    }


# =====================================
# 重複資料辨識
# =====================================

def event_key(event):

    return (
        event.get("title", "").strip(),
        event.get("country", "").strip(),
        event.get("startDate") or ""
    )
# =====================================
# 主要自動蒐集程式
# =====================================

def main():

    print("=" * 40)
    print("展覽自動蒐集引擎 V2")
    print("=" * 40)

    old_data = read_json(DATA_FILE)
    sources = read_json(SOURCE_FILE)

    exhibitions = {
        event_key(event): event
        for event in old_data.get(
            "exhibitions", []
        )
    }

    success = 0
    failures = []

    for source in sources:

        url = source["url"]

        try:

            print("-" * 40)
            print("讀取來源：", url)

                        if source.get("titleZh") == "台灣國際醫療暨健康照護展":
                backup_url = "https://taoyuan.taiwantrade.com/home"

                html = fetch_page(backup_url)

                p = VisibleTextParser()
                p.feed(html)

                content = " ".join(p.parts)
                content = re.sub(r"\s+", " ", content)

                matches = re.findall(
                    r"(\d{4}/\d{1,2}/\d{1,2})\s*"
                    r"[~～–—-]\s*"
                    r"(\d{4}/\d{1,2}/\d{1,2})\s*"
                    r"MEDICAL TAIWAN\b",
                    content,
                    re.IGNORECASE
                )

                candidates = set()

                for a, b in matches:
                    start = datetime.strptime(a, "%Y/%m/%d").date()
                    end = datetime.strptime(b, "%Y/%m/%d").date()

                    if end >= date.today() and 0 <= (end - start).days <= 14:
                        candidates.add((start, end))

                if len(candidates) != 1:
                    raise RuntimeError("無法唯一確認 Medical Taiwan 展期")

                start, end = next(iter(candidates))

                event = {
                    "name": source["titleZh"],
                    "startDate": start.isoformat(),
                    "endDate": end.isoformat(),
                    "url": "https://www.medicaltaiwan.com.tw/"
                }

                normalized = normalize(event, source)
                normalized["sourceUrl"] = backup_url

                for key, old in list(exhibitions.items()):
                    if old.get("title") == source["titleZh"]:
                        if not old.get("startDate") or old["startDate"][:4] == str(start.year):
                            normalized["venue"] = old.get("venue", "")
                            del exhibitions[key]

                exhibitions[event_key(normalized)] = normalized
                success += 1

                print("Medical Taiwan 自動更新成功", start, end)
                continue

            html = fetch_page(url)

            parser = EventParser()
            parser.feed(html)

            found = {}

            # 第一階段：JSON-LD

            for document in parser.documents:

                for event in find_events(document):

                    normalized = normalize(
                        event,
                        source
                    )

                    if normalized:

                        found[
                            event_key(normalized)
                        ] = normalized

                        # 第二階段：HTML 網頁解析
            if (
    not found
    or not any(
        event.get("startDate") and event.get("endDate")
        for event in found.values()
    )
    or "rehacare.com" in url
    or "china-aid.com" in url
):
               
                print("切換 HTML 解析模式")

                for event in extract_html_events(
                    html,
                    source
                ):

                    normalized = normalize(
                        event,
                        source
                    )

                    if normalized:
                        found[event_key(normalized)] = normalized

            if not found:
                raise RuntimeError(
                    "未找到可辨識的展覽資料"
                )

            for new_event in found.values():
                if not new_event.get("startDate") or not new_event.get("endDate"):
                    continue

                for old_key, old_event in list(exhibitions.items()):
                    if (
                        old_event.get("title") == new_event.get("title")
                        and old_event.get("country") == new_event.get("country")
                        and not old_event.get("startDate")
                        and not old_event.get("endDate")
                    ):
                        del exhibitions[old_key]
                        print("移除重複待確認資料：", old_event.get("title"))

            exhibitions.update(found)
            success += 1

            print("取得展覽：", len(found))

        except Exception as error:
            failures.append({
                "url": url,
                "error": str(error)
            })

            print("來源讀取失敗：", error)
    # 固定展覽官方網站，避免錯誤連結
    official_websites = {
        "台灣國際醫療暨健康照護展":
            "https://www.medicaltaiwan.com.tw/",
        "台灣醫療科技展":
            "https://expo.taiwan-healthcare.org/zh/"
    }

    for event in exhibitions.values():
        title = event.get("title", "")

        if title in official_websites:
            event["website"] = official_websites[title]
    if success == 0:
        raise RuntimeError(
            "沒有成功的資料來源，保留原有資料"
        )

    result = {
        "updatedAt": datetime.now(
            ZoneInfo("Asia/Taipei")
        ).strftime("%Y-%m-%d %H:%M:%S"),
        "exhibitions": sorted(
            exhibitions.values(),
            key=lambda e: e.get("startDate") or "9999"
        ),
        "updateReport": {
            "successfulSources": success,
            "failedSources": failures
        }
    }

    temp_file = DATA_FILE.with_suffix(".tmp")

    temp_file.write_text(
        json.dumps(
            result,
            ensure_ascii=False,
            indent=2
        ),
        encoding="utf-8"
    )

    temp_file.replace(DATA_FILE)

    print("展覽總數：", len(exhibitions))
    print("成功來源：", success)
    print("失敗來源：", len(failures))


if __name__ == "__main__":
    main()
