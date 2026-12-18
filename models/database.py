import uuid
from datetime import datetime
from enum import Enum as PyEnum

from sqlalchemy import String, Integer, Float, DateTime, JSON, Boolean, Text, ForeignKey, text, select
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession

from sqlalchemy.pool import NullPool

from config import settings

engine = create_async_engine(settings.DATABASE_URL, echo=False, poolclass=NullPool)
AsyncSessionLocal = async_sessionmaker(engine, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


class JobStatus(str, PyEnum):
    queued      = "queued"
    downloading = "downloading"
    analyzing   = "analyzing"
    processing  = "processing"
    publishing  = "publishing"
    done        = "done"
    failed      = "failed"
    cancelled   = "cancelled"


class AuthorizedChannel(Base):
    __tablename__ = "authorized_channels"

    id:             Mapped[str]           = mapped_column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    channel_id:     Mapped[str]           = mapped_column(String, unique=True, index=True) # ID no YouTube (ex: UC...)
    name:           Mapped[str]           = mapped_column(String)                         # Ex: "Flow Podcast"
    handle:         Mapped[str | None]    = mapped_column(String, nullable=True, index=True) # Ex: "@flowpdc"
    channel_url:    Mapped[str | None]    = mapped_column(String, nullable=True)          # Ex: "https://youtube.com/@flowpdc"
    policy_notes:   Mapped[str | None]    = mapped_column(String, nullable=True)          # Ex: "Carência de 24h, link na descrição"
    min_delay_hours:Mapped[int]           = mapped_column(Integer, default=24)            # Carência mínima em horas
    credit_template:Mapped[str | None]    = mapped_column(String, nullable=True)          # Template opcional customizado
    category:       Mapped[str | None]    = mapped_column(String, default="podcast_oficial", nullable=True) # podcast_oficial | campanha_clipador | livre_cc
    license_type:   Mapped[str | None]    = mapped_column(String, default="standard_with_rules", nullable=True) # standard_with_rules | clipper_campaign | creative_commons | public_domain
    proof_url:      Mapped[str | None]    = mapped_column(String, nullable=True)          # Link de autorização / regras
    default_niche_preset: Mapped[str | None] = mapped_column(String, default="podcast_mesa", nullable=True) # podcast_mesa | clipador | educativo_cc | general
    is_active:      Mapped[bool]          = mapped_column(Boolean, default=True)
    auto_watch:     Mapped[bool]          = mapped_column(Boolean, default=True, nullable=True) # Monitoramento automático ativo
    last_checked_at:Mapped[datetime | None]= mapped_column(DateTime, nullable=True)
    last_video_id:  Mapped[str | None]    = mapped_column(String, nullable=True)
    created_at:     Mapped[datetime]      = mapped_column(DateTime, default=datetime.utcnow)


class Job(Base):
    __tablename__ = "jobs"

    id:             Mapped[str]           = mapped_column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    user_id:        Mapped[str | None]    = mapped_column(String, nullable=True, index=True)
    status:         Mapped[str]           = mapped_column(String, default=JobStatus.queued)
    source_type:    Mapped[str]           = mapped_column(String)          # youtube | google_drive | upload
    source_url:     Mapped[str | None]    = mapped_column(String, nullable=True)
    source_title:   Mapped[str | None]    = mapped_column(String, nullable=True)
    drive_file_id:  Mapped[str | None]    = mapped_column(String, nullable=True)
    cut_mode:       Mapped[str]           = mapped_column(String)          # highlights | sequential
    part_duration:  Mapped[int]           = mapped_column(Integer, default=72)
    max_clip_duration: Mapped[int]        = mapped_column(Integer, default=72)
    max_clips:      Mapped[int]           = mapped_column(Integer, default=3)
    platforms:      Mapped[list]          = mapped_column(JSON, default=list)
    subtitle_style: Mapped[str]           = mapped_column(String, default="none")  # none | simple | karaoke
    aspect_mode:    Mapped[str]           = mapped_column(String, default="fill")  # fill | blur | split
    niche_preset:   Mapped[str]           = mapped_column(String, default="general", nullable=True) # general | emotional | debate
    enable_hook:    Mapped[bool]          = mapped_column(Boolean, default=True)
    jump_cut:       Mapped[bool]          = mapped_column(Boolean, default=True, nullable=True)
    hook_text:      Mapped[str | None]    = mapped_column(String, nullable=True)
    generated_title:Mapped[str | None]    = mapped_column(String, nullable=True)
    generated_caption: Mapped[str | None] = mapped_column(String, nullable=True)
    publish_mode:   Mapped[str]           = mapped_column(String, default="shareNow")  # shareNow | addToQueue | scheduled | draft
    due_at:         Mapped[str | None]    = mapped_column(String, nullable=True)        # ISO 8601 UTC
    scheduled_at:   Mapped[int | None]    = mapped_column(Integer, nullable=True)
    output_files:   Mapped[list]          = mapped_column(JSON, default=list)
    clip_intervals: Mapped[list | None]   = mapped_column(JSON, default=list, nullable=True)
    error_message:  Mapped[str | None]    = mapped_column(String, nullable=True)

    # Compliance & Governança de Canais e Aprovação Humana
    channel_name:      Mapped[str | None] = mapped_column(String, nullable=True)
    channel_id:        Mapped[str | None] = mapped_column(String, nullable=True)
    channel_handle:    Mapped[str | None] = mapped_column(String, nullable=True)
    upload_date:       Mapped[str | None] = mapped_column(String, nullable=True)
    requires_approval: Mapped[bool]       = mapped_column(Boolean, default=True, nullable=True)
    approval_status:   Mapped[str]        = mapped_column(String, default="pending", nullable=True) # pending | approved | rejected | published

    # Transformação Audiovisual Anti-Content ID (Sprint 2 & 4)
    enable_bgm:        Mapped[bool]       = mapped_column(Boolean, default=True, nullable=True)
    speed_boost:       Mapped[float]      = mapped_column(Float, default=1.0, nullable=True)
    enable_headline:   Mapped[bool]       = mapped_column(Boolean, default=True, nullable=True)
    enable_teaser:     Mapped[bool]       = mapped_column(Boolean, default=False, nullable=True)
    horizontal_flip:   Mapped[bool]       = mapped_column(Boolean, default=False, nullable=True)
    watermark_text:    Mapped[str | None] = mapped_column(String, nullable=True)
    enable_cover:      Mapped[bool]       = mapped_column(Boolean, default=True, nullable=True)
    enable_cta:        Mapped[bool]       = mapped_column(Boolean, default=True, nullable=True)
    cta_text:          Mapped[str | None] = mapped_column(String, nullable=True)
    include_part_numbers: Mapped[bool]    = mapped_column(Boolean, default=True, nullable=True)

    # Rastreamento de Publicação Externa & Kill Switch (Sprint 3)
    platform_post_ids: Mapped[str]        = mapped_column(Text, default="[]", nullable=True) # JSON list de post IDs externos
    buffer_profile:    Mapped[str | None] = mapped_column(String, default="clipe-que-vale", nullable=True)

    created_at:     Mapped[datetime]      = mapped_column(DateTime, default=datetime.utcnow)
    updated_at:     Mapped[datetime]      = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class TakedownRequest(Base):
    """Solicitações formais de remoção de conteúdo (DMCA / Notificação Extrajudicial)."""
    __tablename__ = "takedown_requests"

    id:             Mapped[str]           = mapped_column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    job_id:         Mapped[str | None]    = mapped_column(String, ForeignKey("jobs.id", ondelete="SET NULL"), nullable=True)
    video_url:      Mapped[str | None]    = mapped_column(String, nullable=True)
    claimant_name:  Mapped[str]           = mapped_column(String, nullable=False)
    claimant_email: Mapped[str]           = mapped_column(String, nullable=False)
    reason:         Mapped[str]           = mapped_column(Text, nullable=False)
    status:         Mapped[str]           = mapped_column(String, default="pending", nullable=False) # pending | resolved | rejected
    resolution_notes: Mapped[str | None]  = mapped_column(Text, nullable=True)
    created_at:     Mapped[datetime]      = mapped_column(DateTime, default=datetime.utcnow)
    resolved_at:    Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


DEFAULT_AUTHORIZED_CHANNELS = [
    {
        "name": "Flow Podcast",
        "handle": "@flowpdc",
        "channel_id": "UC4ncvgh5hFr5O83MH7-jRJg",
        "channel_url": "https://www.youtube.com/@flowpdc",
        "min_delay_hours": 24,
        "policy_notes": "Pioneiro dos cortes no Brasil. Carência obrigatória de 24h e menção ao canal oficial.",
        "category": "podcast_oficial",
        "license_type": "standard_with_rules",
        "proof_url": "https://www.youtube.com/@flowpdc",
        "default_niche_preset": "podcast_mesa",
    },
    {
        "name": "Podpah",
        "handle": "@podpah",
        "channel_id": "UCvW6n8Teq8P1lX5mX6qT3qw",
        "channel_url": "https://www.youtube.com/@podpah",
        "min_delay_hours": 0,
        "policy_notes": "Campeonato Podpah 4.0 (Real Oficial). Obrigatório #realoficial em todas as redes, conteúdo e corte 2026+, < 1M views na entrada, edição própria e perfil público.",
        "category": "campanha_podpah_realoficial",
        "license_type": "clipper_campaign",
        "proof_url": "https://realoficial.com.br/campeonatos/01kwdw2eb08wmwt1nzbny50820",
        "default_niche_preset": "podpah_realoficial",
    },
    {
        "name": "Inteligência Ltda.",
        "handle": "@inteligencialtda",
        "channel_id": "UCx8t7U_07uFv4o_B8v5L6tw",
        "channel_url": "https://www.youtube.com/@inteligencialtda",
        "min_delay_hours": 24,
        "policy_notes": "Incentiva clipadores independentes mediante carência de 24h e créditos ao canal oficial.",
        "category": "podcast_oficial",
        "license_type": "standard_with_rules",
        "proof_url": "https://www.youtube.com/@inteligencialtda",
        "default_niche_preset": "podcast_mesa",
    },
    {
        "name": "PrimoCast / Thiago Nigro",
        "handle": "@primocast",
        "channel_id": "UCb_ZqU23K-U6lWq9C3eD_7w",
        "channel_url": "https://www.youtube.com/@primocast",
        "min_delay_hours": 24,
        "policy_notes": "Foco em negócios e finanças. Permite cortes com links oficiais e carência.",
        "category": "campanha_clipador",
        "license_type": "clipper_campaign",
        "proof_url": "https://www.youtube.com/@primocast",
        "default_niche_preset": "clipador",
    },
    {
        "name": "Os Sócios Podcast",
        "handle": "@ossociospodcast",
        "channel_id": "UCk2vU7y8N89aX5W-r8s67ww",
        "channel_url": "https://www.youtube.com/@ossociospodcast",
        "min_delay_hours": 24,
        "policy_notes": "Bruno e Malu Perini. Foco em educação e negócios com créditos e carência de 24h.",
        "category": "campanha_clipador",
        "license_type": "clipper_campaign",
        "proof_url": "https://www.youtube.com/@ossociospodcast",
        "default_niche_preset": "clipador",
    },
    {
        "name": "Toguro (Shape Inexplicável 2.0)",
        "handle": "@TOGURO2023",
        "channel_id": "UCEI44xNfQmAukxMf1kW8d5g",
        "channel_url": "https://www.youtube.com/@TOGURO2023",
        "min_delay_hours": 0,
        "policy_notes": "Campanha AutoClipper: Shape Inexplicável 2.0 (Slimex). 3 hashtags obrigatórias (#toguro #shapeinexplicavel #slimex), proibido @.",
        "category": "campanha_clipador",
        "license_type": "clipper_campaign",
        "proof_url": "https://app.autoclipper.live/campaigns/l55kwz9wmcagibmguth1anyr",
        "default_niche_preset": "toguro_slimex",
    },
    {
        "name": "AchismosTV | Podcast & Gerações",
        "handle": "@AchismosTV",
        "channel_id": "UCxcDCeShqZWIUQuEo2iJSVA",
        "channel_url": "https://www.youtube.com/@AchismosTV",
        "min_delay_hours": 0,
        "policy_notes": "Campanha AutoClipper: AchismosTV (Podcast & Gerações). Motion oficial obrigatório. #achismostv #theclippers @achismostv.",
        "category": "campanha_clipador",
        "license_type": "clipper_campaign",
        "proof_url": "https://www.youtube.com/@AchismosTV",
        "default_niche_preset": "achismos_tv",
    },
    {
        "name": "Nobre Investidor",
        "handle": "@nobreinvestidor",
        "channel_id": "UChflwheq2gtEKnONwfmzqbA",
        "channel_url": "https://www.youtube.com/@nobreinvestidor",
        "min_delay_hours": 0,
        "policy_notes": "Campanha AutoClipper: Nobre Investidor (Rafael). Presença visual do Rafael obrigatória. Proibido promessas de ganho garantido ou recomendação individual. IG: #nobreinvestidor #mercadofinanceiro @umnobreinvestidor | YT: #nobreinvestidor #mercadofinanceiro @nobreinvestidor.",
        "category": "campanha_clipador",
        "license_type": "clipper_campaign",
        "proof_url": "https://app.autoclipper.live/campaigns/w8ht4kodcakd4av4zctaaefq",
        "default_niche_preset": "nobre_investidor",
    },
    {
        "name": "Sicoob",
        "handle": "@sicoob",
        "channel_id": "UCV9K78sah480kZTVHP-HFzA",
        "channel_url": "https://www.youtube.com/@sicoob",
        "min_delay_hours": 0,
        "policy_notes": "Campanha AutoClipper: Sicoob. Motion oficial obrigatório (10s), paleta #00AE9D, CTA 'Assista o vídeo completo no canal do Sicoob', #sicoob #theclippers @sicoob.",
        "category": "campanha_sicoob",
        "license_type": "clipper_campaign",
        "proof_url": "https://app.autoclipper.live/campaigns/ften58so8pizno2pblhvto4a",
        "default_niche_preset": "sicoob",
    },
    {
        "name": "BeFitWay",
        "handle": "@BeFitWay",
        "channel_id": "UCxF5zx1TS9buLYkkRoZRMww",
        "channel_url": "https://www.youtube.com/@BeFitWay",
        "min_delay_hours": 0,
        "policy_notes": "Campanha AutoClipper: BeFitWay. Fitness, dieta e calorias por foto. Proibido Collab no IG. IG/TK: #befitway #theclippers @befitway | YT: #befitway #theclippers @BeFitWay.",
        "category": "campanha_befitway",
        "license_type": "clipper_campaign",
        "proof_url": "https://www.youtube.com/@BeFitWay",
        "default_niche_preset": "befitway",
    },
    {
        "name": "Jon Vlogs",
        "handle": "@JonVlogs",
        "channel_id": "UCbIV7t22dH_d75fv1GP56zA",
        "channel_url": "https://www.youtube.com/@JonVlogs",
        "min_delay_hours": 0,
        "policy_notes": "Campeonato Jon Vlogs (Cut.Pro — R$ 50 mil). Obrigatório #cutpro #jonvlogs na legenda e texto legível 'kick.com/jonvlogs' na tela. Valem lives Kick (kick.com/jonvlogs), vídeos recentes @JonVlogs e participações. Proibido antigos relacionamentos, cassinos/afiliados, carrossel e farm/bots.",
        "category": "campanha_jon_vlogs",
        "license_type": "clipper_campaign",
        "proof_url": "https://cut.pro/pt-BR/championships/jon-vlogs-124898791018704896",
        "default_niche_preset": "jon_vlogs",
    },
    {
        "name": "Robozinho19 (Kick)",
        "handle": "@robozinho19",
        "channel_id": "kick:robozinho19",
        "channel_url": "https://kick.com/robozinho19",
        "min_delay_hours": 0,
        "policy_notes": "Copa dos Cortes do Robozinho19 (Cut.Pro — R$ 40 mil). Redes: TikTok e YouTube Shorts. Obrigatório #publi no início, texto legível 'kick.com/robozinho19' na tela, min 15s. TikTok: #cutpro #robozinho19 @michael19robozinho | YouTube: #cutpro #robozinho19 @m19robozinho.",
        "category": "campanha_robozinho19",
        "license_type": "clipper_campaign",
        "proof_url": "https://cut.pro/studio/championships/134697161035796480",
        "default_niche_preset": "robozinho19",
        "auto_watch": False,
    },
    {
        "name": "Kiko Chicabana Exclusive",
        "handle": "@kikochicabanaoficial",
        "channel_id": "gdrive:1vS3eEcGZC4Q68jrEybHfyHB7zs9Zet9a",
        "channel_url": "https://drive.google.com/drive/folders/1vS3eEcGZC4Q68jrEybHfyHB7zs9Zet9a",
        "min_delay_hours": 0,
        "policy_notes": "Campanha Kiko Chicabana Exclusive (Cut.Pro — R$ 10 mil, R$ 1/1k views, teto R$ 250/vídeo). Redes: TikTok, IG Reels (sem Collab) e YT Shorts. Duração 15s–90s (ideal 30s–90s), mín 720p, áudio oficial do DVD. Obrigatório #publi no início, #cutpro #kikochicabanaexclusive #chicabana @kikochicabanaoficial @chicabana. Proibido watermark, QR code ou CTA externo.",
        "category": "campanha_kiko_chicabana",
        "license_type": "clipper_campaign",
        "proof_url": "https://cut.pro/studio/championships/135085970160275456",
        "default_niche_preset": "kiko_chicabana",
        "auto_watch": False,
    },
    {
        "name": "TEDx Talks",
        "handle": "@tedx",
        "channel_id": "UCsT0YIqwnpJCM-mx7-gSA4Q",
        "channel_url": "https://www.youtube.com/@tedx",
        "min_delay_hours": 0,
        "policy_notes": "Licença Creative Commons aberta (CC BY-NC-ND) com atribuição obrigatória.",
        "category": "livre_cc",
        "license_type": "creative_commons",
        "proof_url": "https://www.ted.com/about/our-organization/our-policies-terms/ted-talks-usage-policy",
        "default_niche_preset": "educativo_cc",
    },
    {
        "name": "NASA",
        "handle": "@nasa",
        "channel_id": "UCLA_DiR1FfKNvjuUpBHmylQ",
        "channel_url": "https://www.youtube.com/@nasa",
        "min_delay_hours": 0,
        "policy_notes": "Material governamental aberto de domínio público (EUA), zero restrição comercial.",
        "category": "livre_cc",
        "license_type": "public_domain",
        "proof_url": "https://www.nasa.gov/nasa-brand-center/images-and-media/",
        "default_niche_preset": "educativo_cc",
    },
    {
        "name": "TV Senado",
        "handle": "@tvsenado",
        "channel_id": "UCV0JpWc2n3d4Nn4T3lE9bAg",
        "channel_url": "https://www.youtube.com/@tvsenado",
        "min_delay_hours": 0,
        "policy_notes": "Emissora pública legislativa brasileira, transmissões públicas livres de copyright privado.",
        "category": "livre_cc",
        "license_type": "public_domain",
        "proof_url": "https://www12.senado.leg.br/noticias/tv-senado",
        "default_niche_preset": "educativo_cc",
    },
]


async def init_db():
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

        # Migração defensiva: adiciona colunas à tabela jobs se não existirem
        alter_statements = [
            "ALTER TABLE jobs ADD COLUMN IF NOT EXISTS channel_name VARCHAR;",
            "ALTER TABLE jobs ADD COLUMN IF NOT EXISTS channel_id VARCHAR;",
            "ALTER TABLE jobs ADD COLUMN IF NOT EXISTS channel_handle VARCHAR;",
            "ALTER TABLE jobs ADD COLUMN IF NOT EXISTS upload_date VARCHAR;",
            "ALTER TABLE jobs ADD COLUMN IF NOT EXISTS requires_approval BOOLEAN DEFAULT TRUE;",
            "ALTER TABLE jobs ADD COLUMN IF NOT EXISTS approval_status VARCHAR DEFAULT 'pending';",
            "ALTER TABLE jobs ADD COLUMN IF NOT EXISTS enable_bgm BOOLEAN DEFAULT TRUE;",
            "ALTER TABLE jobs ADD COLUMN IF NOT EXISTS speed_boost FLOAT DEFAULT 1.03;",
            "ALTER TABLE jobs ADD COLUMN IF NOT EXISTS enable_headline BOOLEAN DEFAULT TRUE;",
            "ALTER TABLE jobs ADD COLUMN IF NOT EXISTS enable_teaser BOOLEAN DEFAULT FALSE;",
            "ALTER TABLE jobs ADD COLUMN IF NOT EXISTS source_title VARCHAR;",
            "ALTER TABLE jobs ADD COLUMN IF NOT EXISTS clip_intervals JSON DEFAULT '[]';",
            "ALTER TABLE jobs ADD COLUMN IF NOT EXISTS horizontal_flip BOOLEAN DEFAULT FALSE;",
            "ALTER TABLE jobs ADD COLUMN IF NOT EXISTS watermark_text VARCHAR;",
            "ALTER TABLE jobs ADD COLUMN IF NOT EXISTS platform_post_ids TEXT DEFAULT '[]';",
            "ALTER TABLE jobs ADD COLUMN IF NOT EXISTS buffer_profile VARCHAR DEFAULT 'clipe-que-vale';",
            "ALTER TABLE jobs ADD COLUMN IF NOT EXISTS include_part_numbers BOOLEAN DEFAULT TRUE;",
            "ALTER TABLE authorized_channels ADD COLUMN IF NOT EXISTS auto_watch BOOLEAN DEFAULT TRUE;",
            "ALTER TABLE authorized_channels ADD COLUMN IF NOT EXISTS last_checked_at TIMESTAMP;",
            "ALTER TABLE authorized_channels ADD COLUMN IF NOT EXISTS last_video_id VARCHAR;",
            "ALTER TABLE authorized_channels ADD COLUMN IF NOT EXISTS category VARCHAR DEFAULT 'podcast_oficial';",
            "ALTER TABLE authorized_channels ADD COLUMN IF NOT EXISTS license_type VARCHAR DEFAULT 'standard_with_rules';",
            "ALTER TABLE authorized_channels ADD COLUMN IF NOT EXISTS proof_url VARCHAR;",
            "ALTER TABLE authorized_channels ADD COLUMN IF NOT EXISTS default_niche_preset VARCHAR DEFAULT 'podcast_mesa';",
            # Login por e-mail/senha + aprovação de usuários (usuários já existentes ficam ativos)
            "ALTER TABLE users ADD COLUMN IF NOT EXISTS password_hash VARCHAR;",
            "ALTER TABLE users ADD COLUMN IF NOT EXISTS role VARCHAR DEFAULT 'editor';",
            "ALTER TABLE users ADD COLUMN IF NOT EXISTS status VARCHAR DEFAULT 'active';",
            "ALTER TABLE users ADD COLUMN IF NOT EXISTS last_login_at TIMESTAMP;",
            "ALTER TABLE users ALTER COLUMN google_sub DROP NOT NULL;",
            "UPDATE users SET role = 'admin', status = 'active' WHERE google_sub = 'dev-user-001';",
        ]
        for stmt in alter_statements:
            try:
                await conn.execute(text(stmt))
            except Exception:
                pass

    # Seed inicial de canais autorizados se tabela estiver vazia
    async with AsyncSessionLocal() as session:
        try:
            res = await session.execute(select(AuthorizedChannel).limit(1))
            first = res.scalar_one_or_none()
            if not first:
                for ch in DEFAULT_AUTHORIZED_CHANNELS:
                    session.add(AuthorizedChannel(**ch))
                await session.commit()
        except Exception:
            await session.rollback()


async def get_session() -> AsyncSession:
    async with AsyncSessionLocal() as session:
        yield session
