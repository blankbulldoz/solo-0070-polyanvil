"""支持 ``python3 -m verification <command>`` 形式的入口。"""

from .runner import main

if __name__ == "__main__":
    raise SystemExit(main())
