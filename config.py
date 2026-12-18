from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # App
    APP_ENV: str = "production"
    APP_SECRET_KEY: str
    FRONTEND_URL: str = "http://localhost:5173"

    # Database
    DATABASE_URL: str

    # Redis / Celery
    CELERY_BROKER_URL: str
    CELERY_RESULT_BACKEND: str

    # Segurança
    FERNET_KEY: str
    ADMIN_PIN: str = ""
    ADMIN_EMAIL: str = ""

    # Google Drive
    GOOGLE_CLIENT_ID: str = ""
    GOOGLE_CLIENT_SECRET: str = ""
    GOOGLE_REDIRECT_URI: str = ""

    # Whisper
    WHISPER_MODEL: str = "large-v3-turbo"

    # Renderização e Desempenho (fast = 720x1280 otimizado para 2 CPUs | hq = 1080x1920 Full HD)
    RENDER_PRESET: str = "fast"
    FFMPEG_PRESET: str = "veryfast"
    FFMPEG_THREADS: int = 2

    # LLM (Gemini / Groq / Cerebras / OpenRouter / OpenAI / Ollama)
    GEMINI_API_KEY: str = ""
    GEMINI_MODEL: str = "gemini-2.5-flash"
    GROQ_API_KEY: str = ""
    GROQ_MODEL: str = "openai/gpt-oss-120b"
    GROQ_FALLBACK_MODEL: str = "openai/gpt-oss-20b"
    CEREBRAS_API_KEY: str = ""
    CEREBRAS_MODEL: str = "llama3.1-8b"
    OPENROUTER_API_KEY: str = ""
    OPENROUTER_MODEL: str = "meta-llama/llama-3.3-70b-instruct:free"
    OPENAI_API_KEY: str = ""
    OLLAMA_BASE_URL: str = ""
    OLLAMA_MODEL: str = "phi3:mini"

    # yt-dlp PO Token (Proof of Origin)
    YTDLP_PO_TOKEN: str = ""

    # Cloudflare Workers AI (Whisper gratuito)
    CLOUDFLARE_ACCOUNT_ID: str = ""
    CLOUDFLARE_API_TOKEN: str = ""

    # Provedores de Transcrição Avançada
    DEEPGRAM_API_KEY: str = ""
    ASSEMBLYAI_API_KEY: str = ""

    # Ingestão / Download Alternativo (Cobalt)
    COBALT_API_URL: str = ""

    # Cloudflare R2 (Storage S3-compatible gratuito)
    R2_ACCOUNT_ID: str = ""
    R2_ACCESS_KEY_ID: str = ""
    R2_SECRET_ACCESS_KEY: str = ""
    R2_BUCKET_NAME: str = ""
    R2_PUBLIC_URL: str = ""

    # Storage
    VIDEO_TMP_DIR: str = "/tmp/videos"
    VIDEO_OUTPUT_DIR: str = "/app/outputs"
    VIDEO_CLEANUP_AFTER_SECONDS: int = 3600
    MAX_UPLOAD_SIZE_BYTES: int = 500 * 1024 * 1024  # 500 MB limite padrão

    # Buffer Gateway
    BUFFER_GATEWAY_URL: str = "https://hub.flowmedia.com.br"
    BUFFER_GATEWAY_API_KEY: str = ""
    BUFFER_GATEWAY_PROFILE: str = "clipe-que-vale"
    BUFFER_GATEWAY_DEFAULT_SERVICES: str = "tiktok,instagram,youtube,kwai"
    BUFFER_GATEWAY_MODE: str = "shareNow"

    # Cut.Pro API (leitura gratuita de workspace, saldo, conexões, templates e pré-análise)
    CUTPRO_API_KEY: str = ""
    CUTPRO_API_BASE_URL: str = "https://api.cut.pro/api/v1"

    # Engajamento & Capa
    ENABLE_CTA: bool = True
    CTA_DURATION: float = 3.0
    CTA_TEXT: str = "CURTE, COMPARTILHA E SEGUE PARA MAIS! 🔥"
    COVER_OFFSET_MS: int = 1000

    # Retenção & Viralização (Fase 2)
    ENABLE_PUNCH_IN: bool = True

    # Corte adaptativo (alinhamento por pensamento/tema)
    CLIP_ADAPTIVE_ENABLED: bool = True
    CLIP_HARD_MAX_SEC: float = 180.0
    CLIP_HARD_MIN_SEC: float = 20.0
    CLIP_MIN_RATIO: float = 0.5
    CLIP_MAX_RATIO: float = 1.35
    CLIP_END_BACK_SEC: float = 12.0
    CLIP_END_EXTEND_SEC: float = 20.0

    # Compliance & Governança
    CHECK_AUTHORIZED_CHANNELS: bool = False
    ALLOW_CREATIVE_COMMONS_BYPASS: bool = True
    ENABLE_LEGACY_PRESETS: bool = False
    TAKEDOWN_CONTACT_EMAIL: str = "clipequevale@gmail.com"


settings = Settings()
