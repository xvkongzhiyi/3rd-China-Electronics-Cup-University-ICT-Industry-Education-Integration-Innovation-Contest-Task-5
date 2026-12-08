from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "面向行业数据的智能实体挖掘与关系建模系统"
    app_env: str = "development"
    database_url: str = "sqlite:///./data/app.db"
    upload_dir: Path = Path("./data/uploads")
    active_batch_required: bool = True

    app_auth_enabled: bool = False
    app_auth_username: str = "reviewer"
    app_auth_password_hash: str = ""
    app_session_secret: str = ""
    app_session_max_age_seconds: int = 43_200
    app_cookie_secure: bool = False

    model_family: str = "qwen_or_deepseek"
    model_name: str = ""
    model_version: str = ""
    model_parameter_scale: str = ""
    model_base_url: str = ""
    model_api_key: str = ""
    model_provider: str = "openai_compatible"
    model_reasoning_effort: str = "medium"
    model_timeout_seconds: int = 240
    model_max_concurrency: int = 2
    model_prompt_version: str = "v1"
    codex_binary: str = "codex"
    cache_dir: Path = Path("./data/cache")
    model_candidate_chars: int = 55000
    worker_lease_seconds: int = 900
    ocr_enabled: bool = True
    ocr_provider: Literal["local", "aliyun", "tencent"] = "local"
    ocr_timeout_seconds: int = Field(default=30, ge=1, le=300)
    ocr_fallback_local: bool = False
    aliyun_ocr_access_key_id: str = Field(default="", repr=False)
    aliyun_ocr_access_key_secret: SecretStr = Field(default=SecretStr(""), repr=False)
    tencent_ocr_secret_id: str = Field(default="", repr=False)
    tencent_ocr_secret_key: SecretStr = Field(default=SecretStr(""), repr=False)
    tencent_ocr_region: str = "ap-guangzhou"
    max_pdf_pages: int = 1000
    max_ocr_pages: int = 1000
    max_archive_files: int = 10000
    max_archive_bytes: int = 2 * 1024**3
    vision_enabled: bool = False
    model_max_images: int = 6
    model_proxy_url: str = ""
    model_response_format: Literal['json_schema', 'json_object'] = 'json_schema'
    model_thinking_enabled: bool = False
    model_max_output_tokens: int = 32768
    model_evaluation_proxy_for: str = ''
    model_compliance_verified: bool = False
    parser_workers: int = 4
    structured_fast_path: bool = False
    parser_prefetch_workers: int = 0
    pipeline_profile_enabled: bool = False
    batch_telemetry_enabled: bool = False
    batch_telemetry_interval_seconds: int = Field(default=15, ge=5, le=300)
    pdf_ocr_workers: int = 1
    pdf_ocr_global_workers: int = Field(default=4, ge=1, le=32)
    pdf_ocr_parallel_min_pages: int = 64

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    @property
    def model_is_declared(self) -> bool:
        return all(
            [
                self.model_name,
                self.model_version,
                self.model_parameter_scale,
                self.model_base_url,
            ]
        )

    @property
    def competition_model_compliant(self) -> bool:
        # A gateway alias alone cannot prove the competition's model provenance.
        return self.model_compliance_verified and any(x in self.model_name.lower() for x in ("qwen", "deepseek"))


@lru_cache
def get_settings() -> Settings:
    return Settings()

