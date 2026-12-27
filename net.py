import os
import time
import json
import hashlib
import tempfile
import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry
from PyQt6.QtCore import QUrl, QObject, QRunnable, QThreadPool, pyqtSignal
from PyQt6.QtNetwork import QNetworkAccessManager, QNetworkRequest, QNetworkDiskCache

from config import IMAGE_CACHE_DIR, API_CACHE_DIR, ZZZ_GAME_ID, translate_search_query
from logger import get_logger

_ACTIVE_WORKERS = set()

API_CACHE_TTL = 900  # 15 min
_SESSION = None
_IMG_MGR = None
_MEM_CACHE = {}


def get_http_session():
    global _SESSION
    if _SESSION is None:
        s = requests.Session()
        retry = Retry(
            total=3,
            connect=3,
            read=2,
            backoff_factor=0.6,
            status_forcelist=(429, 500, 502, 503, 504),
            allowed_methods=("GET", "HEAD"),
            raise_on_status=False,
        )
        adapter = HTTPAdapter(pool_connections=16, pool_maxsize=16, max_retries=retry)
        s.mount("https://", adapter)
        s.mount("http://", adapter)
        s.headers.update({"User-Agent": "ZenModHub/1.0"})
        _SESSION = s
    return _SESSION


def get_image_manager():
    global _IMG_MGR
    if _IMG_MGR is None:
        os.makedirs(IMAGE_CACHE_DIR, exist_ok=True)
        mgr = QNetworkAccessManager()
        cache = QNetworkDiskCache(mgr)
        cache.setCacheDirectory(IMAGE_CACHE_DIR)
        cache.setMaximumCacheSize(350 * 1024 * 1024)  # 350 MB
        mgr.setCache(cache)
        _IMG_MGR = mgr
    return _IMG_MGR


def make_cached_request(url):
    req = QNetworkRequest(QUrl(url))
    req.setAttribute(
        QNetworkRequest.Attribute.CacheLoadControlAttribute,
        QNetworkRequest.CacheLoadControl.PreferCache,
    )
    req.setRawHeader(b"User-Agent", b"ZenModHub/1.0")
    return req


def api_cache_get(key):
    now = time.time()
    hit = _MEM_CACHE.get(key)
    if hit and (now - hit[0]) < API_CACHE_TTL:
        return hit[1]
    try:
        os.makedirs(API_CACHE_DIR, exist_ok=True)
        fp = os.path.join(API_CACHE_DIR, hashlib.md5(key.encode("utf-8")).hexdigest() + ".json")
        if os.path.isfile(fp) and (now - os.path.getmtime(fp)) < API_CACHE_TTL:
            with open(fp, "r", encoding="utf-8") as f:
                data = json.load(f)
            _MEM_CACHE[key] = (now, data)
            return data
    except Exception:
        pass
    return None


def api_cache_set(key, data):
    now = time.time()
    _MEM_CACHE[key] = (now, data)
    try:
        os.makedirs(API_CACHE_DIR, exist_ok=True)
        fp = os.path.join(API_CACHE_DIR, hashlib.md5(key.encode("utf-8")).hexdigest() + ".json")
        with open(fp, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False)
    except Exception:
        pass


def clear_all_caches():
    _MEM_CACHE.clear()
    for d in (API_CACHE_DIR, IMAGE_CACHE_DIR):
        if os.path.isdir(d):
            for r, ds, fs in os.walk(d):
                for fn in fs:
                    try:
                        os.remove(os.path.join(r, fn))
                    except OSError:
                        pass


def extract_gb_previews(mod_data):
    """Returns (card_thumb_530_url, list_of_hd_original_urls)."""
    previews = mod_data.get("_aPreviewMedia", [])
    if not isinstance(previews, list):
        return None, []
    card_url = None
    hd_urls = []
    for item in previews:
        if not isinstance(item, dict):
            continue
        if item.get("_sType") and item.get("_sType") != "image":
            continue
        base = item.get("_sBaseUrl")
        if not base:
            continue
        orig = item.get("_sFile") or item.get("_sFile530") or item.get("_sFile220")
        if orig:
            hd_urls.append(f"{base}/{orig}")
        if card_url is None:
            thumb = item.get("_sFile530") or item.get("_sFile") or item.get("_sFile220")
            if thumb:
                card_url = f"{base}/{thumb}"
    return card_url, hd_urls


