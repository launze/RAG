# 关问智能体 - 架构设计文档

> 版本：v1.0 | 日期：2026-04-29 | 状态：待实施

## 1. 项目概述

关问智能体是一个海关领域通用智能体，核心能力是**多路召回 RAG 知识库** + **模拟工具调用**。

### 1.1 核心目标

| 目标 | 说明 |
|------|------|
| 多路召回 RAG | 对文档进行结构化解析 + LLM 语义分段，原文/摘要均支持向量检索和 ES 关键词检索，多路召回后融合重排 |
| 测试验证网站 | 可视化展示检索路径，供技术团队讨论技术路线 |
| 标签体系抽取 | 从 1000+ 文档中抽取多维海关标签体系 |
| 测试集生成 | 生成 200 条 Q&A 测试集，用于评估不同技术路线的效果 |
| 模拟工具 | 报关单号查询、商品归类等海关业务工具 |

### 1.2 技术选型

| 组件 | 技术 | 说明 |
|------|------|------|
| 后端框架 | **FastAPI** | 异步高性能，自带 OpenAPI 文档 |
| 前端框架 | **Vue 3 + Element Plus** | 与现有 ppAI 平台保持一致 |
| 向量数据库 | **Weaviate 4.x** | 语义搜索，分别存储摘要向量和原文向量 |
| 搜索引擎 | **Elasticsearch 8.x** | 中文关键词检索、BM25、字段加权、高亮 |
| 关系数据库 | **PostgreSQL 15+** | 文档/片段元数据、任务状态、测试集、评测结果 |
| 大模型调用 | **阿里云百炼 DashScope OpenAI 兼容接口** | 通义千问用于分段、摘要、标签、问答生成 |
| Embedding 模型 | **通义千问向量 8B** | 通过 OpenAI 兼容 API 生成 query、摘要、原文向量 |
| Reranker 模型 | **通义千问 ReRank 8B** | 对多路融合候选片段进行相关性重排 |
| MCP 服务 | **Python + FastMCP** | 独立微服务，SSE transport |
| 文档格式 | **已转为文本** | 无需 OCR/格式转换 |

---

### 1.3 当前政策文件观察

当前项目目录下的 `海关政策原文/` 已检查到：

| 项目 | 观察结果 | 架构影响 |
|------|----------|----------|
| 文件数量 | 2006 个文件路径，其中 1544 个 `.md`、461 个 `.txt`、1 个 `.rar` | 批处理需要支持递归目录、格式过滤、压缩包忽略或单独处理 |
| 文件规模 | 总文本约 18MB，单个法规/公告最大可达数十万字符 | 分段必须支持长文档、附件、清单类内容 |
| 目录结构 | 存在多个 `default_YYYYMMDD_HHMMSS` 子目录 | 需要记录来源批次、相对路径，避免同名文件覆盖 |
| 元数据 | 部分 `.md` 文件顶部含法规名称、发布部门、发文字号、发布日期、实施日期、时效性、效力级别、法规类别、源地址 | 需要做规则化元数据抽取，不能只依赖 LLM |
| 版本情况 | 同一法规存在 2010/2014/2024/2025 等多个修正版本 | 检索和回答必须优先现行有效版本，同时保留历史版本可追溯 |
| 文本质量 | `.txt` 文件存在网页残留文本、空白、下载链接、浏览次数等噪声 | 文档清洗要先做页脚/导航/空白归一化，再进入分段 |

结论：MVP 不需要 OCR，但必须补充 **元数据解析、版本识别、去重、现行有效优先排序**。

## 2. 项目目录结构

