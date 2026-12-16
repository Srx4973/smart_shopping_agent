"""
【全局配置模块】
负责加载环境变量以及维护全局常量。
"""

import os
from dotenv import load_dotenv

load_dotenv()

GLM_API_KEY = os.getenv("ZHI_PU_API_KEY")
MODEL_NAME = os.getenv("MODEL_NAME", "GLM-4-Flash-250414")
MODEL_URL = os.getenv("MODEL_URL","https://open.bigmodel.cn/api/paas/v4/chat/completions")


TAOBAO_API_URL = os.getenv("TAOBAO_API_URL", "https://api.justoneapi.com")
JO_API_KEY = os.getenv("JO_API_KEY")

FETCHER_MODE = os.getenv("FETCHER_MODE", "mock")
