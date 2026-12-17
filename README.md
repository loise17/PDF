# PDF 本地压缩工具

一个轻量、完全本地运行的 PDF 压缩网页工具：把 PDF 拖进浏览器即可批量压缩文件体积，所有处理都在你的设备本地完成，**文件不会上传任何云端服务器**。

## 功能特点

- **双模式自动切换**：
  - **浏览器免安装模式**：直接双击 `index.html` 或通过 GitHub Pages 打开网址即可使用，换任何电脑/手机都不用装 Python，彻底告别 `Failed to fetch`。
  - **本地 Python 高精度模式**：运行 `server.py` 时自动启用，基于 PyMuPDF 只优化内嵌图片并清理冗余对象，**保留文字清晰可选中**。
- **三档画质可选**：轻度压缩（高画质）、均衡压缩（推荐）、极限压缩（最小体积）。
- **支持拖拽文件夹批量压缩**：直接拖入整个文件夹（或点击「选择整个文件夹」），自动递归找出所有子目录中的 PDF，排队依次压缩不卡顿。
- **一键打包下载 ZIP**：支持将所有压缩好的 PDF 一键打包成 ZIP 下载，**完整保留原文件夹目录结构**和中文文件名。
- **不会越压越大**：如果原文件已经很小，会自动保留原文件体积。

## 使用方式

### 方式一：免安装直接使用（最推荐）
- **在线打开**：在仓库的 `Settings -> Pages` 中将 Branch 设为 `main` / `/ (root)` 并保存，即可通过 `https://loise17.github.io/PDF/` 直接在任何电脑或手机上使用。
- **本地双击**：下载本仓库后，直接双击 `index.html` 用浏览器打开即可压缩。

### 方式二：本地 Python 引擎（保留 PDF 文字可选中）
#### macOS（一键启动）
双击 `启动压缩工具.command`（首次运行会自动创建虚拟环境并安装依赖），浏览器会自动打开 `http://127.0.0.1:8765`。

#### 命令行启动（macOS / Linux / Windows）
需要 Python 3.10+：

```bash
python3 -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python server.py
```

启动后在浏览器访问：`http://127.0.0.1:8765`
