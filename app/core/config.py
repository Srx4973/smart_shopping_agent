"""
【全局配置模块】
负责加载环境变量以及维护全局常量。
"""

import os
from dotenv import load_dotenv

load_dotenv()

GLM_API_KEY = os.getenv("QIAN_WEN_API_KEY")
MODEL_NAME = "deepseek-v4.1-flash"
MODEL_URL = "https://maas.qianwenaiapi.com/compatible-mode/v1/chat/completions"

#获取实时商品数据
TAOBAO_API_URL = "https://api.justoneapi.com"
JO_API_KEY = os.getenv("JO_API_KEY")