```
关问/
├── docs/                       # 文档
│   ├── architecture.md         # 本文件
│   ├── api-reference.md        # API 参考
│   └── deployment.md           # 部署指南
├── .env.example                # 环境变量模板
├── .gitignore
├── requirements.txt            # Python 后端依赖
├── docker-compose.yml          # PostgreSQL + Weaviate + Elasticsearch 本地开发
├── alembic.ini                 # 数据库迁移配置
│
├── backend/                    # ===== FastAPI 后端 =====
│   ├── __init__.py
│   ├── main.py                 # FastAPI 应用入口
│   ├── config.py               # 配置管理（Pydantic BaseSettings）
│   │
│   ├── api/
│   │   └── v1/
│   │       ├── __init__.py
│   │       ├── router.py       # APIRouter 聚合
│   │       └── endpoints/
│   │           ├── __init__.py
│   │           ├── documents.py    # 文档管理 API
│   │           ├── retrieval.py    # 多路召回检索 API
│   │           ├── chat.py         # Agent 对话 API（SSE）
│   │           ├── tags.py         # 标签体系 API
│   │           ├── testsets.py     # 测试集 & 评估 API
│   │           └── system.py       # 健康检查 / 统计 API
│   │
│   ├── schemas/                # Pydantic 请求/响应模型
│   │   ├── __init__.py
│   │   ├── document.py
│   │   ├── retrieval.py
│   │   ├── chat.py
│   │   ├── tag.py
│   │   └── testset.py
│   │
│   ├── models/                 # SQLAlchemy ORM 模型
│   │   ├── __init__.py
│   │   ├── document.py         # gw_documents 表
│   │   ├── segment.py          # gw_segments 表
│   │   ├── tag.py              # gw_tags + gw_segment_tags 表
│   │   ├── testset.py          # gw_testset 表
│   │   └── retrieval_log.py    # gw_retrieval_logs 表
│   │
│   ├── services/               # 业务逻辑层
│   │   ├── __init__.py
│   │   ├── llm_service.py          # LLM API 封装（OpenAI 兼容）
│   │   ├── embedding_service.py    # Embedding 向量生成
│   │   ├── weaviate_service.py     # Weaviate 集合管理
│   │   │
│   │   ├── document_pipeline/      # 文档处理流水线
│   │   │   ├── __init__.py
│   │   │   ├── ingestion.py        # 文件读取 + hash 去重
│   │   │   ├── segmentation.py     # LLM 语义分段
│   │   │   ├── enrichment.py       # 关键词提取 + 摘要生成
│   │   │   ├── indexing.py         # PostgreSQL + Weaviate 索引写入
│   │   │   └── pipeline.py         # 流水线编排器
│   │   │
│   │   ├── retrieval/              # 多路召回
│   │   │   ├── __init__.py
│   │   │   ├── es_search.py        # ES 摘要/原文关键词检索
│   │   │   ├── vector_search.py    # Weaviate 摘要/原文向量检索
│   │   │   ├── merger.py           # 多路合并 + 轻过滤 + 去重 + 候选池构建
│   │   │   ├── reranker.py         # 重排序（reranker 模型）
│   │   │   └── multi_path.py       # 多路召回编排器
│   │   │
│   │   ├── agent/                  # ReAct Agent
│   │   │   ├── __init__.py
│   │   │   ├── agent_service.py    # Agent 主逻辑（ReAct 循环）
│   │   │   ├── tool_registry.py    # 工具注册表
│   │   │   └── tools/
│   │   │       ├── __init__.py
│   │   │       ├── declaration_query.py    # 报关单号查询（模拟）
│   │   │       ├── commodity_classify.py   # 商品归类（模拟）
│   │   │       └── knowledge_query.py      # 知识库检索（封装多路召回）
│   │   │
│   │   ├── tag_extraction/         # 标签体系抽取
│   │   │   ├── __init__.py
│   │   │   ├── extractor.py        # LLM 逐片段提取标签
│   │   │   └── taxonomy_builder.py # 层级标签体系构建
│   │   │
│   │   └── testset_generation/     # 测试集生成
│   │       ├── __init__.py
│   │       ├── generator.py        # LLM 生成 Q&A
│   │       └── evaluator.py        # 召回评估
│   │
│   ├── db/                     # 数据库连接
│   │   ├── __init__.py
│   │   ├── session.py          # SQLAlchemy async session
│   │   └── base.py             # declarative base
│   │
│   ├── migrations/             # Alembic 迁移
│   │   ├── env.py
│   │   └── versions/
│   │
│   └── utils/
│       ├── __init__.py
│       ├── text_processing.py  # 文本清洗、规范化
│       └── batch_processor.py  # 异步批处理（并发控制）
│
├── mcp_service/                # ===== MCP 微服务（独立进程）=====
│   ├── __init__.py
│   ├── server.py               # FastMCP 服务入口
│   ├── requirements.txt
│   ├── tools/
│   │   ├── __init__.py
│   │   ├── registry.py         # 工具注册
│   │   ├── declaration_tools.py
│   │   ├── classify_tools.py
│   │   └── knowledge_tools.py
│   └── services/
│       ├── __init__.py
│       ├── declaration_service.py
│       └── classify_service.py
│
├── frontend/                   # ===== Vue 3 前端 =====
│   ├── package.json
│   ├── vite.config.js
│   ├── index.html
│   └── src/
│       ├── main.js
│       ├── App.vue
│       ├── router/index.js
│       ├── api/                # API 调用封装
│       │   ├── index.js        # Axios 实例
│       │   ├── documents.js
│       │   ├── retrieval.js
│       │   ├── chat.js
│       │   ├── tags.js
│       │   └── testsets.js
│       ├── stores/             # Pinia 状态管理
│       │   ├── chat.js
│       │   └── retrieval.js
│       ├── views/              # 页面视图
│       │   ├── ChatView.vue            # 智能问答
│       │   ├── RetrievalDebug.vue      # 检索调试（核心展示页）
│       │   ├── DocumentManager.vue     # 文档管理
│       │   ├── TagExplorer.vue         # 标签体系
│       │   ├── TestSetView.vue         # 测试评估
│       │   └── PipelineMonitor.vue     # 流程监控
│       ├── components/
│       │   ├── chat/
│       │   │   ├── ChatMessage.vue
│       │   │   ├── ChatInput.vue
│       │   │   ├── ToolCallDisplay.vue
│       │   │   └── SourceReference.vue
│       │   ├── retrieval/
│       │   │   ├── PathResultCard.vue      # 单路结果卡片
│       │   │   ├── MergedResultPanel.vue   # 合并结果面板
│       │   │   ├── SegmentDetail.vue       # 片段详情
│       │   │   └── RetrievalFlowDiagram.vue # 检索流程图
│       │   ├── document/
│       │   │   ├── DocumentList.vue
│       │   │   ├── SegmentViewer.vue
│       │   │   └── ProcessingStatus.vue
│       │   └── tag/
│       │       ├── TagTree.vue
│       │       └── TagCloud.vue
│       └── styles/
│           ├── variables.scss
│           └── global.scss
│
├── scripts/                    # CLI 脚本
│   ├── batch_ingest.py         # 批量文档导入
│   ├── extract_tags.py         # 标签体系抽取
│   ├── generate_testset.py     # 测试集生成
│   └── evaluate.py             # 召回评估
│
├── data/
│   ├── raw/                    # 放置 1000+ 原始文本文件
│   └── processed/              # 处理产物
│
└── tests/
    ├── conftest.py
    ├── test_segmentation.py
    ├── test_retrieval.py
    ├── test_agent.py
    └── test_api.py
```

---

## 3. 数据库设计

### 3.1 PostgreSQL 表结构

#### gw_documents（源文档）

```sql
CREATE TABLE gw_documents (
    id              SERIAL PRIMARY KEY,
    filename        VARCHAR(500) NOT NULL,
    file_path       VARCHAR(1000),
    relative_path   VARCHAR(1000),                  -- 相对 data/raw 或政策文件根目录的路径
    source_batch    VARCHAR(100),                   -- 如 default_20251215_120558
    file_hash       VARCHAR(64) NOT NULL,           -- SHA-256，用于去重
    title           VARCHAR(500),
    doc_type        VARCHAR(50),                    -- regulation/notice/guide/...
    issuing_authority VARCHAR(200),                 -- 发布部门：海关总署/财政部/...
    regulation_number VARCHAR(200),                 -- 发文字号/公告号/总署令编号
    publish_date    DATE,                           -- 发布日期
    effective_date  DATE,                           -- 实施日期/生效日期
    validity_status VARCHAR(50),                    -- 现行有效/已废止/部分废止/历史版本/未知
    effect_level    VARCHAR(100),                   -- 法律/行政法规/部门规章/规范性文件/公告
    regulation_category VARCHAR(200),               -- 法规类别
    source_url      VARCHAR(1000),                  -- 源地址
    source          VARCHAR(200),                   -- 总署/HB/地方/北大法宝等
    total_segments  INTEGER DEFAULT 0,
    status          VARCHAR(20) DEFAULT 'pending',  -- pending/processing/completed/failed
    error_message   TEXT,
    created_at      TIMESTAMP DEFAULT NOW(),
    updated_at      TIMESTAMP DEFAULT NOW(),
    metadata        JSONB DEFAULT '{}'
);

CREATE INDEX idx_gw_documents_status ON gw_documents(status);
CREATE INDEX idx_gw_documents_validity ON gw_documents(validity_status);
CREATE INDEX idx_gw_documents_effective_date ON gw_documents(effective_date);
CREATE INDEX idx_gw_documents_regulation_number ON gw_documents(regulation_number);
CREATE UNIQUE INDEX idx_gw_documents_hash ON gw_documents(file_hash);
```

