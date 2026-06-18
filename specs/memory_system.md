# Memory System Spec

## 设计原则

> **每一次读取记忆都是第一次读取。** 记忆系统不维护连续状态，每次检索都是独立的快照重建。

## 记忆分层

```
┌──────────────────────────────────────────────────────────────┐
│                   Agent Loop (当前会话)                       │
│                                                              │
│  ┌──────────────────────────────────────────────────────┐   │
│  │  Working Memory (工作记忆)                            │   │
│  │  ──────────────────────                               │   │
│  │  • 当前对话的消息列表 (messages[])                      │   │
│  │  • 当前正在执行的工具调用状态                            │   │
│  │  • 生命周期: 一次对话 (AgentLoop.run)                   │   │
│  │  • 存储位置: AgentLoop 内部变量                         │   │
│  └──────────────────────────────────────────────────────┘   │
│              │ 会话结束时 → 归档                             │
│              ▼                                              │
│  ┌──────────────────────────────────────────────────────┐   │
│  │  Episodic Memory (情景记忆)                           │   │
│  │  ──────────────────────                               │   │
│  │  • 完整的对话历史 (user input + AI response)            │   │
│  │  • 工具调用记录 (tool + args + result)                 │   │
│  │  • 生命周期: 持久化 (24h TTL)                         │   │
│  │  • 存储: SQLite + FTS5                                │   │
│  │  • 检索方式: 按时间/关键词 FTS5 搜索                   │   │
│  └──────────────────────────────────────────────────────┘   │
│              │ 重要信息 → 提炼                              │
│              ▼                                              │
│  ┌──────────────────────────────────────────────────────┐   │
│  │  Semantic Memory (语义记忆)                           │   │
│  │  ──────────────────────                               │   │
│  │  • 用户偏好 (语言/习惯/设置)                           │   │
│  │  • 关键事实 (用户的工作/项目/兴趣)                      │   │
│  │  • 交互模式 (用户喜欢的回复风格)                        │   │
│  │  • 生命周期: 持久化 (无限期)                           │   │
│  │  • 存储: SQLite + FTS5                                │   │
│  │  • 检索方式: 按 relevance 排序的 key-value 对           │   │
│  └──────────────────────────────────────────────────────┘   │
│              │ 重复模式 → 固化                              │
│              ▼                                              │
│  ┌──────────────────────────────────────────────────────┐   │
│  │  Procedural Memory (程序记忆)                         │   │
│  │  ──────────────────────                               │   │
│  │  • 用户自定义技能 (Skill 定义)                         │   │
│  │  • 工作流模板 (常用操作序列)                            │   │
│  │  • 工具使用偏好                                        │   │
│  │  • 生命周期: 持久化 (用户管理)                          │   │
│  │  • 存储: 文件系统 (YAML/MD) + SQLite 索引              │   │
│  └──────────────────────────────────────────────────────┘   │
└──────────────────────────────────────────────────────────────┘
```

## 记忆检索流程 (Memory Recall)

每次 AgentLoop 开始前执行的统一检索：

```
AgentLoop.run(task)
  → MemoryRecall.recall(task)
      ├── EpisodicRecall:    搜索相关历史对话
      │     query = extract_keywords(task)
      │     results = FTS5(query, scope="episodic", limit=5)
      │     → max 2000 tokens
      │
      ├── SemanticRecall:    搜索相关事实
      │     results = FTS5(query, scope="semantic", limit=10)
      │     → max 3000 tokens
      │
      ├── ProceduralRecall:  加载匹配的 Skill
      │     skills = match_skill(task)
      │     → max 2000 tokens
      │
      └── ContextAssembly:   组装上下文
            prompt = SYSTEM_PROMPT
            if episodic:  prompt += "\n## 相关历史\n" + episodic
            if semantic:  prompt += "\n## 已知信息\n" + semantic
            if procedural: prompt += "\n## 可用技能\n" + procedural
            → 总 token 限制 7000
```

## 记忆写入流程 (Memory Write)

```
AgentLoop.run 结束时:
  → Working Memory 过期 (自动丢弃)
  → EpisodicMemory.store(session_id, messages, tool_calls)
      → 存储完整对话 + 工具调用
      → 自动 TTL: 24h 后可回收

用户显式要求"记住":
  → SemanticMemory.store(key, value, importance=5)
      → key: 事实标识
      → value: 事实内容
      → importance: 1-10 (影响检索排序权重)

系统自动提炼:
  → 会话结束后异步分析:
      → 提取用户偏好 → SemanticMemory.store("preference.*", ...)
      → 提取关键事实 → SemanticMemory.store("fact.*", ...)
      → 学习交互模式 → ProceduralMemory.store("pattern.*", ...)
```

## 数据模型

```python
@dataclass
class MemoryEntry:
    key: str          # 唯一标识
    tier: str         # "episodic" | "semantic" | "procedural"
    scope: str        # "global" | "user" | "session"
    content: str      # 正文
    importance: int   # 1-10 (仅 semantic)
    ttl: int          # 过期时间戳 (0=永不过期)
    created_at: int
    tags: list[str]   # 标签 (用于分类检索)

@dataclass 
class RecallResult:
    episodic: list[MemoryEntry]
    semantic: list[MemoryEntry]
    procedural: list[MemoryEntry]
    total_tokens: int
```

## Token 预算

| 记忆层 | 最大 Token | 超限策略 |
|--------|-----------|---------|
| Episodic | 2000 | 按 relevance 截断 |
| Semantic | 3000 | 按 importance 截断 |
| Procedural | 2000 | 按使用频率截断 |
| **总计** | **7000** | 全局硬限制 |

## 实现

```python
class MemorySystem:
    """统一记忆系统入口"""

    def __init__(self, db_path: str):
        self.episodic = EpisodicStore(db_path)
        self.semantic = SemanticStore(db_path)
        self.procedural = ProceduralStore(db_path)

    async def recall(self, query: str, max_tokens: int = 7000) -> RecallResult:
        """检索所有相关记忆"""
        episodic = await self.episodic.search(query, token_budget=2000)
        semantic = await self.semantic.search(query, token_budget=3000)
        procedural = await self.procedural.search(query, token_budget=2000)
        return RecallResult(episodic, semantic, procedural)

    async def store_episodic(self, session_id: str, messages: list):
        """存储会话历史"""
        await self.episodic.store(session_id, messages)

    async def store_semantic(self, key: str, content: str, importance: int = 5):
        """存储语义记忆"""
        await self.semantic.store(key, content, importance)

    async def cleanup(self):
        """清理过期条目"""
        await self.episodic.cleanup()
```

```python
class EpisodicStore:
    """情景记忆 - 完整对话历史"""

    async def search(self, query: str, token_budget: int) -> list[MemoryEntry]:
        """FTS5 搜索 + 按 relevance 截断到 token_budget"""

    async def store(self, session_id: str, messages: list):
        """存储一次完整会话"""

    async def cleanup(self):
        """删除超过 TTL 的条目"""


class SemanticStore:
    """语义记忆 - 关键事实与偏好"""

    async def search(self, query: str, token_budget: int) -> list[MemoryEntry]:
        """FTS5 搜索 + 按 importance 排序 + 截断"""

    async def store(self, key: str, content: str, importance: int = 5):
        """存储或更新事实"""


class ProceduralStore:
    """程序记忆 - 技能与工作流"""

    async def search(self, query: str, token_budget: int) -> list[MemoryEntry]:
        """技能匹配 + 按使用频率排序"""

    async def store(self, key: str, content: str):
        """注册技能"""
```
