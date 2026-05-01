from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


MODEL_PARAMETER_HINTS: dict[str, dict[str, str]] = {
    "aliyun:qwen-flash": {
        "recommended_use": "意图模型",
    },
    "aliyun:qwen-turbo": {
        "recommended_use": "快速模型",
    },
    "aliyun:qwen-plus": {
        "recommended_use": "问答模型",
    },
    "qxg:Qwen": {
        "recommended_use": "快速/低成本",
    },
    "volcengine:doubao-seed-1-6-flash-250828": {
        "recommended_use": "快速模型",
    },
    "volcengine:doubao-1-5-lite-32k-250115": {
        "recommended_use": "快速模型",
    },
    "volcengine:kimi-k2.5": {
        "recommended_use": "问答模型",
    },
    "mimo:mimo-v25-pro": {
        "recommended_use": "问答模型",
    },
    "mimo:mimo-v2.5": {
        "recommended_use": "快速/问答",
    },
    "deepseek:deepseek-v4-pro": {
        "recommended_use": "问答模型",
    },
    "deepseek:deepseek-v4-flash": {
        "recommended_use": "快速模型",
    },
}


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "关问智能体"
    app_env: str = "local"
    api_prefix: str = "/api/v1"
    system_password: str = "2900@Hzc"
    policy_source_dir: str = "海关政策原文"
    cors_origins: str = "http://localhost:9090,http://127.0.0.1:9090,http://localhost:5173,http://127.0.0.1:5173"
    max_files_on_startup: int = Field(default=300, ge=1)
    segment_target_chars: int = Field(default=900, ge=300)
    database_url: str = "postgresql+asyncpg://guanwen:guanwen@localhost:5432/guanwen"
    elasticsearch_url: str = "http://localhost:9200"
    elasticsearch_index: str = "guanwen_segments"
    weaviate_url: str = "http://localhost:8080"
    dashscope_api_base: str = "https://dashscope.aliyuncs.com/compatible-mode/v1"
    dashscope_base_url: str | None = None
    dashscope_api_key: str = ""
    aliyun_api_base: str | None = None
    aliyun_api_key: str | None = None
    volcengine_api_base: str | None = None
    volcengine_api_key: str | None = None
    mimo_api_base: str | None = None
    mimo_api_key: str | None = None
    qxg_api_base: str | None = None
    qxg_api_key: str | None = None
    deepseek_api_base: str | None = None
    deepseek_api_key: str | None = None
    llm_api_base: str | None = None
    llm_api_key: str | None = None
    llm_model: str = "qwen-plus"
    llm_timeout_seconds: int = 180
    llm_json_timeout_seconds: int = 600
    default_chat_model_id: str = "aliyun:qwen-plus"
    llm_model_options: str = "aliyun:qwen-plus:阿里云 Qwen Plus,aliyun:qwen-flash:阿里云 Qwen Flash,aliyun:qwen-turbo:阿里云 Qwen Turbo"
    embedding_api_base: str | None = None
    embedding_api_key: str | None = None
    embedding_model: str = "qwen-embedding-8b"
    embedding_dimensions: int = 1024
    reranker_api_base: str | None = None
    reranker_api_key: str | None = None
    reranker_model: str = "qwen-rerank-8b"
    rerank_top_n: int = 50
    rerank_timeout_seconds: int = 15
    mcp_service_port: int = 8100

    @property
    def project_root(self) -> Path:
        return Path(__file__).resolve().parents[1]

    @property
    def source_dir_path(self) -> Path:
        path = Path(self.policy_source_dir)
        return path if path.is_absolute() else self.project_root / path

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def resolved_dashscope_base(self) -> str:
        return self.dashscope_base_url or self.dashscope_api_base

    @property
    def resolved_embedding_api_base(self) -> str:
        return self.embedding_api_base or self.resolved_dashscope_base

    @property
    def resolved_embedding_api_key(self) -> str:
        return self.embedding_api_key or self.dashscope_api_key

    @property
    def resolved_llm_api_base(self) -> str:
        return self.llm_api_base or self.resolved_dashscope_base

    @property
    def resolved_llm_api_key(self) -> str:
        return self.llm_api_key or self.dashscope_api_key

    @property
    def resolved_reranker_api_key(self) -> str:
        return self.reranker_api_key or self.dashscope_api_key

    @property
    def chat_model_options(self) -> list[dict[str, str]]:
        options: list[dict[str, str]] = []
        for raw_option in self.llm_model_options.split(","):
            parts = [part.strip() for part in raw_option.split(":", 2)]
            if len(parts) < 2 or not parts[0] or not parts[1]:
                continue
            provider, model = parts[0], parts[1]
            label = parts[2] if len(parts) == 3 and parts[2] else f"{provider} {model}"
            options.append(
                {
                    "id": f"{provider}:{model}",
                    "provider": provider,
                    "model": model,
                    "label": label,
                    **MODEL_PARAMETER_HINTS.get(f"{provider}:{model}", {}),
                }
            )
        if options:
            return options
        return [
            {
                "id": f"aliyun:{self.llm_model}",
                "provider": "aliyun",
                "model": self.llm_model,
                "label": f"阿里云 {self.llm_model}",
            }
        ]

    def resolve_chat_model(self, model_id: str | None = None) -> dict[str, str]:
        selected_id = model_id or self.default_chat_model_id
        options = self.chat_model_options
        selected = next((option for option in options if option["id"] == selected_id), options[0])
        provider = selected["provider"]
        return {
            **selected,
            "api_base": self._provider_api_base(provider),
            "api_key": self._provider_api_key(provider),
        }

    def _provider_api_base(self, provider: str) -> str:
        if provider in {"aliyun", "ali", "dashscope"}:
            return self.aliyun_api_base or self.resolved_dashscope_base
        if provider in {"volcengine", "volcano", "ark"}:
            return self.volcengine_api_base or self.resolved_llm_api_base
        if provider == "mimo":
            return self.mimo_api_base or self.resolved_llm_api_base
        if provider == "qxg":
            return self.qxg_api_base or self.resolved_llm_api_base
        if provider == "deepseek":
            return self.deepseek_api_base or "https://api.deepseek.com"
        return self.resolved_llm_api_base

    def _provider_api_key(self, provider: str) -> str:
        if provider in {"aliyun", "ali", "dashscope"}:
            return self.aliyun_api_key or self.dashscope_api_key
        if provider in {"volcengine", "volcano", "ark"}:
            return self.volcengine_api_key or self.resolved_llm_api_key
        if provider == "mimo":
            return self.mimo_api_key or self.resolved_llm_api_key
        if provider == "qxg":
            return self.qxg_api_key or self.resolved_llm_api_key
        if provider == "deepseek":
            return self.deepseek_api_key or self.resolved_llm_api_key
        return self.resolved_llm_api_key


@lru_cache
def get_settings() -> Settings:
    return Settings()
