# arisu-chat

在 Telegram 里和你自己的 Claude 聊天。用的是你 **Claude Pro/Max 订阅的额度**，不需要另外买 API。

原理一句话：Claude Code 装在你的 VPS 上、用你的账号登录；这个机器人只负责把 Telegram 消息递给它、把回复端回来。整个过程凭证不离开你的机器，只有你一个人能用（代码里有认主锁）。

> ⚠️ 安全底线：不要把机器人分享给别人用，不要把 `.env`、`.mcp.json`、`persona.md` 这几个文件发给任何人或上传到网上。

---

## 需要准备的东西

- Claude Pro 或 Max 订阅账号
- 手机上装好 Telegram
- 一个部署的地方，**二选一**：
  - **方式 A：Zeabur**（推荐给已经在用 Zeabur 的人，不需要另租服务器）
  - **方式 B：一台 VPS**（Ubuntu / Debian，内存最好 ≥ 2GB）

无论哪种方式，都先完成下面的第 1 步。

---

## 第 1 步：在 Telegram 里创建机器人

1. 在 Telegram 搜索 **@BotFather**（有蓝色认证勾的那个），点开始。
2. 发送 `/newbot`，按提示给机器人起名字（比如 Arisu）和用户名（必须以 `bot` 结尾，比如 `my_arisu_bot`）。
3. BotFather 会回给你一长串 **token**，长得像 `1234567890:AAxxxxxxx...`。**复制保存好，别给任何人。**

---

# 方式 A：部署到 Zeabur

整个过程只需要在 Zeabur 网页上点点点 + 在网页终端里登录一次 Claude。

## A-1 创建服务

1. 打开 Zeabur 控制台，进入你的项目（和 Ombre-Brain 放同一个项目里就行）。
2. 点 **添加服务（Add Service）→ GitHub**，选择 `arisu-chat` 这个仓库。
3. Zeabur 会自动识别仓库里的 Dockerfile 开始构建，第一次要几分钟，等它变成运行状态。

## A-2 挂持久硬盘（关键！不做这步，每次重启都要重新扫码登录）

1. 点开 arisu-chat 服务，找到 **存储卷（Volumes）**。
2. 添加一个卷：挂载路径填 `/data`，容量 1GB 足够。
3. 保存，服务会自动重启一次。

## A-3 填环境变量

在服务的 **环境变量（Variables）** 里逐个添加：

| 变量名 | 填什么 | 必填？ |
|---|---|---|
| `TELEGRAM_TOKEN` | BotFather 给你的 token | ✅ |
| `CLAUDE_MODEL` | `claude-opus-4-6` | 建议 |
| `SHOW_THINKING` | `true`（想看思考过程）或 `false` | 选填 |
| `PERSONA` | 你的人设全文，直接整段粘贴进来 | 选填 |
| `OMBRE_MCP_URL` | 你的 Ombre-Brain 地址（`https://xxx.zeabur.app` 那个） | 选填 |
| `OMBRE_MCP_KEY` | Ombre-Brain 的密钥，没设置过就不填 | 选填 |
| `ALLOWED_CHAT_ID` | 你的 Telegram 数字 ID（找 @userinfobot 要） | 选填 |

保存后服务自动重启。以后想改人设、换模型，都是在这里改，**不需要动任何代码**。

## A-4 登录 Claude（整个方案里唯一的"技术操作"，只做一次）

1. 点开服务的 **终端（Terminal）**，等出现能打字的黑窗口。
2. 输入 `claude` 回车，选择 **用 Claude 账号（订阅）登录**。
3. 它会显示一个网址：用手机浏览器打开、登录你的 Claude 账号授权，把得到的验证码粘贴回终端。
4. 看到对话界面就成功了，输入 `/exit` 退出。

登录状态保存在 `/data` 硬盘上——以后重启、重新部署、升级镜像，**都不需要再登录**。

## A-5 开聊

在 Telegram 给你的机器人发一句话。第一条消息会回复"已认主"，之后就是你们俩的了。

## Zeabur 特有的注意事项

- **内存**：给这个服务至少 1GB（服务设置里可调），不够会出现"偶尔不回复"。
- **费用**：Zeabur 按用量计费，这个机器人是 24 小时常驻的，会持续计费，留意第一个月的账单。
- **平台维护重启**：机器人可能闪断几十秒，自己会恢复，登录不会丢，不用管。
- **在线检查**：给服务绑一个域名后，浏览器打开它，看到 `arisu bot online` 就说明活着（Telegram 里发 `/ping` 也可以）。
- 万一哪天真的提示登录失效：重复 A-4 即可。

---

# 方式 B：部署到传统 VPS

## 第 2 步：登录你的 VPS

