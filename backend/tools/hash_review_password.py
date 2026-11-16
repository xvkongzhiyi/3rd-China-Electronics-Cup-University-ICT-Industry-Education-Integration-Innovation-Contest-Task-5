from __future__ import annotations

from getpass import getpass
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.auth import hash_password


def main() -> None:
    first = getpass("请输入 reviewer 网站密码（至少 12 个字符）: ")
    second = getpass("请再次输入: ")
    if first != second:
        raise SystemExit("两次输入不一致")
    try:
        print(hash_password(first))
    except ValueError as exc:
        raise SystemExit(str(exc)) from exc


if __name__ == "__main__":
    main()
