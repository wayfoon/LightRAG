# 千问模型代码方式插入文档示例

本文说明如何使用**代码方式**（而非 WebUI 的「上传」按钮）向 LightRAG 插入文档，并完成多模式检索。对应脚本为 `examples/lightrag_qwen_demo.py`。

## 背景：WebUI 上传 vs 代码插入

LightRAG 提供两种入库方式，结果等价、适用场景不同：

| 方式 | 入口 | 适用场景 |
| --- | --- | --- |
| WebUI 上传 | 浏览器访问 `http://127.0.0.1:9621/webui/`，点「上传」或拖拽文件 | 人工试用、快速验证、非技术人员 |
| 代码插入 | 调用 `rag.ainsert(text)` | 程序化批量入库、嵌入自有服务、定时任务 |

WebUI 的「上传」按钮本质上也是调用服务端 `POST /documents/upload` 接口，最终走同一条入库流水线（解析 → 分块 → 抽取实体关系 → 写入存储）。代码插入则是直接使用 Python SDK 的 `LightRAG` 类，跳过 HTTP 层，适合在业务代码里集成。

## 前置配置

在项目根目录 `.env` 中配置千问（阿里云百炼 / DashScope）模型，至少需要以下字段：

```bash
LLM_BINDING=openai
LLM_BINDING_HOST=https://dashscope.aliyuncs.com/compatible-mode/v1
LLM_BINDING_API_KEY=sk-你的Key
LLM_MODEL=qwen-plus

EMBEDDING_BINDING=openai
EMBEDDING_BINDING_HOST=https://dashscope.aliyuncs.com/compatible-mode/v1
EMBEDDING_BINDING_API_KEY=sk-你的Key
EMBEDDING_MODEL=text-embedding-v3
EMBEDDING_DIM=1024
```

说明：

- 千问走 OpenAI 兼容协议，`LLM_BINDING` 用 `openai`，通过 `LLM_BINDING_HOST` 指向 DashScope 兼容端点即可，无需专用绑定。
- 端点分两种：经典端点 `https://dashscope.aliyuncs.com/compatible-mode/v1`；2026 年起百炼也提供带 WorkspaceId 的新端点（如 `https://{WorkspaceId}.cn-beijing.maas.aliyuncs.com/compatible-mode/v1`），二者二选一。
- LLM 模型可选 `qwen-max`（旗舰）、`qwen-plus`（推荐，性能/成本均衡）、`qwen-flash`（低价低延迟）。
- Embedding 用 `text-embedding-v3`（维度 1024）；如用 `text-embedding-v4`，需把 `EMBEDDING_DIM` 改为 2048。

## 运行步骤

1. 准备一份待入库的文本文件，默认读取项目根目录的 `book.txt`，也可用环境变量指定：`DEMO_BOOK_PATH=你的文件路径`。
2. 在项目根目录执行：

```bash
.venv/Scripts/python.exe examples/lightrag_qwen_demo.py
```

脚本会依次执行：初始化 → 插入文档 → 用 `naive` / `local` / `global` / `hybrid` 四种模式查询同一问题，并在控制台打印结果，方便对比各检索模式的差异。

## 与 WebUI 数据的关系

脚本使用独立工作目录 `./qwen_demo_storage`，与 WebUI 服务端的 `rag_storage` 互不影响，避免两种入库方式的数据相互覆盖。
