#!/usr/bin/env python3
import base64
import json
import os
import re
import shutil
import socket
import subprocess
import tempfile
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

PORT = int(os.environ.get("PORT", "8080"))
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
PUBLIC_DIR = os.path.join(BASE_DIR, "public")
TRANSCODE_ROOT = os.path.join(tempfile.gettempdir(), "tvwa_hls")
VAAPI_DEVICE = os.environ.get("VAAPI_DEVICE", "/dev/dri/renderD128")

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

# Transcoding presets tailored for legacy iPad 1 (A4, 256MB RAM, H.264 Baseline L3.0) & low-bandwidth devices
# Note: Heights are 16-pixel macroblock aligned (272, 360). vaapi_level is 30 (= Level 3.0, level_idc=30).
TRANSCODE_PROFILES = {
    "270p": {
        "width": 480,
        "height": 272,
        "fps": 24,
        "gop": 48,
        "vb": "320k",
        "maxrate": "380k",
        "bufsize": "640k",
        "ab": "48k",
        "vaapi_level": "30",
        "x264_level": "3.0",
        "label": "초경량 270p",
    },
    "360p": {
        "width": 640,
        "height": 360,
        "fps": 24,
        "gop": 48,
        "vb": "520k",
        "maxrate": "620k",
        "bufsize": "1000k",
        "ab": "64k",
        "vaapi_level": "30",
        "x264_level": "3.0",
        "label": "경량 360p",
    },
}

MAX_TRANSCODE_SESSIONS = int(os.environ.get("MAX_TRANSCODE_SESSIONS", "3"))
SESSION_IDLE_TIMEOUT = int(os.environ.get("SESSION_IDLE_TIMEOUT", "35"))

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
    major = get_ios_major_version(user_agent)
    return major is not None and major <= 5


def default_quality_for_ua(user_agent, low_codec=False):
    if low_codec or is_low_codec_device(user_agent):
        return "270p"
    major = get_ios_major_version(user_agent)
    # iPad mini 1 / iPad 2~4 (iOS 6~9, 512MB~1GB RAM) run smoothly and universally on 360p transcode
    # without hitting High Profile Level 4.0 / memory pressure on heavy HD channels
    if major is not None and major <= 9:
        return "360p"
    return "source"


def is_radio_channel(ch):
    return bool(ch and ch.get("category") == "라디오")


def has_ffmpeg():
    return shutil.which("ffmpeg") is not None


def has_vaapi():
    return os.path.exists(VAAPI_DEVICE) and has_ffmpeg()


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

        # If legacy fallback without transcoding, prefer preview (256Kbps Baseline) if available
        if legacy:
            for item in items:
                if item.get("media_type") == "preview" and item.get("service_url"):
                    chosen_url = item["service_url"]
                    break

        if not chosen_url:
            for item in items:
                if item.get("media_type") in ("tv", "radio") and item.get("service_url"):
                    chosen_url = item["service_url"]
                    break

        if not chosen_url and items and items[0].get("service_url"):
            chosen_url = items[0]["service_url"]

        if chosen_url:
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


def _url_is_reachable(url):
    try:
        req = urllib.request.Request(url, headers=upstream_headers_for(url))
        with urllib.request.urlopen(req, timeout=3) as r:
            return r.status == 200
    except Exception:
        return False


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

        if legacy and source.get("captionurl"):
            if _url_is_reachable(source["captionurl"]):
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


