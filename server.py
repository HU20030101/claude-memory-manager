# -*- coding: utf-8 -*-
"""
记忆管理器 —— 本地记忆的可视化查看与编辑工具
启动后自动打开浏览器页面，改完直接保存回 .md 文件。

记忆目录默认是 ~/.claude/projects/*/memory（找不到就用 ~/.claude/memory），
也可以用环境变量 CLAUDE_MEMORY_DIR 指定。
"""
import glob
import io
import json
import os
import re
import sys
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

BASE = os.path.dirname(os.path.abspath(__file__))
if getattr(sys, "frozen", False):
    BASE = getattr(sys, "_MEIPASS", BASE)
HOME = os.path.expanduser("~")


def default_mem_dir():
    """猜记忆目录：~/.claude/projects/*/memory 里挑 .md 最多的那个；没有就用 ~/.claude/memory。"""
    cands = [d for d in glob.glob(os.path.join(HOME, ".claude", "projects", "*", "memory"))
             if os.path.isdir(d)]
    if cands:
        return max(cands, key=lambda d: sum(1 for f in os.listdir(d) if f.endswith(".md")))
    return os.path.join(HOME, ".claude", "memory")


MEM_DIR = os.environ.get("CLAUDE_MEMORY_DIR") or default_mem_dir()
UI = os.path.join(BASE, "ui.html")
PORT = 8899

TYPE_LABEL = {
    "user": "用户信息",
    "feedback": "协作偏好",
    "project": "项目与工具",
    "reference": "外部资源",
}


# ---------- 读写记忆文件 ----------

def read_text(path):
    with io.open(path, "r", encoding="utf-8") as f:
        return f.read()


def write_text(path, text):
    with io.open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)


def split_fm(text):
    """拆成 (frontmatter 原始行列表, 键名列表, 正文)"""
    if not text.startswith("---"):
        return [], [], ""
    end = text.find("\n---", 3)
    if end == -1:
        return [], [], text
    fm_raw = text[3:end]
    body = text[end + 4:]
    if body.startswith("\n"):
        body = body[1:]
    lines = fm_raw.split("\n")
    if lines and lines[0] == "":
        lines = lines[1:]
    keys = []
    for line in lines:
        m = re.match(r"^([A-Za-z_][\w]*):\s*(.*)$", line)
        if m:
            keys.append(m.group(1))
    return lines, keys, body


def build_fm(lines, keys, desc, typ):
    """重建 frontmatter：按行替换 description / type，其余行（含缩进的嵌套字段）原样保留"""
    out = []
    seen_desc = False
    seen_type = False
    for line in lines:
        m = re.match(r"^(\s*)([A-Za-z_][\w]*):\s*(.*)$", line)
        if m and m.group(2) == "description":
            out.append(m.group(1) + "description: " + desc)
            seen_desc = True
            continue
        if m and m.group(2) == "type":
            out.append(m.group(1) + "type: " + typ)
            seen_type = True
            continue
        out.append(line)
    if not seen_desc:
        out.insert(0, "description: " + desc)
    if not seen_type:
        out.append("type: " + typ)
    return "---\n" + "\n".join(out) + "\n---\n\n"


def list_sections():
    """从 MEMORY.md 解析出每个文件属于哪一节（分组）与中文标题"""
    idx = os.path.join(MEM_DIR, "MEMORY.md")
    sec_map = {}
    title_map = {}
    order = []
    cur = "其它"
    if os.path.exists(idx):
        for line in read_text(idx).split("\n"):
            if line.startswith("## "):
                cur = line[3:].strip()
                order.append(cur)
                continue
            m = re.match(r"^-\s*\[([^\]]+)\]\(([^)]+)\)", line)
            if m:
                fn = os.path.basename(m.group(2))
                sec_map[fn] = cur
                title_map[fn] = m.group(1)
    if "其它" not in order:
        order.append("其它")
    return sec_map, order, title_map


def field_of(lines, key, default=""):
    for line in lines:
        m = re.match(r"^\s*([A-Za-z_][\w]*):\s*(.*)$", line)
        if m and m.group(1) == key:
            return m.group(2).strip()
    return default


def desc_of(lines):
    return field_of(lines, "description")


def type_of(lines):
    return field_of(lines, "type", "project")


