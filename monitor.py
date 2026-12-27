
import base64
import json
import re
import time
from pathlib import Path

import requests
import websocket


DEBUG_PORT = 9222
RAW_FILE = Path("debug_response.bin")
TEXT_FILE = Path("debug_response_decoded.txt")


class ChatGPTMonitor:

    def __init__(self):
        self.ws = None
        self.command_id = 0
        self.pending = {}
        self.requests = {}

    # --------------------------------------------------
    # Chrome CDP
    # --------------------------------------------------

    def connect(self):

        tabs = requests.get(
            f"http://127.0.0.1:{DEBUG_PORT}/json",
            timeout=5
        ).json()

        target = next(
            (
                tab for tab in tabs
                if tab.get("type") == "page"
                and "chatgpt.com" in tab.get("url", "")
            ),
            None
        )

        if not target:
            raise RuntimeError("没有找到 ChatGPT 标签页。")

        self.ws = websocket.create_connection(
            target["webSocketDebuggerUrl"],
            timeout=1,
            suppress_origin=True
        )

        self.send("Network.enable")

        print("已连接 ChatGPT Chrome 标签页。")

    def send(self, method, params=None):

        self.command_id += 1
        command_id = self.command_id

        self.ws.send(json.dumps({
            "id": command_id,
            "method": method,
            "params": params or {}
        }))

        return command_id

    def receive(self, timeout=1):

        try:
            self.ws.settimeout(timeout)
            raw = self.ws.recv()

            if not raw:
                return None

            return json.loads(raw)

        except websocket.WebSocketTimeoutException:
            return None

    # --------------------------------------------------
    # Base64 解码
    # --------------------------------------------------

    @staticmethod
    def decode_base64(data):

        if not data:
            return b""

        return base64.b64decode(data)

    # --------------------------------------------------
    # 初始化
    # --------------------------------------------------

    def reset(self):

        self.pending.clear()
        self.requests.clear()

    # --------------------------------------------------
    # CDP 事件
    # --------------------------------------------------

    def handle_event(self, message):

        method = message.get("method")
        params = message.get("params", {})

        if method == "Network.responseReceived":

            response = params.get("response", {})
            url = response.get("url", "")
            mime = response.get("mimeType", "")

            if (
                "/backend-api/f/conversation" in url
                and mime.startswith("text/event-stream")
            ):

                request_id = params["requestId"]

                self.requests[request_id] = {
                    "body": bytearray(),
                    "early_chunks": [],
                    "ready": False,
                    "finished": False,
                    "failed": False,
                }

                print("已发现 ChatGPT 响应流。")

                command_id = self.send(
                    "Network.streamResourceContent",
                    {"requestId": request_id}
                )

                self.pending[command_id] = request_id

        elif method == "Network.dataReceived":

            request_id = params.get("requestId")
            request = self.requests.get(request_id)

            if request:

                encoded = params.get("data", "")

                if encoded:

                    try:
                        chunk = self.decode_base64(encoded)
                    except Exception as e:
                        print("响应数据 Base64 解码失败：", e)
                        return

                    if request["ready"]:
                        request["body"].extend(chunk)
                    else:
                        request["early_chunks"].append(chunk)

                    total = (
                        len(request["body"])
                        + sum(
                            len(x)
                            for x in request["early_chunks"]
                        )
                    )

                    print(f"收到响应数据，累计 {total} 字节。")

        elif method == "Network.loadingFinished":

            request_id = params.get("requestId")

            if request_id in self.requests:
                self.requests[request_id]["finished"] = True
                print("响应流传输结束。")

        elif method == "Network.loadingFailed":

            request_id = params.get("requestId")

            if request_id in self.requests:
                self.requests[request_id]["failed"] = True
                print("响应流连接结束。")

    # --------------------------------------------------
    # CDP 命令响应
    # --------------------------------------------------

    def handle_response(self, message):

        command_id = message.get("id")

        if command_id not in self.pending:
            return

        request_id = self.pending.pop(command_id)
        request = self.requests.get(request_id)

        if not request:
            return

        if "error" in message:
            request["ready"] = True
            print("读取初始缓存失败。")
            return

        encoded = message.get(
            "result", {}
        ).get("bufferedData", "")

        try:
            initial = self.decode_base64(encoded)
        except Exception as e:
            request["ready"] = True
            print("初始缓存解码失败：", e)
            return

        request["body"].extend(initial)

        for chunk in request["early_chunks"]:
            request["body"].extend(chunk)

        request["early_chunks"].clear()
        request["ready"] = True

        print(f"初始缓存解码后: {len(initial)} 字节。")

    # --------------------------------------------------
    # SSE 解析
    # --------------------------------------------------

    def parse_sse(self, raw):

        text = raw.decode("utf-8", errors="replace")

        answer = ""
        completed = False
        delta_count = 0

        blocks = re.split(r"\r?\n\r?\n", text)

        for block in blocks:

            if not block.strip():
                continue

            event = None
            data_lines = []

            for line in block.splitlines():

                if line.startswith("event:"):
                    event = line[6:].strip()

                elif line.startswith("data:"):
                    data_lines.append(line[5:].lstrip())

            if event != "delta":
                continue

            data = "\n".join(data_lines)

            if not data or data == "[DONE]":
                continue

            try:
                obj = json.loads(data)
            except json.JSONDecodeError:
                continue

            delta_count += 1
            v = obj.get("v")

            # 初始消息
            if isinstance(v, dict):

                message = v.get("message", {})

                if message.get("author", {}).get("role") == "assistant":

                    parts = message.get(
                        "content", {}
                    ).get("parts", [])

                    if parts and isinstance(parts[0], str):
                        answer = parts[0]

                    if message.get("end_turn") is True:
                        completed = True

            # 增量 Patch
            elif isinstance(v, list):

                for patch in v:

                    path = patch.get("p")
                    operation = patch.get("o")
                    value = patch.get("v")

                    if path == "/message/content/parts/0":

                        if operation == "append":
                            if isinstance(value, str):
                                answer += value

                        elif operation == "replace":
                            if isinstance(value, str):
                                answer = value

                        elif operation == "remove":
                            answer = ""

                    elif path == "/message/end_turn":

                        if value is True:
                            completed = True

        return answer, completed, delta_count

    # --------------------------------------------------
    # 保存文件
    # --------------------------------------------------

    def save_response(self, raw):

        RAW_FILE.write_bytes(raw)

        TEXT_FILE.write_text(
            raw.decode("utf-8", errors="replace"),
            encoding="utf-8"
        )

        print(f"原始响应已保存: {RAW_FILE}")
        print(f"文本响应已保存: {TEXT_FILE}")

    # --------------------------------------------------
    # 等待回答
    # --------------------------------------------------

    def wait_for_answer(self, timeout=180):

        start = time.time()

        print("等待 ChatGPT 最终回答……")

        while time.time() - start < timeout:

            message = self.receive(timeout=1)

            if message:

                if "method" in message:
                    self.handle_event(message)

                elif "id" in message:
                    self.handle_response(message)

            for request in self.requests.values():

                if not request["ready"]:
                    continue

                raw = bytes(request["body"])

                if not raw:
                    continue

                answer, completed, count = self.parse_sse(raw)

                if completed and answer.strip():

                    self.save_response(raw)

                    print(f"识别到 {count} 个 delta 事件。")
                    print("回答完成。")

                    return answer

                if request["failed"] or request["finished"]:

                    self.save_response(raw)

                    print(f"识别到 {count} 个 delta 事件。")

                    if answer.strip():
                        print("响应流结束，返回已捕获的回答。")
                        return answer

                    raise RuntimeError(
                        "响应流结束，但没有提取到回答正文。"
                        "请检查 debug_response_decoded.txt。"
                    )

        for request in self.requests.values():
            self.save_response(bytes(request["body"]))

        raise TimeoutError("等待 ChatGPT 回答超时。")

    # --------------------------------------------------
    # 入口
    # --------------------------------------------------

    def ask(self, timeout=180):

        self.reset()

        print("请在 Chrome 中发送一条新的 ChatGPT 消息。")

        return self.wait_for_answer(timeout)

    def close(self):

        if self.ws:
            self.ws.close()
            self.ws = None


if __name__ == "__main__":

    monitor = ChatGPTMonitor()

    try:
        monitor.connect()

        answer = monitor.ask()

        print("\n========== ChatGPT 最终回答 ==========\n")
        print(answer)

    except Exception as e:
        print(f"\n错误：{e}")

    finally:
        monitor.close()
