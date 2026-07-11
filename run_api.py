"""Launch the TVTC report API.

Run with the `automation` conda env (it has selenium + fastapi):

    C:/Users/ebrah/anaconda3/envs/automation/python.exe run_api.py

On startup this force-closes all Chrome windows and opens the automation profile
(needed to release the profile lock). Then browse to http://127.0.0.1:8000/docs
"""
from __future__ import annotations

import uvicorn

from app.config import settings

if __name__ == "__main__":
    # reload=False: a reloader would spawn a second process and a second Chrome.
    uvicorn.run(
        "app.main:app",
        host=settings.host,
        port=settings.port,
        reload=False,
    )
