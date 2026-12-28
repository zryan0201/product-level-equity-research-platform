# 在新电脑上运行 ProductIntel

只想试用？打开[线上应用](https://product-intel-297.netlify.app)。以下说明适用于在电脑上运行 GitHub 仓库中的 Web 应用，不是安装 Flutter 手机原型。

## 第一次安装

1. 安装 Python 3.11（含 SQLite FTS5）和 Node.js 22.12 或更高版本（含 npm）。安装时需要网络。
2. [下载 GitHub 主分支 ZIP](https://github.com/zryan0201/product-level-equity-research-platform/archive/refs/heads/main.zip) 并完整解压，或者用 Git 克隆公开仓库。不要只下载前端。
3. 用 VS Code 打开含有 `run_local.py`、`product_intel.db`、`frontend` 的项目根目录，打开 Terminal，按系统选择下面一条命令。

Windows PowerShell 或命令提示符：

~~~powershell
py -3.11 run_local.py --install
~~~

macOS / Linux：

~~~sh
python3.11 run_local.py --install
~~~

如果本机将相同的 Python 解释器命名为 `python` 或 `python3`，可以替换命令开头。Linux 上如提示缺少 venv，请安装与 Python 版本匹配的 venv 软件包。

脚本会在项目内创建 Python 环境，安装 API 依赖，按锁文件安装前端依赖，启动并检查两项服务。无须激活虚拟环境，也无须重建数据库、配置 GitHub 账号、设置云端密钥或安装 Xcode。

## 验证和退出

看到 `Verified 768 companies` 后，在浏览器打开终端中 `ProductIntel:` 后面的地址。默认是 [127.0.0.1:5173](http://127.0.0.1:5173)，端口被占用时会自动选择其他地址。不要把 API 文档地址当成应用首页。

搜索 `CIEN` 打开公司资料，再搜索 `PLTR` 查看产品对比。按 Ctrl+C 关闭两个服务。下次启动去掉 `--install`；更换电脑时要在新电脑重新安装，不要复制 `.venv` 和 `node_modules`。

安装后在启动命令后加 `--check`，即可检查应用、搜索和数据文件并自动退出。已安装 Google Chrome 的电脑还可用 `--browser-test` 回放浏览器演示。

## 功能范围

本地默认使用仓库内的研究快照。要查 Robinhood 等扩展目录公司或联网检索 SEC 原文，请使用[正式站](https://product-intel-297.netlify.app)或按[可选联网配置](DEPLOY.md#optional-live-features)设置。实时检索仍受网络和来源可用性限制。

如果旧的 Windows 副本出现数据校验失败，请把最新版本克隆到新的目录，不要删除原有的 Git 历史，也不要关闭校验。自主部署 API 与前端的说明见 [DEPLOY.md](DEPLOY.md)。