用你买 VPS 时服务商给的方式连上去（一般是网页控制台，或者电脑上运行 `ssh root@你的服务器IP`）。看到一个可以输入命令的黑窗口就算成功。

先装基础工具（整段复制、粘贴、回车）：

```bash
apt update && apt install -y git python3 python3-requests
```

## 第 3 步：安装 Claude Code 并登录订阅

```bash
curl -fsSL https://claude.ai/install.sh | bash
```

装完后运行：

```bash
claude
```

第一次运行会让你登录：选择 **用 Claude 账号（订阅）登录**，它会给你一个网址——用手机浏览器打开、登录你的 Claude 账号授权，再把得到的验证码粘贴回黑窗口。看到 Claude Code 的对话界面就说明成功了，随便打句话测试一下，然后输入 `/exit` 退出。

## 第 4 步：下载并配置本项目

```bash
cd /root
git clone https://github.com/xinyi010524-blip/arisu-chat.git
cd arisu-chat
cp .env.example .env
nano .env
```

在打开的编辑器里，把 `TELEGRAM_TOKEN=` 后面换成第 1 步拿到的 token。改完按 `Ctrl+O` 回车保存，`Ctrl+X` 退出。

**（可选）设置人设：**

```bash
cp persona.example.md persona.md
nano persona.md
```

把示例内容删掉，换成你自己的人设。同样 `Ctrl+O` 保存、`Ctrl+X` 退出。

**（可选）接入 Ombre-Brain 记忆系统：** 把 `.mcp.json.example` 复制为 `.mcp.json` 并填入你的 Ombre-Brain 地址和密钥（不确定怎么填就先跳过，之后随时可以加）。

## 第 5 步：试运行

```bash
cd /root/arisu-chat
python3 bot.py
```

看到 `arisu bot 已启动` 后，去 Telegram 找到你的机器人，发一句话。第一条消息会回复"已认主"，之后就可以正常聊了。第一次回复可能要等十几秒到几分钟，是正常的。

测试没问题后，在黑窗口按 `Ctrl+C` 停掉它，进入下一步。

## 第 6 步：设置成 24 小时后台运行

```bash
cp /root/arisu-chat/arisu.service /etc/systemd/system/arisu.service
systemctl daemon-reload
systemctl enable --now arisu
```

完成。现在机器人一直在线，VPS 重启后也会自动恢复。手机随时随地都能聊。

---

## 日常使用

| 在 Telegram 里发送 | 作用 |
|---|---|
| 随便说话 | 正常聊天 |
| `/new` | 开始一段新对话（Ombre-Brain 里的长期记忆不受影响） |
| `/ping` | 检查机器人是否在线 |

## 常见问题

**机器人不回复了？** 登录 VPS 看日志：

```bash
journalctl -u arisu -n 50
```

- 日志提示登录/认证问题 → 运行 `claude` 重新登录订阅，然后 `systemctl restart arisu`
- 提示 usage limit / 额度相关 → 订阅额度是按时间窗口计算的，用完了等几个小时自动恢复，不会扣钱
- 其他看不懂的报错 → 把日志复制下来发给 Claude 问

**想重启机器人：** `systemctl restart arisu`

**想更新代码：** `cd /root/arisu-chat && git pull && systemctl restart arisu`

**改了人设想生效：** 人设每条消息都会重新读取，改完 `persona.md` 直接生效，不用重启。

**想换模型 / 关掉思考过程：** `nano /root/arisu-chat/.env`，改 `CLAUDE_MODEL`（opus 或 sonnet）或 `SHOW_THINKING`（true 或 false），保存后 `systemctl restart arisu`。

**担心额度不够用？** 订阅额度按时间窗口算，不按条数扣钱。省额度效果从大到小：① 模型换成 sonnet；② 聊完一个话题就 `/new`（长对话越聊越费，新对话最省，长期记忆交给 Ombre-Brain 兜底）；③ 人设别写太长。思考过程的显示与否基本不影响消耗。

**VPS 只有 1GB 内存？** 加 2GB 虚拟内存兜底（复制整段执行一次即可）：

```bash
fallocate -l 2G /swapfile && chmod 600 /swapfile && mkswap /swapfile && swapon /swapfile && echo '/swapfile none swap sw 0 0' >> /etc/fstab
```

## 关于账号安全

这套方案是"远程使用你自己的 Claude Code"：订阅凭证只存在于你的 VPS 上，由官方程序自己管理，机器人从不读取或转发它。需要避免的是另外两件事——把凭证提取出来给第三方程序直连 API，以及把机器人开放给其他人用（等于共享账号）。只要机器人只有你自己在用，就和你平时在电脑上使用 Claude Code 属于同一种使用方式。