#### gw_segments（文档片段 - 核心表）

```sql
CREATE TABLE gw_segments (
    id              SERIAL PRIMARY KEY,
    stable_id       VARCHAR(128) NOT NULL,           -- 稳定引用ID：doc_hash + section_path + segment_index
    document_id     INTEGER NOT NULL REFERENCES gw_documents(id) ON DELETE CASCADE,
    segment_index   INTEGER NOT NULL,               -- 在文档内的位置序号
    section_path    VARCHAR(500),                    -- 章/节/条/款，如 第一章/第七条
    article_no      VARCHAR(50),                     -- 第X条，用于法规引用
    original_text   TEXT NOT NULL,                   -- 原文
    summary         TEXT,                            -- LLM 生成的摘要
    keywords        TEXT[],                          -- LLM 提取的关键词数组
    keywords_text   TEXT,                            -- 关键词拼接文本（用于全文搜索）
    es_doc_id       VARCHAR(128),                    -- Elasticsearch 文档ID
    weaviate_summary_uuid VARCHAR(64),               -- 摘要向量 UUID
    weaviate_text_uuid VARCHAR(64),                  -- 原文向量 UUID
    char_count      INTEGER,
    content_hash    VARCHAR(64),                     -- original_text 的 SHA-256
    start_offset    INTEGER,                         -- 在清洗后全文中的起始字符位置
    end_offset      INTEGER,                         -- 在清洗后全文中的结束字符位置
    created_at      TIMESTAMP DEFAULT NOW(),
    metadata        JSONB DEFAULT '{}'               -- regulation_number, chapter 等
);

CREATE INDEX idx_gw_segments_doc ON gw_segments(document_id);
CREATE UNIQUE INDEX idx_gw_segments_stable_id ON gw_segments(stable_id);
CREATE INDEX idx_gw_segments_keywords ON gw_segments USING GIN(keywords);
```

全文关键词检索由 Elasticsearch 承担，PostgreSQL 不再作为主全文检索引擎。PostgreSQL 只保留元数据、片段正文、任务状态和评测数据，避免 `to_tsvector('simple')` 对中文分词效果不足的问题。

#### gw_tags（标签层级）

```sql
CREATE TABLE gw_tags (
    id              SERIAL PRIMARY KEY,
    name            VARCHAR(200) NOT NULL,
    parent_id       INTEGER REFERENCES gw_tags(id),
    level           INTEGER NOT NULL DEFAULT 0,      -- 0=维度, 1=分类, 2=子分类
    dimension       VARCHAR(100),                    -- 业务领域/法规类型/商品大类/...
    description     TEXT,
    doc_count       INTEGER DEFAULT 0,               -- 关联文档数
    created_at      TIMESTAMP DEFAULT NOW()
);

CREATE INDEX idx_gw_tags_parent ON gw_tags(parent_id);
CREATE INDEX idx_gw_tags_dimension ON gw_tags(dimension);
```

#### gw_segment_tags（片段-标签 多对多）

```sql
CREATE TABLE gw_segment_tags (
    segment_id      INTEGER NOT NULL REFERENCES gw_segments(id) ON DELETE CASCADE,
    tag_id          INTEGER NOT NULL REFERENCES gw_tags(id) ON DELETE CASCADE,
    confidence      FLOAT DEFAULT 1.0,              -- LLM 置信度
    PRIMARY KEY (segment_id, tag_id)
);
```

#### gw_testset（测试集）

```sql
CREATE TABLE gw_testset (
    id              SERIAL PRIMARY KEY,
    question        TEXT NOT NULL,                   -- 测试问题
    answer          TEXT NOT NULL,                   -- 标准答案
    key_points      TEXT[],                          -- 答案要点（用于评分）
    source_segment_ids INTEGER[],                    -- 引用的片段 ID
    regulation_refs TEXT[],                           -- 引用的法规，如 ["海关法第25条"]
    difficulty      VARCHAR(20) DEFAULT 'medium',    -- easy/medium/hard
    category        VARCHAR(100),                    -- 问题类别
    created_at      TIMESTAMP DEFAULT NOW(),
    metadata        JSONB DEFAULT '{}'
);
```

#### gw_retrieval_logs（检索日志）

```sql
CREATE TABLE gw_retrieval_logs (
    id              SERIAL PRIMARY KEY,
    query           TEXT NOT NULL,
    -- 多路召回结果（JSONB 存储每路的 segment_id + score 列表）
    es_summary_results JSONB,                        -- ES → summary/keywords/title
    vec_summary_results JSONB,                       -- Weaviate → summary vector
    es_text_results JSONB,                           -- ES → original_text
    vec_text_results JSONB,                          -- Weaviate → original_text vector
    merged_results  JSONB,                           -- 合并去重后
    final_results   JSONB,                           -- 重排序后
    -- 各阶段耗时
    total_time_ms   INTEGER,
    es_summary_time_ms INTEGER,
    vec_summary_time_ms INTEGER,
    es_text_time_ms INTEGER,
    vec_text_time_ms INTEGER,
    merge_time_ms   INTEGER,
    rerank_time_ms  INTEGER,
    created_at      TIMESTAMP DEFAULT NOW()
);
```

### 3.2 Weaviate Collections

#### `GuanwenSegmentSummary`

用途：存储摘要文本的 embedding 向量，用于摘要语义召回。

```python
import weaviate.classes as wvc
from weaviate.classes.config import Property, DataType, Configure

client.collections.create(
    name="GuanwenSegmentSummary",
    vectorizer_config=Configure.Vectorizer.none(),  # 外部生成 embedding
    properties=[
        Property(name="segment_id",    data_type=DataType.INT),
        Property(name="stable_id",     data_type=DataType.TEXT),
        Property(name="document_id",   data_type=DataType.INT),
        Property(name="summary",       data_type=DataType.TEXT),
        Property(name="filename",      data_type=DataType.TEXT),
        Property(name="title",         data_type=DataType.TEXT),
        Property(name="validity_status", data_type=DataType.TEXT),
        Property(name="effective_date", data_type=DataType.DATE),
        Property(name="segment_index", data_type=DataType.INT),
    ]
)
```

#### `GuanwenSegmentText`