def fetch_gb_mods(category_id=None, page=1, per_page=20, sort_order="_tsDateUpdated,DESC", search_text="", show_nsfw=False, force_refresh=False):
    """Fast cached GameBanana apiv6 mod fetcher (supports all-ZZZ, specific category, and ZH/EN search)."""
    eff_search = translate_search_query(search_text)
    cache_key = f"gb|cat={category_id}|p={page}|pp={per_page}|sort={sort_order}|q={eff_search}|nsfw={int(show_nsfw)}"
    if not force_refresh:
        cached = api_cache_get(cache_key)
        if cached is not None:
            return cached

    session = get_http_session()
    props = (
        "_idRow,_sName,_sProfileUrl,_aSubmitter,_tsDateUpdated,_tsDateAdded,"
        "_aPreviewMedia,_nViewCount,_nLikeCount,_nDownloadCount,_aFiles,_bIsNsfw,_aCategory"
    )

    if eff_search:
        pool_key = f"gb_search|cat={category_id}|q={eff_search}|nsfw={int(show_nsfw)}"
        all_matched = None if force_refresh else api_cache_get(pool_key)
        if all_matched is None:
            all_matched = []
            url = "https://gamebanana.com/apiv6/Mod/ByName"
            base_params = [
                ("_csvProperties", props),
                ("_nPerpage", "50"),
                ("_sName", f"*{eff_search}*"),
                ("_idGameRow", str(ZZZ_GAME_ID)),
            ]
            for api_page in range(1, 6):
                params = base_params + [("_nPage", str(api_page))]
                if not show_nsfw:
                    params.append(("_aArgs[]", "_sbIsNsfw = false"))
                resp = session.get(url, params=params, timeout=15)
                resp.raise_for_status()
                batch = resp.json() or []
                if not batch:
                    break
                for m in batch:
                    if not show_nsfw and m.get("_bIsNsfw", False):
                        continue
                    if category_id and m.get("_aCategory", {}).get("_idRow") != int(category_id):
                        continue
                    all_matched.append(m)
                if len(batch) < 50:
                    break
            api_cache_set(pool_key, all_matched)
        st = (page - 1) * per_page
        ed = st + per_page
        res = {"mods": all_matched[st:ed], "has_next": ed < len(all_matched), "effective_query": eff_search}
        api_cache_set(cache_key, res)
        return res

    # Browse mode: either whole ZZZ game or specific character/category
    # Fetch larger batch when filtering NSFW client-side so every page stays full (20 cards)
    req_per_page = per_page if show_nsfw else max(40, per_page * 2)
    mods = []
    has_next = False
    max_rounds = 1 if show_nsfw else 3
    api_page = page
    for _ in range(max_rounds):
        if category_id:
            url = "https://gamebanana.com/apiv6/Mod/ByCategory"
            params = [
                ("_csvProperties", props),
                ("_nPerpage", str(req_per_page)),
                ("_sOrderBy", sort_order),
                ("_aCategoryRowIds[]", str(category_id)),
                ("_nPage", str(api_page)),
            ]
        else:
            url = "https://gamebanana.com/apiv6/Mod/ByGame"
            params = [
                ("_csvProperties", props),
                ("_nPerpage", str(req_per_page)),
                ("_sOrderBy", sort_order),
                ("_aGameRowIds[]", str(ZZZ_GAME_ID)),
                ("_nPage", str(api_page)),
            ]
        if not show_nsfw:
            params.append(("_aArgs[]", "_sbIsNsfw = false"))

        resp = session.get(url, params=params, timeout=15)
        resp.raise_for_status()
        raw = resp.json() or []
        if not raw:
            has_next = False
            break
        for m in raw:
            if show_nsfw or not m.get("_bIsNsfw", False):
                mods.append(m)
                if len(mods) >= per_page:
                    break
        has_next = len(raw) >= req_per_page
        if len(mods) >= per_page or not has_next:
            break
        api_page += 1

    res = {"mods": mods[:per_page], "has_next": has_next, "effective_query": ""}
    api_cache_set(cache_key, res)
    return res


def fetch_cached_image_bytes(url, timeout=15):
    """Fetch image via pooled requests.Session (inherits Windows proxy!) with persistent disk cache."""
    os.makedirs(IMAGE_CACHE_DIR, exist_ok=True)
    h = hashlib.md5(url.encode("utf-8")).hexdigest()
    ext = os.path.splitext(url.split("?")[0])[1].lower()
    if ext not in (".jpg", ".jpeg", ".png", ".webp", ".gif"):
        ext = ".img"
    fp = os.path.join(IMAGE_CACHE_DIR, f"{h}{ext}")
    if os.path.isfile(fp) and os.path.getsize(fp) > 0:
        with open(fp, "rb") as f:
            return f.read()
    resp = get_http_session().get(url, timeout=timeout)
    resp.raise_for_status()
    data = resp.content
    if data:
        try:
            with open(fp, "wb") as f:
                f.write(data)
        except OSError:
            pass
    return data


