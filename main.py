
import sys
from pathlib import Path

from chatgpt import ChatGPT


PROMPT_FILE = Path("prompt.md")
OUTPUT_FILE = Path("OUTPUT.txt")


def read_lines(path):

    path = Path(path)

    if not path.is_file():
        raise FileNotFoundError(f"文件不存在：{path}")

    return path.read_text(
        encoding="utf-8-sig"
    ).splitlines()


def append_output(answer):

    with OUTPUT_FILE.open(
        "a",
        encoding="utf-8",
        newline="\n"
    ) as f:

        f.write(answer.rstrip("\r\n"))
        f.write("\n")


def main():

    # --------------------------------------------------
    # 命令行参数
    # --------------------------------------------------

    if len(sys.argv) != 4:

        print(
            "用法：python main.py EN.txt ZH.txt 开始行数"
        )

        sys.exit(1)

    file1 = Path(sys.argv[1])
    file2 = Path(sys.argv[2])

    try:
        start_line = int(sys.argv[3])
    except ValueError:
        raise ValueError("开始行数必须是整数。")

    if start_line < 1:
        raise ValueError("开始行数必须从 1 开始。")

    # --------------------------------------------------
    # 读取文件
    # --------------------------------------------------

    lines1 = read_lines(file1)
    lines2 = read_lines(file2)

    if len(lines1) != len(lines2):

        raise ValueError(
            f"两个文件行数不一致："
            f"{file1}={len(lines1)}，"
            f"{file2}={len(lines2)}"
        )

    if start_line > len(lines1) and len(lines1) > 0:
        raise ValueError("开始行数超过文件总行数。")

    if not PROMPT_FILE.is_file():
        raise FileNotFoundError("当前目录没有 prompt.md。")

    prompt = PROMPT_FILE.read_text(encoding="utf-8-sig")

    # --------------------------------------------------
    # 连接 ChatGPT
    # --------------------------------------------------

    chatgpt = ChatGPT()

    try:

        print("正在发送初始 prompt.md……")

        # 发送 prompt，忽略回答内容
        chatgpt.ask(prompt)

        print("Prompt 已发送，开始逐行处理。\n")

        # --------------------------------------------------
        # 逐行处理
        # --------------------------------------------------

        for index in range(start_line - 1, len(lines1)):

            line_number = index + 1

            text1 = lines1[index]
            text2 = lines2[index]

            print(f"当前处理行数：{line_number}")

            # --------------------------------------------------
            # 章节分隔符
            # --------------------------------------------------

            if not text1.strip() or not text2.strip():

                print("    章节分隔符，开启新对话。")

                chatgpt.new_chat()

                print("    正在重新发送 prompt.md……")

                chatgpt.ask(prompt)

                print("    Prompt 已重新发送。\n")

                continue

            # --------------------------------------------------
            # 组合两行输入
            # --------------------------------------------------

            message = text1 + "\n" + text2

            # --------------------------------------------------
            # 请求 ChatGPT
            # --------------------------------------------------

            response = chatgpt.ask(message)

            # --------------------------------------------------
            # 保存回答
            # --------------------------------------------------

            append_output(response)

            # --------------------------------------------------
            # 比较原文与回答
            # --------------------------------------------------

            original = text2.strip()
            result = response.strip()

            if result == original:

                print("    无修改（完全一致）")

            else:

                print(f"    原文：{original}")
                print(f"    修改：{result}")

            print()

        print("全部处理完成。")
        print(f"输出文件：{OUTPUT_FILE.resolve()}")

    finally:
        chatgpt.close()


if __name__ == "__main__":
    try:
        main()

    except KeyboardInterrupt:
        print("\n用户中断程序。")

    except Exception as e:
        print(f"\n程序错误：{e}")
        sys.exit(1)