用途：存储原文片段的 embedding 向量，用于原文语义召回。原文向量用于补足摘要过度压缩造成的细节丢失，尤其是期限、例外条件、单证清单、商品编码、监管要求等内容。

```python
client.collections.create(
    name="GuanwenSegmentText",
    vectorizer_config=Configure.Vectorizer.none(),
    properties=[
        Property(name="segment_id",    data_type=DataType.INT),
        Property(name="stable_id",     data_type=DataType.TEXT),
        Property(name="document_id",   data_type=DataType.INT),
        Property(name="original_text", data_type=DataType.TEXT),
        Property(name="filename",      data_type=DataType.TEXT),
        Property(name="title",         data_type=DataType.TEXT),
        Property(name="section_path",  data_type=DataType.TEXT),
        Property(name="validity_status", data_type=DataType.TEXT),
        Property(name="effective_date", data_type=DataType.DATE),
        Property(name="segment_index", data_type=DataType.INT),
    ]
)
```

**设计理由**：
- 摘要向量适合泛化语义召回，原文向量适合保留法规细节。
- 向量外部生成后写入，不依赖 Weaviate 内置 vectorizer，便于切换阿里云通义千问向量 8B 或其他 embedding 模型。
- 两个 collection 分开，便于分别调参、观察召回差异和做消融评测。

### 3.3 Elasticsearch Index

**Index: `guanwen_segments`**

用途：对摘要、原文、标题、关键词、法规号、条款路径进行中文 BM25 检索、字段加权和高亮。

核心字段：

```json
{
  "segment_id": 1,
  "stable_id": "doc_hash:第一章/第七条:0007",
  "document_id": 1,
  "title": "中华人民共和国海关进出口货物申报管理规定(2025)",
  "filename": "中华人民共和国海关进出口货物申报管理规定(2025).md",
  "regulation_number": "中华人民共和国海关总署令第277号",
  "validity_status": "现行有效",
  "effect_level": "部门规章",
  "publish_date": "2025-03-27",
  "effective_date": "2025-05-01",
  "section_path": "第二章/第七条",
  "article_no": "第七条",
  "keywords": ["申报期限", "进口货物", "滞报金"],
  "summary": "本条规定进口、出口及转关运输货物的申报期限和滞报金规则。",
  "original_text": "第七条 进口货物的收货人..."
}
```

建议使用 `ik_max_word` 建索引、`ik_smart` 做查询；若暂时不安装 IK 插件，则由后端使用 jieba 预分词后写入 `*_segmented` 辅助字段。

---

## 4. 多路召回检索架构

### 4.1 整体流程

```
┌──────────────┐
│  用户 Query   │
└──────┬───────┘
       │
       ├────────────────────┬────────────────────┬────────────────────┐
       ▼                    ▼                    ▼                    ▼
┌──────────────┐    ┌──────────────┐    ┌──────────────┐    ┌──────────────┐
│ 路径 1        │    │ 路径 2        │    │ 路径 3        │    │ 路径 4        │
│ ES 摘要检索   │    │ 摘要向量检索  │    │ ES 原文检索   │    │ 原文向量检索  │
│              │    │              │    │              │    │              │
│ title/summary│    │ Query Emb    │    │ original_text │    │ Query Emb    │
│ keywords     │    │ Weaviate     │    │ section_path  │    │ Weaviate     │
│ BM25+boost   │    │ Summary coll │    │ BM25+boost    │    │ Text coll    │
│ Top-K1       │    │ Top-K2       │    │ Top-K3        │    │ Top-K4       │
└──────┬───────┘    └──────┬───────┘    └──────┬───────┘    └──────┬───────┘
       └───────────────────┴───────────────────┴───────────────────┘
                                      ▼
                  ┌─────────────────────┐
                  │   候选池 Candidate   │
                  │                     │
                  │ 1. 过滤无效文件       │
                  │ 2. 按 stable_id 去重  │
                  │ 3. 保留召回路径/排名   │
                  │ 4. 截断 Top 50-80     │
                  └──────────┬──────────┘
                             ▼
                  ┌─────────────────────┐
                  │   重排序 Reranker    │
                  │                     │
                  │ 通义千问 ReRank 8B    │
                  │ query + 完整片段证据  │
                  │ 统一相关性排序        │
                  └──────────┬──────────┘
                             ▼
                  ┌─────────────────────┐
                  │     最终结果         │
                  │                     │
                  │ Top-K 片段           │
                  │ + 来源路径标记       │
                  │ + 各路径排名         │
                  │ + 各阶段耗时         │
                  └─────────────────────┘
```

### 4.2 四路搜索实现细节

#### 路径1：ES → summary / keywords / title

```python
async def es_summary_search(query: str, top_k: int = 30) -> List[SearchResult]:
    body = {
        "query": {
            "bool": {
                "must": [{
                    "multi_match": {
                        "query": query,
                        "fields": [
                            "title^4",
                            "regulation_number^5",
                            "keywords^4",
                            "summary^3",
                            "section_path^2"
                        ],
                        "type": "best_fields"
                    }
                }],
                "should": [
                    {"term": {"validity_status.keyword": {"value": "现行有效", "boost": 1.5}}}
                ]
            }
        },
        "size": top_k,
        "highlight": {"fields": {"summary": {}, "title": {}, "keywords": {}}}
    }
    return await es_client.search(index="guanwen_segments", body=body)
```

#### 路径2：Weaviate → summary vector

```python
async def vector_summary_search(query: str, top_k: int = 30) -> List[SearchResult]:
    query_vector = await embedding_service.embed(query)
    collection = weaviate_client.collections.get("GuanwenSegmentSummary")
    results = collection.query.near_vector(
        near_vector=query_vector,
        limit=top_k,
        return_metadata=MetadataQuery(distance=True)
    )

    return [
        SearchResult(
            segment_id=obj.properties["segment_id"],
            score=1 - obj.metadata.distance,
            source_path="vector_on_summary"
        )
        for obj in results.objects
    ]
```

#### 路径3：ES → original_text

```python
async def es_text_search(query: str, top_k: int = 30) -> List[SearchResult]:
    body = {
        "query": {
            "bool": {
                "must": [{
                    "multi_match": {
                        "query": query,
                        "fields": [
                            "original_text^3",
                            "article_no^3",
                            "section_path^2",
                            "title"
                        ],
                        "type": "best_fields"
                    }
                }],
                "should": [
                    {"term": {"validity_status.keyword": {"value": "现行有效", "boost": 1.5}}}
                ]
            }
        },
        "size": top_k,
        "highlight": {"fields": {"original_text": {"fragment_size": 160, "number_of_fragments": 3}}}
    }
    return await es_client.search(index="guanwen_segments", body=body)
```

