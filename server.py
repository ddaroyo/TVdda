#!/usr/bin/env python3
import base64
import json
import os
import re
import socket
import urllib.error
import urllib.parse
import urllib.request
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

PORT = 8080
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
PUBLIC_DIR = os.path.join(BASE_DIR, "public")

DEFAULT_UA = (
    "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) "
    "AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Mobile/15E148 Safari/604.1"
)
DESKTOP_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
)

ALLOWED_HOST_SUFFIXES = (
    ".kbs.co.kr",
    ".sbs.co.kr",
    ".imbc.com",
    ".ebs.co.kr",
)

CHANNELS = [
    # 지상파
    {"id": "kbs1", "name": "KBS 1TV", "category": "지상파", "provider": "kbs", "code": "11"},
    {"id": "kbs2", "name": "KBS 2TV", "category": "지상파", "provider": "kbs", "code": "12"},
    {"id": "mbc", "name": "MBC TV", "category": "지상파", "provider": "mbc", "code": "main"},
    {"id": "sbs", "name": "SBS TV", "category": "지상파", "provider": "sbs", "code": "S01"},
    {"id": "ebs1", "name": "EBS 1TV", "category": "지상파", "provider": "ebs", "code": "groundwavefamilypc"},
    {"id": "ebs2", "name": "EBS 2TV", "category": "지상파", "provider": "ebs", "code": "ebs2familypc"},

    # 보도 / 시사
    {"id": "kbs_news", "name": "KBS 뉴스24", "category": "보도/시사", "provider": "kbs", "code": "81"},
    {"id": "sbs_biz", "name": "SBS Biz", "category": "보도/시사", "provider": "sbs", "code": "S06"},

    # 드라마 / 예능 / 교양
    {"id": "kbs_drama", "name": "KBS 드라마", "category": "드라마/예능", "provider": "kbs", "code": "N91"},
    {"id": "kbs_joy", "name": "KBS Joy", "category": "드라마/예능", "provider": "kbs", "code": "N92"},
    {"id": "kbs_story", "name": "KBS Story", "category": "드라마/예능", "provider": "kbs", "code": "N94"},
    {"id": "kbs_life", "name": "KBS Life", "category": "드라마/예능", "provider": "kbs", "code": "N93"},
    {"id": "kbs_kids", "name": "KBS Kids", "category": "드라마/예능", "provider": "kbs", "code": "N96"},
    {"id": "kbs_world", "name": "KBS World", "category": "드라마/예능", "provider": "kbs", "code": "14"},
    {"id": "mbc_drama", "name": "MBC 드라마넷", "category": "드라마/예능", "provider": "mbc", "code": "1"},
    {"id": "mbc_every1", "name": "MBC 에브리원", "category": "드라마/예능", "provider": "mbc", "code": "2"},
    {"id": "mbc_m", "name": "MBC M", "category": "드라마/예능", "provider": "mbc", "code": "3"},
    {"id": "mbc_on", "name": "MBC ON", "category": "드라마/예능", "provider": "mbc", "code": "6"},
    {"id": "sbs_plus", "name": "SBS Plus", "category": "드라마/예능", "provider": "sbs", "code": "S03"},
    {"id": "sbs_fune", "name": "SBS funE", "category": "드라마/예능", "provider": "sbs", "code": "S04"},
    {"id": "sbs_life", "name": "SBS Life", "category": "드라마/예능", "provider": "sbs", "code": "S11"},
    {"id": "ebs_kids", "name": "EBS Kids", "category": "드라마/예능", "provider": "ebs", "code": "ebsufamilypc"},

    # 스포츠
    {"id": "sbs_sports", "name": "SBS Sports", "category": "스포츠", "provider": "sbs", "code": "S02"},
    {"id": "sbs_golf", "name": "SBS Golf", "category": "스포츠", "provider": "sbs", "code": "S05"},
    {"id": "sbs_golf2", "name": "SBS Golf 2", "category": "스포츠", "provider": "sbs", "code": "S12"},

    # 라디오
    {"id": "kbs_1radio", "name": "KBS 제1라디오", "category": "라디오", "provider": "kbs", "code": "21"},
    {"id": "kbs_2radio", "name": "KBS 제2라디오(해피FM)", "category": "라디오", "provider": "kbs", "code": "22"},
    {"id": "kbs_coolfm", "name": "KBS Cool FM", "category": "라디오", "provider": "kbs", "code": "24"},
    {"id": "mbc_sfm", "name": "MBC 표준FM", "category": "라디오", "provider": "mbc_radio", "code": "sfm"},
    {"id": "mbc_mfm", "name": "MBC FM4U", "category": "라디오", "provider": "mbc_radio", "code": "mfm"},
    {"id": "mbc_chm", "name": "MBC 올댓뮤직", "category": "라디오", "provider": "mbc_radio", "code": "chm"},
    {"id": "sbs_powerfm", "name": "SBS 파워FM", "category": "라디오", "provider": "sbs", "code": "S07"},
    {"id": "sbs_lovefm", "name": "SBS 러브FM", "category": "라디오", "provider": "sbs", "code": "S08"},
    {"id": "sbs_dmb", "name": "SBS 고릴라디오M", "category": "라디오", "provider": "sbs", "code": "S19"},
    {"id": "ebs_fm", "name": "EBS FM 라디오", "category": "라디오", "provider": "ebs", "code": "fmradiofamilypc"},
]

