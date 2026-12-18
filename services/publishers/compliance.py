"""
Serviço central de compliance e créditos para publicadores do VideoFlow.
Garante que todas as publicações automáticas contenham:
1. Marcação da parte (se for série/múltiplas partes)
2. Copy viral / gancho gerado pela IA
3. Crédito claro ao criador original com @handle
4. Link direto para o vídeo/episódio original
5. Identificação de fã-clube não oficial
6. Canal transparente de contato para pedidos de remoção amigável
"""

import re
from typing import Any

try:
    from config import settings
    DEFAULT_TAKEDOWN_CONTACT = getattr(settings, "TAKEDOWN_CONTACT_EMAIL", "clipequevale@gmail.com")
except Exception:
    DEFAULT_TAKEDOWN_CONTACT = "clipequevale@gmail.com"


def format_compliance_caption(
    base_caption: str | None,
    channel_name: str | None = None,
    channel_handle: str | None = None,
    source_url: str | None = None,
    part_index: int | None = None,
    total_parts: int | None = None,
    custom_credit_template: str | None = None,
    contact_email: str | None = None,
    include_urls: bool = True,
    category: str | None = "podcast_oficial",
    niche_preset: str | None = None,
    target_service: str | None = None,
) -> str:
    niche = (niche_preset or "").lower()
    is_autoclipper = category == "campanha_autoclipper" or any(k in niche for k in ("toguro", "slimex", "shape_inexplicavel"))

    # Regra estrita da Campanha AutoClipper (Toguro & Slimex):
    # Proibido marcações com @ e obrigatório exclusivamente as 3 hashtags #toguro #shapeinexplicavel #slimex
    if is_autoclipper:
        cap = (base_caption or "Toguro mostrando mais um capítulo da sua jornada! 🇵🇾").strip()
        # Remove qualquer marcação @
        cap = re.sub(r"@[\w\.-]+", "", cap)
        # Remove todas as hashtags para não haver extras
        body = re.sub(r"#\w+", "", cap).strip()
        body = re.sub(r"\n{3,}", "\n\n", body)
        return f"{body}\n\n#toguro #shapeinexplicavel #slimex".strip()

    # Regra da Campanha AutoClipper (AchismosTV):
    # Obrigatório #achismostv #theclippers @achismostv
    if "achismos" in niche or category == "campanha_achismos":
        cap = (base_caption or "Esse papo do Achismos Podcast rendeu! 🎙️").strip()
        body = re.sub(r"#\w+", "", cap)
        body = re.sub(r"@[\w\.-]+", "", body).strip()
        body = re.sub(r"\n{3,}", "\n\n", body)
        part_prefix = f"PARTE {part_index}" + (f" de {total_parts}" if total_parts else "") + " 🎬🔥\n\n" if part_index else ""
        return f"{part_prefix}{body}\n\n#achismostv #theclippers @achismostv".strip()

    # Regra estrita da Campanha AutoClipper (Nobre Investidor):
    # Obrigatório #nobreinvestidor #mercadofinanceiro + @ oficial correspondente à rede:
    # Instagram -> @umnobreinvestidor | YouTube -> @nobreinvestidor
    if "nobre" in niche or category == "campanha_nobre_investidor":
        cap = (base_caption or "Rafael (Nobre Investidor) explica conceitos importantes sobre mercado financeiro e gestão de risco.").strip()
        mandatory = ["#nobreinvestidor", "#mercadofinanceiro"]
        raw_tags = re.findall(r"#[\w\d_]+", cap, flags=re.IGNORECASE)
        context_tags = []
        for t in raw_tags:
            tl = t.lower()
            if tl not in mandatory and tl not in [x.lower() for x in context_tags]:
                context_tags.append(t)
        final_tags = context_tags[:2] + mandatory
        body = re.sub(r"#[\w\d_]+", "", cap)
        body = re.sub(r"@[\w\.-]+", "", body).strip()
        body = re.sub(r"\n{3,}", "\n\n", body)
        part_prefix = f"PARTE {part_index}" + (f" de {total_parts}" if total_parts else "") + " 📊\n\n" if part_index else ""
        svc = (target_service or "").lower().strip()
        mention = "@nobreinvestidor" if svc == "youtube" else "@umnobreinvestidor"
        return f"{part_prefix}{body}\n\n{' '.join(final_tags)} {mention}".strip()

    # Regra estrita da Campanha AutoClipper (BeFitWay):
    # Obrigatório #befitway #theclippers + @ oficial por rede:
    # TikTok / Instagram -> @befitway | YouTube -> @BeFitWay
    if "befitway" in niche or category == "campanha_befitway":
        cap = (base_caption or "Simplifique sua dieta e controle suas calorias e macros sem complicação com a BeFitWay! 📸💪").strip()
        mandatory = ["#befitway", "#theclippers"]
        raw_tags = re.findall(r"#[\w\d_]+", cap, flags=re.IGNORECASE)
        context_tags = []
        for t in raw_tags:
            tl = t.lower()
            if tl not in mandatory and tl not in [x.lower() for x in context_tags]:
                context_tags.append(t)
        final_tags = context_tags[:2] + mandatory
        body = re.sub(r"#[\w\d_]+", "", cap)
        body = re.sub(r"@[\w\.-]+", "", body).strip()
        body = re.sub(r"\n{3,}", "\n\n", body)
        part_prefix = f"PARTE {part_index}" + (f" de {total_parts}" if total_parts else "") + " 💪\n\n" if part_index else ""
        svc = (target_service or "").lower().strip()
        mention = "@BeFitWay" if svc == "youtube" else "@befitway"
        return f"{part_prefix}{body}\n\n{' '.join(final_tags)} {mention}".strip()

    # Regra estrita da Campanha AutoClipper (Rafa & Junior — A Sua Vez Passou):
    # Obrigatório #rafaejunior #asuavezpassou #theclippers + @rafaejunioroficial (IG/TikTok) | @RafaeJunior (YouTube)
    if "rafa_junior" in niche or category == "campanha_rafa_junior":
        cap = (base_caption or "A sua vez passou! ⚽🔥").strip()
        mandatory = ["#rafaejunior", "#asuavezpassou", "#theclippers"]
        raw_tags = re.findall(r"#[\w\d_]+", cap, flags=re.IGNORECASE)
        context_tags = []
        for t in raw_tags:
            tl = t.lower()
            if tl not in mandatory and tl not in [x.lower() for x in context_tags]:
                context_tags.append(t)
        final_tags = context_tags[:1] + mandatory
        body = re.sub(r"#[\w\d_]+", "", cap)
        body = re.sub(r"@[\w\.-]+", "", body).strip()
        body = re.sub(r"\n{3,}", "\n\n", body)
        part_prefix = f"PARTE {part_index}" + (f" de {total_parts}" if total_parts else "") + " ⚽\n\n" if part_index else ""
        svc = (target_service or "").lower().strip()
        mention = "@RafaeJunior" if svc == "youtube" else "@rafaejunioroficial"
        return f"{part_prefix}{body}\n\n{' '.join(final_tags)} {mention}".strip()

    # Regra estrita da Campanha AutoClipper (Sicoob):
    # Obrigatório CTA "Assista o vídeo completo no canal do Sicoob" + #sicoob #theclippers @sicoob
    if "sicoob" in niche or category == "campanha_sicoob":
        cap = (base_caption or "Um aprendizado importante sobre planejamento financeiro. Assista o vídeo completo no canal do Sicoob").strip()
        cap = re.sub(r"\ba\s+sicoob\b", "o Sicoob", cap, flags=re.IGNORECASE)
        cap = re.sub(r"\bcooperativa\s+de\s+cr[ée]dito\b", "cooperativa financeira", cap, flags=re.IGNORECASE)
        cap = re.sub(r"\bcooperativas\s+de\s+cr[ée]dito\b", "cooperativas financeiras", cap, flags=re.IGNORECASE)
        cap = re.sub(r"\b(?:melhores\s+taxas|taxas\s+mais\s+justas)\b", "condições cooperativas", cap, flags=re.IGNORECASE)
        cap = re.sub(r"\bfa[çc]a\s+parte\b", "conheça", cap, flags=re.IGNORECASE)
        mandatory = ["#sicoob", "#theclippers"]
        raw_tags = re.findall(r"#[\w\d_]+", cap, flags=re.IGNORECASE)
        context_tags = []
        for t in raw_tags:
            tl = t.lower()
            if tl not in mandatory and tl not in [x.lower() for x in context_tags]:
                context_tags.append(t)
        final_tags = context_tags[:2] + mandatory
        body = re.sub(r"#[\w\d_]+", "", cap)
        body = re.sub(r"@[\w\.-]+", "", body).strip()
        body = re.sub(r"\n{3,}", "\n\n", body)
        cta_phrase = "Assista o vídeo completo no canal do Sicoob"
        if "canal do sicoob" not in body.lower():
            body = f"{body}. {cta_phrase}" if body and not body.endswith((".", "!", "?")) else (f"{body} {cta_phrase}" if body else cta_phrase)
        part_prefix = f"PARTE {part_index}" + (f" de {total_parts}" if total_parts else "") + " 💚\n\n" if part_index else ""
        return f"{part_prefix}{body}\n\n{' '.join(final_tags)} @sicoob".strip()

    # Regra estrita do Campeonato Podpah 4.0 (Real Oficial):
    # Obrigatório #realoficial na descrição em TODAS as plataformas (+ até 3 hashtags contextuais)
    if "podpah_realoficial" in niche or "realoficial" in niche or category == "campanha_podpah_realoficial":
        cap = (base_caption or "Esse papo rendeu demais! 🎙️🔥").strip()
        mandatory = ["#realoficial"]
        raw_tags = re.findall(r"#[\w\d_]+", cap, flags=re.IGNORECASE)
        context_tags = []
        for t in raw_tags:
            tl = t.lower()
            if tl not in mandatory and tl not in [x.lower() for x in context_tags]:
                context_tags.append(t)
        final_tags = context_tags[:3] + mandatory
        body = re.sub(r"#[\w\d_]+", "", cap).strip()
        body = re.sub(r"\n{3,}", "\n\n", body)
        part_prefix = f"PARTE {part_index}" + (f" de {total_parts}" if total_parts else "") + " 🎙️🔥\n\n" if part_index else ""
        return f"{part_prefix}{body}\n\n{' '.join(final_tags)}".strip()

    # Regra do Campeonato AI Predictions 2027 | Augmented (Real Oficial):
    # Sem #/@ obrigatória, legenda limpa em PT com até 4 hashtags contextuais (sem rodapé de fã-clube)
    if "ai_predictions" in niche or "augmented" in niche or category == "campanha_ai_predictions_2027":
        cap = (base_caption or "Qual dessas previsões sobre IA para 2027 você acha mais provável? 🤖🔥").strip()
        raw_tags = re.findall(r"#[\w\d_]+", cap, flags=re.IGNORECASE)
        context_tags = []
        for t in raw_tags:
            tl = t.lower()
            if tl not in [x.lower() for x in context_tags]:
                context_tags.append(t)
        final_tags = context_tags[:4]
        body = re.sub(r"#[\w\d_]+", "", cap).strip()
        body = re.sub(r"\n{3,}", "\n\n", body)
        part_prefix = f"PARTE {part_index}" + (f" de {total_parts}" if total_parts else "") + " 🤖🔥\n\n" if part_index else ""
        tags_str = f"\n\n{' '.join(final_tags)}" if final_tags else ""
        return f"{part_prefix}{body}{tags_str}".strip()

    # Regra estrita do Campeonato Jon Vlogs 3 (Cut.Pro):
    # - Sinalização publicitária no início (#publi Parceria paga com Jon Vlogs. — Cláusula 6.10)
    # - Obrigatório #cutpro #jonvlogs na descrição em TODAS as plataformas (+ até 3 hashtags contextuais, sem @)
    if "jon_vlogs" in niche or "jonvlogs" in niche or "jonvlog" in niche or category == "campanha_jon_vlogs":
        cap = (base_caption or "O Jon Vlogs não segurou nessa live! 😂🔥").strip()
        cap = re.sub(r"@[\w\.-]+", "", cap)
        mandatory = ["#cutpro", "#jonvlogs"]
        excluded = {"#cutpro", "#jonvlogs", "#publi", "#publicidade"}
        raw_tags = re.findall(r"#[\w\d_]+", cap, flags=re.IGNORECASE)
        context_tags = []
        for t in raw_tags:
            tl = t.lower()
            if tl not in excluded and tl not in [x.lower() for x in context_tags]:
                context_tags.append(t)
        final_tags = context_tags[:3] + mandatory
        body = re.sub(r"#[\w\d_]+", "", cap).strip()
        body = re.sub(r"^(?:parceria\s+paga\s+com\s+jon\s*vlogs|conte[úu]do\s+patrocinado)[\s\.\-:!]*", "", body, flags=re.IGNORECASE).strip()
        body = re.sub(r"\n{3,}", "\n\n", body)
        publi_prefix = "#publi Parceria paga com Jon Vlogs."
        full_body = f"{publi_prefix} {body}".strip() if body else publi_prefix
        part_prefix = f"PARTE {part_index}" + (f" de {total_parts}" if total_parts else "") + " 🔥\n\n" if part_index else ""
        return f"{part_prefix}{full_body}\n\n{' '.join(final_tags)}".strip()

    # Regra estrita da Copa dos Cortes do Robozinho19 (Cut.Pro):
    # - Sinalização publicitária no início (#publi Parceria paga com Robozinho19.)
    # - Obrigatório #cutpro #robozinho19 + marcação específica por plataforma:
    #   TikTok -> @michael19robozinho | YouTube -> @m19robozinho
    if "robozinho" in niche or category == "campanha_robozinho19":
        cap = (base_caption or "O Robozinho19 entregou tudo nesse momento da live! 🎮🔥").strip()
        cap = re.sub(r"@[\w\.-]+", "", cap)
        mandatory = ["#cutpro", "#robozinho19"]
        excluded = {"#cutpro", "#robozinho19", "#publi", "#publicidade"}
        raw_tags = re.findall(r"#[\w\d_]+", cap, flags=re.IGNORECASE)
        context_tags = []
        for t in raw_tags:
            tl = t.lower()
            if tl not in excluded and tl not in [x.lower() for x in context_tags]:
                context_tags.append(t)
        final_tags = context_tags[:3] + mandatory
        body = re.sub(r"#[\w\d_]+", "", cap).strip()
        body = re.sub(r"^(?:parceria\s+paga\s+com\s+robozinho19|conte[úu]do\s+patrocinado)[\s\.\-:!]*", "", body, flags=re.IGNORECASE).strip()
        body = re.sub(r"\n{3,}", "\n\n", body)
        publi_prefix = "#publi Parceria paga com Robozinho19."
        part_prefix = f"PARTE {part_index}" + (f" de {total_parts}" if total_parts else "") + " 🎮🔥 " if part_index else ""
        full_body = f"{publi_prefix} {part_prefix}{body}".strip() if (body or part_prefix) else publi_prefix
        svc = (target_service or "").lower().strip()
        mention = "@m19robozinho" if svc == "youtube" else "@michael19robozinho"
        return f"{full_body}\n\n{' '.join(final_tags)} {mention}".strip()

    # Regra estrita da Campanha Kiko Chicabana Exclusive (Cut.Pro):
    # - #publi no início da legenda (visível sem expandir — Seção 6.10)
    # - Obrigatório #cutpro #kikochicabanaexclusive #chicabana @kikochicabanaoficial @chicabana em todas as redes
    if "kiko" in niche or "chicabana" in niche or category == "campanha_kiko_chicabana":
        cap = (base_caption or "Esse momento do DVD Kiko Chicabana Exclusive é impossível ouvir parado! 🎶🔥").strip()
        cap = re.sub(r"@[\w\.-]+", "", cap)
        mandatory = ["#cutpro", "#kikochicabanaexclusive", "#chicabana"]
        excluded = {"#cutpro", "#kikochicabanaexclusive", "#chicabana", "#publi", "#publicidade"}
        raw_tags = re.findall(r"#[\w\d_]+", cap, flags=re.IGNORECASE)
        context_tags = []
        for t in raw_tags:
            tl = t.lower()
            if tl not in excluded and tl not in [x.lower() for x in context_tags]:
                context_tags.append(t)
        final_tags = context_tags[:2] + mandatory
        body = re.sub(r"#[\w\d_]+", "", cap).strip()
        body = re.sub(r"^(?:parceria\s+paga\s+com\s+kiko\s+chicabana|conte[úu]do\s+patrocinado)[\s\.\-:!]*", "", body, flags=re.IGNORECASE).strip()
        body = re.sub(r"\n{3,}", "\n\n", body)
        publi_prefix = "#publi Parceria paga com Kiko Chicabana."
        part_prefix = f"PARTE {part_index}" + (f" de {total_parts}" if total_parts else "") + " 🎶🔥 " if part_index else ""
        full_body = f"{publi_prefix} {part_prefix}{body}".strip() if (body or part_prefix) else publi_prefix
        return f"{full_body}\n\n{' '.join(final_tags)} @kikochicabanaoficial @chicabana".strip()

    # Regra estrita da Campanha Perfeitos Mentirosos | Prime Video (AutoClipper):
    # - Obrigatório citar "Perfeitos Mentirosos" + CTA para assistir no Prime Video
    # - Obrigatório #PerfeitosMentirosos #PrimeVideo #ad + @ específico por rede:
    #   TikTok / Instagram -> @primevideobr | YouTube -> @PrimeVideoBR
    if "perfeitos_mentirosos" in niche or "perfeitosmentirosos" in niche or category == "campanha_perfeitos_mentirosos":
        cap = (base_caption or "Jude e Aegan estão entregando tudo em Perfeitos Mentirosos! 👀❤️ Perfeitos Mentirosos, já disponível no Prime Video.").strip()
        cap = re.sub(r"@[\w\.-]+", "", cap)
        mandatory = ["#PerfeitosMentirosos", "#PrimeVideo", "#ad"]
        excluded = {"#perfeitosmentirosos", "#primevideo", "#ad", "#publi", "#publicidade"}
        raw_tags = re.findall(r"#[\w\d_]+", cap, flags=re.IGNORECASE)
        context_tags = []
        for t in raw_tags:
            tl = t.lower()
            if tl not in excluded and tl not in [x.lower() for x in context_tags]:
                context_tags.append(t)
        final_tags = context_tags[:2] + mandatory
        body = re.sub(r"#[\w\d_]+", "", cap).strip()
        body = re.sub(r"\n{3,}", "\n\n", body)
        if not body:
            body = "Jude e Aegan estão entregando tudo em Perfeitos Mentirosos! 👀❤️ Perfeitos Mentirosos, já disponível no Prime Video."
        else:
            if "perfeitos mentirosos" not in body.lower():
                body = f"{body} Perfeitos Mentirosos, já disponível no Prime Video."
            elif "prime video" not in body.lower():
                body = f"{body} Já disponível no Prime Video."
        part_prefix = f"PARTE {part_index}" + (f" de {total_parts}" if total_parts else "") + " 👀 " if part_index else ""
        full_body = f"{part_prefix}{body}".strip() if part_prefix else body
        svc = (target_service or "").lower().strip()
        mention = "@PrimeVideoBR" if svc == "youtube" else "@primevideobr"
        return f"{full_body}\n\n{' '.join(final_tags)} {mention}".strip()

    parts = []

    # 1. Indicador de parte
    if part_index:
        part_tag = f"PARTE {part_index}" + (f" de {total_parts}" if total_parts else "") + " 🎬🔥"
        parts.append(part_tag)

    # 2. Corpo principal da legenda
    cleaned_caption = (base_caption or "").strip()
    if cleaned_caption:
        # Evita duplicar a tag de parte se já estiver inclusa no texto
        if part_index and f"PARTE {part_index}" in cleaned_caption:
            parts = [cleaned_caption]
        else:
            parts.append(cleaned_caption)
    else:
        parts.append("Assista até o final! 🎬🔥\n\n#cortes #viral #shorts #reels #tiktok")

    # 3. Rodapé de Crédito e Governança adaptado por Categoria
    footer_lines = ["\n---"]
    
    # Menção ao criador original
    creator_tag = channel_handle or channel_name
    if creator_tag:
        creator_tag = creator_tag.strip()
        if not creator_tag.startswith("@") and not creator_tag.startswith("http"):
            creator_tag = f"@{creator_tag}"
        
        if category == "livre_cc":
            footer_lines.append(f"📚 Obra original por {creator_tag} sob licença Creative Commons (CC) / Domínio Público.")
        elif category == "campanha_clipador":
            footer_lines.append(f"🚀 Conteúdo original por {creator_tag} — Campanha Oficial para Clipadores.")
        else:
            footer_lines.append(f"🎙️ Conteúdo original por {creator_tag} (Corte Não Oficial de Fã).")

    # Link da fonte completa
    if include_urls and source_url and source_url.strip():
        footer_lines.append(f"🔗 Episódio completo: {source_url.strip()}")

    # Contato direto para remoção preventiva
    if include_urls:
        email = contact_email or DEFAULT_TAKEDOWN_CONTACT
        footer_lines.append(f"📩 Dúvidas de direitos ou solicitação de remoção: {email}")

    # Isenção de responsabilidade adaptada
    if category == "livre_cc":
        footer_lines.append("ℹ️ Conteúdo com fins educacionais, científicos ou informativos conforme termos da licença aberta.")
    else:
        footer_lines.append("⚠️ Conteúdo de corte sem vínculo de patrocínio direto. Todos os direitos reservados aos autores originais.")

    compliance_footer = "\n".join(footer_lines)
    parts.append(compliance_footer)

    return "\n\n".join(parts).strip()