#### 路径4：Weaviate → original_text vector

```python
async def vector_text_search(query: str, top_k: int = 30) -> List[SearchResult]:
    query_vector = await embedding_service.embed(query)
    collection = weaviate_client.collections.get("GuanwenSegmentText")
    results = collection.query.near_vector(
        near_vector=query_vector,
        limit=top_k,
        return_metadata=MetadataQuery(distance=True)
    )
    return [
        SearchResult(
            segment_id=obj.properties["segment_id"],
            score=1 - obj.metadata.distance,
            source_path="vector_on_text"
        )
        for obj in results.objects
    ]
```

### 4.3 候选池策略

默认采用 **宽召回 + 轻过滤 + 去重 + 整体重排**，不在召回阶段做复杂加权评分。

召回阶段的分数只用于：
- 单路内部 Top-K 截断；
- 调试页面展示；
- 评测时分析每一路的召回贡献。

召回阶段不使用 ES BM25 分数、向量相似度分数、关键词命中数做最终融合排序，因为这些分数不在同一量纲，直接加权会降低可解释性。

候选池构建规则：

| 步骤 | 规则 |
|------|------|
| 基础过滤 | 默认过滤无效文件、处理失败文件、正文为空片段 |
| 时效过滤 | 用户未指定历史版本时，默认排除 `已废止/失效`；用户询问历史沿革时保留历史版本 |
| 去重 | 优先按 `stable_id` 去重，其次按 `content_hash` 去重 |
| 信息保留 | 保留每个候选片段的 `source_paths`、`rank_in_path`、`raw_score`、ES 高亮 |
| 候选规模 | 每路建议 Top 30，去重后控制在 50-80 条进入 reranker |
| 排序方式 | 进入 reranker 前只做稳定排序，不做相关性加权；稳定排序可按“多路命中数量、最小单路排名、segment_index”兜底 |

```python
def build_candidate_pool(
    path_results: Dict[str, List[SearchResult]],
    max_candidates: int = 80,
) -> List[CandidateSegment]:
    candidates = {}

    for path_name, results in path_results.items():
        for rank, result in enumerate(results, start=1):
            if result.invalid_document or not result.original_text:
                continue
            if result.validity_status in {"已废止", "失效"} and not result.query_requires_history:
                continue

            key = result.stable_id or result.content_hash or str(result.segment_id)
            candidate = candidates.setdefault(key, CandidateSegment.from_result(result))
            candidate.source_paths.append(path_name)
            candidate.rank_in_path[path_name] = rank
            candidate.raw_scores[path_name] = result.score

    # 这里只是候选截断兜底，不代表最终相关性排序。
    return sorted(
        candidates.values(),
        key=lambda c: (-len(c.source_paths), min(c.rank_in_path.values()), c.segment_index),
    )[:max_candidates]
```

### 4.4 整体重排策略

Reranker 将每个候选片段作为完整证据排序。输入不只包含原文，还包含关键词、元数据、摘要和法规路径。

```text
Query:
进口货物最晚什么时候申报，逾期会怎样？

Candidate:
标题：中华人民共和国海关进出口货物申报管理规定(2025)
发文字号：中华人民共和国海关总署令第277号
时效性：现行有效
实施日期：2025-05-01
效力级别：部门规章
章节：第二章/第七条
关键词：申报期限、进口货物、转关运输货物、滞报金
摘要：本条规定进口、出口及转关运输货物的申报期限，并说明逾期申报依法征收滞报金。
原文：第七条 进口货物的收货人、受委托的报关企业应当自交通运输工具申报进境之日起十四日内向海关申报...
```

这样把相关性判断交给通义千问 ReRank 8B，召回阶段只负责尽可能把候选找全。该策略比手工加权更适合海关法规场景，因为相关性往往取决于标题、法规号、时效性、条款语义和原文限定条件的组合判断。

### 4.5 检索日志

每次检索自动记录到 `gw_retrieval_logs`，包含：
- 原始 query
- 四路各自的结果（segment_id + score 列表）
- 合并后结果
- 重排序后最终结果
- 各阶段耗时（ms）

前端 **RetrievalDebug** 页面基于此日志数据进行可视化。

---

## 5. 文档处理流水线

### 5.1 四阶段流程

```
Stage 1: 导入 (Ingestion)
    │  读取文本文件 → 计算 SHA-256 hash → 去重检查
    │  写入 gw_documents (status=pending)
    ▼
Stage 2: LLM 语义分段 (Segmentation)
    │  全文送入 LLM → 按语义边界切分
    │  每段 200-800 字，不拆条款/条目
    │  长文档用滑动窗口（6000字+500字重叠）
    │  写入 gw_segments
    ▼
Stage 3: LLM 丰富 (Enrichment)
    │  每段提取关键词（5-15个）→ keywords
    │  每段生成摘要（50-150字）→ summary
    │  更新 gw_segments
    ▼
Stage 4: 索引 (Indexing)
    │  摘要 → embedding → 写入 Weaviate
    │  更新 weaviate_uuid
    │  PostgreSQL 全文索引自动更新
    │  更新 gw_documents (status=completed)
```

### 5.2 LLM Prompt 设计

#### 语义分段 Prompt

```
你是海关领域文档分析专家。请将以下海关文档按语义边界切分为多个片段。

规则：
1. 每个片段 200-800 个中文字符
2. 不要拆分法规条款（如"第X条"及其内容保持在一个片段内）
3. 相关的子条款与父条款保持在一起
4. 保留编号和引用信息
5. 每个片段应该是一个语义完整的独立信息单元

文档内容：
{document_text}

输出JSON格式：
[
  {"text": "片段1原文...", "metadata": {"type": "regulation_clause", "ref": "第X条"}},
  {"text": "片段2原文...", "metadata": {"type": "procedure_step"}},
  ...
]
```

#### 关键词提取 Prompt

```
从以下海关文档片段中提取 5-15 个关键词。
重点关注：海关术语、法规名称、商品编码、业务流程名称、机构名称、法律引用。
输出 JSON 数组。

片段：{segment_text}

关键词：
```

#### 摘要生成 Prompt

```
为以下海关文档片段撰写简洁摘要（50-150个中文字符）。
摘要应捕捉核心含义，适合用于语义检索。

片段：{segment_text}

摘要：
```

### 5.3 批处理设计