class TranscodeSession:
    def __init__(self, key, channel_id, quality, work_dir):
        self.key = key
        self.channel_id = channel_id
        self.quality = quality
        self.work_dir = work_dir
        self.playlist_path = os.path.join(work_dir, "index.m3u8")
        self.proc = None
        self.last_access = time.time()
        self.started_at = time.time()
        self.use_vaapi = has_vaapi()
        self.lock = threading.Lock()
        self.ready_event = threading.Event()
        self.start_ok = False
        self.stopped = False

    def touch(self):
        self.last_access = time.time()

    def is_running(self):
        return self.proc is not None and self.proc.poll() is None

    def build_ffmpeg_cmd(self, input_url):
        prof = TRANSCODE_PROFILES[self.quality]
        hdrs = upstream_headers_for(input_url)
        hdr_str = "".join(f"{k}: {v}\r\n" for k, v in hdrs.items())

        cmd = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-nostdin"]
        if self.use_vaapi:
            cmd += [
                "-hwaccel", "vaapi",
                "-hwaccel_device", VAAPI_DEVICE,
                "-hwaccel_output_format", "vaapi",
            ]

        cmd += [
            "-rw_timeout", "10000000",
            "-reconnect", "1",
            "-reconnect_streamed", "1",
            "-reconnect_delay_max", "3",
            "-headers", hdr_str,
            "-i", input_url,
        ]

        if self.use_vaapi:
            # Hybrid pipeline: Intel GPU (VAAPI) decodes HD & scales in hardware,
            # while libx264 (ultrafast) writes a 100% textbook H.264 Baseline Level 3.0
            # bitstream (avc1.42e01e, zero B-frames, strict SPS/VUI) so iPad 1 (iOS 5.1.1)
            # and all Safari/QuickTime/hls.js players decode without any hardware quirk!
            cmd += [
                "-vf", f"scale_vaapi=w={prof['width']}:h={prof['height']}:format=nv12,hwdownload,format=nv12",
            ]
        else:
            cmd += [
                "-vf", f"scale={prof['width']}:{prof['height']},format=yuv420p",
            ]

        cmd += [
            "-r", str(prof["fps"]),
            "-g", str(prof["gop"]),
            "-keyint_min", str(prof["gop"]),
            "-sc_threshold", "0",
            "-c:v", "libx264",
            "-preset", "ultrafast",
            "-tune", "zerolatency",
            "-profile:v", "baseline",
            "-level", prof["x264_level"],
            "-x264-params", "aud=1:bframes=0:ref=1:cabac=0",
            "-b:v", prof["vb"],
            "-maxrate", prof["maxrate"],
            "-bufsize", prof["bufsize"],
        ]

        seg_pattern = os.path.join(self.work_dir, "seg_%05d.ts")
        # IMPORTANT:
        # - Do NOT pass independent_segments (forces #EXT-X-VERSION:6, rejected by iOS 5 Safari)
        # - Wait for >= 3 segments in _playlist_ready() so Apple native HLS live buffer starts immediately
        cmd += [
            "-c:a", "aac",
            "-b:a", prof["ab"],
            "-ac", "2",
            "-ar", "44100",
            "-f", "hls",
            "-hls_time", "2",
            "-hls_list_size", "6",
            "-hls_delete_threshold", "3",
            "-hls_flags", "delete_segments+temp_file",
            "-hls_segment_filename", seg_pattern,
            self.playlist_path,
        ]
        return cmd

    def _playlist_ready(self):
        if not os.path.exists(self.playlist_path):
            return False
        try:
            with open(self.playlist_path, "r", encoding="utf-8", errors="ignore") as f:
                txt = f.read()
            # Apple HLS spec requires at least 3 segments in a live sliding-window m3u8 before playback begins!
            segs = [ln for ln in txt.splitlines() if ln.strip() and not ln.startswith("#")]
            return len(segs) >= 3
        except Exception:
            return False

    def start(self, input_url):
        with self.lock:
            if self.stopped:
                return False
            self._cleanup_files()
            os.makedirs(self.work_dir, exist_ok=True)
            cmd = self.build_ffmpeg_cmd(input_url)
            self.proc = subprocess.Popen(
                cmd,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.PIPE,
            )
            self.started_at = time.time()
            self.touch()

        # Wait up to 11s for initial 3 HLS segments (~1.8s with 4.5x VAAPI decode) to be ready
        deadline = time.time() + 11.0
        while time.time() < deadline:
            if self._playlist_ready():
                self.start_ok = True
                self.ready_event.set()
                return True
            if self.proc.poll() is not None:
                # If VAAPI hwdecode failed on a particular stream format, fall back to pure CPU once
                if self.use_vaapi and not self.stopped:
                    self.use_vaapi = False
                    return self.start(input_url)
                self.start_ok = False
                self.ready_event.set()
                return False
            time.sleep(0.15)
        self.start_ok = os.path.exists(self.playlist_path) and os.path.getsize(self.playlist_path) > 40
        self.ready_event.set()
        return self.start_ok

    def _cleanup_files(self):
        if os.path.exists(self.work_dir):
            shutil.rmtree(self.work_dir, ignore_errors=True)

    def stop(self):
        with self.lock:
            self.stopped = True
            proc = self.proc
            self.proc = None
        if proc is not None:
            try:
                proc.terminate()
                proc.wait(timeout=2)
            except Exception:
                try:
                    proc.kill()
                except Exception:
                    pass
        self._cleanup_files()