def fetch_gb_mod_profile(mod_id, force_refresh=False):
    """Fetch full GameBanana mod description & file list via apiv11 (cached)."""
    cache_key = f"gb_profile|{mod_id}"
    if not force_refresh:
        cached = api_cache_get(cache_key)
        if cached is not None:
            return cached
    import re, html
    url = f"https://gamebanana.com/apiv11/Mod/{mod_id}/ProfilePage"
    resp = get_http_session().get(url, timeout=15)
    resp.raise_for_status()
    raw = resp.json() or {}
    raw_html = raw.get("_sText") or ""
    # Convert basic HTML line breaks to clean readable text
    text = re.sub(r"<\s*(br|p|div|li)[^>]*>", "\n", raw_html, flags=re.I)
    text = re.sub(r"<[^>]+>", "", text)
    text = html.unescape(text)
    lines = [ln.strip() for ln in text.splitlines()]
    clean_text = "\n".join(ln for ln in lines if ln)
    files = []
    for f in raw.get("_aFiles") or []:
        files.append({
            "id": str(f.get("_idRow") or ""),
            "name": f.get("_sFile") or "",
            "size_mb": round((f.get("_nFilesize") or 0) / (1024 * 1024), 2),
            "desc": (f.get("_sDescription") or "").strip(),
            "date": f.get("_tsDateAdded") or 0,
        })
    res = {
        "text": clean_text or "作者未填写额外文字说明。",
        "files": files,
        "updated": raw.get("_tsDateModified") or raw.get("_tsDateUpdated") or raw.get("_tsDateAdded") or 0,
    }
    api_cache_set(cache_key, res)
    return res


class DownloadCancelledError(Exception):
    pass


def friendly_download_error(exc):
    msg = str(exc)
    low = msg.lower()
    if isinstance(exc, DownloadCancelledError) or "取消" in msg:
        return "用户已取消下载"
    if "incompleteread" in low or "connection broken" in low or "premature" in low:
        return "海外节点中途断连（已多次续传仍超时，可点击重试）"
    if "timed out" in low or "timeout" in low:
        return "连接超时（海外节点响应慢，可点击重试）"
    if "ssl" in low or "eof" in low:
        return "SSL 握手或网络中断（可检查代理后点击重试）"
    if "404" in low:
        return "源文件已被作者删除或链接失效 (404)"
    if "403" in low:
        return "访问被拒绝或触发限流 (403)"
    if "429" in low:
        return "请求过于频繁，请稍后点击重试 (429)"
    if "rar" in low or "7z" in low or "zip" in low or "解压" in msg:
        return f"压缩包解压失败：{msg}"
    return msg