```python
class BatchProcessor:
    def __init__(self, concurrency: int = 5, retry_max: int = 3):
        self.semaphore = asyncio.Semaphore(concurrency)
        self.retry_max = retry_max

    async def process_all(self, file_paths: List[str]):
        # Phase 1: 批量导入（I/O 操作，快速）
        documents = await self._batch_ingest(file_paths)

        # Phase 2: 批量分段（LLM 调用，控制并发）
        for doc in documents:
            async with self.semaphore:
                segments = await self._segment_document(doc)

        # Phase 3: 批量丰富（LLM 调用，可批量）
        for segment_batch in chunked(all_segments, batch_size=10):
            async with self.semaphore:
                await self._enrich_batch(segment_batch)

        # Phase 4: 批量索引（Embedding + Weaviate）
        await self._batch_index(all_segments)
```

- 并发控制：`asyncio.Semaphore(5)` 限制同时 5 个 LLM 请求
- 重试机制：LLM API 调用失败自动重试（指数退避）
- 进度追踪：更新 `gw_documents.status`，前端可轮询

---

## 6. Agent 与工具设计

### 6.1 ReAct Agent

```python
class CustomsAgent:
    """ReAct 模式海关智能体：思考 → 行动 → 观察 → 循环"""

    SYSTEM_PROMPT = """你是一个专业的海关业务助手。你可以使用以下工具来回答用户问题：

    1. 海关知识库查询 - 检索海关法规、政策、业务规定
    2. 报关单号查询 - 根据报关单号查询报关单信息
    3. 商品归类 - 根据商品描述查询HS编码和归类建议

    请根据用户问题，决定是否需要使用工具，并给出准确的回答。
    回答时请引用具体的法规条文和来源。"""

    async def run(self, query: str, history: List[Message]):
        messages = [{"role": "system", "content": self.SYSTEM_PROMPT}]
        messages.extend(history)
        messages.append({"role": "user", "content": query})

        for step in range(MAX_STEPS := 5):
            response = await self.llm.chat(
                messages=messages,
                tools=self.tool_registry.get_schemas()
            )

            if response.tool_calls:
                for tool_call in response.tool_calls:
                    result = await self.tool_registry.execute(
                        tool_call.name, tool_call.arguments
                    )
                    yield {"type": "tool_call", "tool": tool_call.name, "result": result}
                    messages.append({"role": "tool", "content": json.dumps(result)})
            else:
                yield {"type": "answer", "content": response.content}
                break
```

### 6.2 模拟工具

| 工具名 | 输入 | 输出 | 说明 |
|--------|------|------|------|
| 报关单号查询 | declaration_no: str | 报关单状态、贸易方式、企业、商品列表 | 模拟数据 |
| 商品归类 | description: str | HS编码建议、归类依据、相关规则 | LLM + RAG |
| 海关知识库查询 | query: str, top_k: int | 相关片段列表（含原文、来源） | 封装多路召回 |

### 6.3 MCP 微服务

```python
# mcp_service/server.py
from fastmcp import FastMCP

mcp = FastMCP(
    name="GuanWen Customs MCP Service",
    instructions="海关智能体 MCP 服务：报关单查询、商品归类、知识库检索",
)

# 注册工具...

if __name__ == "__main__":
    mcp.run(transport="sse", host="0.0.0.0", port=8100)
```

- 独立进程运行，端口 8100
- SSE transport，可供 Dify / Claude Desktop 等外部系统调用
- 工具逻辑委托给 backend API 或直接提供模拟数据

---

## 7. API 接口设计

### 7.1 文档管理 `/api/v1/documents/`

| 方法 | 路径 | 说明 |
|------|------|------|
| POST | `/upload` | 上传单个文档 |
| POST | `/batch-upload` | 批量上传 |
| GET | `/` | 文档列表（分页） |
| GET | `/{id}` | 文档详情 + 片段列表 |
| DELETE | `/{id}` | 删除文档及其片段 |
| POST | `/{id}/reprocess` | 重新处理失败的文档 |
| GET | `/stats` | 处理统计 |
| POST | `/batch-process` | 触发批量处理流水线 |
| GET | `/pipeline-status` | 流水线处理状态 |

### 7.2 多路召回 `/api/v1/retrieval/`

| 方法 | 路径 | 说明 |
|------|------|------|
| POST | `/search` | 多路召回检索（返回最终排序结果） |
| POST | `/search-debug` | 多路召回检索（返回各路详细信息，供调试页面使用） |
| POST | `/single-path` | 单路检索（指定某一路，用于对比测试） |
| GET | `/segments/{id}` | 获取片段详情 |
| GET | `/logs` | 检索日志查询 |

#### 核心请求/响应模型

```python
# 检索请求
class RetrievalRequest(BaseModel):
    query: str                              # 用户查询
    top_k: int = 10                         # 返回片段数
    paths_enabled: List[str] = [            # 启用的路径
        "es_on_summary",
        "vector_on_summary",
        "es_on_text",
        "vector_on_text"
    ]
    rerank: bool = True                     # 是否重排序
    candidate_strategy: str = "light_filter" # light_filter / rrf_debug / weighted_debug
    max_candidates: int = 80                # 进入 reranker 的最大候选数
    tag_filter: Optional[List[int]] = None  # 标签过滤
    validity_filter: Optional[str] = None   # 现行有效/历史版本/全部

# 调试响应（search-debug 接口）
class RetrievalDebugResponse(BaseModel):
    query: str
    final_segments: List[SegmentResult]     # 最终排序结果
    path_details: Dict[str, PathResult]     # 各路详情
    timing: TimingInfo                      # 各阶段耗时
    total_candidates: int                   # 去重前候选数
    unique_candidates: int                  # 去重后候选数

class PathResult(BaseModel):
    segments: List[SegmentResult]
    count: int
    time_ms: int

class SegmentResult(BaseModel):
    segment_id: int
    document_id: int
    filename: str
    original_text: str
    summary: str
    keywords: List[str]
    score: float
    source_paths: List[str]                 # 哪些路径召回了此片段
    rank_in_path: Dict[str, int]            # 在各路径中的排名
```

### 7.3 智能对话 `/api/v1/chat/`

| 方法 | 路径 | 说明 |
|------|------|------|
| POST | `/completions` | Agent 对话（SSE 流式） |
| GET | `/conversations` | 对话列表 |
| GET | `/conversations/{id}` | 对话消息 |
| DELETE | `/conversations/{id}` | 删除对话 |
| GET | `/tools` | 可用工具列表 |

### 7.4 标签体系 `/api/v1/tags/`