class TranscodeManager:
    def __init__(self):
        self.sessions = {}
        self.lock = threading.Lock()
        os.makedirs(TRANSCODE_ROOT, exist_ok=True)
        self._reaper_thread = threading.Thread(target=self._reap_loop, daemon=True)
        self._reaper_thread.start()

    def get_or_start(self, channel_id, quality, client_ip=""):
        if quality not in TRANSCODE_PROFILES:
            quality = "270p"
        key = f"{channel_id}_{quality}"

        with self.lock:
            existing = self.sessions.get(key)
            if existing and not existing.stopped:
                if existing.is_running() and existing.ready_event.is_set() and existing.start_ok:
                    existing.touch()
                    return existing
                if not existing.ready_event.is_set():
                    wait_sess = existing
                else:
                    wait_sess = None
            else:
                wait_sess = None

            if wait_sess is None:
                if existing:
                    self.sessions.pop(key, None)
                    threading.Thread(target=existing.stop, daemon=True).start()

                # Evict oldest session(s) if we are at capacity so instant channel switching stays light on NAS
                while len(self.sessions) >= MAX_TRANSCODE_SESSIONS:
                    oldest_key = min(self.sessions.keys(), key=lambda k: self.sessions[k].last_access)
                    old_sess = self.sessions.pop(oldest_key, None)
                    if old_sess:
                        threading.Thread(target=old_sess.stop, daemon=True).start()

                work_dir = os.path.join(TRANSCODE_ROOT, key)
                sess = TranscodeSession(key, channel_id, quality, work_dir)
                self.sessions[key] = sess

        if wait_sess is not None:
            wait_sess.ready_event.wait(timeout=12.0)
            if wait_sess.start_ok and wait_sess.is_running():
                wait_sess.touch()
                return wait_sess
            raise RuntimeError("실시간 경량 변환기 준비 대기 중 실패했습니다.")

        try:
            # Always fetch high-compatibility upstream stream (non-legacy) so SBS 720p etc. work cleanly
            upstream_url = resolve_stream(channel_id, legacy=False)
            if not upstream_url:
                raise StreamUnavailableError("스트림 주소를 찾을 수 없습니다.")
            ok = sess.start(upstream_url)
            if not ok:
                with self.lock:
                    if self.sessions.get(key) is sess:
                        self.sessions.pop(key, None)
                sess.stop()
                raise RuntimeError("실시간 경량 변환기 초기화에 실패했습니다.")
            return sess
        except Exception:
            with self.lock:
                if self.sessions.get(key) is sess:
                    self.sessions.pop(key, None)
            sess.stop()
            raise

    def get_session(self, key):
        with self.lock:
            sess = self.sessions.get(key)
            if sess:
                sess.touch()
            return sess

    def _reap_loop(self):
        while True:
            time.sleep(5)
            now = time.time()
            to_stop = []
            with self.lock:
                for key, sess in list(self.sessions.items()):
                    idle = now - sess.last_access
                    dead = not sess.is_running() and (now - sess.started_at > 10)
                    if idle > SESSION_IDLE_TIMEOUT or dead:
                        self.sessions.pop(key, None)
                        to_stop.append(sess)
            for sess in to_stop:
                try:
                    sess.stop()
                except Exception:
                    pass


TRANSCODER = TranscodeManager()


class ReliableThreadingHTTPServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True


