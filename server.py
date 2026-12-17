#!/usr/bin/env python3
"""Local PDF Compressor Web Server."""

import io
import json
import os
import platform
import subprocess
import sys
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import fitz  # PyMuPDF
from PIL import Image

BASE_DIR = Path(__file__).resolve().parent
INDEX_HTML = BASE_DIR / "index.html"

PRESETS = {
    "high": {
        "label": "轻度压缩（高画质）",
        "max_dim": 2200,
        "jpeg_quality": 85,
    },
    "medium": {
        "label": "均衡压缩（推荐）",
        "max_dim": 1500,
        "jpeg_quality": 68,
    },
    "low": {
        "label": "极限压缩（最小体积）",
        "max_dim": 1000,
        "jpeg_quality": 48,
    },
}


def sanitize_rel_parts(raw_path: str) -> list[str]:
    """Sanitize a relative path into safe path segments (preventing traversal)."""
    cleaned = raw_path.replace("\\", "/").strip("/")
    parts: list[str] = []
    for seg in cleaned.split("/"):
        seg = seg.strip()
        if not seg or seg in (".", ".."):
            continue
        # Remove control chars
        seg = "".join(ch for ch in seg if ord(ch) >= 32)
        if seg:
            parts.append(seg)
    return parts


def resolve_output_base() -> Path:
    """Prefer ~/Downloads if writable, otherwise fall back to ./output."""
    downloads = Path.home() / "Downloads"
    try:
        downloads.mkdir(parents=True, exist_ok=True)
        probe = downloads / ".pdf_compressor_write_test"
        probe.write_bytes(b"ok")
        probe.unlink(missing_ok=True)
        return downloads
    except OSError:
        fallback = BASE_DIR / "output"
        fallback.mkdir(parents=True, exist_ok=True)
        return fallback


def is_allowed_output_dir(target: Path) -> bool:
    """Check that target path is inside ~/Downloads or ./output."""
    resolved = target.resolve()
    allowed_roots = [
        (Path.home() / "Downloads").resolve(),
        (BASE_DIR / "output").resolve(),
    ]
    return any(resolved == root or root in resolved.parents for root in allowed_roots)


def compress_pdf_bytes(pdf_bytes: bytes, preset_name: str = "medium") -> tuple[bytes, dict]:
    """Compress PDF bytes by optimizing embedded images and cleaning PDF structure."""
    preset = PRESETS.get(preset_name, PRESETS["medium"])
    max_dim = preset["max_dim"]
    jpeg_quality = preset["jpeg_quality"]

    original_size = len(pdf_bytes)
    doc = fitz.open(stream=pdf_bytes, filetype="pdf")
    page_count = len(doc)

    processed_xrefs: set[int] = set()
    images_optimized = 0

    for page in doc:
        image_list = page.get_images(full=True)
        for img_info in image_list:
            xref = img_info[0]
            smask = img_info[1]
            if xref in processed_xrefs or smask > 0:
                continue
            processed_xrefs.add(xref)

            try:
                base_img = doc.extract_image(xref)
                if not base_img:
                    continue

                img_bytes = base_img["image"]
                width = base_img.get("width", 0)
                height = base_img.get("height", 0)

                # Skip tiny icons/thumbnails
                if width < 100 and height < 100:
                    continue

                with Image.open(io.BytesIO(img_bytes)) as pil_img:
                    # Skip images with transparency
                    if pil_img.mode in ("RGBA", "LA") or (
                        pil_img.mode == "P" and "transparency" in pil_img.info
                    ):
                        continue

                    if pil_img.mode not in ("RGB", "L"):
                        pil_img = pil_img.convert("RGB")

                    w, h = pil_img.size
                    if max(w, h) > max_dim:
                        scale = max_dim / float(max(w, h))
                        new_size = (max(1, int(w * scale)), max(1, int(h * scale)))
                        pil_img = pil_img.resize(new_size, Image.Resampling.LANCZOS)

                    out_buf = io.BytesIO()
                    pil_img.save(
                        out_buf,
                        format="JPEG",
                        quality=jpeg_quality,
                        optimize=True,
                        progressive=True,
                    )
                    new_img_bytes = out_buf.getvalue()

                    if len(new_img_bytes) < len(img_bytes):
                        page.replace_image(xref, stream=new_img_bytes)
                        images_optimized += 1
            except Exception:
                # If a specific image can't be recompressed, safely keep it as-is
                continue

    out_pdf = io.BytesIO()
    doc.save(
        out_pdf,
        garbage=4,
        deflate=True,
        deflate_images=True,
        deflate_fonts=True,
        clean=True,
    )
    doc.close()

    compressed_bytes = out_pdf.getvalue()
    # Never return a file larger than the original
    if len(compressed_bytes) >= original_size:
        compressed_bytes = pdf_bytes

    compressed_size = len(compressed_bytes)
    saved_bytes = max(0, original_size - compressed_size)
    saved_percent = round((saved_bytes / original_size) * 100, 1) if original_size > 0 else 0.0

    stats = {
        "original_size": original_size,
        "compressed_size": compressed_size,
        "saved_bytes": saved_bytes,
        "saved_percent": saved_percent,
        "page_count": page_count,
        "images_optimized": images_optimized,
    }
    return compressed_bytes, stats


class CompressorHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, format, *args):
        sys.stderr.write(f"[PDF Compressor] {format % args}\n")

    def _send_json(self, status: int, data: dict):
        body = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        if parsed.path in ("/", "/index.html"):
            if not INDEX_HTML.exists():
                self.send_error(404, "index.html not found")
                return
            content = INDEX_HTML.read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(content)))
            self.end_headers()
            self.wfile.write(content)
            return

        if parsed.path == "/api/health":
            self._send_json(200, {"status": "ok", "local_folder_export": True})
            return

        self.send_error(404, "Not Found")

    def do_POST(self):
        parsed = urllib.parse.urlparse(self.path)
        query = urllib.parse.parse_qs(parsed.query)

        if parsed.path == "/api/compress":
            self._handle_compress(query)
            return

        if parsed.path == "/api/save-file":
            self._handle_save_file(query)
            return

        if parsed.path == "/api/open-folder":
            self._handle_open_folder()
            return

        self.send_error(404, "Not Found")

    def _handle_compress(self, query: dict):
        preset = query.get("preset", ["medium"])[0]
        content_length = int(self.headers.get("Content-Length", "0"))
        if content_length <= 0:
            self._send_json(400, {"error": "未收到 PDF 文件数据"})
            return

        if content_length > 300 * 1024 * 1024:
            self._send_json(413, {"error": "单个文件不能超过 300MB"})
            return

        pdf_bytes = self.rfile.read(content_length)
        if not pdf_bytes.startswith(b"%PDF"):
            self._send_json(400, {"error": "请上传有效的 PDF 文件"})
            return

        try:
            compressed_bytes, stats = compress_pdf_bytes(pdf_bytes, preset)
        except Exception as exc:
            self._send_json(500, {"error": f"压缩失败: {exc}"})
            return

        self.send_response(200)
        self.send_header("Content-Type", "application/pdf")
        self.send_header("Content-Length", str(len(compressed_bytes)))
        self.send_header("X-Original-Size", str(stats["original_size"]))
        self.send_header("X-Compressed-Size", str(stats["compressed_size"]))
        self.send_header("X-Saved-Bytes", str(stats["saved_bytes"]))
        self.send_header("X-Saved-Percent", str(stats["saved_percent"]))
        self.send_header("X-Page-Count", str(stats["page_count"]))
        self.send_header("X-Images-Optimized", str(stats["images_optimized"]))
        self.end_headers()
        self.wfile.write(compressed_bytes)

    def _handle_save_file(self, query: dict):
        folder_raw = query.get("folder", ["PDF_已压缩"])[0]
        relpath_raw = query.get("relpath", ["document.pdf"])[0]

        folder_parts = sanitize_rel_parts(folder_raw)
        folder_name = folder_parts[0] if folder_parts else "PDF_已压缩"
        rel_parts = sanitize_rel_parts(relpath_raw)
        if not rel_parts:
            rel_parts = ["document.pdf"]

        content_length = int(self.headers.get("Content-Length", "0"))
        if content_length <= 0 or content_length > 300 * 1024 * 1024:
            self._send_json(400, {"error": "无效的文件大小"})
            return

        file_bytes = self.rfile.read(content_length)

        try:
            base_dir = resolve_output_base()
            folder_dir = base_dir / folder_name
            target_file = folder_dir.joinpath(*rel_parts)
            target_file.parent.mkdir(parents=True, exist_ok=True)
            target_file.write_bytes(file_bytes)
        except Exception as exc:
            self._send_json(500, {"error": f"写入文件夹失败: {exc}"})
            return

        self._send_json(
            200,
            {
                "folder_path": str(folder_dir),
                "saved_path": str(target_file),
            },
        )

    def _handle_open_folder(self):
        content_length = int(self.headers.get("Content-Length", "0"))
        body = self.rfile.read(content_length) if content_length > 0 else b"{}"
        try:
            data = json.loads(body.decode("utf-8"))
            folder_path = Path(data.get("folder_path", ""))
        except Exception:
            self._send_json(400, {"error": "参数错误"})
            return

        if not folder_path.exists() or not folder_path.is_dir() or not is_allowed_output_dir(folder_path):
            self._send_json(400, {"error": "无效的输出文件夹路径"})
            return

        try:
            system = platform.system()
            if system == "Darwin":
                subprocess.Popen(["open", str(folder_path)])
            elif system == "Windows":
                subprocess.Popen(["explorer", str(folder_path)])
            else:
                subprocess.Popen(["xdg-open", str(folder_path)])
            self._send_json(200, {"status": "opened"})
        except Exception as exc:
            self._send_json(500, {"error": f"无法打开文件夹: {exc}"})


def main():
    port = int(os.environ.get("PORT", "8765"))
    host = "127.0.0.1"
    server = ThreadingHTTPServer((host, port), CompressorHandler)
    print(f"PDF 压缩工具已启动: http://{host}:{port}", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n服务已停止。")
        server.server_close()


if __name__ == "__main__":
    main()