CHANNEL_MAP = {c["id"]: c for c in CHANNELS}


class StreamUnavailableError(Exception):
    pass


def get_ios_major_version(user_agent):
    if not user_agent:
        return None
    # Match iOS version on iPad/iPhone/iPod (e.g., "CPU OS 5_1_1 like Mac OS X", "CPU OS 9_3_5 like Mac OS X")
    m = re.search(r"(?:CPU(?: iPhone)? OS|iPhone OS)\s+(\d+)_", user_agent)
    if m:
        try:
            return int(m.group(1))
        except ValueError:
            pass
    return None


def is_legacy_ios(user_agent):
    major = get_ios_major_version(user_agent)
    return major is not None and major <= 10


def is_low_codec_device(user_agent):
    # iPad 1st Gen / iPhone 4 / iPod touch 4th Gen (A4 chip, max iOS 5.1.1~6)
    # Only supports up to H.264 Level 3.1 smoothly; iPad mini 1 / iPad 2+ (A5+, iOS 8~9) supports High Profile HD!
    major = get_ios_major_version(user_agent)
    return major is not None and major <= 5


def is_allowed_proxy_url(url):
    try:
        parsed = urllib.parse.urlparse(url)
        if parsed.scheme not in ("http", "https"):
            return False
        host = (parsed.hostname or "").lower()
        return any(host == s[1:] or host.endswith(s) for s in ALLOWED_HOST_SUFFIXES)
    except Exception:
        return False


def encode_proxy_url(target_url, ext_hint=""):
    b64 = base64.urlsafe_b64encode(target_url.encode("utf-8")).decode("ascii")
    if ext_hint:
        return f"/api/hls/{ext_hint}?u={b64}"
    return f"/api/hls?u={b64}"


def upstream_headers_for(target_url):
    host = (urllib.parse.urlparse(target_url).hostname or "").lower()
    headers = {"User-Agent": DEFAULT_UA}
    if host.endswith(".imbc.com"):
        headers["User-Agent"] = DESKTOP_UA
        if "mini" in host:
            headers["Referer"] = "https://mini.imbc.com/"
        else:
            headers["Referer"] = "https://onair.imbc.com/"
    elif host.endswith(".kbs.co.kr"):
        headers["Referer"] = "https://onair.kbs.co.kr/"
    elif host.endswith(".sbs.co.kr"):
        headers["Referer"] = "https://www.sbs.co.kr/"
    elif host.endswith(".ebs.co.kr"):
        headers["Referer"] = "https://www.ebs.co.kr/"
    return headers