class TVwaHandler(SimpleHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=PUBLIC_DIR, **kwargs)

    def log_message(self, fmt, *args):
        if args and isinstance(args[0], str):
            req_line = args[0]
            if "/api/hls/seg.ts" in req_line:
                return
        super().log_message(fmt, *args)

    def send_json(self, status_code, payload):
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        try:
            self.send_response(status_code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store, no-cache, must-revalidate")
            self.send_header("Access-Control-Allow-Origin", "*")
            self.end_headers()
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError, socket.timeout):
            pass

    def do_HEAD(self):
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path

        if path in ("/", "/index.html", "/tvdda", "/tvdda/", "/TVdda", "/TVdda/"):
            idx_path = os.path.join(PUBLIC_DIR, "index.html")
            body_len = os.path.getsize(idx_path)
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(body_len))
            self.send_header("Cache-Control", "no-store, no-cache, must-revalidate")
            self.end_headers()
            return

        if path.startswith("/api/live/"):
            return self.handle_live_entry(parsed, head_only=True)

        if path.startswith("/api/tc/"):
            return self.handle_transcode_file(path, head_only=True)

        if path == "/api/hls" or path.startswith("/api/hls/"):
            return self.handle_hls_proxy(parsed, head_only=True)

        return super().do_HEAD()

    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path

        if path in ("/", "/index.html", "/tvdda", "/tvdda/", "/TVdda", "/TVdda/"):
            idx_path = os.path.join(PUBLIC_DIR, "index.html")
            with open(idx_path, "rb") as f:
                body = f.read()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store, no-cache, must-revalidate")
            self.end_headers()
            self.wfile.write(body)
            return

        if path.startswith("/api/live/"):
            return self.handle_live_entry(parsed, head_only=False)

        if path == "/api/health":
            self.send_json(
                200,
                {
                    "status": "ok",
                    "ffmpeg": has_ffmpeg(),
                    "vaapi": has_vaapi(),
                    "activeTranscodes": len(TRANSCODER.sessions),
                },
            )
            return

        if path == "/api/channels":
            self.send_json(200, CHANNELS)
            return

        if path == "/api/stream":
            query = urllib.parse.parse_qs(parsed.query)
            ch_id = query.get("id", [""])[0]
            mode = query.get("mode", ["proxy"])[0]
            quality = query.get("quality", ["auto"])[0]
            ua = self.headers.get("User-Agent", "")
            legacy_ios = is_legacy_ios(ua)
            low_codec = (query.get("lowcodec", [""])[0] == "1") or is_low_codec_device(ua)

            ch = CHANNEL_MAP.get(ch_id)
            if not ch:
                self.send_json(404, {"status": "error", "message": "존재하지 않는 채널입니다."})
                return

            # Determine effective quality:
            # - "270p" or "360p": real-time VAAPI/FFmpeg lightweight transcode (for TV channels)
            # - "source": original broadcaster HLS via proxy/direct
            # - "auto": "270p" on iOS <= 5, "360p" on iOS 6~9 (iPad mini 1 / iPad 2~4), "source" on newer devices
            if quality in ("270p", "360p", "source"):
                eff_quality = quality
            else:
                eff_quality = default_quality_for_ua(ua, low_codec=low_codec)

            try:
                # Radio channels are already lightweight AAC (~64-128kbps), no video transcode needed
                if eff_quality in TRANSCODE_PROFILES and not is_radio_channel(ch) and has_ffmpeg():
                    sess = TRANSCODER.get_or_start(ch_id, eff_quality, self.client_address[0])
                    tc_url = f"/api/tc/{sess.key}/index.m3u8"
                    self.send_json(
                        200,
                        {
                            "status": "success",
                            "channelId": ch_id,
                            "url": tc_url,
                            "transcoded": True,
                            "quality": eff_quality,
                            "hwaccel": sess.use_vaapi,
                            "legacy": legacy_ios,
                            "lowCodec": low_codec,
                        },
                    )
                    return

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
                        "transcoded": False,
                        "quality": "source",
                        "legacy": legacy_ios,
                        "lowCodec": low_codec,
                    },
                )
            except StreamUnavailableError as e:
                self.send_json(200, {"status": "unavailable", "message": str(e)})
            except Exception as e:
                self.send_json(500, {"status": "error", "message": f"스트림 연결 실패: {e}"})
            return

        if path.startswith("/api/tc/"):
            self.handle_transcode_file(path)
            return

        if path == "/api/hls" or path.startswith("/api/hls/"):
            self.handle_hls_proxy(parsed)
            return

        super().do_GET()

    def handle_live_entry(self, parsed, head_only=False):
        """Direct synchronous M3U8 endpoint (/api/live/<channel_id>.m3u8?quality=...)
        Serves a clean #EXTM3U playlist directly (HTTP 200, no 302 redirect) so iOS 5~10 Safari / QuickTime
        never trips on redirect caching or Range: bytes=0-1 probe truncation."""
        m = re.match(r"^/api/live/([a-zA-Z0-9_-]+)\.m3u8$", parsed.path)
        if not m:
            self.send_error(404, "Invalid live channel path")
            return
        ch_id = m.group(1)
        ch = CHANNEL_MAP.get(ch_id)
        if not ch:
            self.send_error(404, "Channel not found")
            return

        query = urllib.parse.parse_qs(parsed.query)
        quality = query.get("quality", ["auto"])[0]
        ua = self.headers.get("User-Agent", "")
        low_codec = (query.get("lowcodec", [""])[0] == "1") or is_low_codec_device(ua)

        if quality in ("270p", "360p", "source"):
            eff_quality = quality
        else:
            eff_quality = default_quality_for_ua(ua, low_codec=low_codec)

        if head_only:
            self.send_response(200)
            self.send_header("Content-Type", "application/vnd.apple.mpegurl")
            self.send_header("Cache-Control", "no-store, no-cache, must-revalidate")
            self.send_header("Access-Control-Allow-Origin", "*")
            self.end_headers()
            return

        try:
            if eff_quality in TRANSCODE_PROFILES and not is_radio_channel(ch) and has_ffmpeg():
                sess = TRANSCODER.get_or_start(ch_id, eff_quality, self.client_address[0])
                with open(sess.playlist_path, "r", encoding="utf-8", errors="replace") as f:
                    raw_m3u8 = f.read()
                out_lines = []
                for raw_line in raw_m3u8.splitlines():
                    ln = raw_line.strip()
                    if not ln:
                        out_lines.append("")
                    elif ln.startswith("#"):
                        out_lines.append(ln)
                    else:
                        out_lines.append(f"/api/tc/{sess.key}/{ln}")
                body = ("\n".join(out_lines) + "\n").encode("utf-8")
            else:
                raw_url = resolve_stream(ch_id, legacy=low_codec)
                if not raw_url:
                    self.send_error(404, "Stream unavailable")
                    return
                up_req = urllib.request.Request(raw_url, headers=upstream_headers_for(raw_url))
                with urllib.request.urlopen(up_req, timeout=8) as up:
                    raw_bytes = up.read()
                    final_url = up.geturl() or raw_url
                text = raw_bytes.decode("utf-8", errors="replace")
                if not text.lstrip().startswith("#EXTM3U"):
                    self.send_error(502, "Invalid upstream M3U8")
                    return
                body = rewrite_m3u8(text, final_url).encode("utf-8")

            self.send_response(200)
            self.send_header("Content-Type", "application/vnd.apple.mpegurl")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store, no-cache, must-revalidate")
            self.send_header("Access-Control-Allow-Origin", "*")
            self.end_headers()
            self.wfile.write(body)
            self.wfile.flush()
        except (BrokenPipeError, ConnectionResetError, socket.timeout):
            pass
        except Exception as e:
            try:
                self.send_error(502, f"Live stream error: {e}")
            except Exception:
                pass

    def handle_transcode_file(self, path, head_only=False):
        # Format: /api/tc/<session_key>/<filename>
        parts = path.strip("/").split("/")
        if len(parts) != 4:
            self.send_error(404, "Invalid transcode path")
            return
        _, _, key, filename = parts
        if not re.match(r"^[a-zA-Z0-9_.-]+$", key) or not re.match(r"^[a-zA-Z0-9_.-]+$", filename):
            self.send_error(400, "Invalid path characters")
            return

        sess = TRANSCODER.get_session(key)
        if not sess:
            # Auto-recover if playlist requested right after idle timeout
            if filename == "index.m3u8" and "_" in key:
                ch_id, qual = key.rsplit("_", 1)
                if ch_id in CHANNEL_MAP and qual in TRANSCODE_PROFILES:
                    try:
                        sess = TRANSCODER.get_or_start(ch_id, qual, self.client_address[0])
                    except Exception:
                        sess = None
            if not sess:
                self.send_error(404, "Transcode session expired")
                return

        file_path = os.path.join(sess.work_dir, filename)
        if not os.path.isfile(file_path):
            self.send_error(404, "Segment not found")
            return

        try:
            total = os.path.getsize(file_path)
            if filename.endswith(".m3u8"):
                ctype = "application/vnd.apple.mpegurl"
                cache = "no-store, no-cache, must-revalidate"
            else:
                ctype = "video/MP2T"
                cache = "public, max-age=20"

            client_range = self.headers.get("Range", "")
            start = 0
            end = max(0, total - 1)
            status = 200
            if client_range and client_range.startswith("bytes=") and not filename.endswith(".m3u8") and total > 0:
                m_rng = re.match(r"bytes=(\d*)-(\d*)", client_range)
                if m_rng:
                    s_str, e_str = m_rng.groups()
                    if s_str:
                        start = min(int(s_str), total - 1)
                    if e_str:
                        end = min(int(e_str), total - 1)
                    if start <= end:
                        status = 206

            length = (end - start + 1) if total > 0 else 0
            self.send_response(status)
            self.send_header("Content-Type", ctype)
            self.send_header("Accept-Ranges", "bytes")
            if status == 206:
                self.send_header("Content-Range", f"bytes {start}-{end}/{total}")
            self.send_header("Content-Length", str(length))
            self.send_header("Cache-Control", cache)
            self.send_header("Access-Control-Allow-Origin", "*")
            self.end_headers()

            if head_only or length <= 0:
                return

            with open(file_path, "rb") as f:
                if start > 0:
                    f.seek(start)
                self.wfile.write(f.read(length))
            self.wfile.flush()
        except (BrokenPipeError, ConnectionResetError, socket.timeout):
            pass
        except Exception as e:
            try:
                self.send_error(500, f"Read error: {e}")
            except Exception:
                pass

    def handle_hls_proxy(self, parsed, head_only=False):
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
        url_path = urllib.parse.urlparse(target_url).path.lower()
        likely_m3u8 = url_path.endswith(".m3u8") or parsed.path.endswith(".m3u8")
        client_range = self.headers.get("Range")
        # CRITICAL: Never forward Range (e.g. QuickTime Range: bytes=0-1 probe) on .m3u8 playlists!
        # Upstream CDNs return a 2-byte '#E' partial body, which breaks rewrite_m3u8() and causes iOS '재생 불가'.
        if client_range and not head_only and not likely_m3u8:
            headers["Range"] = client_range
        req = urllib.request.Request(target_url, headers=headers)

        try:
            if head_only:
                url_path = urllib.parse.urlparse(target_url).path.lower()
                if url_path.endswith(".m3u8") or parsed.path.endswith(".m3u8"):
                    out_ctype = "application/vnd.apple.mpegurl"
                elif parsed.path.endswith("key.bin"):
                    out_ctype = "application/octet-stream"
                elif url_path.endswith(".ts") or parsed.path.endswith(".ts"):
                    out_ctype = "video/MP2T"
                elif url_path.endswith(".aac") or parsed.path.endswith(".aac"):
                    out_ctype = "audio/aac"
                else:
                    out_ctype = "application/octet-stream"
                self.send_response(200)
                self.send_header("Content-Type", out_ctype)
                self.send_header("Accept-Ranges", "bytes")
                self.send_header("Access-Control-Allow-Origin", "*")
                self.end_headers()
                return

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

                if parsed.path.endswith("key.bin"):
                    out_ctype = "application/octet-stream"
                elif url_path.endswith(".ts") or parsed.path.endswith(".ts"):
                    out_ctype = "video/MP2T"
                elif url_path.endswith(".aac") or parsed.path.endswith(".aac"):
                    out_ctype = "audio/aac"
                else:
                    out_ctype = ctype or "application/octet-stream"

                status = getattr(up, "status", 200)
                clen = up.headers.get("Content-Length")
                crange = up.headers.get("Content-Range")
                buffered_body = None
                if not clen:
                    buffered_body = up.read()
                    clen = str(len(buffered_body))

                self.send_response(status)
                self.send_header("Content-Type", out_ctype)
                self.send_header("Accept-Ranges", "bytes")
                self.send_header("Content-Length", clen)
                if crange:
                    self.send_header("Content-Range", crange)
                self.send_header("Cache-Control", "public, max-age=30")
                self.send_header("Access-Control-Allow-Origin", "*")
                self.end_headers()

                if buffered_body is not None:
                    self.wfile.write(buffered_body)
                else:
                    while True:
                        chunk = up.read(65536)
                        if not chunk:
                            break
                        self.wfile.write(chunk)
                self.wfile.flush()

        except (BrokenPipeError, ConnectionResetError, socket.timeout):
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
    print("  TVdda Web App Server (Legacy iOS + VAAPI Transcoder)")
    print(f"  Listening on http://0.0.0.0:{PORT}")
    print(f"  FFmpeg: {has_ffmpeg()} | VAAPI ({VAAPI_DEVICE}): {has_vaapi()}")
    print("=====================================================")
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down server.")
