# 🚀 LightRAG 中文说明

**语言**：简体中文 ｜ [English](./README.md)

![Version](https://img.shields.io/badge/version-1.5.9-1A73E8)

![Python](https://img.shields.io/badge/python-%3E%3D3.11-26C9FF)

![License](https://img.shields.io/badge/license-MIT-34A853)

![Upstream](https://img.shields.io/badge/upstream-HKUDS%2FLightRAG-5F6368)

> **一句话定位**：LightRAG 不是 Naive RAG，而是由 LLM 抽取实体关系构建知识图谱、查询时图谱与原文双路召回的图增强 RAG。本分支在此基础上落地供应链金融审单 Agent 知识图谱，用于审单风险识别。

本仓库是上游 [HKUDS/LightRAG](https://github.com/HKUDS/LightRAG) 的个人维护分支（MIT 协议），当前代码对应上游 v1.5.9。本文所有数量、端口、版本号均以本仓库源码为准。

### 效果预览

以下为本仓库实际运行的供应链金融保理审单场景：9 份单据完成入库，图谱含 82 个节点、89 条关系，可检索出重复转让疑点等风险项。

|                     审单文档入库                    |                       审单知识图谱                      |
| :-------------------------------------------: | :-----------------------------------------------: |
| ![审单文档管理界面](docs/images/review-documents.png) | ![审单知识图谱](docs/images/review-knowledge-graph.png) |

## 目录

- [核心机制](#核心机制)
- [能力与组件](#能力与组件)
- [快速开始](#快速开始)
- [架构与源码导览](#架构与源码导览)
- [关键配置](#关键配置)
- [维护工具](#维护工具)
- [开发与测试](#开发与测试)
- [常见问题与排错](#常见问题与排错)
- [与原版的关系](#与原版的关系)
- [口径说明](#口径说明)

## 核心机制

### 入库：先建图，再落库

1. **解析**：根据文件后缀和 `LIGHTRAG_PARSER` 规则选择解析引擎（`native` / `legacy` / `mineru` / `docling`），产出正文、表格、图片引用等结构化内容。
2. **分块**：按 `F` / `R` / `V` / `P` 或自定义 `C` 策略切分文本块，记录块与章节标题的归属关系。
3. **抽取**：对每个文本块调用抽取角色 LLM，输出实体（名称、类型、描述）、关系（源、目标、关键词、描述）和块级摘要。
4. **合并**：同一实体或关系跨块出现时，由合并阶段做摘要式去重，超过 `MAX_SOURCE_IDS_PER_RELATION` 等上限后按策略停止追加描述。
5. **落库**：实体与关系写入图存储，实体/关系/块的向量写入向量存储，块正文与抽取缓存写入 KV 存储，文档状态写入文档状态存储，同时维护块到知识图谱的反向索引（用于按文档过滤查询）。

删除文档时，系统借助入库阶段留下的 LLM 缓存重建受影响的实体与关系，无需整库重跑。

### 查询：图谱 + 原文双路召回

1. 从问题中抽取高层关键词与低层关键词；
2. 按查询模式分别召回：图谱侧的实体邻域、关系链，或原文侧的向量相似块；
3. 按 `MAX_ENTITY_TOKENS`、`MAX_RELATION_TOKENS`、`MAX_TOTAL_TOKENS` 裁剪上下文，可选经 Rerank 重排；
4. 拼装提示词交给查询角色 LLM 生成答案，返回内容、引用来源与检索上下文。

## 能力与组件

数量以源码为准，与上游说明不一致的地方见[口径说明](#口径说明)。

| 维度       | 数量                                      | 出处                                     |
| -------- | --------------------------------------- | -------------------------------------- |
| 查询模式     | 5 种                                     | `lightrag/api/routers/query_routes.py` |
| 业务存储类型   | 4 类（KV / 图 / 向量 / 文档状态），另有独立的配置存储       | `lightrag/kg/__init__.py`              |
| LLM 角色   | 4 个（EXTRACT / QUERY / KEYWORD / VLM）    | `lightrag/llm_roles.py`                |
| LLM 绑定选项 | 8 个                                     | `lightrag/api/config.py`               |
| 嵌入绑定选项   | 8 个                                     | `lightrag/api/config.py`               |
| 重排绑定选项   | 4 个（`null` 表示不启用）                       | `lightrag/api/config.py`               |
| 文档解析引擎   | 4 个（native / legacy / mineru / docling） | `lightrag/parser/registry.py`          |
| 内置分块策略   | 4 个 + 自定义回调 `C`                         | `lightrag/chunker/`                    |
| 维护工具模块   | 20 个（注册 16 个命令入口）                       | `lightrag/tools/`、`pyproject.toml`     |
| 测试文件     | 809 个 `test_*.py`                       | `tests/`                               |

### 查询模式

| 模式       | 召回来源                         | 适用场景              |
| -------- | ---------------------------- | ----------------- |
| `local`  | 图谱中具体实体的邻域与属性                | 针对某个对象、概念或细节事实的问答 |
| `global` | 图谱中跨文档的关系链与主题                | 归纳总结、趋势分析、实体间深层关联 |
| `hybrid` | `local` + `global`           | 同时需要细节实体与宏观关系     |
| `naive`  | 原文块的向量相似度，不用图谱               | 纯文本语义检索，延迟最低      |
| `mix`    | `local` + `global` + `naive` | 默认模式，覆盖最全         |

### 存储后端

| 存储类型 | 可用实现                                                                          | 说明                  |
| ---- | ----------------------------------------------------------------------------- | ------------------- |
| KV   | Json、Redis、PostgreSQL、MongoDB、OpenSearch（5）                                   | 抽取缓存、文本块、实体与关系文本    |
| 图    | NetworkX、Neo4j、PostgreSQL（属性图）、PostgreSQL（表结构）、MongoDB、Memgraph、OpenSearch（7） | 知识图谱本体              |
| 向量   | Noop、NanoVectorDB、Milvus、PGVector、Faiss、Qdrant、MongoDB、OpenSearch（8）          | 实体、关系、文本块向量         |
| 文档状态 | Json、Redis、PostgreSQL、MongoDB、OpenSearch（5）                                   | 文档列表与处理状态           |
| 配置存储 | Json、PostgreSQL、MongoDB、OpenSearch（4）                                         | 独立于四类业务存储，先于向量存储初始化 |

选型要点：

- **默认组合**（`JsonKVStorage`、`NetworkXStorage`、`NanoVectorDBStorage`、`JsonDocStatusStorage`）全量数据驻留内存，本地文件只做持久化，容量受内存限制，仅适合小规模测试与评估，**不要用于生产**。
- **生产推荐 PostgreSQL**，单库可覆盖四类业务存储与配置存储；MongoDB 是另一种单库方案；向量与图也可分别换用 Milvus / Qdrant 与 Neo4j / Memgraph。
- **已标记弃用**：`RedisKVStorage`、`RedisDocStatusStorage`、`PGGraphStorage` 在选择时可用但启动会告警（`DEPRECATED_STORAGES`）；OpenSearch 系列计划在 2.0 移除；Chroma 实现已从注册表注释停用。

### 角色化 LLM 配置

四个角色可各自指定绑定、模型、端点、密钥与超时，未单独配置时回退到全局 `LLM_BINDING` 系列变量：

| 角色  | 前缀         | 职责                 | 选型建议              |
| --- | ---------- | ------------------ | ----------------- |
| 抽取  | `EXTRACT_` | 逐块抽取实体、关系与摘要，调用量最大 | 快速、非思考型模型，控制成本与时延 |
| 查询  | `QUERY_`   | 基于长上下文生成最终答案       | 能力更强的模型，可开启思考模式   |
| 关键词 | `KEYWORD_` | 查询前抽取关键词，对延迟敏感     | 轻量非思考型模型          |
| 视觉  | `VLM_`     | 解析图片、图表等多模态内容      | 支持图像输入的多模态模型      |

### 解析引擎与支持格式

| 引擎        | 默认支持后缀数          | 特点                                                                              |
| --------- | ---------------- | ------------------------------------------------------------------------------- |
| `native`  | docx、md、textpack | 原生解析 Word / Markdown，保留表格、公式（OMML）与图片；docx 可选 `smart_heading` 标题识别（依赖 spaCy 模型） |
| `legacy`  | 39               | 本地轻量解析，覆盖 txt、md、pdf、docx、pptx、xlsx、csv、json、yaml 及数十种源码后缀                      |
| `mineru`  | 11               | 通过 MinerU 服务解析 pdf、office 与图片，适合复杂版面；需配置端点                                      |
| `docling` | 13               | 通过 Docling 服务解析 pdf、office、html 与图片；需配置端点                                       |

`mineru` 与 `docling` 可通过 `MINERU_ADDITIONAL_SUFFIXES`、`DOCLING_ADDITIONAL_SUFFIXES` 追加后缀；也支持通过插件接入第三方解析器。路由规则写在 `LIGHTRAG_PARSER`，格式为 `匹配模式:引擎-分块策略+选项`，例如 `*:native-iteP,*:mineru-iteP,*:legacy-R`。

### 分块策略

| 代号  | 策略                  | 实现                                        |
| --- | ------------------- | ----------------------------------------- |
| `F` | 定长切分（默认）            | `lightrag/chunker/token_size.py`          |
| `R` | 递归字符切分              | `lightrag/chunker/recursive_character.py` |
| `V` | 向量语义切分              | `lightrag/chunker/semantic_vector.py`     |
| `P` | 段落语义切分，对齐标题、段落、表格边界 | `lightrag/chunker/paragraph_semantic.py`  |
| `C` | 自定义回调               | 通过配置或插件注入                                 |

### 服务与客户端

- **服务端**：FastAPI 应用 `lightrag-server`，同时提供 REST API、OpenAI 兼容接口（`/v1/models`、`/v1/chat/completions`）、Ollama 兼容接口（`/api/*`）与内置 WebUI。默认监听 `0.0.0.0:9621`。
- **WebUI 两个入口**：`/webui` 为管理台（文档管理、图谱浏览、查询调试）；`/workspace` 为只含问答的轻量入口，适合移动端与普通用户。前端技术栈为 React 19 + TypeScript + Vite + Tailwind。
- **客户端 CLI**：独立分发包 `lightrag-cli`，提供 `lightrag` 命令（通过 REST 操作服务端，逐条输出 JSON），以及可选的 `lightrag-mcp` 适配器（安装 `lightrag-cli[mcp]`）。

主要 HTTP 端点：

| 方法与路径                                                                                                                    | 作用                   |
| ------------------------------------------------------------------------------------------------------------------------ | -------------------- |
| `POST /query`、`POST /query/stream`、`POST /query/data`                                                                    | 查询、流式查询、仅返回检索数据      |
| `POST /documents/upload`、`POST /documents/text`、`POST /documents/texts`                                                  | 上传文件、写入单条或多条文本       |
| `POST /documents/paginated`、`GET /documents/status_counts`                                                               | 分页查询文档、按状态统计         |
| `POST /documents/scan`、`DELETE /documents/delete_document`、`DELETE /documents`                                           | 扫描输入目录、删除单个文档、清空全部文档 |
| `GET /documents/pipeline_status`、`POST /documents/cancel_pipeline`                                                       | 流水线进度与取消             |
| `GET /graphs`、`GET /graph/label/list`、`GET /graph/entity/exists`、`POST /graph/entity/edit`、`DELETE /graph/entity/delete` | 图谱查询与人工修订实体、关系       |
| `GET /health`、`GET /docs`                                                                                                | 健康检查、Swagger 文档      |

## 快速开始

### 环境要求

- Python **>= 3.11**（`pyproject.toml`；仓库 `.python-version` 固定为 3.12，CI 覆盖 3.11 / 3.12 / 3.14）
- [uv](https://docs.astral.sh/uv/)（推荐）或 pip
- [bun](https://bun.sh/)（仅从源码构建 WebUI 时需要）
- Docker / Docker Compose（可选）

### 方式一：从 PyPI 安装（最快）

PyPI 包已内置构建好的 WebUI，无需编译前端。

```bash
uv tool install "lightrag-hku[api]"

curl -O https://raw.githubusercontent.com/HKUDS/LightRAG/main/env.example
cp env.example .env
# 编辑 .env，至少填写模型密钥，见下方“最小 .env 配置”

lightrag-server
```

### 方式二：从源码运行

```bash
git clone https://github.com/wayfoon/LightRAG.git
cd LightRAG

# 仅运行服务端（最小安装）
uv sync --extra api

# 或：参与开发，带测试工具与全部存储、模型集成
# uv sync --extra test --extra offline

cd lightrag_webui
bun install --frozen-lockfile
bun run build
cd ..

cp env.example .env
lightrag-server
```

用 pip 替代 uv 时：`pip install -e ./lightrag-cli -e ".[api]"`。`make dev` 等价于“选项 B 安装依赖 + 构建 WebUI”。

### 方式三：Docker Compose

```bash
git clone https://github.com/wayfoon/LightRAG.git
cd LightRAG
cp env.example .env   # 先改好模型配置
docker compose up
```

### 最小 .env 配置

`env.example` 默认使用本地文件存储、不启用重排、使用内置解析器，开箱即可启动，只需处理模型相关配置：

| 变量                                                             | 说明                                                 |
| -------------------------------------------------------------- | -------------------------------------------------- |
| `LLM_BINDING_API_KEY`                                          | 必填，LLM 接口密钥                                        |
| `EMBEDDING_BINDING_API_KEY`                                    | 必填，嵌入模型密钥，可与上面相同                                   |
| `OPENAI_LLM_REASONING_EFFORT`                                  | 建议取消注释并设为 `low`，降低默认推理模型的抽取耗时与费用                   |
| `LLM_BINDING_HOST` / `LLM_MODEL`                               | 换用其他提供方时修改；任何 OpenAI 兼容接口都可保持 `LLM_BINDING=openai` |
| `EMBEDDING_BINDING_HOST` / `EMBEDDING_MODEL` / `EMBEDDING_DIM` | 换用其他嵌入模型时修改，`EMBEDDING_DIM` 必须等于模型输出维度             |

> **先定嵌入模型，再首次入库。** 入库后再更换嵌入模型需要重建全部向量（用 `lightrag-rebuild-vdb`），不能靠删除向量表或工作目录解决。

### 启动与访问

启动 `lightrag-server` 后：

| 地址                                | 说明                                                  |
| --------------------------------- | --------------------------------------------------- |
| `http://localhost:9621/`          | 按 `LIGHTRAG_DEFAULT_UI` 跳转到 `/webui` 或 `/workspace` |
| `http://localhost:9621/webui`     | 管理台                                                 |
| `http://localhost:9621/workspace` | 轻量问答入口                                              |
| `http://localhost:9621/docs`      | Swagger 交互文档                                        |

也可以用交互式向导生成 `.env`：`make env-base`、`make env-storage`、`make env-server`、`make env-security-check`，详见 [docs/InteractiveSetup.md](./docs/InteractiveSetup.md)。

> **安全提示**：服务未配置认证时默认关闭鉴权，且监听 `0.0.0.0`，云主机上等同公网可调用。首次启动前二选一：在 `.env` 中改为 `HOST=127.0.0.1`；或配置认证，使用 `LIGHTRAG_API_KEY`，或同时配置 `AUTH_ACCOUNTS` 与 `TOKEN_SECRET`（生成方式：`openssl rand -hex 32`）。设置 `LIGHTRAG_API_KEY` 后，Ollama 兼容的 `/api/*` 路由同样需要该密钥。

## 架构与源码导览

### 顶层目录

| 目录                                                | 作用                                                                                         |
| ------------------------------------------------- | ------------------------------------------------------------------------------------------ |
| `lightrag/`                                       | 核心 Python 包                                                                                |
| `lightrag-cli/`                                   | 独立分发的客户端包：REST 客户端、`lightrag` 命令、MCP 适配器                                                   |
| `lightrag_webui/`                                 | React 19 + TypeScript + Vite + Tailwind 前端                                                 |
| `scripts/`                                        | 测试脚本、环境向导、发布脚本                                                                             |
| `tests/`                                          | 测试套件，子目录按 `lightrag/` 模块对应组织                                                               |
| `docs/`                                           | 设计与使用文档，部分提供 `-zh.md` 中文版                                                                  |
| `examples/`                                       | 示例代码（含千问模型代码插入文档示例，见 [examples/lightrag\_qwen\_demo.md](./examples/lightrag_qwen_demo.md)） |
| `k8s-deploy/`、`docker-compose*.yml`、`Dockerfile*` | 部署编排                                                                                       |

### 核心模块

| 文件                                                          | 职责                                                                                                                                    |
| ----------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------- |
| `lightrag/lightrag.py`                                      | 主类 `LightRAG`，组合各 Mixin，提供 `ainsert`、`aquery`、`ainsert_custom_kg`、`initialize_storages` 等入口；实例化后必须先 `await rag.initialize_storages()` |
| `lightrag/pipeline.py`                                      | 文档入库流水线：入队、解析、校验、多模态分析、并发调度                                                                                                           |
| `lightrag/operate.py`                                       | 实体关系抽取、合并、分块与多模式检索的核心逻辑                                                                                                               |
| `lightrag/query_doc_scope.py`                               | 查询按文档过滤（`doc_ids`）的子图与候选块裁剪                                                                                                           |
| `lightrag/llm_roles.py`                                     | 角色化 LLM 的配置、构建与运行时更新                                                                                                                  |
| `lightrag/base.py`、`lightrag/kg/`                           | 存储抽象基类与各后端实现，`kg/factory.py` 负责按配置解析实现类                                                                                               |
| `lightrag/llm/`                                             | 各模型提供方适配，全部异步并带缓存                                                                                                                     |
| `lightrag/parser/`                                          | 统一解析层：路由规则、native / legacy / mineru / docling 适配器                                                                                     |
| `lightrag/chunker/`                                         | 分块策略与第三方分块器注册                                                                                                                         |
| `lightrag/api/`                                             | FastAPI 服务、中间件、鉴权与各路由                                                                                                                 |
| `lightrag/tools/`                                           | 维护与修复工具                                                                                                                               |
| `lightrag/storage_migrations.py`、`lightrag/addon_params.py` | 存储迁移与可观测的附加参数                                                                                                                         |

### 一致性约定

LightRAG 的图、KV、向量、文档状态四类存储之间**没有跨存储事务**，任何一次写入都可能停在中间状态。项目的取舍写在 `AGENTS.md` 中：只接受“后续重试、重建或下一次写入能自愈，或方向无害”的中间状态；丢数据的中间状态不可接受；所有被接受的残留必须写明原因与恢复路径；任何持久化失败都不允许静默吞掉。


## 关键配置

完整变量清单与注释见 [env.example](./env.example)（仅取变量名，不要提交真实密钥）。

| 分类 | 变量 | 说明 |
| --- | --- | --- |
| 服务 | `HOST`、`PORT` | 默认 `0.0.0.0`、`9621` |
| 目录 | `WORKING_DIR`、`INPUT_DIR` | 工作目录默认 `./rag_storage`，输入目录默认 `./inputs`（相对启动目录） |
| 模型 | `LLM_BINDING`、`LLM_BINDING_HOST`、`LLM_MODEL`、`LLM_BINDING_API_KEY` | 全局 LLM 配置；`LLM_BINDING` 可选 `openai`、`openai_responses`、`ollama`、`lollms`、`openai-ollama`、`azure_openai`、`bedrock`、`gemini` |
| 角色 | `EXTRACT_*`、`QUERY_*`、`KEYWORD_*`、`VLM_*` | 覆盖对应角色的绑定、模型、端点与密钥 |
| 嵌入 | `EMBEDDING_BINDING`、`EMBEDDING_MODEL`、`EMBEDDING_DIM` | 嵌入绑定可选 `openai`、`azure_openai`、`ollama`、`lollms`、`bedrock`、`jina`、`gemini`、`voyageai` |
| 重排 | `RERANK_BINDING`、`RERANK_BINDING_HOST` | 可选 `null`、`cohere`、`jina`、`aliyun`，`env.example` 默认为 `null` |
| 解析 | `LIGHTRAG_PARSER`、`VLM_PROCESS_ENABLE` | 解析路由规则与图片分析开关 |
| 分块 | `CHUNK_SIZE`、`CHUNK_OVERLAP_SIZE` | 默认 1200 / 100；`F`、`R`、`V`、`P` 可各自用 `CHUNK_*_SIZE` 覆盖，最小 64 |
| 并发 | `MAX_ASYNC_LLM`、`EXTRACT_MAX_ASYNC_LLM`、`MAX_PARALLEL_INSERT` | LLM 并发、抽取并发、并行处理文档数（建议为 `MAX_ASYNC_LLM` 的三分之一） |
| 嵌入并发 | `EMBEDDING_FUNC_MAX_ASYNC`、`EMBEDDING_BATCH_NUM`、`EMBEDDING_TIMEOUT` | 默认 8 并发、30 秒超时（实际超时为目标值的 2 倍） |
| 查询 | `TOP_K`、`CHUNK_TOP_K`、`MAX_ENTITY_TOKENS`、`MAX_RELATION_TOKENS`、`MAX_TOTAL_TOKENS` | 召回数量与上下文预算 |
| 输出 | `SUMMARY_LANGUAGE` | 实体、关系名称与摘要的输出语言，如 `Chinese`、`English` |
| 缓存 | `ENABLE_LLM_CACHE` | 查询结果缓存；代码默认开启，`env.example` 中为 `false`，见[口径说明](#口径说明) |
| 安全 | `LIGHTRAG_API_KEY`、`AUTH_ACCOUNTS`、`TOKEN_SECRET`、`LIGHTRAG_DEFAULT_UI` | 接口密钥、WebUI 账号、令牌密钥、默认入口（`webui` 或 `workspace`） |

更多调优：抽取超时看 `*_LLM_TIMEOUT`（有效超时为配置值的 2 倍）与输出 token 上限；嵌入超时只受 `EMBEDDING_TIMEOUT` 控制，与 `LLM_TIMEOUT` 无关；本地 Ollama 部署时让 `OLLAMA_NUM_PARALLEL` 不小于 `EMBEDDING_FUNC_MAX_ASYNC`。

## 维护工具

`lightrag/tools/` 提供 20 个工具模块，其中 16 个注册为命令行入口：

| 命令 | 用途 |
| --- | --- |
| `lightrag-server` / `lightrag-gunicorn` | 启动服务（单进程 / Gunicorn 多进程） |
| `lightrag-hash-password` | 生成 WebUI 账号密码哈希 |
| `lightrag-download-cache` | 预下载离线缓存（tiktoken、spaCy 模型等） |
| `lightrag-clear-storage` | 清空指定存储 |
| `lightrag-rebuild-vdb` | 从图与文本块重建向量库 |
| `lightrag-rebuild-chunk-kg-refs` | 重建块到图谱的反向索引 |
| `lightrag-repair-chunk-tracking` | 修复块追踪数据 |
| `lightrag-migrate-llm-cache` / `lightrag-gc-llm-cache` / `lightrag-clean-llmqc` | 迁移、回收、清理 LLM 缓存 |
| `lightrag-migrate-config` | 迁移配置存储 |
| `lightrag-migrate-mongo-doc-filter` | 迁移 MongoDB 文档过滤字段 |
| `lightrag-export-graph` / `lightrag-import-graph` / `lightrag-diff-graph` | 导出、导入、比对知识图谱 |

其余模块（`check_initialization`、`kg_integrity_repair`、`repair_shared_chunks`、`source_conflict_repair`）以 Python 模块方式调用，各自的使用说明见 `lightrag/tools/README_*.md`。

## 开发与测试

```bash
# 首选测试入口
bash scripts/test.sh

# 或直接运行 pytest（离线用例为默认门禁）
pytest tests -m offline
```

- 测试标记：`offline`（不依赖外部服务）、`integration`（需要外部服务，默认跳过，使用 `--run-integration` 开启）、`requires_db`、`requires_api`、`pg_smoke`。
- 测试按模块分目录：`tests/kg`、`tests/llm`、`tests/parser`、`tests/chunker`、`tests/api`、`tests/pipeline`、`tests/operate` 等。
- 代码风格：ruff（规则集 `E4`、`E7`、`E9`、`F`，目标 Python 3.11），提交前可跑 pre-commit。
- **README 维护约定**：`tests/test_readme_translations.py` 要求 `README.md` 与上游三份逐行翻译（`README-ar.md`、`README-id.md`、`README-ja.md`）行数一致、逐行结构一致。修改 `README.md` 时必须同步修改这三份；本文件 `README.zh-CN.md` 不参与该测试。

## 常见问题与排错

| 现象 | 原因 | 处理 |
| --- | --- | --- |
| 抽取阶段 LLM 超时 | 模型过慢、单块实体关系过多或模型陷入重复输出 | 调大 `EXTRACT_LLM_TIMEOUT`（有效值为配置的 2 倍）；用输出 token 上限约束单次输出，按“输出上限 < 超时时间 × 每秒 token 数”估算；偶发重复输出可直接重跑该文档 |
| `Embedding func: Worker execution timeout after 60s` | `EMBEDDING_TIMEOUT` 默认 30 秒，实际超时为 60 秒，与 `LLM_TIMEOUT` 无关 | 先排查嵌入服务本身，再按服务承载能力调整 `EMBEDDING_FUNC_MAX_ASYNC` 或提高 `EMBEDDING_TIMEOUT` |
| WebUI 无法登录或仍弹旧登录框 | 受保护访问需要账号体系，API Key 已不再作为 WebUI 登录方式 | 配置 `AUTH_ACCOUNTS` 与强 `TOKEN_SECRET`，重启服务并刷新所有标签页 |
| 查询总是返回 “No relevant context found” | 部分推理服务（如 LM Studio）不接受 `response_format` 中的 `json_object` | 将 `KEYWORD_EXTRACTION_JSON_MODE` 设为 `none` 或 `json_object` |
| 文档一多就内存暴涨或变慢 | 默认四类存储为内存实现，文件只做持久化 | 生产改用 PostgreSQL 或 MongoDB 存储后端 |
| 换嵌入模型后查询召回全乱 | 向量维度或语义空间已变化 | 统一 `EMBEDDING_MODEL` 与 `EMBEDDING_DIM`，用 `lightrag-rebuild-vdb` 重建向量 |
| 长表格切分后表头丢失或标题错位 | 默认分块策略不感知文档结构 | 用 `P` 段落语义分块并配合 `native` / `mineru` 解析器输出结构化 sidecar |
| 首页打开不是想要的界面 | `/` 的跳转目标由 `LIGHTRAG_DEFAULT_UI` 决定 | 设为 `webui` 或 `workspace`，其它取值会导致启动失败 |

## 与原版的关系

- 上游仓库：[HKUDS/LightRAG](https://github.com/HKUDS/LightRAG)，论文：[arXiv:2410.05779](https://arxiv.org/abs/2410.05779)，协议：MIT（见 [LICENSE](./LICENSE)）。
- 本仓库保留上游的包名 `lightrag-hku`、品牌标识与示例数据，上游更新可按常规方式合并。
- 其他语言版本：`README.md`、`README-ja.md`、`README-id.md`、`README-ar.md`。
- 上游另提供多份中文文档：`docs/ExploreLightRAG-zh.md`、`docs/FileProcessingPipeline-zh.md`、`docs/LightRAG-API-Server-zh.md`、`docs/LightRAGSidecarFormat-zh.md`、`docs/ParagraphSemanticChunking-zh.md`、`docs/ParserDebugCLI-zh.md`、`docs/RoleSpecificLLMConfiguration-zh.md`、`docs/ThirdPartyChunker-zh.md`、`docs/ThirdPartyParser-zh.md`、`docs/UserDefinedUI-zh.md`。

## 口径说明

以下不一致之处均以源码为准：

1. **`ENABLE_LLM_CACHE` 默认值**：上游 README 称查询缓存“默认开启”，`lightrag/api/config.py` 中未设置环境变量时默认 `True`，但 `env.example` 里明确写的是 `ENABLE_LLM_CACHE=false`。照模板复制 `.env` 后查询缓存实际处于关闭状态。
2. **未设置绑定时的服务端默认值**：`lightrag/api/config.py` 中 `LLM_BINDING`、`EMBEDDING_BINDING` 的缺省值为 `ollama`；而 `env.example` 预置的是 `openai` 与模型 `gpt-6-luna`。
3. **LLM 绑定选项数量**：`--llm-binding` 实际提供 8 个选项，包含 `openai-ollama`；`env.example` 对应注释只列了 7 个。
4. **存储后端计数含弃用项**：KV 5、图 7、向量 8、文档状态 5 的统计包含已标记弃用的 `RedisKVStorage`、`RedisDocStatusStorage`、`PGGraphStorage` 及计划移除的 OpenSearch 系列；可用实现中没有 Chroma。
5. **推荐解析配置与实际默认不同**：`env.example` 默认 `LIGHTRAG_PARSER=*:native-teP,*:legacy-R`；上游 README 推荐启用 MinerU 的 `*:native-iteP,*:mineru-iteP,*:legacy-R`，需要额外部署 MinerU 服务。

## 联系

联系方式：wayfoon

其他开源项目：

- [Auto Ontology](https://github.com/wayfoon/auto-ontology.git) —— 从库表结构与查询历史自动起草业务本体，为 Agent 提供可信的 text-to-SQL 语义层（Gitee 镜像见 [gitee.com/wayfoon/auto-ontology](https://gitee.com/wayfoon/auto-ontology)）。
