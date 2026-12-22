"""LightRAG 通义千问（Qwen / 阿里云百炼 DashScope）代码方式插入文档示例。

与 WebUI 的「上传文档」不同，本脚本演示如何**用代码直接调用 LightRAG**，
完成「插入文档 → 多模式检索」的完整闭环，可作为在自有服务中嵌入 LightRAG 的最小模板。

运行前：
1. 在项目根目录的 .env 中配置千问模型（见 README.zh-CN.md「关键配置」）：
       LLM_BINDING=openai
       LLM_BINDING_HOST=https://dashscope.aliyuncs.com/compatible-mode/v1
       LLM_BINDING_API_KEY=sk-你的Key
       LLM_MODEL=qwen-plus
       EMBEDDING_BINDING=openai
       EMBEDDING_BINDING_HOST=https://dashscope.aliyuncs.com/compatible-mode/v1
       EMBEDDING_BINDING_API_KEY=sk-你的Key
       EMBEDDING_MODEL=text-embedding-v3
       EMBEDDING_DIM=1024
2. 准备一份待入库的文本文件，默认读取 ./book.txt（可改为任意路径）。

运行方式（在项目根目录）：
    .venv/Scripts/python.exe examples/lightrag_qwen_demo.py
"""

import os
import asyncio
import inspect

from dotenv import load_dotenv

from lightrag import LightRAG, QueryParam
from lightrag.llm.openai import openai_complete_if_cache, openai_embed
from lightrag.utils import EmbeddingFunc

# 先加载项目根目录的 .env（不影响服务端，仅为本脚本提供密钥与模型名）
load_dotenv(dotenv_path=".env", override=False)

# 独立工作目录，避免与服务端 WebUI 的 rag_storage 数据混在一起
WORKING_DIR = "./qwen_demo_storage"

# 待入库的文本文件（可自行替换为任意路径）
BOOK_PATH = os.getenv("DEMO_BOOK_PATH", "./book.txt")


async def llm_model_func(
    prompt, system_prompt=None, history_messages=[], keyword_extraction=False, **kwargs
) -> str:
    """千问走 OpenAI 兼容端点：模型名与密钥均从 .env 读取。"""
    return await openai_complete_if_cache(
        os.getenv("LLM_MODEL", "qwen-plus"),
        prompt,
        system_prompt=system_prompt,
        history_messages=history_messages,
        api_key=os.getenv("LLM_BINDING_API_KEY"),
        base_url=os.getenv(
            "LLM_BINDING_HOST", "https://dashscope.aliyuncs.com/compatible-mode/v1"
        ),
        **kwargs,
    )


async def print_stream(stream):
    async for chunk in stream:
        if chunk:
            print(chunk, end="", flush=True)


async def main():
    rag = None
    try:
        # 初始化 RAG：LLM 用千问，Embedding 用 DashScope 的 text-embedding-v3
        rag = LightRAG(
            working_dir=WORKING_DIR,
            llm_model_func=llm_model_func,
            embedding_func=EmbeddingFunc(
                embedding_dim=int(os.getenv("EMBEDDING_DIM", "1024")),
                max_token_size=int(os.getenv("MAX_EMBED_TOKENS", "8192")),
                func=openai_embed.func,
            ),
        )
        await rag.initialize_storages()

        # 读取文档并以代码方式插入（等价于 WebUI 的上传 + 入库）
        with open(BOOK_PATH, "r", encoding="utf-8") as f:
            await rag.ainsert(f.read())
        print(f"已插入文档：{BOOK_PATH}\n")

        # 依次用四种检索模式查询，展示 naive/local/global/hybrid 的区别
        question = "这个故事的核心主题是什么？"
        for mode in ["naive", "local", "global", "hybrid"]:
            print(f"\n===================== 查询模式：{mode} =====================")
            resp = await rag.aquery(
                question, param=QueryParam(mode=mode, stream=True)
            )
            if inspect.isasyncgen(resp):
                await print_stream(resp)
            else:
                print(resp)
            print()

    except Exception as e:
        print(f"发生错误：{e}")
    finally:
        if rag:
            await rag.finalize_storages()


if __name__ == "__main__":
    asyncio.run(main())
    print("\nDone!")
