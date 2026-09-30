#!/usr/bin/env python3
"""R6B 手写假 SMTP 服务器：记录协议序列与 DATA 内容，按场景返回不同响应。

用法: r6b_smtp_stub.py <scenario> <port> <transcript_path> [certfile keyfile]
场景: normal | no_starttls | rcpt550 | mail550 | data550 | silent_after_ehlo | tls | tls_wrongname | tls_untrusted

TLS 场景按真实客户端行为建模：客户端在 STARTTLS 后会 **关掉原连接、另开一条 TCP** 做握手，
所以本 stub 会 accept 第二条连接并直接在其上做 TLS 握手（不再发 220 问候）。
"""
import json
import socket
import ssl
import sys
import time

SCENARIO = sys.argv[1]
PORT = int(sys.argv[2])
OUT = sys.argv[3]
CERT = sys.argv[4] if len(sys.argv) > 4 else None
KEY = sys.argv[5] if len(sys.argv) > 5 else None

T = {"scenario": SCENARIO, "port": PORT, "events": [], "data": None, "tls": False,
     "connections": 0, "handshake_error": None}


def rec(kind, text):
    T["events"].append([kind, text])
    with open(OUT, "w", encoding="utf-8") as fh:
        json.dump(T, fh, ensure_ascii=False, indent=1)


class Sess:
    def __init__(self, conn):
        self.conn = conn
        self.f = conn.makefile("rwb", buffering=0)

    def send(self, line):
        rec("S", line)
        self.f.write((line + "\r\n").encode())
        self.f.flush()

    def readline(self):
        try:
            raw = self.f.readline()
        except Exception as exc:
            rec("E", f"read error {type(exc).__name__}: {exc}")
            return None
        if not raw:
            rec("C", "<EOF>")
            return None
        line = raw.decode("utf-8", "replace").rstrip("\r\n")
        rec("C", line)
        return line


def dialogue(sess, allow_starttls, greeting=True):
    """返回 'STARTTLS_REQUESTED' / 'DONE' / 'ABORT'。"""
    if greeting:
        sess.send("220 r6b-stub ESMTP")
    while True:
        line = sess.readline()
        if line is None:
            return "ABORT"
        upper = line.upper()
        if upper.startswith(("EHLO", "HELO")):
            if allow_starttls and CERT:
                sess.send("250-r6b-stub")
                sess.send("250-STARTTLS")
                sess.send("250 SIZE 1048576")
                cont = sess.readline()
                if cont and cont.upper().startswith("STARTTLS"):
                    sess.send("220 ready to start TLS")
                    return "STARTTLS_REQUESTED"
                rec("E", "客户端在 STARTTLS 广告后没有请求 STARTTLS")
                return "ABORT"
            sess.send("250-r6b-stub")
            sess.send("250 SIZE 1048576")
            continue
        if upper.startswith("AUTH LOGIN"):
            sess.send("334 VXNlcm5hbWU6")
            sess.readline()
            sess.send("334 UGFzc3dvcmQ6")
            sess.readline()
            sess.send("235 ok")
            continue
        if upper.startswith("MAIL FROM"):
            if SCENARIO == "mail550":
                sess.send("550 5.7.1 CANARY-SMTP-TEXT mail rejected")
                continue
            if SCENARIO == "silent_after_ehlo":
                time.sleep(40)
                rec("E", "silent_after_ehlo: 客户端在 MAIL FROM 之后超时了（服务器一直不回）")
                return "ABORT"
            sess.send("250 ok")
            continue
        if upper.startswith("RCPT TO"):
            if SCENARIO == "rcpt550":
                sess.send("550 5.1.1 CANARY-SMTP-TEXT no such user")
                continue
            sess.send("250 ok")
            continue
        if upper == "DATA":
            sess.send("354 end with .")
            body = []
            while True:
                dl = sess.readline()
                if dl is None:
                    return "ABORT"
                if dl == ".":
                    break
                body.append(dl)
            T["data"] = "\n".join(body)
            if SCENARIO == "data550":
                sess.send("554 5.7.0 CANARY-SMTP-TEXT content rejected")
                continue
            sess.send("250 2.0.0 queued")
            continue
        if upper == "QUIT":
            sess.send("221 bye")
            return "DONE"
        sess.send("500 unrecognized")


def main():
    srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    srv.bind(("127.0.0.1", PORT))
    srv.listen(4)
    srv.settimeout(30)
    tls_mode = SCENARIO.startswith("tls")
    try:
        while True:
            try:
                conn, _ = srv.accept()
            except socket.timeout:
                rec("E", "30s 内没有新连接")
                return
            T["connections"] += 1
            rec("N", f"connection #{T['connections']}")
            if tls_mode and T["connections"] == 2:
                ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
                ctx.load_cert_chain(CERT, KEY)
                try:
                    conn = ctx.wrap_socket(conn, server_side=True)
                    T["tls"] = True
                    T["negotiated"] = conn.version()
                    rec("N", f"TLS 握手成功 {conn.version()}")
                except Exception as exc:
                    T["handshake_error"] = f"{type(exc).__name__}: {exc}"
                    rec("E", f"TLS 握手失败 {T['handshake_error']}")
                    conn.close()
                    return
                st = dialogue(Sess(conn), allow_starttls=False, greeting=False)
                rec("N", f"tls 后对话结束: {st}")
                return
            sess = Sess(conn)
            st = dialogue(sess, allow_starttls=tls_mode)
            if st == "STARTTLS_REQUESTED":
                try:
                    conn.close()
                except Exception:
                    pass
                continue  # 等客户端的第二条连接
            rec("N", f"对话结束: {st}")
            return
    finally:
        try:
            srv.close()
        except Exception:
            pass


if __name__ == "__main__":
    main()
