# -*- coding: utf-8 -*-
from __future__ import annotations
import os
from waitress import serve
from app_factory import create_app

PORT = int(os.environ.get("WAXCOMB_PORT") or "13600")


def main() -> None:
    app = create_app()
    serve(app, host="0.0.0.0", port=PORT, threads=8)


if __name__ == "__main__":
    main()