def rewrite_m3u8(content, base_url):
    out_lines = []
    uri_attr_re = re.compile(r'URI="([^"]+)"')

    for raw_line in content.splitlines():
        line = raw_line.strip()
        if not line:
            out_lines.append("")
            continue

        if line.startswith("#"):
            if 'URI="' in line:
                def _repl(match):
                    abs_uri = urllib.parse.urljoin(base_url, match.group(1))
                    return f'URI="{encode_proxy_url(abs_uri, "key.bin")}"'
                line = uri_attr_re.sub(_repl, line)
            out_lines.append(line)
        else:
            abs_url = urllib.parse.urljoin(base_url, line)
            path_lower = urllib.parse.urlparse(abs_url).path.lower()
            if path_lower.endswith(".m3u8"):
                ext = "playlist.m3u8"
            elif path_lower.endswith(".aac"):
                ext = "audio.aac"
            else:
                ext = "seg.ts"
            out_lines.append(encode_proxy_url(abs_url, ext))

    return "\n".join(out_lines) + "\n"


def get_kbs_stream(code, legacy=False):
    api_url = f"https://cfpwwwapi.kbs.co.kr/api/v1/landing/live/channel_code/{code}"
    req = urllib.request.Request(api_url, headers={"User-Agent": DEFAULT_UA, "Referer": "https://onair.kbs.co.kr/"})
    with urllib.request.urlopen(req, timeout=6) as res:
        data = json.loads(res.read().decode("utf-8"))
        items = data.get("channel_item") or []
        chosen_url = None
        for item in items:
            if item.get("media_type") in ("tv", "radio") and item.get("service_url"):
                chosen_url = item["service_url"]
                break
        if not chosen_url and items and items[0].get("service_url"):
            chosen_url = items[0]["service_url"]

        if chosen_url:
            # Verify KBS N cable channels where AES-128 key server returns 403 during copyright blackout
            if str(code).startswith("N"):
                try:
                    m_req = urllib.request.Request(chosen_url, headers=upstream_headers_for(chosen_url))
                    m_txt = urllib.request.urlopen(m_req, timeout=4).read().decode("utf-8", errors="ignore")
                    k_match = re.search(r'URI="([^"]+)"', m_txt)
                    if k_match:
                        k_url = urllib.parse.urljoin(chosen_url, k_match.group(1))
                        k_req = urllib.request.Request(k_url, headers=upstream_headers_for(k_url))
                        urllib.request.urlopen(k_req, timeout=3).read()
                except urllib.error.HTTPError as e:
                    if e.code == 403:
                        raise StreamUnavailableError(
                            "현재 방송 중인 프로그램은 방송사(KBS N) 온라인 저작권 제한으로 온에어가 제공되지 않습니다."
                        )
            return chosen_url

    raise StreamUnavailableError("KBS 온에어 스트림 주소를 찾을 수 없습니다.")


def get_sbs_stream(code, legacy=False):
    api_url = (
        f"http://apis.sbs.co.kr/play-api/1.0/onair/channel/{code}"
        f"?v_type=2&platform=pcweb&protocol=hls&ssl=Y&jwt-token=&rnd=155"
    )
    req = urllib.request.Request(api_url, headers={"User-Agent": DEFAULT_UA, "Referer": "https://www.sbs.co.kr/"})
    with urllib.request.urlopen(req, timeout=6) as res:
        data = json.loads(res.read().decode("utf-8"))
        onair = data.get("onair") or {}
        info = onair.get("info") or {}
        source = onair.get("source") or {}

        # On legacy iPad 1 (A4 chip, max H.264 Level 3.1), prefer captionurl if available
        # because SBS main 720p stream uses High Profile Level 4.0 (avc1.100.40), whereas
        # captionurl uses Main Profile Level 3.1 (avc1.77.31, ~850Kbps) which decodes smoothly!
        if legacy and source.get("captionurl"):
            return source["captionurl"]

        url = (source.get("mediasource") or {}).get("mediaurl")
        if url:
            return url

        reason = info.get("onair_text") or "현재 방송 중이 아니거나 저작권 제한 프로그램입니다."
        raise StreamUnavailableError(f"SBS 안내: {reason}")


