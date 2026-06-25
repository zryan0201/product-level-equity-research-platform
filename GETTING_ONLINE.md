# 把后端 API 上线 —— 手把手清单

我（Claude）已经准备好的东西:`app/` 代码、`product_intel.db`(20MB 快照)、
`Dockerfile`、`requirements-serve.txt`、`render.yaml`、`fly.toml`、`.gitignore`、
`.dockerignore`、`DEPLOY.md`,并已在本地按容器方式跑通(31/31 测试通过)。

下面这些步骤需要**你自己的账号**,所以由你来做。预计 15–20 分钟。

---

## 准备:两个免费账号
- **GitHub** 账号(放代码):https://github.com  —— 你的邮箱 z.ryan0201@gmail.com 可注册。
- **Render** 账号(跑服务):https://render.com  —— 可以直接用 GitHub 账号登录。

电脑需要装 git(Mac 一般自带;若没装,终端运行 `git --version` 会提示你安装)。

---

## 第 1 步:在你电脑上重建一个干净的 git 仓库

我在沙箱里建的 `.git` 留下了删不掉的锁文件,最省事的办法是删掉重建(代码和配置都还在,只是重做版本记录)。

打开「终端」(Terminal),逐行运行:

```bash
cd ~/Desktop/ADS/Capstone/app_backend
rm -rf .git                      # 删掉沙箱留下的脏 git 目录
git init
git add -A
git commit -m "Serving API: FastAPI + SQLite snapshot + Docker/deploy configs"
git branch -M main
```

验证一下(应该看到一条提交、且 product_intel.db 在列表里):

```bash
git log --oneline -1
git ls-files | grep -E "product_intel.db|Dockerfile|render.yaml"
```

> 如果 `git commit` 报错说缺少身份,先运行这两行再重试 commit:
> ```bash
> git config user.email "z.ryan0201@gmail.com"
> git config user.name "Ryan Zhang"
> ```

---

## 第 2 步:推到 GitHub(二选一)

### 方式 A —— 用 GitHub Desktop(图形界面,最省心,推荐)
1. 下载安装 GitHub Desktop:https://desktop.github.com  ,用 GitHub 账号登录。
2. 顶部菜单 **File → Add Local Repository**,选择文件夹
   `~/Desktop/ADS/Capstone/app_backend`。
3. 右上角点 **Publish repository**。把它设为 **Private**(私有),点发布。
   —— 完成,代码已经在 GitHub 上了,全程不用处理密码/令牌。

### 方式 B —— 用命令行
1. 浏览器打开 https://github.com/new ,仓库名填 `product-intel-api`,
   选 **Private**,**不要**勾选 "Add a README",点 **Create repository**。
2. 回到终端运行(把 `<你的用户名>` 换成你的 GitHub 用户名):
   ```bash
   git remote add origin https://github.com/<你的用户名>/product-intel-api.git
   git push -u origin main
   ```
3. 它会要求登录。**注意:GitHub 现在不接受账号密码,需要 Personal Access Token**:
   - 打开 https://github.com/settings/tokens → **Generate new token (classic)**
   - 勾选 `repo` 权限,生成,**复制那串令牌**。
   - 回终端,用户名填你的 GitHub 用户名,密码处**粘贴这个令牌**(不是你的登录密码)。
   - 如果嫌麻烦,直接用上面的方式 A(GitHub Desktop)就没有这个步骤。

---

## 第 3 步:在 Render 上部署

1. 登录 https://render.com (用 GitHub 登录最方便,会自动授权读取你的仓库)。
2. 右上角 **New → Blueprint**。
3. 选中你刚推上去的 `product-intel-api` 仓库 → Render 会自动读到 `render.yaml`。
4. 点 **Apply / Create**。它会:用 Dockerfile 构建镜像 → 启动 → 用 `/health` 做健康检查。
5. 等几分钟构建完成。你会拿到一个网址,形如
   `https://product-intel-api.onrender.com`。

---

## 第 4 步:测试线上 API

浏览器打开(把域名换成你拿到的):
- `https://你的域名/health` —— 应返回 `{"status":"ok", ... "companies":768 ...}`
- `https://你的域名/docs` —— 交互式 API 文档,可以点着试
- `https://你的域名/companies/NVDA` —— 应返回 NVIDIA 的数据

只要这些通了,**后端就正式上线了**,前端可以拿这个域名当作 API 地址来接。

---

## 第 5 步(收尾,等前端定了再做)
- **收紧 CORS**:前端域名确定后,把 `app/main.py` 里的
  `allow_origins=["*"]` 改成你的前端域名,再 `git push` 一次(自动重新部署)。

## 以后更新数据(标准流程)
本地重建数据库,提交,推送,Render 自动重新部署:
```bash
cd ~/Desktop/ADS/Capstone/app_backend
python3 -m etl.build_database
python3 -m etl.build_growth
python3 -m pytest tests/ -q     # 期望 31 passed
git add product_intel.db && git commit -m "data refresh" && git push
```

---

## 常见问题
- **Render free 套餐会"睡觉"**:一段时间没人访问会休眠,下次首个请求要等 ~30 秒
  唤醒,属正常,demo 够用。
- **push 报 "authentication failed"**:用方式 A(GitHub Desktop),或确认密码处填的是
  Personal Access Token 而不是登录密码。
- **Render 构建失败**:点进 Logs 看报错;最常见是仓库里漏了 `product_intel.db`
  —— 用 `git ls-files | grep product_intel.db` 确认它被提交了。
- **卡住或报错看不懂**:把报错信息发给我,我帮你看。
