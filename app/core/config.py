"""
【全局配置模块】
负责加载环境变量以及维护全局常量。
"""

import os
from dotenv import load_dotenv

load_dotenv()

GLM_API_KEY = os.getenv("GUI_JI_API_KEY")
MODEL_NAME = "Qwen/Qwen2.5-7B-Instruct"
MODEL_URL = "https://api.siliconflow.cn/v1/chat/completions"