def get_mbc_stream(code):
    if code == "main":
        api_url = "https://mediaapi.imbc.com/Player/OnAirURLUtil?type=m"
    else:
        api_url = f"https://mediaapi.imbc.com/Player/OnAirPlusURLUtil?ch={code}&type=m"
    req = urllib.request.Request(
        api_url,
        headers={
            "Referer": "https://onair.imbc.com/",
            "User-Agent": DESKTOP_UA,
        },
    )
    with urllib.request.urlopen(req, timeout=6) as res:
        data = json.loads(res.read().decode("utf-8"))
        media_info = data.get("MediaInfo")
        if isinstance(media_info, dict) and media_info.get("MediaURL"):
            return media_info["MediaURL"]
        msg = data.get("Msg") or "현재 온에어 제공 시간이 아닙니다."
        if msg == "No OnAir":
            raise StreamUnavailableError("현재 이 채널은 저작권 또는 편성 사정으로 온에어가 제공되지 않습니다.")
        raise StreamUnavailableError(f"MBC 안내: {msg}")


def get_mbc_radio_stream(code):
    api_url = f"https://sminiplay.imbc.com/aacplay.ashx?agent=webapp&channel={code}"
    req = urllib.request.Request(
        api_url,
        headers={
            "Referer": "https://mini.imbc.com/",
            "User-Agent": DEFAULT_UA,
        },
    )
    with urllib.request.urlopen(req, timeout=6) as res:
        url = res.read().decode("utf-8", errors="ignore").strip()
        if url.startswith("http"):
            return url
    raise StreamUnavailableError("MBC 라디오 스트림을 가져오지 못했습니다.")


def get_ebs_stream(code):
    return f"https://ebsonair.ebs.co.kr/{code}/familypc1m/playlist.m3u8"


def resolve_stream(channel_id, legacy=False):
    ch = CHANNEL_MAP.get(channel_id)
    if not ch:
        return None
    provider = ch["provider"]
    code = ch["code"]
    if provider == "kbs":
        return get_kbs_stream(code, legacy=legacy)
    elif provider == "sbs":
        return get_sbs_stream(code, legacy=legacy)
    elif provider == "mbc":
        return get_mbc_stream(code)
    elif provider == "mbc_radio":
        return get_mbc_radio_stream(code)
    elif provider == "ebs":
        return get_ebs_stream(code)
    return None


class ReliableThreadingHTTPServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True


