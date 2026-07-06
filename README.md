# arisu-chat

在 Telegram 里和你自己的 Claude 聊天。用的是你 **Claude Pro/Max 订阅的额度**，不需要另外买 API。

原理一句话：Claude Code 装在你的 VPS 上、用你的账号登录；这个机器人只负责把 Telegram 消息递给它、把回复端回来。整个过程凭证不离开你的机器，只有你一个人能用（代码里有认主锁）。

> ⚠️ 安全底线：不要把机器人分享给别人用，不要把 `.env`、`.mcp.json`、`persona.md` 这几个文件发给任何人或上传到网上。

---

## 需要准备的东西

- 一台 VPS（Ubuntu / Debian 系统，内存最好 ≥ 2GB；只有 1GB 的话见文末"加内存"）
- Claude Pro 或 Max 订阅账号
- 手机上装好 Telegram

全程只需要复制粘贴命令，每一步大概几分钟。

---

## 第 1 步：在 Telegram 里创建机器人

1. 在 Telegram 搜索 **@BotFather**（有蓝色认证勾的那个），点开始。
2. 发送 `/newbot`，按提示给机器人起名字（比如 Arisu）和用户名（必须以 `bot` 结尾，比如 `my_arisu_bot`）。
3. BotFather 会回给你一长串 **token**，长得像 `1234567890:AAxxxxxxx...`。**复制保存好，别给任何人。**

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