def scan():
    sec_map, order, title_map = list_sections()
    items = []
    for fn in sorted(os.listdir(MEM_DIR)):
        if not fn.endswith(".md") or fn == "MEMORY.md":
            continue
        path = os.path.join(MEM_DIR, fn)
        text = read_text(path)
        lines, keys, body = split_fm(text)
        items.append({
            "name": fn,
            "title": title_map.get(fn) or field_of(lines, "name", fn[:-3]),
            "desc": desc_of(lines),
            "type": type_of(lines),
            "section": sec_map.get(fn, "其它"),
            "body": body,
            "size": len(text),
            "hasIndex": fn in sec_map,
        })
    items.sort(key=lambda x: (order.index(x["section"]) if x["section"] in order else 99, x["name"]))
    return items, order


def save_file(name, desc, typ, body):
    if not re.match(r"^[A-Za-z0-9_\-一-鿿]+\.md$", name):
        raise ValueError("文件名不合法")
    path = os.path.join(MEM_DIR, name)
    if not os.path.exists(path):
        raise ValueError("文件不存在：" + name)
    write_text(path + ".bak", read_text(path))
    lines, keys, _ = split_fm(read_text(path))
    write_text(path, build_fm(lines, keys, desc, typ) + body)
    return name


def delete_file(name):
    path = os.path.join(MEM_DIR, name)
    if os.path.exists(path):
        write_text(path + ".bak", read_text(path))
        os.remove(path)


def new_file(name):
    name = name.strip()
    if not name:
        raise ValueError("名字不能为空")
    if not name.endswith(".md"):
        name += ".md"
    path = os.path.join(MEM_DIR, name)
    if os.path.exists(path):
        raise ValueError("同名文件已存在")
    write_text(path, build_fm([], [], "（待填写）", "project") +
               "在这里写这条记忆的内容。\n")
    return name


# ---------- HTTP ----------

class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _send(self, code, body, ctype="application/json; charset=utf-8"):
        if isinstance(body, str):
            body = body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path in ("/", "/index.html"):
            return self._send(200, read_text(UI), "text/html; charset=utf-8")
        if self.path == "/api/state":
            items, order = scan()
            idx = os.path.join(MEM_DIR, "MEMORY.md")
            return self._send(200, json.dumps({
                "items": items,
                "groups": order,
                "index": read_text(idx) if os.path.exists(idx) else "",
                "typeLabels": TYPE_LABEL,
            }, ensure_ascii=False))
        return self._send(404, "{}")

    def do_POST(self):
        n = int(self.headers.get("Content-Length", 0))
        try:
            req = json.loads(self.rfile.read(n).decode("utf-8"))
        except Exception:
            return self._send(400, json.dumps({"ok": False, "msg": "请求格式错误"}, ensure_ascii=False))
        try:
            act = req.get("act")
            if act == "save":
                fn = save_file(req["name"], req.get("desc", ""), req.get("type", "project"), req.get("body", ""))
                msg = "已保存 " + fn
            elif act == "delete":
                delete_file(req["name"])
                msg = "已删除 " + req["name"]
            elif act == "new":
                fn = new_file(req.get("name", ""))
                msg = "已新建 " + fn
            elif act == "saveindex":
                write_text(os.path.join(MEM_DIR, "MEMORY.md"), req.get("text", ""))
                msg = "索引已保存"
            elif act == "quit":
                def _bye():
                    threading.Timer(0.3, lambda: os._exit(0)).start()
                msg = "已退出"
                self._send(200, json.dumps({"ok": True, "msg": msg}, ensure_ascii=False))
                _bye()
                return
            else:
                raise ValueError("未知操作")
            return self._send(200, json.dumps({"ok": True, "msg": msg}, ensure_ascii=False))
        except Exception as e:
            return self._send(200, json.dumps({"ok": False, "msg": str(e)}, ensure_ascii=False))


def main():
    if not os.path.exists(MEM_DIR):
        print("找不到记忆目录：", MEM_DIR)
        input("按回车退出")
        return
    if not os.path.exists(UI):
        print("缺少界面文件：", UI)
        input("按回车退出")
        return
    url = "http://127.0.0.1:%d/" % PORT
    try:
        srv = ThreadingHTTPServer(("127.0.0.1", PORT), H)
    except OSError:
        # 端口已被占用（已经开着一个），直接打开页面即可
        print("记忆管理器已在运行，正在打开页面：", url)
        webbrowser.open(url)
        return
    threading.Timer(0.8, lambda: webbrowser.open(url)).start()
    print("记忆管理器已启动：", url)
    print("关闭这个窗口即可退出。")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