class TVwaHandler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=PUBLIC_DIR, **kwargs)

    def log_message(self, fmt, *args):
        # Suppress noisy per-segment .ts logs while keeping API/page errors visible
        if args and isinstance(args[0], str) and "/api/hls/seg.ts" in args[0]:
            return
        super().log_message(fmt, *args)

    def send_json(self, status_code, payload):
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status_code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store, no-cache, must-revalidate")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path

        if path == "/api/channels":
            self.send_json(200, CHANNELS)
            return

        if path == "/api/stream":
            query = urllib.parse.parse_qs(parsed.query)
            ch_id = query.get("id", [""])[0]
            mode = query.get("mode", ["proxy"])[0]
            ua = self.headers.get("User-Agent", "")
            legacy_ios = is_legacy_ios(ua)
            low_codec = (query.get("lowcodec", [""])[0] == "1") or is_low_codec_device(ua)

            try:
                raw_url = resolve_stream(ch_id, legacy=low_codec)
                if not raw_url:
                    self.send_json(404, {"status": "error", "message": "존재하지 않는 채널입니다."})
                    return

                final_url = raw_url if mode == "direct" else encode_proxy_url(raw_url, "playlist.m3u8")
                self.send_json(
                    200,
                    {
                        "status": "success",
                        "channelId": ch_id,
                        "url": final_url,
                        "rawUrl": raw_url,
                        "legacy": legacy_ios,
                        "lowCodec": low_codec,
                    },
                )
            except StreamUnavailableError as e:
                self.send_json(200, {"status": "unavailable", "message": str(e)})
            except Exception as e:
                self.send_json(500, {"status": "error", "message": f"스트림 연결 실패: {e}"})
            return

        if path == "/api/hls" or path.startswith("/api/hls/"):
            self.handle_hls_proxy(parsed)
            return

        super().do_GET()

    def handle_hls_proxy(self, parsed):
        query = urllib.parse.parse_qs(parsed.query)
        b64 = query.get("u", [""])[0]
        if not b64:
            self.send_error(400, "Missing target parameter")
            return

        try:
            padding = "=" * (-len(b64) % 4)
            target_url = base64.urlsafe_b64decode((b64 + padding).encode("ascii")).decode("utf-8")
        except Exception:
            self.send_error(400, "Invalid target encoding")
            return

        if not is_allowed_proxy_url(target_url):
            self.send_error(403, "Forbidden upstream host")
            return

        headers = upstream_headers_for(target_url)
        req = urllib.request.Request(target_url, headers=headers)

        try:
            with urllib.request.urlopen(req, timeout=10) as up:
                ctype = (up.headers.get("Content-Type") or "").lower()
                url_path = urllib.parse.urlparse(target_url).path.lower()
                is_m3u8 = (
                    url_path.endswith(".m3u8")
                    or "mpegurl" in ctype
                    or parsed.path.endswith(".m3u8")
                )

                if is_m3u8:
                    raw_bytes = up.read()
                    text = raw_bytes.decode("utf-8", errors="replace")
                    final_url = up.geturl() or target_url
                    if text.lstrip().startswith("#EXTM3U"):
                        rewritten = rewrite_m3u8(text, final_url).encode("utf-8")
                        self.send_response(200)
                        self.send_header("Content-Type", "application/vnd.apple.mpegurl")
                        self.send_header("Content-Length", str(len(rewritten)))
                        self.send_header("Cache-Control", "no-store, no-cache, must-revalidate")
                        self.send_header("Access-Control-Allow-Origin", "*")
                        self.end_headers()
                        self.wfile.write(rewritten)
                        return
                    else:
                        self.send_response(200)
                        self.send_header("Content-Type", ctype or "application/octet-stream")
                        self.send_header("Content-Length", str(len(raw_bytes)))
                        self.send_header("Access-Control-Allow-Origin", "*")
                        self.end_headers()
                        self.wfile.write(raw_bytes)
                        return

                # Binary segment (.ts, .aac) or AES-128 key
                if parsed.path.endswith("key.bin"):
                    out_ctype = "application/octet-stream"
                elif url_path.endswith(".ts") or parsed.path.endswith(".ts"):
                    out_ctype = "video/MP2T"
                elif url_path.endswith(".aac") or parsed.path.endswith(".aac"):
                    out_ctype = "audio/aac"
                else:
                    out_ctype = ctype or "application/octet-stream"

                self.send_response(200)
                self.send_header("Content-Type", out_ctype)
                clen = up.headers.get("Content-Length")
                if clen:
                    self.send_header("Content-Length", clen)
                self.send_header("Cache-Control", "public, max-age=30")
                self.send_header("Access-Control-Allow-Origin", "*")
                self.end_headers()

                while True:
                    chunk = up.read(65536)
                    if not chunk:
                        break
                    self.wfile.write(chunk)

        except (BrokenPipeError, ConnectionResetError, socket.timeout):
            # Client switched channel or closed connection mid-segment
            pass
        except urllib.error.HTTPError as e:
            try:
                self.send_error(e.code, f"Upstream HTTP {e.code}")
            except Exception:
                pass
        except Exception as e:
            try:
                self.send_error(502, f"Upstream error: {e}")
            except Exception:
                pass


if __name__ == "__main__":
    os.chdir(BASE_DIR)
    server_address = ("0.0.0.0", PORT)
    httpd = ReliableThreadingHTTPServer(server_address, TVwaHandler)
    print("=====================================================")
    print("  TVdda Web App Server (with Legacy iOS HLS Proxy)   ")
    print(f"  Listening on http://0.0.0.0:{PORT}")
    print("=====================================================")
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down server.")