def download_file_with_progress(url, suffix=".zip", progress_cb=None, cancel_event=None, max_retries=5):
    """Robust streaming downloader with automatic HTTP Range resume, exponential backoff, and strict size check."""
    session = get_http_session()
    fd, path = tempfile.mkstemp(suffix=suffix)
    os.close(fd)
    done = 0
    expected_total = 0
    last_err = None

    try:
        for attempt in range(1, max_retries + 1):
            if cancel_event and cancel_event.is_set():
                raise DownloadCancelledError("用户已取消下载")

            headers = {"Connection": "close"} if attempt > 1 else {}
            if done > 0:
                headers["Range"] = f"bytes={done}-"

            try:
                with session.get(url, stream=True, timeout=(15, 30), headers=headers) as resp:
                    if resp.status_code == 416 and expected_total > 0 and done >= expected_total:
                        break
                    resp.raise_for_status()

                    is_partial = (resp.status_code == 206 and done > 0)
                    content_len = int(resp.headers.get("content-length") or 0)
                    if is_partial:
                        # Try parsing total from Content-Range: bytes start-end/total
                        cr = resp.headers.get("content-range", "")
                        if "/" in cr:
                            try:
                                expected_total = int(cr.split("/")[-1])
                            except ValueError:
                                pass
                        if expected_total <= 0 and content_len > 0:
                            expected_total = done + content_len
                        mode = "ab"
                    else:
                        # Server did not honor Range (200 OK) -> restart cleanly from 0
                        done = 0
                        if content_len > 0:
                            expected_total = content_len
                        mode = "wb"

                    t_last = time.time()
                    bytes_last = done
                    with open(path, mode) as fp:
                        for chunk in resp.iter_content(chunk_size=65536):
                            if cancel_event and cancel_event.is_set():
                                raise DownloadCancelledError("用户已取消下载")
                            if chunk:
                                fp.write(chunk)
                                done += len(chunk)
                                now = time.time()
                                if progress_cb and (now - t_last >= 0.2 or (expected_total > 0 and done >= expected_total)):
                                    dt = max(0.05, now - t_last)
                                    speed_mbs = ((done - bytes_last) / dt) / (1024 * 1024)
                                    pct = min(99, int(done * 100 / expected_total)) if expected_total > 0 else 0
                                    progress_cb({
                                        "status": "downloading",
                                        "pct": pct,
                                        "speed": speed_mbs,
                                        "done_mb": done / (1024 * 1024),
                                        "total_mb": expected_total / (1024 * 1024),
                                    })
                                    t_last = now
                                    bytes_last = done

                if cancel_event and cancel_event.is_set():
                    raise DownloadCancelledError("用户已取消下载")

                # Verify completeness! Never return a truncated archive!
                if expected_total > 0 and done < expected_total:
                    raise IOError(f"IncompleteRead: {done}/{expected_total} bytes received")
                if done <= 0 or not os.path.isfile(path) or os.path.getsize(path) <= 0:
                    raise IOError("下载内容为空 (0 bytes)")

                if progress_cb:
                    progress_cb({
                        "status": "extracting",
                        "pct": 100,
                        "speed": 0.0,
                        "done_mb": done / (1024 * 1024),
                        "total_mb": (expected_total or done) / (1024 * 1024),
                    })
                return path

            except DownloadCancelledError:
                raise
            except Exception as e:
                last_err = e
                get_logger().warning(
                    "Download attempt %d/%d failed at %.2fMB/%.2fMB (%s): %s",
                    attempt, max_retries, done / (1024 * 1024), expected_total / (1024 * 1024), url, e
                )
                # Don't retry permanent client errors (404/403)
                resp_obj = getattr(e, "response", None)
                if resp_obj is not None and resp_obj.status_code in (400, 401, 403, 404, 410):
                    raise RuntimeError(friendly_download_error(e)) from e
                if attempt >= max_retries:
                    raise RuntimeError(friendly_download_error(e)) from e
                wait_s = min(8.0, 1.5 * attempt)
                if progress_cb:
                    pct = min(99, int(done * 100 / expected_total)) if expected_total > 0 else 0
                    progress_cb({
                        "status": "retrying",
                        "attempt": attempt + 1,
                        "max_attempts": max_retries,
                        "pct": pct,
                        "speed": 0.0,
                        "done_mb": done / (1024 * 1024),
                        "total_mb": expected_total / (1024 * 1024),
                    })
                # Sleep in short slices so cancel remains instant
                t_end = time.time() + wait_s
                while time.time() < t_end:
                    if cancel_event and cancel_event.is_set():
                        raise DownloadCancelledError("用户已取消下载")
                    time.sleep(0.15)

        raise RuntimeError(friendly_download_error(last_err or RuntimeError("下载失败")))
    except Exception:
        if path and os.path.exists(path):
            try:
                os.remove(path)
            except OSError:
                pass
        raise


def download_preview_bytes(mod_data):
    thumb, hds = extract_gb_previews(mod_data)
    url = thumb or (hds[0] if hds else None)
    if not url:
        return None, ".jpg"
    try:
        resp = get_http_session().get(url, timeout=15)
        resp.raise_for_status()
        ext = os.path.splitext(url.split("?")[0])[1].lower()
        if ext not in (".png", ".jpg", ".jpeg", ".webp"):
            ext = ".jpg"
        return resp.content, ext
    except Exception:
        return None, ".jpg"


class WorkerSignals(QObject):
    result = pyqtSignal(object)
    error = pyqtSignal(str)
    progress = pyqtSignal(object)
    finished = pyqtSignal()


class BgWorker(QRunnable):
    def __init__(self, fn, *args, pass_progress=False, **kwargs):
        super().__init__()
        self.setAutoDelete(False)  # Prevent C++ from freeing while Python holds ref
        self.fn = fn
        self.args = args
        self.kwargs = kwargs
        self.pass_progress = pass_progress
        self.signals = WorkerSignals()

    def run(self):
        try:
            if self.pass_progress:
                self.kwargs["progress_cb"] = self._safe_progress
            res = self.fn(*self.args, **self.kwargs)
            try:
                self.signals.result.emit(res)
            except RuntimeError:
                pass
        except Exception as e:
            if not isinstance(e, DownloadCancelledError):
                get_logger().warning("BgWorker error (%s): %s", getattr(self.fn, "__name__", "?"), e)
            try:
                self.signals.error.emit(str(e))
            except RuntimeError:
                pass
        finally:
            try:
                self.signals.finished.emit()
            except RuntimeError:
                pass

    def _safe_progress(self, val):
        try:
            self.signals.progress.emit(val)
        except RuntimeError:
            pass


def run_in_pool(worker):
    """Safely pin worker in Python until Qt finishes delivering its signals."""
    _ACTIVE_WORKERS.add(worker)
    worker.signals.finished.connect(lambda w=worker: _ACTIVE_WORKERS.discard(w))
    QThreadPool.globalInstance().start(worker)
    return worker