| 方法 | 路径 | 说明 |
|------|------|------|
| GET | `/tree` | 完整标签树 |
| GET | `/dimensions` | 顶层维度列表 |
| GET | `/{id}/segments` | 某标签关联的片段 |
| POST | `/extract` | 触发标签抽取 |
| GET | `/extract/status` | 抽取进度 |

### 7.5 测试集 `/api/v1/testsets/`

| 方法 | 路径 | 说明 |
|------|------|------|
| GET | `/` | 测试集列表 |
| GET | `/{id}` | 单条详情 |
| POST | `/generate` | 触发测试集生成 |
| GET | `/generate/status` | 生成进度 |
| POST | `/evaluate` | 运行评估 |
| GET | `/evaluate/results` | 评估结果 |

### 7.6 系统 `/api/v1/system/`

| 方法 | 路径 | 说明 |
|------|------|------|
| GET | `/health` | 健康检查 |
| GET | `/stats` | 系统统计（文档数、片段数、标签数等） |

---

## 8. 前端页面设计

### 8.1 导航结构

```
侧边栏菜单：
├── 智能问答      (ChatView)           — 主对话界面
├── 检索调试      (RetrievalDebug)     — 多路召回可视化 ★核心展示页
├── 文档管理      (DocumentManager)    — 文档 CRUD + 处理
├── 标签体系      (TagExplorer)        — 标签分类浏览
├── 测试评估      (TestSetView)        — 测试集 & 评估结果
└── 流程监控      (PipelineMonitor)    — 流水线状态
```

### 8.2 各页面设计

#### 智能问答 ChatView

```
┌─────────────────────────────────────────────────────────────────┐
│  ┌──────────┐  ┌─────────────────────────────┐  ┌───────────┐  │
│  │ 对话列表  │  │        对话区域              │  │ 检索详情   │  │
│  │          │  │                             │  │           │  │
│  │ 对话1    │  │ 🤖 回答内容(SSE流式)         │  │ 召回片段   │  │
│  │ 对话2    │  │                             │  │ 来源文档   │  │
│  │ 对话3    │  │ 📎 [工具调用展示]            │  │ 相关度分数  │  │
│  │          │  │    报关单号查询 → 结果        │  │           │  │
│  │          │  │                             │  │           │  │
│  │          │  │ 📄 来源引用: [文件名:片段N]   │  │           │  │
│  │          │  │                             │  │           │  │
│  │          │  │ ┌─────────────────────────┐ │  │           │  │
│  │          │  │ │ 输入框          [发送]   │ │  │           │  │
│  │          │  │ └─────────────────────────┘ │  │           │  │
│  └──────────┘  └─────────────────────────────┘  └───────────┘  │
└─────────────────────────────────────────────────────────────────┘
```

#### 检索调试 RetrievalDebug ★

这是**核心展示页面**，供技术团队讨论技术路线。

```
┌──────────────────────────────────────────────────────────────────┐
│  [搜索框: 输入查询]                                    [搜索]     │
│                                                                  │
│  ┌── ES摘要 ──┐ ┌─ 摘要向量 ─┐ ┌── ES原文 ──┐ ┌─ 原文向量 ─┐ │
│  │⏱23ms 📊15条│ │⏱45ms 📊20条│ │⏱31ms 📊18条│ │⏱48ms 📊20条│ │
│  │1.片段A .95 │ │1.片段C .91 │ │1.片段A .88 │ │1.片段F .86 │ │
│  │2.片段B .82 │ │2.片段A .87 │ │2.片段D .76 │ │2.片段A .84 │ │
│  │3.片段D .71 │ │3.片段E .83 │ │3.片段C .72 │ │3.片段C .79 │ │
│  └────────────┘ └────────────┘ └────────────┘ └────────────┘ │
│                                                                  │
│  ┌────── 候选池 ────────────────────────────────────────────┐    │
│  │ 去重前: 73条 → 去重后: 36条   策略: 轻过滤 + 去重          │    │
│  │                                                          │    │
│  │ 片段A  来源: [ES摘要 摘要向量 ES原文 原文向量]             │    │
│  │ 片段C  来源: [摘要向量 ES原文 原文向量]                    │    │
│  │ 片段D  来源: [ES摘要 ES原文]                              │    │
│  └──────────────────────────────────────────────────────────┘    │
│                                                                  │
│  ┌────── 重排序结果 ────────────────────────────────────────┐    │
│  │ Reranker: Qwen ReRank 8B   ⏱ 120ms                      │    │
│  │                                                          │    │
│  │ 1. 片段C  0.96  [查看详情]                                │    │
│  │ 2. 片段A  0.93  [查看详情]                                │    │
│  │ 3. 片段D  0.81  [查看详情]                                │    │
│  └──────────────────────────────────────────────────────────┘    │
│                                                                  │
│  总耗时: 219ms                                                   │
└──────────────────────────────────────────────────────────────────┘
```

- 单路分数仅在对应路径卡片中展示，用于调试，不作为最终排序依据
- 多路都召回的片段高亮标记 badge
- 点击片段展开详情（原文、摘要、关键词、来源文件）
- 可切换候选池策略（轻过滤/RRF调试/加权调试）做实验对比

#### 其他页面

- **文档管理**：上传 + 列表(状态筛选) + 点击查看片段 + 批处理按钮 + 进度条
- **标签体系**：左侧树形(el-tree) + 右侧关联片段 + 词云(ECharts)
- **测试评估**：测试集表格 + 生成/评估按钮 + Recall@K / MRR 折线图(ECharts) + 逐条详情
- **流程监控**：各阶段进度条 + 错误日志 + 重试按钮

---

## 9. 标签体系抽取

### 9.1 两阶段流程

**阶段一：自底向上提取**

对每个片段，LLM 提取五维标签：

| 维度 | 示例标签 |
|------|---------|
| 业务领域 | 进口、出口、转关、保税、跨境电商、过境 |
| 法规类型 | 法律、行政法规、部门规章、公告、通知、规范性文件 |
| 商品大类 | 机电产品、纺织品、化工品、农产品、食品、矿产品 |
| 业务环节 | 申报、查验、征税、放行、后续核查、稽查 |
| 适用主体 | 报关企业、进出口收发货人、海关、检验检疫机构 |

```
LLM Prompt:
分析以下海关文档片段，提取以下维度的标签：
1. 业务领域  2. 法规类型  3. 商品大类  4. 业务环节  5. 适用主体

输出 JSON: {"维度名": ["标签1", "标签2", ...], ...}

片段：{segment_text}
```

**阶段二：自顶向下合并**

