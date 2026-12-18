# 记忆管理器 · Claude 记忆可视化编辑

一个本地网页小工具：把 Claude Code 的记忆文件（Markdown）按分组列出来，点开就能改标题、说明、类型和正文，改完直接写回文件。

纯 Python 标准库，零第三方依赖，Windows 上双击即用。

## 功能

- 自动扫描记忆目录里的所有 `.md` 文件，按 `MEMORY.md` 里的章节分组
- 左边列表、右边编辑：标题、一句话描述、类型（用户信息 / 协作偏好 / 项目与工具 / 外部资源）、正文
- 新建、删除（自动留 `.bak` 备份）、直接编辑总索引 `MEMORY.md`
- 只监听 `127.0.0.1`，数据不出本机

## 运行

需要 Python 3.8+：

```bash
python server.py
```

浏览器会自动打开 `http://127.0.0.1:8899/`。窗口关掉即退出，也可以点页面上的退出按钮。

也可以双击 `启动记忆管理器.bat`（Windows，会调用 PATH 里的 python）。

## 记忆目录在哪

默认自动找 `~/.claude/projects/*/memory` 里 `.md` 文件最多的那个目录；找不到就用 `~/.claude/memory`。

想指定别的目录，设置环境变量 `CLAUDE_MEMORY_DIR` 即可：

```bat
set CLAUDE_MEMORY_DIR=D:\my-notes
python server.py
```

## 文件说明

| 文件 | 作用 |
|------|------|
| `server.py` | 本地 HTTP 服务：读目录、返回页面、保存/删除/新建 |
| `ui.html` | 单页界面（原生 JS，无构建步骤） |
| `启动记忆管理器.bat` | 双击启动（GBK 编码，Windows 用） |

## 许可

MIT License
