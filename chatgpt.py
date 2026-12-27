
import json
import time

from monitor import ChatGPTMonitor


class ChatGPT:

    def __init__(self):
        self.monitor = ChatGPTMonitor()
        self.monitor.connect()

    # --------------------------------------------------
    # CDP 命令
    # --------------------------------------------------

    def cdp_command(self, method, params=None, timeout=15):

        command_id = self.monitor.send(
            method,
            params or {}
        )

        start = time.time()

        while time.time() - start < timeout:

            message = self.monitor.receive(timeout=1)

            if not message:
                continue

            if message.get("id") == command_id:

                if "error" in message:
                    raise RuntimeError(
                        f"CDP 命令失败：{message['error']}"
                    )

                return message.get("result", {})

            if "method" in message:
                self.monitor.handle_event(message)

            elif "id" in message:
                self.monitor.handle_response(message)

        raise TimeoutError(f"CDP 命令超时：{method}")

    # --------------------------------------------------
    # JavaScript
    # --------------------------------------------------

    def evaluate(self, expression, timeout=15):

        result = self.cdp_command(
            "Runtime.evaluate",
            {
                "expression": expression,
                "returnByValue": True,
                "awaitPromise": True
            },
            timeout
        )

        if "exceptionDetails" in result:
            raise RuntimeError("网页 JavaScript 执行失败。")

        return result.get("result", {}).get("value")

    # --------------------------------------------------
    # 定位输入框
    # --------------------------------------------------

    def focus_editor(self):

        expression = """
        (() => {

            const selectors = [
                '#prompt-textarea',
                '[contenteditable="true"][data-testid="prompt-textarea"]',
                '[contenteditable="true"]',
                'textarea'
            ];

            for (const selector of selectors) {

                const elements = [
                    ...document.querySelectorAll(selector)
                ];

                const editor = elements.find(el => {

                    const rect = el.getBoundingClientRect();
                    const style = getComputedStyle(el);

                    return (
                        rect.width > 0 &&
                        rect.height > 0 &&
                        style.visibility !== 'hidden' &&
                        style.display !== 'none'
                    );
                });

                if (editor) {

                    editor.focus();

                    return JSON.stringify({
                        result: "OK",
                        selector: selector,
                        tag: editor.tagName,
                        contentEditable:
                            editor.getAttribute("contenteditable"),
                        visible: true
                    });
                }
            }

            return JSON.stringify({
                result: "EDITOR_NOT_FOUND"
            });

        })()
        """

        result = self.evaluate(expression)
        info = json.loads(result)

        if info.get("result") != "OK":
            raise RuntimeError(
                "没有找到可见的 ChatGPT 输入框。"
            )

        print("输入框定位：", info)

    # --------------------------------------------------
    # 输入文本
    # --------------------------------------------------

    def type_text(self, text):

        self.focus_editor()

        # 全选现有内容
        self.cdp_command(
            "Input.dispatchKeyEvent",
            {
                "type": "keyDown",
                "key": "a",
                "code": "KeyA",
                "modifiers": 2
            }
        )

        self.cdp_command(
            "Input.dispatchKeyEvent",
            {
                "type": "keyUp",
                "key": "a",
                "code": "KeyA",
                "modifiers": 2
            }
        )

        # 插入文本
        self.cdp_command(
            "Input.insertText",
            {
                "text": text
            }
        )

        time.sleep(0.5)

    # --------------------------------------------------
    # 诊断输入框和按钮
    # --------------------------------------------------

    def diagnose_page(self):

        expression = """
        (() => {

            const editors = [
                ...document.querySelectorAll(
                    '#prompt-textarea, [contenteditable="true"], textarea'
                )
            ];

            const editorInfo = editors.map(el => {

                const rect = el.getBoundingClientRect();

                return {
                    tag: el.tagName,
                    id: el.id,
                    testId: el.getAttribute("data-testid"),
                    contentEditable:
                        el.getAttribute("contenteditable"),
                    visible: rect.width > 0 && rect.height > 0,
                    focused: document.activeElement === el,
                    text: (
                        el.innerText ||
                        el.value ||
                        el.textContent ||
                        ""
                    ).slice(0, 250)
                };
            });

            const buttons = [
                ...document.querySelectorAll("button")
            ].map(button => {

                const rect = button.getBoundingClientRect();

                return {
                    text: (button.innerText || "").trim(),
                    ariaLabel: button.getAttribute("aria-label"),
                    testId: button.getAttribute("data-testid"),
                    disabled: button.disabled,
                    visible: rect.width > 0 && rect.height > 0
                };

            }).filter(b =>
                b.visible &&
                (b.ariaLabel || b.testId || b.text)
            );

            return JSON.stringify({

                activeElement: {
                    tag: document.activeElement?.tagName,
                    id: document.activeElement?.id,
                    testId: document.activeElement?.getAttribute(
                        "data-testid"
                    )
                },

                editors: editorInfo,
                buttons: buttons

            });

        })()
        """

        result = self.evaluate(expression)
        info = json.loads(result)

        print("\n========== 页面诊断 ==========")

        print("\n当前焦点：")
        print(info.get("activeElement"))

        print("\n输入框：")
        for editor in info.get("editors", []):
            print(editor)

        print("\n可见按钮：")
        for button in info.get("buttons", []):
            print(button)

        print("================================\n")

        return info

    # --------------------------------------------------
    # 等待发送按钮
    # --------------------------------------------------

    def wait_for_send_button(self, timeout=180):

        print("等待 ChatGPT 可以发送消息……")

        start = time.time()
        last_status = None

        while time.time() - start < timeout:

            expression = """
            (() => {

                const buttons = [
                    ...document.querySelectorAll("button")
                ];

                const visible = button => {

                    const rect = button.getBoundingClientRect();
                    const style = getComputedStyle(button);

                    return (
                        rect.width > 0 &&
                        rect.height > 0 &&
                        style.visibility !== 'hidden' &&
                        style.display !== 'none'
                    );
                };

                const sendButton = buttons.find(button => {

                    const label = (
                        button.getAttribute("aria-label") || ""
                    ).toLowerCase();

                    const testid = (
                        button.getAttribute("data-testid") || ""
                    ).toLowerCase();

                    return (
                        visible(button) &&
                        (
                            label === "send" ||
                            testid.includes("send")
                        )
                    );
                });

                const stopButton = buttons.find(button => {

                    const label = (
                        button.getAttribute("aria-label") || ""
                    ).toLowerCase();

                    const testid = (
                        button.getAttribute("data-testid") || ""
                    ).toLowerCase();

                    return (
                        visible(button) &&
                        (
                            label === "stop" ||
                            testid.includes("stop")
                        )
                    );
                });

                if (sendButton && !sendButton.disabled) {
                    return "READY";
                }

                if (stopButton) {
                    return "GENERATING";
                }

                if (sendButton && sendButton.disabled) {
                    return "DISABLED";
                }

                return "WAITING";

            })()
            """

            status = self.evaluate(expression)

            if status != last_status:
                print("当前状态：", status)
                last_status = status

            if status == "READY":
                print("发送按钮已就绪。")
                return

            time.sleep(1)

        raise TimeoutError(
            f"等待发送按钮超时（{timeout} 秒）。"
            "请检查 ChatGPT 页面状态。"
        )

    # --------------------------------------------------
    # 点击发送
    # --------------------------------------------------

    def click_send_button(self):

        expression = """
        (() => {

            const buttons = [
                ...document.querySelectorAll("button")
            ];

            const button = buttons.find(button => {

                const rect = button.getBoundingClientRect();
                const style = getComputedStyle(button);

                const label = (
                    button.getAttribute("aria-label") || ""
                ).toLowerCase();

                const testid = (
                    button.getAttribute("data-testid") || ""
                ).toLowerCase();

                return (
                    rect.width > 0 &&
                    rect.height > 0 &&
                    style.visibility !== 'hidden' &&
                    style.display !== 'none' &&
                    (
                        label === "send" ||
                        testid.includes("send")
                    )
                );
            });

            if (!button) {
                return "BUTTON_NOT_FOUND";
            }

            if (button.disabled) {
                return "BUTTON_DISABLED";
            }

            button.click();

            return "OK";

        })()
        """

        result = self.evaluate(expression)

        if result != "OK":
            raise RuntimeError(
                f"无法发送消息：{result}"
            )

        print("消息已点击发送。")

    # --------------------------------------------------
    # 发送文本
    # --------------------------------------------------

    def _submit_text(self, text):

        self.type_text(text)

        # 输出诊断信息，但不依赖诊断结果判断按钮
        self.diagnose_page()

        # 等待上一条回答结束，直到 Send 按钮出现
        self.wait_for_send_button(timeout=180)

        # 点击发送
        self.click_send_button()

        time.sleep(0.5)

    # --------------------------------------------------
    # 发送并等待回答
    # --------------------------------------------------

    def ask(self, text, timeout=180):

        self.monitor.reset()

        self._submit_text(text)

        return self.monitor.wait_for_answer(timeout)

    # --------------------------------------------------
    # 新建对话
    # --------------------------------------------------

    def new_chat(self):

        expression = """
        (() => {

            const buttons = [
                ...document.querySelectorAll("button")
            ];

            const button = buttons.find(button =>
                button.getAttribute("aria-label") === "New chat"
            );

            if (!button) {
                return "NEW_CHAT_BUTTON_NOT_FOUND";
            }

            button.click();

            return "OK";

        })()
        """

        result = self.evaluate(expression)

        if result != "OK":
            raise RuntimeError(
                f"无法开启新对话：{result}"
            )

        time.sleep(1.5)

    # --------------------------------------------------
    # 关闭
    # --------------------------------------------------

    def close(self):

        self.monitor.close()


if __name__ == "__main__":

    chatgpt = ChatGPT()

    try:

        answer = chatgpt.ask("测试消息")
        print(answer)

    finally:

        chatgpt.close()