```
所有片段标签汇总 → 统计频次
    ↓
LLM 合并同义词/近义词（如"进口货物"与"进口"合并）
    ↓
LLM 构建 2-3 层层级结构
    ↓
写入 gw_tags 表
    ↓
重新映射片段标签 → gw_segment_tags
```

---

## 10. 测试集生成 & 评估

### 10.1 生成策略

```
1. 从 gw_segments 中采样片段（确保覆盖不同文档、主题、难度）
2. 将相邻/相关片段聚类
3. 每个聚类用 LLM 生成 1-3 条 Q&A：
   - question: 海关人员可能问的自然语言问题
   - answer: 基于片段内容的事实性回答
   - key_points: 答案必须包含的要点
   - regulation_refs: 引用的法规（如"海关法第25条"）
   - difficulty: easy / medium / hard
4. 去重（embedding 相似度去除近似问题）
5. 质量过滤（LLM 审核低质量条目）
6. 目标：200 条，覆盖多样主题和难度
```

### 10.2 评估指标

| 指标 | 公式 | 说明 |
|------|------|------|
| **Hit Rate @K** | 前K条中包含任一相关片段的比例 | 基本召回能力 |
| **Recall @5** | 前5条中相关片段数 / 总相关片段数 | 前5条的召回率 |
| **Recall @10** | 前10条中相关片段数 / 总相关片段数 | 前10条的召回率 |
| **MRR** | 1 / (第一个相关片段的排名) | 排序质量 |

评估流程：
```python
for test_case in testset:
    retrieved = multi_path_search(test_case.question, top_k=20)
    retrieved_ids = [s.segment_id for s in retrieved]
    expected_ids = test_case.source_segment_ids

    hit_at_10 = any(sid in expected_ids for sid in retrieved_ids[:10])
    recall_at_5 = len(set(retrieved_ids[:5]) & set(expected_ids)) / len(expected_ids)
    recall_at_10 = len(set(retrieved_ids[:10]) & set(expected_ids)) / len(expected_ids)
    mrr = next((1/(i+1) for i, sid in enumerate(retrieved_ids) if sid in expected_ids), 0)
```

前端展示：ECharts 折线图对比不同策略、不同参数下的指标变化。

---

## 11. 实施计划

| 阶段 | 内容 | 产出 | 验证方式 |
|------|------|------|---------|
| **1. 基础搭建** | 项目初始化、DB 建表、核心服务封装(LLM/Embedding/Weaviate)、配置管理 | 可运行的 FastAPI 骨架 | 单元测试 LLM、Weaviate CRUD |
| **2. 文档流水线** | 导入→分段→丰富→索引，批处理 CLI 脚本 | `scripts/batch_ingest.py` 可用 | 处理 10-20 份文档，检查片段质量 |
| **3. 多路召回** | ES 摘要、摘要向量、ES 原文、原文向量四路搜索 + 轻过滤候选池 + 整体重排 + API 接口 | `/api/v1/retrieval/search-debug` 可用 | 手动查询对比单路、双路、四路效果 |
| **4. Agent + MCP** | ReAct Agent、模拟工具、SSE 对话、MCP 服务 | 对话和 MCP 服务可用 | 端到端对话测试 |
| **5. 前端网站** | 6 个页面，重点检索调试页 | 完整前端可访问 | Demo 走查 |
| **6. 标签 + 测试集** | 标签抽取、测试集生成、评估流程 | 标签体系 + 200 条测试集 | 评估指标报告 |
| **7. 全量处理** | 1000+ 文档全量跑、完整评估 | 最终评估报告 | 全量指标 |

---

## 12. 关键依赖

### Python 后端

```
fastapi>=0.110
uvicorn[standard]
sqlalchemy[asyncio]>=2.0
asyncpg
alembic
weaviate-client>=4.0
elasticsearch[async]>=8.0
openai>=1.0
jieba
httpx
pydantic-settings
fastmcp
python-multipart
sse-starlette
```

### 前端

```
vue@^3.3
element-plus
pinia
vue-router@4
axios
echarts
vite
@element-plus/icons-vue
sass
marked
highlight.js
```

### 基础设施

```yaml
# docker-compose.yml
services:
  postgres:
    image: postgres:15
    ports: ["5432:5432"]
    environment:
      POSTGRES_DB: guanwen
      POSTGRES_USER: guanwen
      POSTGRES_PASSWORD: guanwen123

  weaviate:
    image: cr.weaviate.io/semitechnologies/weaviate:1.27.0
    ports: ["8080:8080", "50051:50051"]
    environment:
      QUERY_DEFAULTS_LIMIT: 25
      AUTHENTICATION_ANONYMOUS_ACCESS_ENABLED: 'true'
      PERSISTENCE_DATA_PATH: '/var/lib/weaviate'

  elasticsearch:
    image: docker.elastic.co/elasticsearch/elasticsearch:8.15.3
    ports: ["9200:9200"]
    environment:
      discovery.type: single-node
      xpack.security.enabled: "false"
      ES_JAVA_OPTS: "-Xms1g -Xmx1g"
    volumes:
      - es_data:/usr/share/elasticsearch/data

volumes:
  es_data:
```

### 环境变量 (.env.example)

```bash
# Database
DATABASE_URL=postgresql+asyncpg://guanwen:guanwen123@localhost:5432/guanwen

# Weaviate
WEAVIATE_URL=http://localhost:8080

# Elasticsearch
ELASTICSEARCH_URL=http://localhost:9200
ELASTICSEARCH_INDEX=guanwen_segments

# DashScope OpenAI compatible API
DASHSCOPE_API_BASE=https://dashscope.aliyuncs.com/compatible-mode/v1
DASHSCOPE_API_KEY=sk-xxx

# LLM API
LLM_API_BASE=${DASHSCOPE_API_BASE}
LLM_API_KEY=${DASHSCOPE_API_KEY}
LLM_MODEL=qwen-plus

# Embedding
EMBEDDING_API_BASE=${DASHSCOPE_API_BASE}
EMBEDDING_API_KEY=${DASHSCOPE_API_KEY}
EMBEDDING_MODEL=qwen-embedding-8b
EMBEDDING_DIMENSIONS=1024

# Reranker
RERANKER_API_BASE=${DASHSCOPE_API_BASE}
RERANKER_API_KEY=${DASHSCOPE_API_KEY}
RERANKER_MODEL=qwen-rerank-8b
RERANK_TOP_N=50
RERANK_TIMEOUT_SECONDS=15

# MCP Service
MCP_SERVICE_PORT=8100

# Backend
BACKEND_HOST=0.0.0.0
BACKEND_PORT=8000
```
