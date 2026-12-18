import re
import json
import httpx
import numpy as np
from pathlib import Path
try:
    import structlog
except ImportError:
    import logging as structlog  # fallback para testes sem structlog

from config import settings


# ── Diretrizes e Sanitização de Linguagem PT-BR ───────────────

PT_BR_LANGUAGE_RULES = (
    "DIRETRIZES OBRIGATÓRIAS DE LÍNGUA PORTUGUESA (PT-BR) E PERSPECTIVA DE CONTEÚDO:\n"
    "1. Gramática e ortografia impecáveis segundo o Novo Acordo Ortográfico.\n"
    "2. Conjugação e significados corretos:\n"
    "   - Verbo PROVAR (experimentar sabor/comida): use 'provou'/'provar' (NUNCA confunda com 'prover'/'proveu').\n"
    "   - Substantivo 'perda' vs verbo 'perca': use 'não sofra essa perda' (nunca 'essa perca').\n"
    "   - Tempo decorrido: use 'faz' impessoal ('faz anos', nunca 'fazem anos').\n"
    "   - Verbo haver (existir): use 'houve' impessoal ('houve problemas', nunca 'houveram').\n"
    "3. Regras de acentuação estritas:\n"
    "   - NUNCA invente acentos em palavras paroxítonas terminadas em A, E, O (ex.: 'paçoca', NUNCA 'paçocá'; 'ideia', 'apoio', 'autoestima', 'item', 'gratuito').\n"
    "   - NUNCA invente pontuação estrangeira ou invertida (¿, ¡).\n"
    "4. Estilo natural para criadores de conteúdo do Brasil: dinâmico, direto, sem clichês robóticos.\n"
    "5. PERSPECTIVA DE TERCEIRA PESSOA / CURADORIA (REGRA CRÍTICA E ABSOLUTA):\n"
    "   - Este perfil é um canal de CORTES E CURADORIA que compartilha fatos e vídeos de terceiros.\n"
    "   - O canal/criador NUNCA é quem viveu, gravou ou participou da cena.\n"
    "   - PROIBIDO TERMINANTEMENTE escrever em 1ª pessoa do singular ('vi', 'presenciei', 'gravei', 'ajudei', 'parei', 'estava passando', 'meu carro').\n"
    "   - SEMPRE escreva em 3ª PESSOA narrando o que acontece com os personagens do vídeo: 'O motorista presenciou...', 'Ele viu a moça e parou...', 'Veja a atitude desse rapaz...', 'Um desconhecido decidiu ajudar...', 'Essa pessoa não pensou duas vezes...'.\n"
    "   - Mesmo que a pessoa no áudio fale em 1ª pessoa ('eu vi', 'eu fiz'), transponha OBRIGATORIAMENTE para 3ª pessoa ('ele viu', 'ele ajudou')."
)


def _match_case(template: str, replacement: str) -> str:
    """Preserva maiúsculas/minúsculas da palavra original."""
    if template.isupper():
        return replacement.upper()
    if template.istitle():
        return replacement.capitalize()
    return replacement.lower()


def _replace_word(pattern: str, target: str, text: str) -> str:
    def repl(m: re.Match) -> str:
        orig = m.group(0)
        return _match_case(orig, target)
    return re.sub(pattern, repl, text, flags=re.IGNORECASE)


def sanitize_ptbr_text(text: str) -> str:
    """
    Corrige alucinações gramaticais e ortográficas recorrentes de LLMs em PT-BR,
    limpa pontuações espúrias e normaliza espaçamento.
    """
    if not text:
        return ""

    out = text

    # Remove pontuação invertida (espanhol: ¿, ¡)
    out = re.sub(r"[¿¡]", "", out)

    # Acentuação indevida em paroxítonas comuns e erros ortográficos
    out = _replace_word(r"\bpaçoc[áàâã]\b", "paçoca", out)
    out = _replace_word(r"\bgratu[íi]to\b", "gratuito", out)
    out = _replace_word(r"\br[úu]brica\b", "rubrica", out)
    out = _replace_word(r"\bid[éê]ia\b", "ideia", out)
    out = _replace_word(r"\bauto-estima\b", "autoestima", out)

    # Prover (abastecer) vs Provar (degustar sabor / testar)
    out = re.sub(
        r"\b(j[áa]|voc[êe]|tu|ele|ela|algu[ée]m)\s+proveu\b",
        lambda m: m.group(1) + (" PROVOU" if m.group(0).isupper() else " provou"),
        out,
        flags=re.IGNORECASE,
    )
    out = re.sub(
        r"\bproveu\s+(o|a|os|as|um|uma|do|da|dos|das|desse|dessa|deste|desta|comida|doce|prato|sabor|paçoca|disso|disto|daquilo)\b",
        lambda m: ("PROVOU " if m.group(0).isupper() else "provou ") + m.group(1),
        out,
        flags=re.IGNORECASE,
    )

    # Concordâncias comuns
    out = re.sub(
        r"\bfazem\s+(\d+|muitos|vários|anos|meses|dias|semanas|horas)\b",
        lambda m: ("FAZ " if m.group(0).isupper() else "faz ") + m.group(1),
        out,
        flags=re.IGNORECASE,
    )
    out = re.sub(
        r"\bhouveram\s+(muitos|vários|problemas|casos|motivos)\b",
        lambda m: ("HOUVE " if m.group(0).isupper() else "houve ") + m.group(1),
        out,
        flags=re.IGNORECASE,
    )
    out = re.sub(
        r"\b(essa|uma|grande|minha|sua|qualquer)\s+perca\b",
        lambda m: m.group(1) + (" PERDA" if m.group(0).isupper() else " perda"),
        out,
        flags=re.IGNORECASE,
    )

    # Limpa repetições bizarras de pontuação (ex: '???!!' -> '?!')
    out = re.sub(r"\?{2,}", "?", out)
    out = re.sub(r"!{2,}", "!", out)

    # Correção de alucinações fonéticas de espanhol/portunhol e termos farmacêuticos
    out = _replace_word(r"\bbiogiliza[çc][ãa]o\b", "liofilização", out)
    out = _replace_word(r"\bbiogilizad[oa]s?\b", "liofilizado", out)
    out = _replace_word(r"\bbioliza[çc][ãa]o\b", "liofilização", out)
    out = _replace_word(r"\bbiolizad[oa]s?\b", "liofilizado", out)
    out = _replace_word(r"\bti[sz][ie]patid[ae]\b", "Tirzepatida", out)
    out = _replace_word(r"\btir[sz][ie]patin[ae]\b", "Tirzepatida", out)
    out = _replace_word(r"\btir[sz]epatid[ae]\b", "Tirzepatida", out)
    out = _replace_word(r"\btirzipatid[ae]\b", "Tirzepatida", out)
    out = _replace_word(r"\bmonjar[ou]\b", "Mounjaro", out)
    out = re.sub(r"\b(?:beefitway|be\s*fit\s*way|bi\s*fit\s*way)\b", "BeFitWay", out, flags=re.IGNORECASE)
    out = re.sub(r"\b(evapora|concentra|transforma em|vira|mistura|do)\s+polvo\b", r"\1 o pó", out, flags=re.IGNORECASE)
    out = re.sub(r"\b(em|no|do)\s+polvo\b", r"\1 pó", out, flags=re.IGNORECASE)
    out = re.sub(r"\bpolvo\b", "pó", out, flags=re.IGNORECASE)
    out = re.sub(r"\bfechar o tap[ãa]o\b", "tampar o frasco", out, flags=re.IGNORECASE)
    out = re.sub(r"\bo tap[ãa]o\b", "a tampa", out, flags=re.IGNORECASE)

    # Normaliza espaços múltiplos
    out = re.sub(r"[ \t]+", " ", out).strip()

    return out


def _enforce_single_part_caption(caption: str, niche_preset: str) -> str:
    """Aplica conformidade de campanha para um corte individual."""
    preset = (niche_preset or "").lower()
    if any(k in preset for k in ("toguro", "slimex", "shape_inexplicavel")):
        mandatory = ["#toguro", "#shapeinexplicavel", "#slimex"]
        cap = re.sub(r"@[\w\.-]+", "", caption)
        raw_tags = re.findall(r"#[\w\d_]+", cap, flags=re.IGNORECASE)
        context_tags = []
        for t in raw_tags:
            tl = t.lower()
            if tl not in mandatory and tl not in [x.lower() for x in context_tags]:
                context_tags.append(t)
        final_tags = context_tags[:2] + mandatory
        body = re.sub(r"#[\w\d_]+", "", cap).strip()
        body = re.sub(r"\n{3,}", "\n\n", body)
        return f"{body}\n\n{' '.join(final_tags)}".strip()

    elif "achismos" in preset:
        mandatory = ["#achismostv", "#theclippers"]
        raw_tags = re.findall(r"#[\w\d_]+", caption, flags=re.IGNORECASE)
        context_tags = []
        for t in raw_tags:
            tl = t.lower()
            if tl not in mandatory and tl not in [x.lower() for x in context_tags]:
                context_tags.append(t)
        final_tags = context_tags[:3] + mandatory
        body = re.sub(r"#[\w\d_]+", "", caption)
        body = re.sub(r"@[\w\.-]+", "", body).strip()
        body = re.sub(r"\n{3,}", "\n\n", body)
        return f"{body}\n\n{' '.join(final_tags)} @achismostv".strip()

    elif "nobre" in preset:
        mandatory = ["#nobreinvestidor", "#mercadofinanceiro"]
        raw_tags = re.findall(r"#[\w\d_]+", caption, flags=re.IGNORECASE)
        context_tags = []
        for t in raw_tags:
            tl = t.lower()
            if tl not in mandatory and tl not in [x.lower() for x in context_tags]:
                context_tags.append(t)
        final_tags = context_tags[:2] + mandatory
        body = re.sub(r"#[\w\d_]+", "", caption)
        body = re.sub(r"@[\w\.-]+", "", body).strip()
        body = re.sub(r"\n{3,}", "\n\n", body)
        return f"{body}\n\n{' '.join(final_tags)} @umnobreinvestidor".strip()

    elif "befitway" in preset:
        mandatory = ["#befitway", "#theclippers"]
        raw_tags = re.findall(r"#[\w\d_]+", caption, flags=re.IGNORECASE)
        context_tags = []
        for t in raw_tags:
            tl = t.lower()
            if tl not in mandatory and tl not in [x.lower() for x in context_tags]:
                context_tags.append(t)
        final_tags = context_tags[:2] + mandatory
        body = re.sub(r"#[\w\d_]+", "", caption)
        body = re.sub(r"@[\w\.-]+", "", body).strip()
        body = re.sub(r"\n{3,}", "\n\n", body)
        return f"{body}\n\n{' '.join(final_tags)} @befitway".strip()

    elif "rafa_junior" in preset:
        # Campanha AutoClipper: Rafa & Junior — A Sua Vez Passou
        mandatory = ["#rafaejunior", "#asuavezpassou", "#theclippers"]
        raw_tags = re.findall(r"#[\w\d_]+", caption, flags=re.IGNORECASE)
        context_tags = []
        for t in raw_tags:
            tl = t.lower()
            if tl not in mandatory and tl not in [x.lower() for x in context_tags]:
                context_tags.append(t)
        final_tags = context_tags[:1] + mandatory
        body = re.sub(r"#[\w\d_]+", "", caption)
        body = re.sub(r"@[\w\.-]+", "", body).strip()
        body = re.sub(r"\n{3,}", "\n\n", body)
        return f"{body}\n\n{' '.join(final_tags)} @rafaejunioroficial".strip()

    elif "sicoob" in preset:
        # AutoClipper Sicoob: obrigatório CTA + #sicoob #theclippers @sicoob
        # Corrige nomenclaturas proibidas ('a Sicoob' -> 'o Sicoob', 'cooperativa de crédito' -> 'cooperativa financeira')
        mandatory = ["#sicoob", "#theclippers"]
        cap = re.sub(r"\ba\s+sicoob\b", "o Sicoob", caption, flags=re.IGNORECASE)
        cap = re.sub(r"\bcooperativa\s+de\s+cr[ée]dito\b", "cooperativa financeira", cap, flags=re.IGNORECASE)
        cap = re.sub(r"\bcooperativas\s+de\s+cr[ée]dito\b", "cooperativas financeiras", cap, flags=re.IGNORECASE)
        cap = re.sub(r"\b(?:melhores\s+taxas|taxas\s+mais\s+justas)\b", "condições cooperativas", cap, flags=re.IGNORECASE)
        cap = re.sub(r"\bfa[çc]a\s+parte\b", "conheça", cap, flags=re.IGNORECASE)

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
        return f"{body}\n\n{' '.join(final_tags)} @sicoob".strip()

    elif "podpah_realoficial" in preset or "realoficial" in preset:
        # Campeonato Podpah 4.0 (Real Oficial): #realoficial obrigatória + até 3 hashtags contextuais
        mandatory = ["#realoficial"]
        raw_tags = re.findall(r"#[\w\d_]+", caption, flags=re.IGNORECASE)
        context_tags = []
        for t in raw_tags:
            tl = t.lower()
            if tl not in mandatory and tl not in [x.lower() for x in context_tags]:
                context_tags.append(t)
        final_tags = context_tags[:3] + mandatory
        body = re.sub(r"#[\w\d_]+", "", caption).strip()
        body = re.sub(r"\n{3,}", "\n\n", body)
        return f"{body}\n\n{' '.join(final_tags)}".strip()

    elif "ai_predictions" in preset or "augmented" in preset:
        # Campeonato AI Predictions 2027 | Augmented (Real Oficial): sem #/@ obrigatória, até 4 hashtags contextuais em PT
        raw_tags = re.findall(r"#[\w\d_]+", caption, flags=re.IGNORECASE)
        context_tags = []
        for t in raw_tags:
            tl = t.lower()
            if tl not in [x.lower() for x in context_tags]:
                context_tags.append(t)
        final_tags = context_tags[:4]
        body = re.sub(r"#[\w\d_]+", "", caption).strip()
        body = re.sub(r"\n{3,}", "\n\n", body)
        return f"{body}\n\n{' '.join(final_tags)}".strip() if final_tags else body

    elif "jon_vlogs" in preset or "jonvlogs" in preset or "jonvlog" in preset:
        # Campeonato Jon Vlogs 3 (Cut.Pro): #publi no início (Cláusula 6.10) + até 3 hashtags contextuais + #cutpro #jonvlogs (sem @)
        mandatory = ["#cutpro", "#jonvlogs"]
        excluded = {"#cutpro", "#jonvlogs", "#publi", "#publicidade"}
        cap = re.sub(r"@[\w\.-]+", "", caption)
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
        return f"{full_body}\n\n{' '.join(final_tags)}".strip()

    elif "robozinho" in preset:
        # Copa dos Cortes do Robozinho19 (Cut.Pro): #publi no início + até 3 hashtags contextuais + #cutpro #robozinho19 (o @ específico por rede entra na publicação/UI)
        mandatory = ["#cutpro", "#robozinho19"]
        excluded = {"#cutpro", "#robozinho19", "#publi", "#publicidade"}
        cap = re.sub(r"@[\w\.-]+", "", caption)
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
        full_body = f"{publi_prefix} {body}".strip() if body else publi_prefix
        return f"{full_body}\n\n{' '.join(final_tags)}".strip()

    elif "kiko" in preset or "chicabana" in preset:
        # Campanha Kiko Chicabana Exclusive (Cut.Pro): #publi no início + até 2 hashtags contextuais + #cutpro #kikochicabanaexclusive #chicabana @kikochicabanaoficial @chicabana
        mandatory = ["#cutpro", "#kikochicabanaexclusive", "#chicabana"]
        excluded = {"#cutpro", "#kikochicabanaexclusive", "#chicabana", "#publi", "#publicidade"}
        cap = re.sub(r"@[\w\.-]+", "", caption)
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
        full_body = f"{publi_prefix} {body}".strip() if body else publi_prefix
        return f"{full_body}\n\n{' '.join(final_tags)} @kikochicabanaoficial @chicabana".strip()

    elif "perfeitos_mentirosos" in preset or "perfeitosmentirosos" in preset:
        # Campanha Perfeitos Mentirosos | Prime Video (AutoClipper):
        # - Proibido marcar elenco (@ de atores); @ específico da Prime Video entra na publicação/UI
        # - Obrigatório citar "Perfeitos Mentirosos" e CTA para assistir no Prime Video
        # - Até 2 hashtags contextuais + #PerfeitosMentirosos #PrimeVideo #ad
        mandatory = ["#PerfeitosMentirosos", "#PrimeVideo", "#ad"]
        excluded = {"#perfeitosmentirosos", "#primevideo", "#ad", "#publi", "#publicidade"}
        cap = re.sub(r"@[\w\.-]+", "", caption)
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
        return f"{body}\n\n{' '.join(final_tags)}".strip()

    else:
        raw_tags = re.findall(r"#[\w\d_]+", caption, flags=re.IGNORECASE)
        if len(raw_tags) > 5:
            seen = set()
            keep = []
            for t in raw_tags:
                if t.lower() not in seen:
                    seen.add(t.lower())
                    keep.append(t)
                if len(keep) >= 5:
                    break
            body = re.sub(r"#[\w\d_]+", "", caption).strip()
            body = re.sub(r"\n{3,}", "\n\n", body)
            return f"{body}\n\n{' '.join(keep)}".strip()
        return caption


def _enforce_niche_caption_rules(caption: str, niche_preset: str) -> str:
    """Aplica conformidade estrita com regulamentos específicos de campanhas, suportando multi-partes."""
    if not caption:
        return ""
    parts = re.split(r'\n*={10,}\n*', caption)
    if len(parts) > 1:
        sanitized_parts = [_enforce_single_part_caption(p, niche_preset) for p in parts if p.strip()]
        return ("\n\n" + ("=" * 40) + "\n\n").join(sanitized_parts)
    return _enforce_single_part_caption(caption, niche_preset)



# ── 1. Transcrição de Áudio (Groq Whisper API ou local) ───────

def _get_niche_instructions(niche_preset: str) -> dict:
    preset = (niche_preset or "general").lower()

    # ── Campanha AutoClipper: Toguro & Slimex (Shape Inexplicável 2.0) ────────
    if "toguro" in preset or "slimex" in preset or "shape_inexplicavel" in preset:
        return {
            "ranking_directive": (
                "DIRETRIZES DE NICHO (CAMPANHA AUTOCLIPPER: TOGURO & SLIMEX — SHAPE INEXPLICÁVEL 2.0):\n"
                "- Prioridade ABSOLUTA para a jornada do Toguro em busca do emagrecimento/Shape Inexplicável: uso de Tirzepatida, "
                "perda de peso, balança, dieta, superação física, treinos e bastidores da visita à fábrica da Slimex no Paraguai.\n"
                "- REGRA DE OURO DA CAMPANHA: Se houver no vídeo falas sobre o uso da Tirzepatida, emagrecimento, peso ou "
                "evolução corporal, esses trechos TÊM PRIORIDADE MÁXIMA (Score 10) sobre qualquer outro assunto.\n"
                "- DESQUALIFIQUE ou dê score baixo (< 5) para trechos paralelos de cotidiano (visitas a adegas, compras, "
                "passeios, carros, conversas avulsas de negócios sem ligação com treino, saúde ou emagrecimento).\n"
                "- A marca Slimex DEVE aparecer de forma natural, discreta e contextualizada, NUNCA como publicidade forçada.\n"
                "- RIGOROSAMENTE PROIBIDO: chamadas comerciais, ofertas, cupons de desconto, links de compra ou tom de vendedor.\n"
                "- RIGOROSAMENTE PROIBIDO: alegações médicas de emagrecimento milagroso, resultados irreais ou eficácia de produtos não autorizadas no material original.\n"
                "- RIGOROSAMENTE PROIBIDO: alterar falas ou tirar trechos de contexto.\n"
                "- GLOSSÁRIO TÉCNICO OBRIGATÓRIO (VÍDEOS DA FÁBRICA NO PARAGUAI):\n"
                "  * O processo farmacêutico industrial de desidratação do peptídeo a vácuo/frio é 'LIOFILIZAÇÃO' (NUNCA invente 'biogilização', 'biolização').\n"
                "  * 'Polvo' em espanhol significa 'PÓ' ou 'peptídeo em pó'. NUNCA use a palavra 'polvo' em títulos ou ganchos em português.\n"
                "  * 'Tapón' em espanhol significa 'tampa' ou 'rolha' do frasco de injeção, NUNCA 'tapão'.\n"
                "  * O medicamento é 'Tirzepatida'.\n"
                "- Score 9 a 10 para momentos de curiosidade genuína, bastidores inéditos, desafios e superação física."
            ),
            "hook_directive": "Gancho forte e magnético em CAIXA ALTA (3 a 5 palavras) em 3ª pessoa instigando a jornada ou o bastidor (ex: 'O BASTIDOR NO PARAGUAI 👀', 'A JORNADA DO TOGURO 🔥', 'O QUE ELE ENCONTROU LÁ?', 'A DECISÃO DO TOGURO 💥'). NUNCA use nomes comerciais nem promessas milagrosas no gancho.",
            "title_directive": "Título autêntico e curioso em 3ª pessoa narrando o momento do Toguro (ex: 'Toguro mostra os bastidores da visita à fábrica no Paraguai #Shorts', 'A jornada do Toguro em busca do Shape Inexplicável #Shorts'). Máximo 60 caracteres.",
            "caption_directive": (
                "REGRA CRÍTICA E INEGOCIÁVEL DA AUDITORIA AUTOCLIPPER:\n"
                "- Legenda em 3ª pessoa descrevendo a cena e valorizando a jornada do Toguro com curiosidade.\n"
                "- Inclua de 1 a 2 hashtags de CONTEXTO diretamente ligadas ao tema específico da fala (ex: se o corte fala de games/GTA, use #gta #games; se fala de treino, use #treino; etc.).\n"
                "- OBRIGATÓRIO incluir as 3 hashtags oficiais da campanha: #toguro #shapeinexplicavel #slimex\n"
                "- LIMITE MÁXIMO TOTAL: 5 hashtags no total (até 2 de contexto + as 3 obrigatórias).\n"
                "- TERMINANTEMENTE PROIBIDO marcar qualquer perfil com @ (sem @toguro, sem @slimex, sem nenhum arroba sob pena de desclassificação)."
            ),
            "default_hook": "A JORNADA DO TOGURO 🔥",
            "default_title": "Toguro na Busca do Shape Inexplicável #Shorts",
            "default_caption": (
                "Toguro mostrando mais um capítulo da sua jornada! 🇵🇾\n\n"
                "#toguro #shapeinexplicavel #slimex"
            ),
        }

    # ── Campanha AutoClipper: AchismosTV | Podcast & Gerações ────────────────
    elif "achismos" in preset:
        return {
            "ranking_directive": (
                "DIRETRIZES DE NICHO (CAMPANHA AUTOCLIPPER: ACHISMOSTV — PODCAST & GERAÇÕES):\n"
                "- Prioridade ABSOLUTA para diálogos marcantes, reflexões de vida, humor inteligente, "
                "conflitos/debates entre diferentes gerações e revelações autênticas de convidados no AchismosTV (Maurício Meirelles).\n"
                "- O clipe DEVE preservar com rigor o contexto original das declarações e a dignidade de todos os participantes.\n"
                "- RIGOROSAMENTE PROIBIDO: distorcer falas, ridicularizar pessoas, criar desinformação ou difamação.\n"
                "- Score 9 a 10 para momentos com começo, meio e desfecho envolventes, risadas espontâneas e reflexões que geram identificação e debate nos comentários."
            ),
            "hook_directive": "Gancho magnético e instigante em CAIXA ALTA (3 a 5 palavras) provocando curiosidade sobre o assunto ou choque de opiniões (ex: 'O CHOQUE DE GERAÇÕES! 😱', 'A HISTÓRIA QUE SURPREENDEU', 'VOCÊ CONCORDA COM ELE? 👀', 'A VISÃO DELES MUDOU! 🔥', 'O RELATO DO CONVIDADO 🎙️'). NUNCA use clichês vazios.",
            "title_directive": "Título curto, curioso e autêntico em 3ª pessoa narrando o debate ou relato (ex: 'O que mudou de uma geração para outra? 👀 #Shorts', 'Esse papo do Achismos rendeu reflexão! #Shorts'). Máximo 60 caracteres.",
            "caption_directive": (
                "REGRA CRÍTICA E OBRIGATÓRIA DA CAMPANHA ACHISMOSTV:\n"
                "- Legenda em 3ª pessoa instigando o debate saudável e reflexão do público sobre o assunto do corte.\n"
                "- Inclua de 1 a 3 hashtags de CONTEXTO diretamente ligadas ao tema específico da fala (ex: se o corte fala de games/GTA, use #gta #games; se fala de finanças, use #dinheiro; se fala de humor, use #humor, etc.).\n"
                "- OBRIGATÓRIO incluir ao final as duas hashtags e marcação oficial da campanha: #achismostv #theclippers @achismostv\n"
                "- LIMITE MÁXIMO TOTAL: 5 hashtags no total (até 3 de contexto + as 2 obrigatórias).\n"
                "- Lembrete interno: no Instagram deve ser feito Collab com @achismostv."
            ),
            "default_hook": "O CHOQUE DE GERAÇÕES! 😱",
            "default_title": "Momento Marcante no AchismosTV #Shorts",
            "default_caption": (
                "Esse papo do Achismos Podcast rendeu reflexões valiosas! 🎙️\n\n"
                "#achismostv #theclippers @achismostv"
            ),
        }

    # ── Campanha AutoClipper: Nobre Investidor (Rafael) ──────────────────────
    elif "nobre" in preset:
        return {
            "ranking_directive": (
                "DIRETRIZES DE NICHO (CAMPANHA AUTOCLIPPER: NOBRE INVESTIDOR — RAFAEL):\n"
                "- Prioridade ABSOLUTA para falas, explicações e análises apresentadas pelo próprio Rafael (Nobre Investidor) "
                "sobre educação financeira, mercado financeiro, bolsa de valores, ações, estratégias com opções "
                "(venda de put, venda coberta, travas, hedge, gestão de risco, fluxo institucional) e oportunidades do mercado.\n"
                "- ESTRUTURA OBRIGATÓRIA: Dê preferência a trechos com COMEÇO, DESENVOLVIMENTO E CONCLUSÃO completos, "
                "preservando integralmente o sentido e o contexto da fala original do Rafael.\n"
                "- RIGOROSAMENTE PROIBIDO:\n"
                "  1. Cortes com apenas falas de convidados, entrevistas ou terceiros sem a participação ativa do Rafael.\n"
                "  2. Promessas de ganhos garantidos, rentabilidade certa, enriquecimento rápido ou investimentos 'sem risco'.\n"
                "  3. Transformar opiniões/análises educacionais em recomendações individuais de compra ou venda de ativos.\n"
                "  4. Informações financeiras distorcidas, manipuladas, fora de contexto ou que incentivem decisões financeiras irresponsáveis.\n"
                "  5. Qualquer trecho que prejudique a imagem do Nobre Investidor.\n"
                "- Score 9 a 10 para explicações claras, didáticas e bem concluídas sobre conceitos financeiros, estratégias de opções e gestão de risco."
            ),
            "hook_directive": (
                "Gancho educativo, claro e objetivo em CAIXA ALTA (3 a 5 palavras) descrevendo o conceito ou análise do trecho "
                "(ex: 'COMO FUNCIONAM AS OPÇÕES 📊', 'ESTRATÉGIA NA BOLSA 📈', 'GESTÃO DE RISCO REAL 💡', 'LEITURA DO MERCADO 📉'). "
                "TERMINANTEMENTE PROIBIDO sensacionalismo ou promessas financeiras ('FIQUE RICO', 'LUCRO GARANTIDO', 'DINHEIRO FÁCIL', 'COMPRE AGORA')."
            ),
            "title_directive": (
                "Título educativo, fiel ao conteúdo original e sem sensacionalismo em 3ª pessoa "
                "(ex: 'Rafael explica como funciona a gestão de risco em opções #Shorts', 'Entenda o fluxo institucional no mercado financeiro #Shorts'). "
                "PROIBIDO prometer resultados financeiros ou dar recomendação individual de investimento. Máximo 60 caracteres."
            ),
            "caption_directive": (
                "REGRA CRÍTICA E OBRIGATÓRIA DA AUDITORIA NOBRE INVESTIDOR (AUTOCLIPPER):\n"
                "- Legenda educativa em 3ª pessoa preservando fielmente o contexto da explicação do Rafael, sem sensacionalismo.\n"
                "- PROIBIDO prometer ganhos garantidos, rentabilidade certa, enriquecimento rápido ou fazer recomendação individual de investimento.\n"
                "- Inclua até 2 hashtags contextuais do tema (ex: #opcoes #bolsadevalores #educacaofinanceira).\n"
                "- OBRIGATÓRIO incluir ao final as 2 hashtags oficiais da campanha: #nobreinvestidor #mercadofinanceiro e a marcação @umnobreinvestidor.\n"
                "- LIMITE MÁXIMO TOTAL: até 4 hashtags no total (até 2 contextuais + as 2 obrigatórias)."
            ),
            "default_hook": "ESTRATÉGIA NO MERCADO 📊",
            "default_title": "Análise sobre educação financeira e opções #Shorts",
            "default_caption": (
                "Rafael (Nobre Investidor) explica conceitos importantes sobre mercado financeiro, estratégias e gestão de risco.\n\n"
                "#educacaofinanceira #nobreinvestidor #mercadofinanceiro @umnobreinvestidor"
            ),
        }

    # ── Campanha AutoClipper: BeFitWay ───────────────────────────────────────
    elif "befitway" in preset:
        return {
            "ranking_directive": (
                "DIRETRIZES DE NICHO (CAMPANHA AUTOCLIPPER: BEFITWAY — FITNESS, DIETA & IA):\n"
                "- Prioridade ABSOLUTA para demonstrações práticas do aplicativo BeFitWay calculando calorias e macros "
                "com uma foto do prato, dicas reais de déficit calórico, emagrecimento sem pesar comida, "
                "rotina de treino/cardio e transformações físicas apresentadas no acervo oficial.\n"
                "- O clipe DEVE manter fielmente o contexto e a mensagem original da BeFitWay.\n"
                "- RIGOROSAMENTE PROIBIDO:\n"
                "  1. Qualquer menção ou conteúdo de bets, apostas esportivas ou jogos de azar.\n"
                "  2. Promessas milagrosas irreais ou distorção das funcionalidades do aplicativo.\n"
                "  3. Conteúdo ofensivo, impróprio ou fora do nicho fitness, saúde, alimentação e bem-estar.\n"
                "- Score 9 a 10 para momentos visuais fortes mostrando o app em ação ou ganchos práticos sobre dieta/calorias."
            ),
            "hook_directive": (
                "Gancho magnético em CAIXA ALTA (3 a 5 palavras) despertando curiosidade sobre dieta prática, déficit calórico "
                "ou contagem de calorias por foto (ex: 'CALORIAS EM 1 FOTO 📸', 'DIETA SEM PESAR COMIDA 🔥', "
                "'O SEGREDO DO DÉFICIT 💪', 'MACROS EM 2 SEGUNDOS ⚡'). "
                "PROIBIDO clichês vazios ou promessas médicas milagrosas."
            ),
            "title_directive": (
                "Título curto e atrativo incentivando conhecer o app BeFitWay ou mostrando o benefício prático "
                "(ex: 'Como contar calorias tirando apenas 1 foto do prato #Shorts', 'O segredo do déficit calórico sem pesar comida #Shorts'). "
                "Máximo 60 caracteres."
            ),
            "caption_directive": (
                "REGRA CRÍTICA E OBRIGATÓRIA DA CAMPANHA BEFITWAY (AUTOCLIPPER):\n"
                "- Legenda envolvente no nicho fitness/alimentação incentivando o público a conhecer o app BeFitWay.\n"
                "- Inclua até 2 hashtags contextuais ligadas ao tema do vídeo (ex: #deficitcalorico #dieta #fitness).\n"
                "- OBRIGATÓRIO incluir ao final as 2 hashtags oficiais e a marcação: #befitway #theclippers @befitway\n"
                "- LIMITE MÁXIMO TOTAL: até 4 hashtags no total (até 2 contextuais + #befitway #theclippers)."
            ),
            "default_hook": "CALORIAS EM 1 FOTO 📸",
            "default_title": "Descubra as calorias da refeição com 1 foto #Shorts",
            "default_caption": (
                "Simplifique sua dieta e controle suas calorias e macros sem complicação com a BeFitWay! 📸💪\n\n"
                "#dieta #fitness #befitway #theclippers @befitway"
            ),
        }

    # ── Campanha AutoClipper: Rafa & Junior — A Sua Vez Passou ───────────────
    elif "rafa_junior" in preset:
        return {
            "ranking_directive": (
                "DIRETRIZES DE NICHO (CAMPANHA AUTOCLIPPER: RAFA & JUNIOR — 'A SUA VEZ PASSOU' / FUTEBOL):\n"
                "- Conteúdo OBRIGATORIAMENTE de futebol: lances, gols, dribles, comemorações, bastidores e notícias.\n"
                "- Prioridade para Neymar no Santos, Super Santos 2027, títulos e comemorações do Palmeiras em 2026 "
                "e momentos marcantes do futebol em geral. Formatos de edit/montagem/tela dividida são bem-vindos.\n"
                "- Duração livre, porém NUNCA menor que 15 segundos. Escolha o trecho pelo ritmo do lance "
                "(início da jogada até a comemoração/reação).\n"
                "- O áudio final receberá a música 'A Sua Vez Passou' por cima: priorize momentos de forte impacto VISUAL, "
                "que funcionem sem depender da fala.\n"
                "- RIGOROSAMENTE PROIBIDO: conteúdo sem relação com futebol; associar Rafa & Junior a situações negativas "
                "ou prejudicar a imagem da dupla; bets/apostas.\n"
                "- Score 9 a 10 para lances icônicos e momentos de grande emoção."
            ),
            "hook_directive": (
                "Gancho curto em CAIXA ALTA (3 a 5 palavras) com linguagem autêntica de lances e edits de futebol "
                "(ex: 'NEYMAR HUMILHA A ZAGA ⚽', 'DRIBLE ABSURDO NA ÁREA 🔥', 'QUE GOLAÇO DE PLACA 🚀', "
                "'CAMISA PESADA DECIDE 🏆', 'OLHA O QUE ELE FEZ 👀'). "
                "PROIBIDO inventar histórias genéricas sem relação com a jogada (ex: 'ELE AGRADECE', 'ATITUDE EMOCIONANTE') "
                "e PROIBIDO tom negativo ou ofensivo."
            ),
            "title_directive": (
                "Título curto de futebol (máx. 60 caracteres) citando o lance/jogador/time "
                "(ex: 'Neymar decide de novo no Santos #Shorts')."
            ),
            "caption_directive": (
                "REGRA CRÍTICA E OBRIGATÓRIA DA CAMPANHA RAFA & JUNIOR (AUTOCLIPPER):\n"
                "- Legenda curta e empolgante sobre o lance de futebol.\n"
                "- Até 1 hashtag contextual (ex: #futebol).\n"
                "- OBRIGATÓRIO incluir ao final: #rafaejunior #asuavezpassou #theclippers @rafaejunioroficial\n"
                "- Nunca associar a dupla a nada negativo."
            ),
            "default_hook": "OLHA ESSE LANCE! ⚽",
            "default_title": "Lance absurdo no futebol! #Shorts",
            "default_caption": (
                "A sua vez passou! ⚽🔥\n\n"
                "#futebol #rafaejunior #asuavezpassou #theclippers @rafaejunioroficial"
            ),
        }

    # ── Campanha AutoClipper: Sicoob ─────────────────────────────────────────
    elif "sicoob" in preset:
        return {
            "ranking_directive": (
                "DIRETRIZES DE NICHO (CAMPANHA AUTOCLIPPER: SICOOB — EDUCAÇÃO FINANCEIRA, COOPERATIVISMO & NEGÓCIOS):\n"
                "- Prioridade ABSOLUTA para histórias reais de empreendedores e pessoas, educação financeira prática, "
                "planejamento financeiro, alertas contra golpes, controle de gastos e cooperativismo do acervo oficial do Sicoob.\n"
                "- Mantenha o protagonista da história em evidência e priorize trechos com começo, desenvolvimento e conclusão que despertem curiosidade para o vídeo completo.\n"
                "- RIGOROSAMENTE PROIBIDO:\n"
                "  1. Retirar falas de contexto, alterar dados/números ou criar promessas financeiras.\n"
                "  2. Chamar o Sicoob de 'banco', usar 'cooperativa de crédito' ou escrever 'a Sicoob' (o correto é sempre 'o Sicoob' / 'instituição financeira cooperativa' / 'cooperativa financeira').\n"
                "  3. Usar as expressões 'melhores taxas', 'taxas mais justas' ou 'faça parte'.\n"
                "- Score 9 a 10 para histórias autênticas de negócios ('Por Trás do Negócio') e dicas claras de finanças pessoais ('Mistérios do Seu Bolso')."
            ),
            "hook_directive": (
                "Gancho informativo e curioso em CAIXA ALTA (3 a 5 palavras) fiel ao trecho "
                "(ex: 'QUANTO CUSTA ABRIR UM NEGÓCIO?', 'O ERRO NO 13º SALÁRIO', 'COMO EVITAR ESSE GOLPE', 'PLANEJAMENTO FINANCEIRO NA PRÁTICA'). "
                "PROIBIDO sensacionalismo, promessas financeiras ou termos proibidos ('banco', 'melhores taxas', 'a Sicoob')."
            ),
            "title_directive": (
                "Título claro, curioso e fiel ao vídeo original incentivando assistir ao completo "
                "(ex: 'Uma história que ensina muito sobre dinheiro | Assista o vídeo completo no canal do Sicoob #Shorts'). "
                "Máximo 75 caracteres. PROIBIDO chamar Sicoob de 'banco' ou prometer lucro."
            ),
            "caption_directive": (
                "REGRA CRÍTICA E OBRIGATÓRIA DA CAMPANHA SICOOB (AUTOCLIPPER):\n"
                "- Legenda fiel ao vídeo sobre educação financeira, empreendedorismo ou cooperativismo.\n"
                "- OBRIGATÓRIO incluir o CTA exato: 'Assista o vídeo completo no canal do Sicoob'.\n"
                "- OBRIGATÓRIO incluir ao final: #sicoob #theclippers @sicoob (pode incluir até 2 hashtags contextuais antes, máx. 4 hashtags no total).\n"
                "- TERMINANTEMENTE PROIBIDO usar: 'banco', 'cooperativa de crédito', 'a Sicoob', 'melhores taxas', 'taxas mais justas' ou 'faça parte'."
            ),
            "default_hook": "LIÇÃO DE EDUCAÇÃO FINANCEIRA 💡",
            "default_title": "Uma história que ensina sobre finanças | Canal do Sicoob #Shorts",
            "default_caption": (
                "Um aprendizado importante sobre planejamento financeiro e negócios. "
                "Assista o vídeo completo no canal do Sicoob\n\n"
                "#educacaofinanceira #planejamento #sicoob #theclippers @sicoob"
            ),
        }

    # ── Campanha Real Oficial: Campeonato Podpah 4.0 ────────────────────────
    elif "podpah_realoficial" in preset or "realoficial" in preset:
        return {
            "ranking_directive": (
                "DIRETRIZES DE NICHO (CAMPEONATO PODPAH 4.0 — REAL OFICIAL):\n"
                "- Prioridade ABSOLUTA para momentos de alto potencial viral do ecossistema Podpah TV "
                "(Podcast Podpah, Madhouse, Rango Brabo, Quebrada FC, Podpaquera, Podpah Visita, "
                "Conflito Total, Falha de Cobertura, De Mala e Cuia, Batalha da Aldeia, Bom Dia Quebrada, Visitantes, Copa Podpah).\n"
                "- Busque resenhas autênticas, risadas espontâneas, histórias envolventes, debates quentes e revelações de convidados "
                "com começo, desenvolvimento e desfecho fortes.\n"
                "- RIGOROSAMENTE PROIBIDO: retirar falas de contexto de forma manifestamente enganosa, atribuir falas inexistentes, "
                "difamação, discurso de ódio ou conteúdo ofensivo/ilícito.\n"
                "- Score 9 a 10 para trechos dinâmicos e completos que prendem atenção nos primeiros 3 segundos e geram comentários."
            ),
            "hook_directive": (
                "Gancho magnético e autêntico em CAIXA ALTA (3 a 5 palavras) capturando a energia da resenha ou revelação "
                "(ex: 'ESSA HISTÓRIA FOI INSANA 🔥', 'NÃO DAVA PRA SEGURAR O RISO 😂', 'O CONVIDADO SOLTOU ESSA 👀', 'O CLIMA MUDOU NA HORA 😱'). "
                "PROIBIDO clickbait mentiroso ou distorcer a fala original."
            ),
            "title_directive": (
                "Título curto, curioso e autêntico em 3ª pessoa narrando o momento do episódio "
                "(ex: 'A história mais absurda que rolou nesse papo 😂 #Shorts', 'O que ele revelou no meio da resenha 👀 #Shorts'). "
                "Máximo 60 caracteres."
            ),
            "caption_directive": (
                "REGRA CRÍTICA E OBRIGATÓRIA DO CAMPEONATO PODPAH 4.0 (REAL OFICIAL):\n"
                "- Legenda envolvente em 3ª pessoa contextualizando o momento e puxando comentários do público.\n"
                "- Inclua até 3 hashtags contextuais ligadas diretamente ao tema, programa ou convidado do corte (ex: #podpah #podcast #resenha).\n"
                "- OBRIGATÓRIO incluir a hashtag oficial #realoficial ao final em TODAS as plataformas (sem ela o corte é desclassificado).\n"
                "- LIMITE MÁXIMO TOTAL: até 4 hashtags no total (até 3 contextuais + #realoficial)."
            ),
            "default_hook": "ESSA RESENHA RENDEU 🔥",
            "default_title": "Momento imperdível no Podpah 🎙️ #Shorts",
            "default_caption": (
                "Esse papo rendeu demais! O que você achou desse momento? 🎙️🔥\n\n"
                "#podpah #podcast #cortes #realoficial"
            ),
        }

    # ── Campanha Real Oficial: AI Predictions 2027 | Augmented ──────────────
    elif "ai_predictions" in preset or "augmented" in preset:
        return {
            "ranking_directive": (
                "DIRETRIZES DE NICHO (CAMPEONATO AI PREDICTIONS 2027 | AUGMENTED — REAL OFICIAL):\n"
                "- Prioridade ABSOLUTA para previsões ousadas sobre Inteligência Artificial em 2027, números e apostas concretas, "
                "bastidores do Vale do Silício, opiniões fortes sobre empresas/modelos de IA e menções à Augmented "
                "na live de Bernardo Precht e Felipe Lourenço.\n"
                "- PRESERVE O CONTEXTO INTEGRAL: título, legenda e gancho chamativos só são válidos quando batem fielmente "
                "com o que foi dito na live.\n"
                "- RIGOROSAMENTE PROIBIDO: mudar o sentido de uma previsão, inventar polêmica inexistente, colocar palavras na boca "
                "dos apresentadores ou usar legenda/texto em idioma diferente de PORTUGUÊS (chinês/inglês/outros = rejeição imediata).\n"
                "- Score 9 a 10 para previsões impactantes com começo, raciocínio e conclusão claros."
            ),
            "hook_directive": (
                "Gancho magnético e fiel ao trecho em CAIXA ALTA, ESTRITAMENTE EM PORTUGUÊS (3 a 5 palavras) "
                "(ex: 'PREVISÃO OUSADA PARA 2027 🤖', 'BASTIDORES DO VALE DO SILÍCIO 🔥', 'O FUTURO DA IA EM 2027 👀', 'APOSTA FORTE SOBRE IA ⚡'). "
                "PROIBIDO qualquer outro idioma que não seja português."
            ),
            "title_directive": (
                "Título curto, chamativo e fiel ao que foi dito na live, em 3ª pessoa e em PORTUGUÊS "
                "(ex: 'A previsão mais ousada para a IA em 2027 🤖 #Shorts', 'O que vai mudar na tecnologia até 2027 👀 #Shorts'). "
                "Máximo 60 caracteres."
            ),
            "caption_directive": (
                "REGRA CRÍTICA DO CAMPEONATO AI PREDICTIONS 2027 (REAL OFICIAL):\n"
                "- Legenda 100% em PORTUGUÊS (proibido chinês ou outro idioma) contextualizando a previsão e incentivando debate nos comentários.\n"
                "- Inclua até 4 hashtags contextuais ligadas ao tema do corte (ex: #inteligenciaartificial #ia #tecnologia #augmented).\n"
                "- Não há hashtag ou @ obrigatória na campanha — não invente marcações desnecessárias e preserve o contexto fiel."
            ),
            "default_hook": "PREVISÃO PARA 2027 🤖",
            "default_title": "O futuro da IA em 2027 segundo o Vale do Silício #Shorts",
            "default_caption": (
                "Qual dessas previsões sobre inteligência artificial para 2027 você acha mais provável? 🤖🔥\n\n"
                "#inteligenciaartificial #ia #tecnologia #augmented"
            ),
        }

    # ── Campanha Cut.Pro: Campeonato Jon Vlogs 3 (R$ 50 mil • 17/12/2026–16/01/2027) ──
    elif "jon_vlogs" in preset or "jonvlogs" in preset or "jonvlog" in preset:
        return {
            "ranking_directive": (
                "DIRETRIZES DE NICHO (CAMPEONATO JON VLOGS 3 — CUT.PRO):\n"
                "- Prioridade ABSOLUTA para os melhores momentos das lives na Kick (kick.com/jonvlogs), vídeos recentes do YouTube (@JonVlogs) "
                "e participações/interações evidentes do próprio Jon em outros conteúdos: reações espontâneas, humor, desafios, "
                "histórias marcantes, resenhas com amigos/convidados e interações divertidas com o chat.\n"
                "- DESQUALIFIQUE IMEDIATAMENTE (Score 1 a 3 — NUNCA SELECIONE): trechos sobre antigos relacionamentos do Jon, "
                "ex-namoradas, fofocas amorosas do passado.\n"
                "- DESQUALIFIQUE IMEDIATAMENTE (Score 1 a 3 — NUNCA SELECIONE): divulgação de cassinos, casas de apostas, bets, "
                "links promocionais ou afiliados usando a imagem do Jon.\n"
                "- PRESERVE O CONTEXTO INTEGRAL: não fragmente cortes sem sentido (Cláusula 9.2.i) e não distorça falas.\n"
                "- Score 9 a 10 para momentos virais de energia alta, risadas genuínas, situações inesperadas e desfechos claros com o Jon em foco."
            ),
            "hook_directive": (
                "Gancho forte, dinâmico e em CAIXA ALTA (3 a 5 palavras) em 3ª pessoa instigando o momento do Jon "
                "(ex: 'O JON NÃO ACREDITOU! 😂', 'A REAÇÃO DO JON 🔥', 'ISSO SAIU DO CONTROLE 👀', 'O BASTIDOR DA LIVE 💥'). "
                "PROIBIDO mencionar antigos relacionamentos, cassinos ou apostas."
            ),
            "title_directive": (
                "Título curto, chamativo e autêntico em 3ª pessoa sobre o momento do Jon Vlogs "
                "(ex: 'A reação do Jon Vlogs nessa live 😂 #Shorts', 'O que aconteceu na live do Jon? 👀 #Shorts'). "
                "Máximo 60 caracteres."
            ),
            "caption_directive": (
                "REGRA CRÍTICA E OBRIGATÓRIA DO CAMPEONATO JON VLOGS 3 (CUT.PRO):\n"
                "- O sistema adiciona automaticamente '#publi Parceria paga com Jon Vlogs.' no início da legenda (Cláusula 6.10).\n"
                "- Legenda em 3ª pessoa contextualizando a cena e puxando comentário/engajamento natural.\n"
                "- Inclua até 3 hashtags de CONTEXTO diretamente ligadas ao tema do corte (ex: #live #kick #resenha #cortes).\n"
                "- OBRIGATÓRIO incluir as hashtags oficiais da campanha: #cutpro #jonvlogs\n"
                "- LIMITE MÁXIMO TOTAL: 5 hashtags (até 3 de contexto + #cutpro #jonvlogs).\n"
                "- PROIBIDO: tags de farm/bug de algoritmo (ex: #TVアニメ), divulgação de cassinos/afiliados/links promocionais ou menção a antigos relacionamentos."
            ),
            "default_hook": "A REAÇÃO DO JON 🔥",
            "default_title": "Momento imperdível na live do Jon Vlogs #Shorts",
            "default_caption": (
                "#publi Parceria paga com Jon Vlogs. O Jon Vlogs não segurou nessa live! 😂🔥 O que você achou desse momento?\n\n"
                "#live #kick #cortes #cutpro #jonvlogs"
            ),
        }

    # ── Campanha Cut.Pro: Copa dos Cortes do Robozinho19 (R$ 40 mil) ─────────
    elif "robozinho" in preset:
        return {
            "ranking_directive": (
                "DIRETRIZES DE NICHO (COPA DOS CORTES DO ROBOZINHO19 — CUT.PRO):\n"
                "- Prioridade ABSOLUTA para os melhores momentos das lives e VODs do Robozinho19 na Kick (kick.com/robozinho19):\n"
                "  1. GTA RP e RedM: histórias da cidade, perseguições intensas, tretas de RP e interações marcantes de personagens.\n"
                "  2. Call of Duty e EA FC: jogadas absurdas, viradas no fim, raiva engraçada (rage) e comemorações explosivas.\n"
                "  3. Resenha e reações: interações com o chat, sustos e momentos espontâneos engraçados.\n"
                "- COMEÇO FORTE E CORTE AUTOCONTIDO (15s a 90s): comece imediatamente pelo clímax/melhor momento (os primeiros segundos decidem a retenção) e entregue uma cena completa com começo, meio e desfecho claro sem picotar.\n"
                "- DURAÇÃO MÍNIMA OBRIGATÓRIA: pelo menos 15 segundos.\n"
                "- DESQUALIFIQUE IMEDIATAMENTE (Score 1 a 3 — NUNCA SELECIONE): falas tiradas de contexto, conteúdo ofensivo, enganoso ou trechos mortos sem ação/reação.\n"
                "- Score 9 a 10 para momentos de alta energia, humor genuíno, tensão de gameplay ou histórias de RP envolventes."
            ),
            "hook_directive": (
                "Gancho forte, direto e magnético em CAIXA ALTA (3 a 5 palavras) em 3ª pessoa destacando o clímax da live "
                "(ex: 'ESSA FUGA NO RP! 🚨', 'QUE VIRADA ABSURDA! 🔥', 'O ROBOZINHO NÃO TANKOU 😂', 'OLHA ESSA JOGADA! 💥')."
            ),
            "title_directive": (
                "Título curto e chamativo em 3ª pessoa iniciando OBRIGATORIAMENTE com '#publi ' visível no começo "
                "(ex: '#publi O Robozinho19 não acreditou nessa jogada! 🔥 #Shorts', '#publi Perseguição insana na live do Robozinho19 🚨 #Shorts'). "
                "Máximo 70 caracteres."
            ),
            "caption_directive": (
                "REGRA CRÍTICA E OBRIGATÓRIA DA COPA DOS CORTES DO ROBOZINHO19 (CUT.PRO):\n"
                "- Inicie a legenda OBRIGATORIAMENTE com '#publi Parceria paga com Robozinho19.' visível na primeira linha (art. 36 CDC / CONAR).\n"
                "- Em seguida, escreva 1 a 2 frases curtas em 3ª pessoa contextualizando o momento da live e puxando comentários.\n"
                "- Inclua até 3 hashtags de CONTEXTO ligadas ao jogo/momento (ex: #gtarp #cod #eafc #kick #live).\n"
                "- OBRIGATÓRIO incluir as hashtags oficiais da campanha: #cutpro #robozinho19\n"
                "- Não inclua @ no corpo (o sistema anexa automaticamente @michael19robozinho no TikTok e @m19robozinho no YouTube)."
            ),
            "default_hook": "OLHA ESSE MOMENTO! 🔥",
            "default_title": "#publi Momento insano na live do Robozinho19 🔥 #Shorts",
            "default_caption": (
                "#publi Parceria paga com Robozinho19. O Robozinho19 entregou tudo nesse momento da live! 🎮🔥\n\n"
                "#kick #live #gaming #cutpro #robozinho19"
            ),
        }

    # ── Campanha Cut.Pro: Kiko Chicabana Exclusive (R$ 10 mil) ────────────────
    elif "kiko" in preset or "chicabana" in preset:
        return {
            "ranking_directive": (
                "DIRETRIZES DE NICHO (KIKO CHICABANA EXCLUSIVE — CUT.PRO):\n"
                "- Prioridade ABSOLUTA para os momentos de maior energia, refrões explosivos, viradas musicais, interação com a plateia "
                "e interpretação marcante das faixas oficiais lançadas do DVD Kiko Chicabana Exclusive.\n"
                "- INTEGRIDADE MUSICAL: preserve frases cantadas e o groove/refrão completos; NÃO corte no meio de um verso ou virada.\n"
                "- DURAÇÃO OBRIGATÓRIA: entre 15 segundos e 90 segundos (ideal entre 30s e 90s).\n"
                "- DESQUALIFIQUE IMEDIATAMENTE (Score 1 a 3 — NUNCA SELECIONE): trechos mortos sem música/energia, conteúdo ofensivo ou fora de contexto.\n"
                "- Score 9 a 10 para refrões contagiantes, momentos de arrepiar com o público e aberturas fortes logo nos primeiros segundos."
            ),
            "hook_directive": (
                "Gancho curto, direto e em CAIXA ALTA (3 a 6 palavras) deixando claro que é o DVD Kiko Chicabana Exclusive "
                "(ex: 'DVD KIKO CHICABANA EXCLUSIVE 🎶', 'ESSE REFRÃO ARREPIA! 🔥', 'KIKO CHICABANA AO VIVO 💥', 'AUMENTA O SOM DESSE DVD! 🔊')."
            ),
            "title_directive": (
                "Título curto e envolvente iniciando OBRIGATORIAMENTE com '#publi ' visível no começo, referenciando a música ou o DVD Kiko Chicabana Exclusive "
                "(ex: '#publi Esse refrão do DVD Kiko Chicabana Exclusive arrepia! 🎶', '#publi Kiko Chicabana entregando tudo ao vivo! 🔥'). "
                "Máximo 70 caracteres."
            ),
            "caption_directive": (
                "REGRA CRÍTICA E OBRIGATÓRIA DA CAMPANHA KIKO CHICABANA EXCLUSIVE (CUT.PRO):\n"
                "- Inicie a legenda OBRIGATORIAMENTE com '#publi Parceria paga com Kiko Chicabana.' visível na primeira linha (Regulamento Seção 6.10).\n"
                "- Escreva 1 a 2 frases curtas contextualizando a música/momento do DVD Kiko Chicabana Exclusive e convidando comentários.\n"
                "- Inclua até 2 hashtags de CONTEXTO ligadas à música/axé (ex: #axemusic #dvd #aovivo).\n"
                "- OBRIGATÓRIO incluir exatamente as hashtags e menções oficiais: #cutpro #kikochicabanaexclusive #chicabana @kikochicabanaoficial @chicabana\n"
                "- PROIBIDO adicionar @ de terceiros, links externos ou CTAs para outra plataforma."
            ),
            "default_hook": "DVD KIKO CHICABANA EXCLUSIVE 🎶",
            "default_title": "#publi Momento arrepiante do DVD Kiko Chicabana Exclusive! 🔥",
            "default_caption": (
                "#publi Parceria paga com Kiko Chicabana. Esse momento do DVD Kiko Chicabana Exclusive é impossível ouvir parado! 🎶🔥\n\n"
                "#axemusic #dvd #cutpro #kikochicabanaexclusive #chicabana @kikochicabanaoficial @chicabana"
            ),
        }

    # ── Campanha AutoClipper: Perfeitos Mentirosos | Prime Video (R$ 20 mil) ──
    elif "perfeitos_mentirosos" in preset or "perfeitosmentirosos" in preset:
        return {
            "ranking_directive": (
                "DIRETRIZES DE NICHO (PERFEITOS MENTIROSOS | PRIME VIDEO — AUTOCLIPPER):\n"
                "- Prioridade ABSOLUTA para cenas de Jude e Aegan envolvendo romance, tensão emocional, mistério, reviravoltas e ganchos de alta curiosidade.\n"
                "- ÁUDIO E INTEGRIDADE: selecione apenas trechos com diálogo claro em português (dublado PT-BR), mantendo a ordem cronológica e o sentido real da cena.\n"
                "- DURAÇÃO OBRIGATÓRIA: entre 15 segundos e 120 segundos (ideal entre 30s e 90s). Cortes abaixo de 15s são rejeitados.\n"
                "- DESQUALIFIQUE IMEDIATAMENTE (Score 1 a 3 — NUNCA SELECIONE): trechos fora de contexto que distorçam o enredo, silêncios longos ou cenas sem gancho narrativo.\n"
                "- Score 9 a 10 para diálogos intensos entre Jude e Aegan com abertura impactante logo nos primeiros 3 segundos."
            ),
            "hook_directive": (
                "Gancho curto, direto e em CAIXA ALTA (3 a 6 palavras) instigando curiosidade real sobre a cena sem inventar fatos "
                "(ex: 'JUDE E AEGAN 👀❤️', 'A VERDADE SEMPRE APARECE 🤫', 'ESSE SEGREDO MUDA TUDO 🔥', 'QUEM ESTÁ MENTINDO? 👀')."
            ),
            "title_directive": (
                "Título curioso sobre Perfeitos Mentirosos e a trama de Jude e Aegan, convidando o público a assistir no Prime Video "
                "(ex: 'Jude e Aegan entregando tensão em Perfeitos Mentirosos 👀', 'O segredo de Jude e Aegan no Prime Video 🤫'). "
                "Proibido marcar integrantes do elenco. Máximo 70 caracteres."
            ),
            "caption_directive": (
                "REGRA CRÍTICA E OBRIGATÓRIA DA CAMPANHA PERFEITOS MENTIROSOS (PRIME VIDEO):\n"
                "- Escreva 1 a 2 frases curtas sobre a cena (destacando Jude e Aegan quando aplicável) que despertem curiosidade sem distorcer a história.\n"
                "- OBRIGATÓRIO citar o nome 'Perfeitos Mentirosos' e incluir um CTA para assistir no Prime Video (ex: 'Perfeitos Mentirosos, já disponível no Prime Video.').\n"
                "- Inclua até 2 hashtags de CONTEXTO ligadas à série/romance/mistério (ex: #judeaegan #series #romance).\n"
                "- OBRIGATÓRIO incluir as hashtags oficiais: #PerfeitosMentirosos #PrimeVideo #ad\n"
                "- RIGOROSAMENTE PROIBIDO marcar integrantes do elenco (@ de atores), comentar vida pessoal de atores, política ou temas ofensivos."
            ),
            "default_hook": "JUDE E AEGAN 👀❤️",
            "default_title": "Jude e Aegan em Perfeitos Mentirosos 👀🔥",
            "default_caption": (
                "Jude e Aegan estão entregando tudo em Perfeitos Mentirosos! 👀❤️ Será que esse romance vai dar certo? "
                "Perfeitos Mentirosos, já disponível no Prime Video.\n\n"
                "#series #romance #PerfeitosMentirosos #PrimeVideo #ad"
            ),
        }

    # ── Pilar 1 Seguro: Grandes Mesas e Podcasts Oficiais ────────────────────
    elif "podcast_mesa" in preset or "mesa" in preset or "flow" in preset or "podpah" in preset or "inteligencia" in preset:
        return {
            "ranking_directive": (
                "DIRETRIZES DE NICHO (PODCASTS & MESAS BRASILEIRAS — PILAR 1 REGULAMENTADO):\n"
                "- Prioridade ABSOLUTA para diálogos com começo, meio e fim, reflexões de vida, histórias engraçadas ou revelações autênticas de convidados.\n"
                "- O clipe DEVE preservar integralmente o contexto da fala, sem distorcer o posicionamento do convidado.\n"
                "- RIGOROSAMENTE PROIBIDO cortar frases fora de contexto para criar falsas brigas, fake news ou acusações difamatórias.\n"
                "- Momentos de clímax, risadas genuínas ou ensinamentos profundos recebem score 9 a 10."
            ),
            "hook_directive": "Frase magnética contextual em CAIXA ALTA (3 a 5 palavras) destacando o tema real do diálogo (ex: 'O RELATO DO CONVIDADO 👀', 'A HISTÓRIA QUE NINGUÉM SABIA', 'A LIÇÃO DE EXPERIÊNCIA 🔥'). Proibido clickbait mentiroso.",
            "title_directive": "Título curioso e respeitoso em 3ª pessoa sobre o assunto do diálogo (máx 60 caracteres).",
            "caption_directive": "Legenda em 3ª pessoa contextualizando o trecho da conversa, mencionando o convidado, incentivando reflexão nos comentários e hashtags relevantes (#cortesdepodcast #podcastbrasil #reflexao #shorts).",
            "default_hook": "O RELATO IMPRESSIONANTE 👀",
            "default_title": "Momento Marcante no Podcast #Shorts",
            "default_caption": (
                "Uma história que traz uma reflexão valiosa para quem escuta. 🎙️💡\n\n"
                "Você concorda com essa visão? Deixe sua opinião nos comentários! 👇\n\n"
                "#cortesdepodcast #podcastbrasil #conversa #reflexao #shorts"
            ),
        }

    # ── Pilar 2 Seguro: Campanhas Abertas para Clipadores & Negócios ─────────
    elif "clipador" in preset or "campanha" in preset or "negocio" in preset or "primo" in preset or "socios" in preset or "mentoria" in preset:
        return {
            "ranking_directive": (
                "DIRETRIZES DE NICHO (CAMPANHAS DE CLIPADORES / NEGÓCIOS / DESENVOLVIMENTO PESSOAL — PILAR 2):\n"
                "- Prioridade para SACADAS PRÁTICAS, DICAS FINANCEIRAS/EMPREENDEDORAS, MUDANÇA DE MENTALIDADE, HISTÓRIAS DE SUPERAÇÃO E ENERGIA ALTA.\n"
                "- O corte deve começar imediatamente na formulação do problema e terminar na conclusão de impacto ou regra de ouro.\n"
                "- Ritmo dinâmico e claro para retenção máxima em Reels e TikTok. Score 9 a 10 para lições acionáveis."
            ),
            "hook_directive": "Gancho forte e direto em CAIXA ALTA (3 a 5 palavras) provocando aprendizado imediato (ex: 'APRENDA ESSA REGRA DE OURO 💡', 'O ERRO QUE CUSTA CARO', 'A CHAVE PARA CRESCER 🔥').",
            "title_directive": "Título focado em resultado, aprendizado ou estratégia de negócios (máx 60 caracteres).",
            "caption_directive": "Legenda concisa destacando o aprendizado prático, incentivo a salvar o vídeo para rever e hashtags estratégicas (#empreendedorismo #negocios #financas #mentoria #clipador #shorts).",
            "default_hook": "APRENDA ESSA REGRA DE OURO 💡",
            "default_title": "A Estratégia Que Muda o Jogo #Shorts",
            "default_caption": (
                "Uma sacada prática que faz toda a diferença para quem busca evoluir. 💼🚀\n\n"
                "Salve esse vídeo para não esquecer e compartilhe com um amigo empreendedor! 📲\n\n"
                "#empreendedorismo #negocios #desenvolvimentopessoal #sucesso #clipador #shorts"
            ),
        }

    # ── Pilar 3 Seguro: Conteúdo 100% Livre Juridicamente / Creative Commons 
    elif "educativo_cc" in preset or "creative_commons" in preset or "ted" in preset or "ciencia" in preset or "livre" in preset or "publico" in preset:
        return {
            "ranking_directive": (
                "DIRETRIZES DE NICHO (CONTEÚDO LIVRE / CREATIVE COMMONS / EDUCATIVO — PILAR 3 ZERO RISCO):\n"
                "- Prioridade para EXPLICAÇÕES CIENTÍFICAS CLARAS, DESCOBERTAS, FATOS CURIOSOS, PALESTRAS INSPIRADORAS E EDUCAÇÃO.\n"
                "- Trechos onde o palestrante/apresentador resume uma teoria complexa de forma acessível e fascinante recebem score 9 a 10.\n"
                "- Manter tom respeitoso, enriquecedor e rigor factual."
            ),
            "hook_directive": "Frase de curiosidade científica ou intelectual em CAIXA ALTA (3 a 5 palavras) (ex: 'COMO O CÉREBRO FUNCIONA 🧠', 'A DESCOBERTA CIENTÍFICA 🔬', 'O FATO QUE SURPREENDE 🌍').",
            "title_directive": "Título educativo instigante sobre o tema ou curiosidade (máx 60 caracteres).",
            "caption_directive": "Legenda explicativa resumindo o conceito abordado, com crédito ao palestrante/instituição e hashtags temáticas (#ciencia #educacao #curiosidades #conhecimento #creativecommons #shorts).",
            "default_hook": "A DESCOBERTA FASCINANTE 🔬",
            "default_title": "Curiosidade Científica Incrível #Shorts",
            "default_caption": (
                "O conhecimento compartilhado abre portas para entender melhor o mundo ao nosso redor. 🌍✨\n\n"
                "Você já conhecia essa explicação? Comente o que achou! 👇\n\n"
                "#ciencia #conhecimento #curiosidades #educacao #creativecommons #shorts"
            ),
        }

    elif "emotional" in preset or "ajuda" in preset or "emocao" in preset:
        return {
            "ranking_directive": (
                "DIRETRIZES DE NICHO (AJUDA AO PRÓXIMO / EMOÇÃO / HISTÓRIAS HUMANAS):\n"
                "- Prioridade ABSOLUTA para momentos de maior EMOÇÃO, CHORO, GRATIDÃO, REVELAÇÃO DA AJUDA OU LIÇÃO DE MORAL.\n"
                "- Encontre a cena em que a pessoa humilde é surpreendida, a entrega do gesto de caridade, ou ensinamentos comoventes.\n"
                "- Momentos de comoção, lágrimas e superação recebem score 9 a 10."
            ),
            "hook_directive": "Frase tocante em CAIXA ALTA (3 a 5 palavras) resumindo a ação ou comoção real da cena (ex: 'O RESGATE DA VÍTIMA 🙏', 'A ATITUDE QUE EMOCIONOU ❤️', 'ELE AJUDOU SEM HESITAR!'). NUNCA use clichês vazios nem 1ª pessoa.",
            "title_directive": "Título comovente e humanizado sobre a história de ajuda ou lição de vida em 3ª pessoa (máx 60 caracteres).",
            "caption_directive": "Legenda comovente em 3ª pessoa narrando o que a pessoa no vídeo fez ('Ele presenciou a situação e decidiu intervir...'), mensagem de fé/solidariedade, convite para seguir e hashtags (#ajuda #fazerobem #solidariedade #reflexao #emocionante). PROIBIDO falar em 1ª pessoa ('eu vi', 'ajudei', 'gravei').",
            "default_hook": "O GESTO QUE EMOCIONOU A TODOS 🙏",
            "default_title": "Um Gesto que Toca a Alma #Shorts",
            "default_caption": (
                "Um gesto simples que transformou o dia de quem mais precisava. ❤️🙏\n\n"
                "O bem que a gente faz sempre volta. Que essa atitude inspire o seu dia.\n\n"
                "Você faria o mesmo no lugar dele? Comente aqui 👇\n\n"
                "#ajuda #fazerobem #solidariedade #reflexao #emocionante #shorts"
            ),
        }
    elif "automotive" in preset or "transito" in preset or "carro" in preset or "socorro" in preset or "valentim" in preset:
        return {
            "ranking_directive": (
                "DIRETRIZES DE NICHO (SEGURANÇA VIÁRIA / RESGATE / MECÂNICA / EDUCATIVO):\n"
                "- Prioridade ABSOLUTA para momentos de DIAGNÓSTICO MECÂNICO, DICA DE SEGURANÇA, HISTÓRIA DE SUPERAÇÃO OU RESGATE HUMANITÁRIO.\n"
                "- OBRIGATÓRIO: O veículo deve estar parado, estacionado ou em atendimento seguro pelo socorrista.\n"
                "- PROIBIDO qualquer cena de direção arriscada em movimento, velocidade ou manobra perigosa (risco de diretrizes da comunidade)."
            ),
            "hook_directive": "Frase de alerta ou fato real da cena em CAIXA ALTA (3 a 5 palavras) descrevendo o ocorrido (ex: 'O RISCO NA RODOVIA! ⚠️', 'O ERRO NO ATENDIMENTO 🚗', 'A REAÇÃO DO MOTORISTA 👀'). NUNCA use clichês vazios nem 1ª pessoa.",
            "title_directive": "Título educativo ou de curiosidade automotiva segura em 3ª pessoa (máx 60 caracteres).",
            "caption_directive": "Legenda em 3ª pessoa relatando a ocorrência ou ensinamento do motorista/socorrista do vídeo, alerta de segurança viária e hashtags (#segurancaviaria #mecanica #carros #dicasautomotivas #shorts). PROIBIDO usar 1ª pessoa ('eu vi', 'ajudei').",
            "default_hook": "ATENÇÃO A ESSE DETALHE NA ESTRADA ⚠️",
            "default_title": "Dica Essencial de Estrada #Shorts",
            "default_caption": (
                "Preste atenção nessa orientação de segurança na estrada! ⚠️🚗\n\n"
                "Atenção e manutenção preventiva salvam vidas no trânsito.\n\n"
                "Você já passou por uma situação parecida na rodovia? Comente aqui 👇\n\n"
                "#segurancaviaria #carros #mecanica #dicasautomotivas #shorts"
            ),
        }
    elif "futebol_lances" in preset:
        return {
            "ranking_directive": (
                "DIRETRIZES DE NICHO (LANCES DE FUTEBOL / GOLS / DRIBLES / DEFESAS):\n"
                "- Prioridade ABSOLUTA para gols, golaços, dribles desconcertantes, defesas difíceis, jogadas decisivas, "
                "lances de efeito e comemorações completas.\n"
                "- Preserve a jogada inteira: início da construção do lance até a finalização/replay imediato, sem cortar no meio da ação."
            ),
            "hook_directive": (
                "Gancho visual curto em CAIXA ALTA (3 a 5 palavras) descrevendo o lance específico "
                "(ex: 'GOLAÇO DE FALTA NO ÂNGULO', 'DRIBLE HUMILHANTE NA ÁREA', 'DEFESA IMPOSSÍVEL NO FINAL'). "
                "PROIBIDO usar clichês vazios ou mencionar campanhas."
            ),
            "title_directive": "Título curto e direto de futebol citando o lance, jogador ou time (máx. 60 caracteres).",
            "caption_directive": (
                "Legenda curta e empolgante em PT-BR sobre o lance de futebol, com pergunta engajadora no final e "
                "hashtags orgânicas (#futebol #gols #lances #futebolbrasileiro #shorts)."
            ),
            "default_hook": "LANCE ABSURDO EM CAMPO! ⚽",
            "default_title": "Lance incrível no futebol! #Shorts",
            "default_caption": (
                "Que jogada absurda! Você viu esse lance? ⚽🔥\n\n"
                "Comenta o que achou dessa jogada 👇\n\n"
                "#futebol #gols #lances #futebolbrasileiro #shorts"
            ),
        }
    elif "debate" in preset or "podcast" in preset or "futebol" in preset or "polemica" in preset:
        return {
            "ranking_directive": (
                "DIRETRIZES DE NICHO (PODCASTS / FUTEBOL / DEBATE POLÊMICO):\n"
                "- Prioridade ABSOLUTA para momentos de CONFRONTO, OPINIÕES POLÊMICAS, DISCUSSÕES ACALORADAS OU REVELAÇÕES DE BASTIDORES.\n"
                "- Encontre discordâncias fortes sobre futebol/jogadores/técnicos, declarações contundentes de convidados ou opiniões que dividem o público.\n"
                "- Frases de efeito, ironia, momentos cômicos marcantes ou verdades duras recebem score 9 a 10."
            ),
            "hook_directive": "Frase de confronto ou tema em CAIXA ALTA (3 a 5 palavras) sintetizando a discussão central (ex: 'A RESPOSTA DO CONVIDADO! 🔥', 'CONCORDA COM ELE? 😱', 'A VERDADE SOBRE O CLUBE 💥'). NUNCA use clichês vazios.",
            "title_directive": "Título curto, magnético e provocativo sobre a polêmica, clube ou convidado (máx 60 caracteres).",
            "caption_directive": "Legenda provocando discussão ('Quem tem razão?', 'Concorda ou discorda?'), breve resumo da opinião e hashtags (#futebol #debate #polemica #cortesdepodcast #futebolbrasileiro).",
            "default_hook": "A OPINIÃO QUE DEU O QUE FALAR! 🔥",
            "default_title": "Debate Quente no Podcast #Shorts",
            "default_caption": (
                "Essa opinião deu o que falar! Você concorda ou acha exagero? 🔥⚽\n\n"
                "Deixe sua opinião nos comentários: quem está certo nessa discussão? 👇\n\n"
                "#futebol #debate #polemica #cortesdepodcast #futebolbrasileiro #shorts"
            ),
        }
    elif "biblico" in preset or "faith" in preset or "fe" in preset or "chosen" in preset or "religioso" in preset or "jesus" in preset or "gospel" in preset:
        return {
            "ranking_directive": (
                "DIRETRIZES DE NICHO (BÍBLICO / FÉ / THE CHOSEN / CRISTÃO / EVANGELHO):\n"
                "- Prioridade ABSOLUTA para momentos de MILAGRES, ENSINAMENTOS DE JESUS, DIÁLOGOS DE ALTO IMPACTO EMOCIONAL, PERDÃO, FÉ E TRANSFORMAÇÃO DE VIDA.\n"
                "- Priorize falas profundas, parábolas, orações sinceras, momentos de compaixão ou demonstrações da graça divina.\n"
                "- Cenas que tocam o coração, inspiram esperança e promovem reflexão espiritual recebem score 9 a 10.\n"
                "- Evite cenas puramente de transição, deslocamento físico ou silêncios sem carga espiritual relevante."
            ),
            "hook_directive": "Frase tocante de fé em CAIXA ALTA (3 a 5 palavras) destacando a fala ou momento sagrado (ex: 'O ENSINAMENTO DE JESUS 🙏', 'A CENA QUE TOCA O CORAÇÃO 😭', 'A MENSAGEM DO EVANGELHO ✝️'). NUNCA use clichês vazios.",
            "title_directive": "Título curto, inspirador e comovente sobre fé ou ensinamento bíblico (máx 60 caracteres).",
            "caption_directive": "Legenda profunda com lição de fé/esperança, versículo ou reflexão bíblica aplicável, chamada para reflexão/comentário ('Comente Amém', 'Envie para quem precisa ouvir'), CRÉDITO OBRIGATÓRIO DA OBRA ('🎬 Cena da série The Chosen — Assista completo no app oficial The Chosen (thechosen.tv)') e hashtags (#jesus #thechosen #fe #versiculododia #deus #reflexaobiblica #cristao #shorts).",
            "default_hook": "A CENA QUE TOCA O CORAÇÃO 🙏",
            "default_title": "O Poder do Amor de Deus #Shorts",
            "default_caption": (
                "Quando o mundo parecer pesado demais, lembre-se desta mensagem de esperança e fé. 🙏✝️\n\n"
                "\"Porque para Deus nada é impossível.\" - Lucas 1:37\n\n"
                "Deixe um 'Amém' nos comentários e compartilhe essa bênção com quem você ama. ❤️\n\n"
                "🎬 Cena da série The Chosen — Assista completo no app oficial The Chosen (thechosen.tv)\n\n"
                "#jesus #thechosen #fe #deus #reflexaobiblica #cristao #amor #shorts"
            ),
        }
    elif "series" in preset or "serie" in preset or "mentalista" in preset or "cinema" in preset or "filme" in preset or "suspense" in preset or "drama" in preset:
        return {
            "ranking_directive": (
                "DIRETRIZES DE NICHO (SÉRIES / CINEMA / SUSPENSE / O MENTALISTA / SUITS / INVESTIGAÇÃO):\n"
                "- Prioridade ABSOLUTA para momentos de DEDUÇÃO BRILHANTE, INTERROGATÓRIOS TENSOS, DESMASCARAMENTO DE MENTIRAS, JOGOS MENTAIS, BLEFES OU REVIRAVOLTAS PSICOLÓGICAS.\n"
                "- Busque trechos onde um personagem inteligente (como Patrick Jane, Harvey Specter, Dr. House) humilha ou expõe alguém arrogante, revela uma verdade oculta através de linguagem corporal ou vira o jogo com um raciocínio genial.\n"
                "- Diálogos marcantes, ironias refinadas, silêncios dramáticos seguidos de revelação e momentos 'Xeque-Mate' recebem score 9 a 10.\n"
                "- O corte deve começar imediatamente antes da pergunta-chave ou teste psicológico e terminar com a reação/desfecho conclusivo."
            ),
            "hook_directive": "Frase magnética de tensão em CAIXA ALTA (3 a 5 palavras) sintetizando o raciocínio ou confronto (ex: 'ELE DESCOBRIU A VERDADE! 🧠', 'O BLEFE DESMASCARADO! 😱', 'A RESPOSTA PERFEITA! 🔥'). NUNCA use clichês vazios.",
            "title_directive": "Título curto, instigante e com tom de mistério/astúcia (máx 60 caracteres).",
            "caption_directive": "Legenda instigando a inteligência da cena ('Você teria percebido esse detalhe?', 'Patrick Jane não perdoa mentirosos'), chamada para seguir o canal, crédito da obra e hashtags (#omentalista #thementalist #series #cenasdeseries #cortesdeseries #inteligencia #cinema #shorts).",
            "default_hook": "ELE DESCOBRIU A VERDADE! 🧠",
            "default_title": "A Arte da Dedução Genial #Shorts",
            "default_caption": (
                "Preste atenção nos mínimos detalhes dessa dedução... Você teria desvendado esse blefe? 🧠👀\n\n"
                "Qual é a sua cena favorita desse personagem? Deixe nos comentários! 👇🎬\n\n"
                "Siga para mais cortes de filmes e séries épicas!\n\n"
                "#omentalista #thementalist #series #cenasdeseries #cortesdeseries #cinema #shorts"
            ),
        }
    else:
        return {
            "ranking_directive": (
                "DIRETRIZES DE NICHO (GERAL / VIRAL / ENTRETENIMENTO):\n"
                "- Prioridade para o momento mais surpreendente, clímax de história, ensinamento valioso ou curiosidade de alta retenção."
            ),
            "hook_directive": "Frase magnética e contextual em CAIXA ALTA (3 a 5 palavras) sintetizando o fato ou assunto real discutido (ex: 'A REVELAÇÃO DO EPISÓDIO 👀', 'A DECISÃO QUE MUDOU TUDO', 'O FATO QUE NINGUÉM CONTA'). PROIBIDO usar clichês vazios como 'NUNCA FAÇA ISSO', 'ISSO MUDA TUDO' ou 'PRESTE ATENÇÃO'.",
            "title_directive": "Título chamativo curto para Shorts (máx 60 caracteres) sobre o conteúdo ou história real do clipe em 3ª pessoa.",
            "caption_directive": "Legenda completa em 3ª pessoa com gancho, resumo do acontecimento (NUNCA fingir ser o autor em 1ª pessoa), 2 frases de valor, CTA provocando comentários e 5 hashtags.",
            "default_hook": "A REVELAÇÃO DO EPISÓDIO 👀",
            "default_title": "Clipe que Vale a Pena #Shorts",
            "default_caption": (
                "Preste atenção nisso até o final... 👀\n\n"
                "Uma reflexão que vale a pena levar para a vida.\n\n"
                "Você concorda com essa visão? Deixe sua opinião nos comentários 👇\n\n"
                "#cortes #reflexao #shorts #reels #viral #sabedoria"
            ),
        }

def _extract_audio_for_transcription(video_path: str, temp_dir: Path) -> Path:
    """Extrai áudio comprimido do vídeo para envio leve à API."""
    import subprocess
    audio_path = temp_dir / "audio_extract.mp3"
    cmd = [
        "ffmpeg", "-y", "-i", str(video_path),
        "-vn", "-acodec", "libmp3lame", "-b:a", "48k", "-ar", "16000", "-ac", "1",
        str(audio_path)
    ]
    res = subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)
    if res.returncode != 0:
        raise RuntimeError(f"FFmpeg falhou ao extrair áudio: {res.stderr}")
    return audio_path


def transcribe_groq(video_path: str) -> list[dict]:
    """Transcreve via Groq Whisper API (whisper-large-v3-turbo) com word timestamps explícitos."""
    import tempfile

    with tempfile.TemporaryDirectory() as tmpdir:
        audio_file = _extract_audio_for_transcription(video_path, Path(tmpdir))

        with open(audio_file, "rb") as f:
            audio_bytes = f.read()

        files = [
            ("file", ("audio.mp3", audio_bytes, "audio/mpeg")),
            ("model", (None, "whisper-large-v3-turbo")),
            ("response_format", (None, "verbose_json")),
            ("temperature", (None, "0.0")),
            ("timestamp_granularities[]", (None, "word")),
            ("timestamp_granularities[]", (None, "segment")),
        ]
        response = httpx.post(
            "https://api.groq.com/openai/v1/audio/transcriptions",
            headers={"Authorization": f"Bearer {settings.GROQ_API_KEY}"},
            files=files,
            timeout=120,
        )
        response.raise_for_status()
        res_data = response.json()

    segments = res_data.get("segments") or []
    words = res_data.get("words") or []

    # Se a API retornou words mas nenhum segment, agrupa words em segmentos
    if not segments and words:
        curr_words = []
        for w in words:
            if curr_words and (float(w.get("start", 0)) - float(curr_words[-1].get("end", 0)) > 0.6 or len(curr_words) >= 8):
                segments.append({
                    "start": float(curr_words[0].get("start", 0)),
                    "end": float(curr_words[-1].get("end", 0)),
                    "text": " ".join(cw.get("word", "") for cw in curr_words).strip(),
                    "words": curr_words,
                })
                curr_words = []
            curr_words.append(w)
        if curr_words:
            segments.append({
                "start": float(curr_words[0].get("start", 0)),
                "end": float(curr_words[-1].get("end", 0)),
                "text": " ".join(cw.get("word", "") for cw in curr_words).strip(),
                "words": curr_words,
            })

    # Se ainda estiver vazio mas houver texto global
    if not segments and res_data.get("text"):
        segments = [{
            "start": 0.0,
            "end": float(res_data.get("duration", 60.0) or 60.0),
            "text": res_data.get("text", "").strip(),
            "words": words,
        }]

    out = []
    assigned_word_indices = set()
    for s in segments:
        seg_item = {
            "start": float(s["start"]),
            "end": float(s["end"]),
            "text": s.get("text", "").strip(),
        }
        if "words" in s and s["words"]:
            seg_item["words"] = s["words"]
        elif words:
            # Associa pelo ponto médio da palavra garantindo que cada palavra pertença a apenas um segmento
            seg_words = []
            for idx, w in enumerate(words):
                if idx in assigned_word_indices:
                    continue
                w_mid = (float(w.get("start", 0)) + float(w.get("end", 0))) / 2.0
                if seg_item["start"] - 0.20 <= w_mid <= seg_item["end"] + 0.20:
                    seg_words.append(w)
                    assigned_word_indices.add(idx)
            if seg_words:
                seg_item["words"] = seg_words
        out.append(seg_item)

    return out


def _vtt_time_to_seconds(ts: str) -> float:
    """Converte formato VTT (00:01.230 ou 01:20:00.500) para segundos float."""
    ts = ts.strip().replace(",", ".")
    parts = ts.split(":")
    try:
        if len(parts) == 3:
            return int(parts[0]) * 3600 + int(parts[1]) * 60 + float(parts[2])
        elif len(parts) == 2:
            return int(parts[0]) * 60 + float(parts[1])
        elif len(parts) == 1:
            return float(parts[0])
    except Exception:
        pass
    return 0.0


def _parse_vtt_to_segments(vtt_text: str) -> list[dict]:
    """Converte legenda WebVTT do Cloudflare Whisper em lista estruturada de segmentos."""
    if not vtt_text:
        return []
    blocks = re.split(r"\n\s*\n", vtt_text.strip())
    segments = []
    time_pattern = re.compile(r"(\d+(?::\d+)?(?::\d+)?[\.,]\d+)\s*-->\s*(\d+(?::\d+)?(?::\d+)?[\.,]\d+)")

    for block in blocks:
        lines = [line.strip() for line in block.split("\n") if line.strip()]
        for idx, line in enumerate(lines):
            match = time_pattern.search(line)
            if match:
                start_sec = _vtt_time_to_seconds(match.group(1))
                end_sec = _vtt_time_to_seconds(match.group(2))
                text = " ".join(lines[idx + 1:])
                if text:
                    segments.append({
                        "start": round(start_sec, 2),
                        "end": round(end_sec, 2),
                        "text": text,
                    })
                break
    return segments


def transcribe_cloudflare(video_path: str) -> list[dict]:
    """Transcreve via Cloudflare Workers AI Whisper (@cf/openai/whisper-large-v3-turbo)."""
    if not settings.CLOUDFLARE_ACCOUNT_ID or not settings.CLOUDFLARE_API_TOKEN:
        raise ValueError("Cloudflare Workers AI não configurado.")

    import tempfile
    with tempfile.TemporaryDirectory() as tmpdir:
        audio_file = _extract_audio_for_transcription(video_path, Path(tmpdir))
        with open(audio_file, "rb") as f:
            audio_bytes = f.read()

    url = (
        f"https://api.cloudflare.com/client/v4/accounts/"
        f"{settings.CLOUDFLARE_ACCOUNT_ID}/ai/run/@cf/openai/whisper-large-v3-turbo"
    )
    headers = {
        "Authorization": f"Bearer {settings.CLOUDFLARE_API_TOKEN}",
        "Content-Type": "application/octet-stream",
    }
    response = httpx.post(url, headers=headers, content=audio_bytes, timeout=120)
    response.raise_for_status()
    res = response.json()
    result = res.get("result", {})

    vtt = result.get("vtt", "")
    segments = _parse_vtt_to_segments(vtt)
    if not segments and result.get("text"):
        segments = [{"start": 0.0, "end": 60.0, "text": result.get("text", "")}]
    return segments


def transcribe_local(video_path: str) -> list[dict]:
    """
    Fallback local:
    1. Tenta faster-whisper (CTranslate2 int8) com modelo configurado (large-v3-turbo),
       word timestamps e Silero VAD integrado para evitar alucinações.
    2. Fallback para faster-whisper base se faltar memória.
    3. Fallback para whisper PyTorch padrão.
    """
    model_name = getattr(settings, "WHISPER_MODEL", "large-v3-turbo") or "large-v3-turbo"
    for candidate in [model_name, "base"]:
        try:
            from faster_whisper import WhisperModel
            model = WhisperModel(candidate, device="cpu", compute_type="int8")
            segments_iter, _ = model.transcribe(
                video_path,
                beam_size=1,
                word_timestamps=True,
                vad_filter=True,
                vad_parameters=dict(min_silence_duration_ms=400),
            )
            segments = []
            for s in segments_iter:
                seg_dict = {
                    "start": float(s.start),
                    "end": float(s.end),
                    "text": s.text.strip(),
                }
                if getattr(s, "words", None):
                    seg_dict["words"] = [
                        {"word": w.word, "start": float(w.start), "end": float(w.end)}
                        for w in s.words
                    ]
                segments.append(seg_dict)
            del model
            if segments:
                return segments
        except Exception:
            continue

    # 3. Fallback para whisper PyTorch original
    try:
        import whisper
        import torch

        model = whisper.load_model("base")
        result = model.transcribe(video_path, verbose=False)
        segments = result.get("segments", [])

        # Libera RAM imediatamente
        del model
        if torch.cuda.is_available():
            torch.cuda.empty_cache()

        return [{"start": float(s["start"]), "end": float(s["end"]), "text": s["text"]} for s in segments]
    except Exception:
        return []


def transcribe_deepgram(video_path: str) -> list[dict]:
    """Transcreve via Deepgram Nova-2 API com word timestamps (suporta áudios longos sem limite de 25MB)."""
    deepgram_key = getattr(settings, "DEEPGRAM_API_KEY", "")
    if not deepgram_key:
        raise ValueError("DEEPGRAM_API_KEY não configurada.")

    import tempfile
    with tempfile.TemporaryDirectory() as tmpdir:
        audio_file = _extract_audio_for_transcription(video_path, Path(tmpdir))
        with open(audio_file, "rb") as f:
            audio_bytes = f.read()

    url = "https://api.deepgram.com/v1/listen?model=nova-2&language=pt-BR&smart_format=true&punctuate=true&utterances=true"
    headers = {
        "Authorization": f"Token {deepgram_key}",
        "Content-Type": "audio/mp3",
    }
    r = httpx.post(url, headers=headers, content=audio_bytes, timeout=180)
    r.raise_for_status()
    data = r.json()

    utterances = data.get("results", {}).get("utterances", [])
    segments = []
    if utterances:
        for u in utterances:
            words = [
                {"word": w.get("word", ""), "start": float(w.get("start", 0)), "end": float(w.get("end", 0))}
                for w in u.get("words", [])
            ]
            segments.append({
                "start": float(u.get("start", 0)),
                "end": float(u.get("end", 0)),
                "text": u.get("transcript", "").strip(),
                "words": words,
            })
    else:
        alt = data.get("results", {}).get("channels", [{}])[0].get("alternatives", [{}])[0]
        words = alt.get("words", [])
        curr_words = []
        for w in words:
            curr_words.append({"word": w.get("word", ""), "start": float(w.get("start", 0)), "end": float(w.get("end", 0))})
            if len(curr_words) >= 8 or (curr_words and (float(w.get("start", 0)) - float(curr_words[-1].get("end", 0)) > 0.6)):
                segments.append({
                    "start": float(curr_words[0]["start"]),
                    "end": float(curr_words[-1]["end"]),
                    "text": " ".join(cw["word"] for cw in curr_words).strip(),
                    "words": list(curr_words),
                })
                curr_words = []
        if curr_words:
            segments.append({
                "start": float(curr_words[0]["start"]),
                "end": float(curr_words[-1]["end"]),
                "text": " ".join(cw["word"] for cw in curr_words).strip(),
                "words": curr_words,
            })
    return segments


def transcribe_assemblyai(video_path: str) -> list[dict]:
    """Transcreve via AssemblyAI API com polling e word timestamps."""
    assemblyai_key = getattr(settings, "ASSEMBLYAI_API_KEY", "")
    if not assemblyai_key:
        raise ValueError("ASSEMBLYAI_API_KEY não configurada.")

    import tempfile
    import time
    with tempfile.TemporaryDirectory() as tmpdir:
        audio_file = _extract_audio_for_transcription(video_path, Path(tmpdir))
        with open(audio_file, "rb") as f:
            audio_bytes = f.read()

    headers = {"Authorization": assemblyai_key}

    upload_res = httpx.post("https://api.assemblyai.com/v2/upload", headers=headers, content=audio_bytes, timeout=120)
    upload_res.raise_for_status()
    audio_url = upload_res.json()["upload_url"]

    transcript_req = httpx.post(
        "https://api.assemblyai.com/v2/transcript",
        headers=headers,
        json={"audio_url": audio_url, "language_code": "pt"},
        timeout=30,
    )
    transcript_req.raise_for_status()
    transcript_id = transcript_req.json()["id"]

    poll_url = f"https://api.assemblyai.com/v2/transcript/{transcript_id}"
    for _ in range(60):
        time.sleep(3)
        poll_res = httpx.get(poll_url, headers=headers, timeout=30)
        poll_res.raise_for_status()
        status_data = poll_res.json()
        if status_data["status"] == "completed":
            words = status_data.get("words", [])
            segments = []
            curr_words = []
            for w in words:
                start_sec = float(w.get("start", 0)) / 1000.0
                end_sec = float(w.get("end", 0)) / 1000.0
                curr_words.append({"word": w.get("text", ""), "start": start_sec, "end": end_sec})
                if len(curr_words) >= 8 or (curr_words and (start_sec - float(curr_words[-1]["end"]) > 0.6)):
                    segments.append({
                        "start": float(curr_words[0]["start"]),
                        "end": float(curr_words[-1]["end"]),
                        "text": " ".join(cw["word"] for cw in curr_words).strip(),
                        "words": list(curr_words),
                    })
                    curr_words = []
            if curr_words:
                segments.append({
                    "start": float(curr_words[0]["start"]),
                    "end": float(curr_words[-1]["end"]),
                    "text": " ".join(cw["word"] for cw in curr_words).strip(),
                    "words": curr_words,
                })
            return segments
        elif status_data["status"] == "error":
            raise RuntimeError(f"AssemblyAI erro: {status_data.get('error')}")

    raise TimeoutError("AssemblyAI tempo limite de polling excedido.")


def transcribe_video(video_path: str) -> list[dict]:
    """
    Ponto de entrada de transcrição em cascata:
    1. Groq Whisper (rápido, tier grátis)
    2. Deepgram Nova-2 (ultra rápido, sem limite de 25MB, português impecável)
    3. AssemblyAI (alta precisão e timestamps de palavras)
    4. Cloudflare Workers AI Whisper (10k neurônios/dia grátis)
    5. Whisper local (fallback offline)
    """
    import structlog
    log = structlog.get_logger()

    if getattr(settings, "GROQ_API_KEY", ""):
        try:
            return transcribe_groq(video_path)
        except Exception as e:
            log.warning("pipeline.transcribe_groq.failed", error=str(e)[:150])

    if getattr(settings, "DEEPGRAM_API_KEY", ""):
        try:
            log.info("pipeline.transcribe_deepgram.start")
            return transcribe_deepgram(video_path)
        except Exception as e:
            log.warning("pipeline.transcribe_deepgram.failed", error=str(e)[:150])

    if getattr(settings, "ASSEMBLYAI_API_KEY", ""):
        try:
            log.info("pipeline.transcribe_assemblyai.start")
            return transcribe_assemblyai(video_path)
        except Exception as e:
            log.warning("pipeline.transcribe_assemblyai.failed", error=str(e)[:150])

    if getattr(settings, "CLOUDFLARE_ACCOUNT_ID", "") and getattr(settings, "CLOUDFLARE_API_TOKEN", ""):
        try:
            log.info("pipeline.transcribe_cloudflare.start")
            return transcribe_cloudflare(video_path)
        except Exception as e:
            log.warning("pipeline.transcribe_cloudflare.failed", error=str(e)[:150])

    return transcribe_local(video_path)


def _call_gemini_json(system_prompt: str, user_prompt: str, temperature: float = 0.2) -> str:
    """Chama a API do Google Gemini (Google AI Studio) com modo JSON estruturado."""
    if not settings.GEMINI_API_KEY:
        raise ValueError("GEMINI_API_KEY não configurada.")

    model = getattr(settings, "GEMINI_MODEL", "gemini-3.8-flash")
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={settings.GEMINI_API_KEY}"

    payload = {
        "contents": [
            {
                "parts": [
                    {"text": f"{system_prompt}\n\n{user_prompt}"}
                ]
            }
        ],
        "generationConfig": {
            "temperature": temperature,
            "responseMimeType": "application/json",
        },
    }

    resp = httpx.post(url, json=payload, timeout=35)
    resp.raise_for_status()
    data = resp.json()
    candidates = data.get("candidates", [])
    if not candidates:
        raise ValueError(f"Resposta vazia da API do Gemini: {data}")
    return candidates[0]["content"]["parts"][0]["text"]


def _call_groq_json(system_prompt: str, user_prompt: str, temperature: float = 0.2) -> str:
    if not settings.GROQ_API_KEY:
        raise ValueError("GROQ_API_KEY não configurada.")
    model_name = getattr(settings, "GROQ_MODEL", "openai/gpt-oss-120b")
    fallback_model = getattr(settings, "GROQ_FALLBACK_MODEL", "openai/gpt-oss-20b")

    # Groq API exige explicitamente a palavra 'json' em 'messages' ao usar response_format json_object
    sys_content = system_prompt
    if "json" not in sys_content.lower() and "json" not in user_prompt.lower():
        sys_content = f"{sys_content}\nOutput format: valid json object."
    elif "json" not in sys_content.lower():
        sys_content = f"{sys_content}\nFormat: json."

    try:
        r = httpx.post(
            "https://api.groq.com/openai/v1/chat/completions",
            headers={"Authorization": f"Bearer {settings.GROQ_API_KEY}"},
            json={
                "model": model_name,
                "messages": [
                    {"role": "system", "content": sys_content},
                    {"role": "user", "content": user_prompt},
                ],
                "temperature": temperature,
                "response_format": {"type": "json_object"},
            },
            timeout=30,
        )
        r.raise_for_status()
        return r.json()["choices"][0]["message"]["content"]
    except Exception:
        r = httpx.post(
            "https://api.groq.com/openai/v1/chat/completions",
            headers={"Authorization": f"Bearer {settings.GROQ_API_KEY}"},
            json={
                "model": fallback_model,
                "messages": [
                    {"role": "system", "content": sys_content},
                    {"role": "user", "content": user_prompt},
                ],
                "temperature": temperature,
                "response_format": {"type": "json_object"},
            },
            timeout=30,
        )
        r.raise_for_status()
        return r.json()["choices"][0]["message"]["content"]


def _call_cerebras_json(system_prompt: str, user_prompt: str, temperature: float = 0.2) -> str:
    cerebras_key = getattr(settings, "CEREBRAS_API_KEY", "")
    if not cerebras_key:
        raise ValueError("CEREBRAS_API_KEY não configurada.")
    model = getattr(settings, "CEREBRAS_MODEL", "llama3.1-8b") or "llama3.1-8b"
    r = httpx.post(
        "https://api.cerebras.ai/v1/chat/completions",
        headers={"Authorization": f"Bearer {cerebras_key}"},
        json={
            "model": model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "temperature": temperature,
            "response_format": {"type": "json_object"},
        },
        timeout=30,
    )
    r.raise_for_status()
    return r.json()["choices"][0]["message"]["content"]


def _call_openrouter_json(system_prompt: str, user_prompt: str, temperature: float = 0.2) -> str:
    openrouter_key = getattr(settings, "OPENROUTER_API_KEY", "")
    if not openrouter_key:
        raise ValueError("OPENROUTER_API_KEY não configurada.")
    model = getattr(settings, "OPENROUTER_MODEL", "meta-llama/llama-3.3-70b-instruct:free") or "meta-llama/llama-3.3-70b-instruct:free"
    r = httpx.post(
        "https://openrouter.ai/api/v1/chat/completions",
        headers={
            "Authorization": f"Bearer {openrouter_key}",
            "HTTP-Referer": "https://videoflow.local",
            "X-Title": "VideoFlow",
        },
        json={
            "model": model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "temperature": temperature,
            "response_format": {"type": "json_object"},
        },
        timeout=30,
    )
    r.raise_for_status()
    return r.json()["choices"][0]["message"]["content"]


def _call_openai_json(system_prompt: str, user_prompt: str, temperature: float = 0.2) -> str:
    if not settings.OPENAI_API_KEY:
        raise ValueError("OPENAI_API_KEY não configurada.")
    r = httpx.post(
        "https://api.openai.com/v1/chat/completions",
        headers={"Authorization": f"Bearer {settings.OPENAI_API_KEY}"},
        json={
            "model": "gpt-4o-mini",
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "temperature": temperature,
            "response_format": {"type": "json_object"},
        },
        timeout=30,
    )
    r.raise_for_status()
    return r.json()["choices"][0]["message"]["content"]


def _call_ollama_json(system_prompt: str, user_prompt: str) -> str:
    if not settings.OLLAMA_BASE_URL:
        raise ValueError("OLLAMA_BASE_URL não configurada.")
    r = httpx.post(
        f"{settings.OLLAMA_BASE_URL}/api/generate",
        json={"model": settings.OLLAMA_MODEL, "prompt": f"{system_prompt}\n{user_prompt}", "stream": False},
        timeout=120,
    )
    r.raise_for_status()
    return r.json()["response"]


def _call_llm_json(system_prompt: str, user_prompt: str, temperature: float = 0.2) -> str:
    """
    Executa cascata completa de provedores LLM:
    1. Google Gemini
    2. Groq
    3. Cerebras AI
    4. OpenRouter (:free)
    5. OpenAI
    6. Ollama
    """
    import structlog
    log = structlog.get_logger()

    providers = [
        ("gemini", lambda: _call_gemini_json(system_prompt, user_prompt, temperature)),
        ("groq", lambda: _call_groq_json(system_prompt, user_prompt, temperature)),
        ("cerebras", lambda: _call_cerebras_json(system_prompt, user_prompt, temperature)),
        ("openrouter", lambda: _call_openrouter_json(system_prompt, user_prompt, temperature)),
        ("openai", lambda: _call_openai_json(system_prompt, user_prompt, temperature)),
        ("ollama", lambda: _call_ollama_json(system_prompt, user_prompt)),
    ]

    for name, caller in providers:
        try:
            res = caller()
            if res and res.strip():
                return res
        except Exception as e:
            if "não configurad" not in str(e).lower():
                log.warning("llm_cascade.failed", provider=name, error=str(e)[:150])

    raise RuntimeError("Nenhum provedor de LLM configurado ou disponível (GEMINI, GROQ, CEREBRAS, OPENROUTER, OPENAI ou OLLAMA).")


def _format_excluded_prompt(excluded_intervals: list[tuple[float, float]] | None) -> str:
    if not excluded_intervals:
        return ""
    ranges = ", ".join(f"{s:.0f}s-{e:.0f}s" for s, e in excluded_intervals[:20])
    return (
        f"\nTRECHOS JÁ CORTADOS ANTERIORMENTE (PROIBIDO REPETIR — escolha momentos 100% inéditos fora destas faixas): "
        f"{ranges}.\n"
    )


def _filter_excluded_clips(
    clips: list[dict] | None,
    excluded_intervals: list[tuple[float, float]] | None,
    max_overlap_ratio: float = 0.35,
) -> list[dict]:
    if not clips:
        return []
    if not excluded_intervals:
        return clips
    fresh = []
    for c in clips:
        cs = float(c.get("start", 0.0))
        ce = float(c.get("end", 0.0))
        dur = max(1.0, ce - cs)
        overlapped = False
        for es, ee in excluded_intervals:
            ov = min(ce, ee) - max(cs, es)
            if ov > 0 and (ov / dur) > max_overlap_ratio:
                overlapped = True
                break
        if not overlapped:
            fresh.append(c)
    return fresh


def is_text_primarily_non_pt(text: str) -> bool:
    """Detecta se a transcrição está predominantemente em idioma estrangeiro (ex: espanhol ou inglês)."""
    if not text or len(text.strip()) < 20:
        return False
    low = text.lower()
    # Marcadores fortes de PT-BR (se presentes em quantidade razoável, já é português)
    pt_markers = len(re.findall(r"\b(?:não|você|vocês|são|então|também|muito|isso|pra|está|estão|porque|aqui|agora|gente)\b|[ãõç]", low))
    # Marcadores fortes de Espanhol e Inglês
    es_markers = len(re.findall(r"\b(?:el|la|los|las|pero|muy|también|nosotros|ustedes|tiene|tienen|está|están|esto|aquí|ahora|y|en|un|una|por qué|qué)\b|[¿¡ñ]", low))
    en_markers = len(re.findall(r"\b(?:the|is|are|was|were|and|of|to|in|that|with|for|you|this|have|from|they|what|just)\b", low))
    foreign_score = es_markers + en_markers
    if pt_markers >= 4 and pt_markers >= foreign_score * 0.5:
        return False
    return foreign_score >= 4 and foreign_score > pt_markers * 1.8


def translate_segments_to_pt(segments: list[dict]) -> list[dict]:
    """Traduz segmentos de transcrição em idioma estrangeiro (espanhol/inglês) para PT-BR mantendo timestamps."""
    if not segments:
        return segments
    sample = " ".join(s.get("text", "") for s in segments[:30])
    if not is_text_primarily_non_pt(sample):
        return segments

    if not (settings.GEMINI_API_KEY or settings.GROQ_API_KEY or settings.OPENAI_API_KEY):
        return segments

    translated = []
    batch_size = 25
    for i in range(0, len(segments), batch_size):
        chunk = segments[i: i + batch_size]
        payload = [{"i": idx, "text": s.get("text", "")} for idx, s in enumerate(chunk)]
        system_prompt = (
            "Você é um tradutor especialista em legendas para vídeos curtos no Brasil (PT-BR).\n"
            "Traduza cada frase do JSON para Português do Brasil natural, direto e fiel ao sentido original.\n"
            f"{PT_BR_LANGUAGE_RULES}\n"
            "Retorne APENAS um JSON válido no formato {\"translations\": [{\"i\": 0, \"text\": \"...\"}, ...]} mantendo todos os índices."
        )
        user_prompt = json.dumps(payload, ensure_ascii=False)
        mapped = {}
        try:
            raw = _call_llm_json(system_prompt, user_prompt, temperature=0.2)
            s_pos = raw.find("{")
            e_pos = raw.rfind("}") + 1
            if s_pos != -1 and e_pos > s_pos:
                data = json.loads(raw[s_pos:e_pos])
                for item in data.get("translations", []):
                    if isinstance(item, dict) and "i" in item and "text" in item:
                        mapped[int(item["i"])] = sanitize_ptbr_text(str(item["text"])).strip()
        except Exception as e:
            structlog.get_logger().warning("ai_analyzer.translate_segments.failed", batch=i, error=str(e)[:120])

        for idx, s in enumerate(chunk):
            new_seg = {
                "start": float(s["start"]),
                "end": float(s["end"]),
                "text": mapped.get(idx, s.get("text", "")),
            }
            # Remove 'words' do idioma original apenas quando traduzido, para que subtitle_generator distribua as palavras em PT-BR
            if idx not in mapped and "words" in s:
                new_seg["words"] = s["words"]
            translated.append(new_seg)

    return translated


def _compute_duration_bounds(max_duration: int | float | None) -> tuple[int, int, int]:
    """Retorna (ideal_dur, min_dur, max_dur) respeitando modo adaptativo e teto Shorts (180s)."""
    ideal = int(max_duration or 75)
    if getattr(settings, "CLIP_ADAPTIVE_ENABLED", True):
        hard_min = int(getattr(settings, "CLIP_HARD_MIN_SEC", 20.0))
        hard_max = int(getattr(settings, "CLIP_HARD_MAX_SEC", 180.0))
        min_ratio = float(getattr(settings, "CLIP_MIN_RATIO", 0.5))
        max_ratio = float(getattr(settings, "CLIP_MAX_RATIO", 1.35))
        min_dur = max(hard_min, int(round(ideal * min_ratio)))
        max_dur = min(hard_max, max(ideal, int(round(ideal * max_ratio))))
        return ideal, min_dur, max_dur

    if ideal >= 65:
        return ideal, 68, min(88, max(75, ideal))
    min_dur = 30 if ideal <= 60 else max(30, int(ideal * 0.5))
    return ideal, min_dur, ideal


def rank_segments_gemini_multimodal(
    video_path: str,
    max_duration: int = 60,
    max_clips: int = 3,
    niche_preset: str = "general",
    excluded_intervals: list[tuple[float, float]] | None = None,
) -> list[dict] | None:
    """
    Ranking multimodal: analisa entonação, energia e clímax ouvindo o áudio diretamente
    através do Google Gemini com base64 inlineData (para áudios de até 20MB).
    """
    if not settings.GEMINI_API_KEY:
        return None

    import base64
    import tempfile
    import structlog
    log = structlog.get_logger()

    try:
        with tempfile.TemporaryDirectory() as tmpdir:
            audio_file = _extract_audio_for_transcription(video_path, Path(tmpdir))
            if not audio_file.exists() or audio_file.stat().st_size > 20 * 1024 * 1024:
                return None
            with open(audio_file, "rb") as f:
                audio_b64 = base64.b64encode(f.read()).decode("utf-8")

        ideal_dur, min_dur, target_dur = _compute_duration_bounds(max_duration)

        if max_clips == 0:
            qty_instruction = (
                "Encontre TODOS os momentos contínuos de CLÍMAX e alto potencial viral contidos no vídeo "
                f"(duração alvo em torno de {ideal_dur}s, podendo variar livremente entre {min_dur}s e {target_dur}s, nunca passando de 180s, geralmente de 2 a 8 momentos de destaque). "
                "Retorne todos os que tiverem conteúdo relevante com score de 7 a 10."
            )
        else:
            n_target = max(max_clips, 2)
            qty_instruction = (
                f"Encontre os {n_target} melhores momentos contínuos de CLÍMAX "
                f"(duração alvo em torno de {ideal_dur}s, aceitável entre {min_dur}s e {target_dur}s, nunca passando de 180s)."
            )

        niche_info = _get_niche_instructions(niche_preset)

        excl_note = _format_excluded_prompt(excluded_intervals)
        prompt_text = (
            f"Você é um Diretor Especialista em Vídeos Curtos Virais (TikTok, Reels, Shorts).\n"
            f"Ouça o áudio completo anexado prestando atenção em tom de voz, risadas, entusiasmo, quebra de expectativa e momentos de ouro.\n\n"
            f"{niche_info['ranking_directive']}\n"
            f"{excl_note}\n"
            f"REGRAS:\n"
            f"1. {qty_instruction}\n"
            f"2. COERÊNCIA DE PENSAMENTO E TEMA (REGRA DE OURO): Comece exatamente no início da ideia/pergunta/história e termine SOMENTE quando o pensamento ou assunto for concluído. "
            f"Prefira terminar mais cedo (até {min_dur}s) se o tema acabou para não entrar em assunto irrelevante; estenda até {target_dur}s (máx. 180s) se o raciocínio final ainda não fechou.\n"
            f"3. NUNCA selecione trechos de patrocínio, anúncios comerciais, saudações iniciais, despedidas ou momentos com músicas comerciais em primeiro plano (alto risco de Content ID).\n"
            f"4. Responda EXCLUSIVAMENTE em formato JSON: {{\"best\": [{{\"start\": 120.0, \"end\": {120.0 + float(ideal_dur)}, \"score\": 10}}]}}"
        )

        model = getattr(settings, "GEMINI_MODEL", "gemini-3.8-flash")
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={settings.GEMINI_API_KEY}"
        payload = {
            "contents": [
                {
                    "parts": [
                        {
                            "inlineData": {
                                "mimeType": "audio/mp3",
                                "data": audio_b64,
                            }
                        },
                        {"text": prompt_text}
                    ]
                }
            ],
            "generationConfig": {
                "temperature": 0.2,
                "responseMimeType": "application/json",
            },
        }
        resp = httpx.post(url, json=payload, timeout=60)
        resp.raise_for_status()
        raw = resp.json()["candidates"][0]["content"]["parts"][0]["text"]
        start_pos = raw.find("{")
        end_pos = raw.rfind("}") + 1
        if start_pos != -1 and end_pos > start_pos:
            data = json.loads(raw[start_pos:end_pos])
            best = data.get("best", [])
            if best:
                parsed = [
                    {
                        "start": round(float(c.get("start", 0)), 1),
                        "end": round(float(c.get("end", target_dur)), 1),
                        "score": round(float(c.get("score", 10)), 1),
                    }
                    for c in best
                ]
                filtered = _filter_excluded_clips(parsed, excluded_intervals)
                if filtered:
                    log.info("pipeline.gemini_multimodal.success", clips_found=len(filtered))
                    return filtered
                log.warning("pipeline.gemini_multimodal.all_excluded", raw_count=len(parsed))
    except Exception as e:
        log.warning("pipeline.gemini_multimodal.fallback", error=str(e)[:150])

    return None


# ── 2. Ranking de segmentos com LLM ──────────────────────────

SPONSOR_KEYWORDS = {
    "cupom", "desconto", "patrocinador", "patrocina", "apoiador", "parceiro de hoje",
    "baixe o app", "baixe o aplicativo", "link na descrição", "use o código", "use o cupom",
    "gringo", "blaze", "betano", "1xbet", "nordvpn", "manual", "insiders", "promocode",
    "cadastre-se", "primeiro depósito", "cashback", "aposte", "link fixado", "merchandising",
    "meu patrocinador", "nosso patrocinador", "apoio desse vídeo", "apoio deste vídeo",
}

TRAFFIC_RISK_KEYWORDS = {
    "km/h", "quilômetros por hora", "acelerando", "aceleração máxima", "cortando giro",
    "costurando", "racha", "rachando", "alta velocidade", "correndo muito", "velocímetro",
    "ultrapassagem forçada", "contramão", "quase bati", "quase bateu", "quase capotou",
    "capotou", "bateu de frente", "empinando moto", "dando grau", "sem freio",
    "sem cinto de segurança", "sem cinto", "furou o sinal", "farol vermelho", "furou o semáforo",
    "radar móvel", "fugindo da polícia", "fuga da polícia", "perseguição policial",
}


def _has_heavy_sponsor(text: str) -> bool:
    t = text.lower()
    matches = sum(1 for kw in SPONSOR_KEYWORDS if kw in t)
    return matches >= 1


def has_traffic_risk(text: str) -> bool:
    """Detecta termos de risco viário e infração que acionam diretrizes da comunidade no TikTok/Reels."""
    t = text.lower()
    return any(kw in t for kw in TRAFFIC_RISK_KEYWORDS)


def _split_segments_into_windows(
    segments: list[dict],
    window_duration: float = 600.0,
    overlap: float = 60.0,
) -> list[list[dict]]:
    """
    Divide a transcrição em janelas deslizantes temporais (ex: 10 min com 1 min de sobreposição).
    Garante que vídeos longos (30min-2h) sejam analisados por completo sem estourar limites de payload (HTTP 413)
    das APIs de LLM como Groq e Cerebras.
    """
    if not segments:
        return []

    total_dur = float(segments[-1]["end"]) - float(segments[0]["start"])
    # Se o vídeo for menor ou igual à janela + margem, retorna em bloco único
    if total_dur <= (window_duration + 45.0):
        return [segments]

    chunks = []
    current_start = float(segments[0]["start"])
    max_end = float(segments[-1]["end"])

    while current_start < max_end:
        current_end = current_start + window_duration
        chunk = [s for s in segments if float(s["end"]) > current_start and float(s["start"]) < current_end]
        if chunk:
            chunks.append(chunk)
        step = window_duration - overlap
        if step <= 0:
            step = window_duration
        current_start += step
        if current_start >= max_end - overlap:
            break

    return chunks if chunks else [segments]


def _deduplicate_clips(clips: list[dict], min_distance: float = 25.0) -> list[dict]:
    """
    Remove clipes duplicados ou excessivamente sobrepostos vindos de janelas adjacentes,
    preservando o clipe de maior score.
    """
    sorted_clips = sorted(clips, key=lambda x: x.get("score", 0), reverse=True)
    kept = []
    for c in sorted_clips:
        overlap = False
        c_s, c_e = float(c["start"]), float(c["end"])
        for k in kept:
            k_s, k_e = float(k["start"]), float(k["end"])
            ov_s = max(c_s, k_s)
            ov_e = min(c_e, k_e)
            if ov_e > ov_s and (ov_e - ov_s) >= min_distance:
                overlap = True
                break
        if not overlap:
            kept.append(c)
    return kept


def _rank_window(
    chunk_segs: list[dict],
    target_dur: int,
    min_dur: int,
    qty_instruction: str,
    niche_info: dict,
    total_video_dur: float,
    excluded_intervals: list[tuple[float, float]] | None = None,
) -> list[dict]:
    """Envia um bloco de transcrição para LLM e extrai os melhores cortes."""
    text = "\n".join(
        f"[{s['start']:.1f}s-{s['end']:.1f}s]: {s['text']}" for s in chunk_segs
    )
    # Limita tamanho de texto seguro para o payload HTTP da LLM (~25k caracteres)
    safe_text = text[:25000]

    system_prompt = (
        "Você é um Diretor e Editor Especialista em Cortes Virais de Alta Retenção para TikTok, Reels e Shorts.\n"
        "Sua missão é encontrar o momento MAIS VALIOSO, IMPACTANTE E RELEVANTE do vídeo sobre o conteúdo real discutido.\n\n"
        f"{niche_info['ranking_directive']}\n\n"
        "REGRAS ESTRITAS DE EXCLUSÃO (PROIBIDO SELECIONAR):\n"
        "1. PROIBIDO JABÁ / PATROCÍNIO / PROPAGANDA: NUNCA selecione trechos onde o criador fala de patrocinadores, "
        "marcas, aplicativos (ex: Gringo, apostas, bancos, cursos), cupons de desconto, 'link na descrição', 'compre agora' "
        "ou comerciais pagos. Isso NÃO É MELHOR MOMENTO e arruína a audiência.\n"
        "2. PROIBIDO INTRODUÇÕES E VINHETAS: NUNCA selecione saudações iniciais ('fala galera', 'seja bem-vindo'), "
        "apresentações formais de convidados ou pedidos de like/inscrição ('deixe seu like', 'se inscreva no canal').\n"
        "3. PROIBIDO ENCERRAMENTOS: NUNCA selecione despedidas, agradecimentos finais ou créditos.\n"
        "4. PROIBIDO MÚSICAS PROTEGIDAS / TRECHOS MUSICAIS: NUNCA selecione trechos onde toca música comercial de fundo ou cantoria protegida por direitos autorais (alto risco de Content ID).\n"
        "5. PROIBIDO DIREÇÃO INSEGURA E ATOS PERIGOSOS NO TRÂNSITO: NUNCA selecione trechos com pessoas dirigindo em alta velocidade, "
        "filmando velocímetro, segurando celular ao volante, ultrapassagens arriscadas, pilotando moto empinando ou desrespeitando leis de trânsito "
        "(risco severo de exclusão por 'Diretrizes da Comunidade' no TikTok/Reels). Priorize SEMPRE conversas com o veículo parado, diagnósticos mecânicos, "
        "resgates e orientações educativas de segurança viária.\n\n"
        "CRITÉRIOS OBRIGATÓRIOS DO MELHOR MOMENTO:\n"
        "- Deve ser o CLÍMAX do vídeo: uma revelação surpreendente, história inacreditável, insight poderoso, debate acalorado, "
        "momento muito engraçado ou ensinamento marcante sobre o TEMA PRINCIPAL do vídeo.\n"
        f"- Duração flexível: mire próximo ao alvo, aceitando entre {min_dur}s e {target_dur}s (limite absoluto 180s).\n"
        "- COERÊNCIA DE PENSAMENTO E TEMA (REGRA DE OURO): Comece exatamente no início da ideia/pergunta/história e termine SOMENTE quando o pensamento ou tema concluir. "
        "NUNCA corte no meio de um raciocínio final e NUNCA estique além do tema só para preencher tempo — se o assunto acabou antes, termine mais cedo; se o raciocínio final ainda está fechando, estenda até concluir (máx. 180s).\n\n"
        "Responda EXCLUSIVAMENTE em formato JSON."
    )
    excl_note = _format_excluded_prompt(excluded_intervals)
    user_prompt = (
        f"Analise a transcrição abaixo e encontre os melhores trechos contínuos de conteúdo real ({qty_instruction}).\n"
        f"DURAÇÃO FLEXÍVEL: entre {min_dur}s e {target_dur}s (priorize fechar o pensamento completo; nunca ultrapassar 180s).\n"
        "Lembre-se: IGNORE completamente qualquer publicidade, anúncio ou patrocínio comercial!\n"
        f"{excl_note}"
        f"Responda no formato exato: {{\"best\": [{{\"start\": 120.0, \"end\": {120.0 + float(target_dur)}, \"score\": 10}}]}}\n\n"
        f"Transcrição:\n{safe_text}"
    )

    raw = _call_llm_json(system_prompt, user_prompt, temperature=0.2)

    start_pos = raw.find("{")
    end_pos = raw.rfind("}") + 1
    if start_pos == -1 or end_pos <= start_pos:
        raise ValueError(f"Resposta da IA nao contem JSON valido: {raw}")

    data = json.loads(raw[start_pos:end_pos])
    raw_clips = data.get("best", [])
    processed = []

    for item in raw_clips:
        s = float(item.get("start", 0.0))
        e = float(item.get("end", s + float(target_dur)))

        # Respeita bordas da IA no modo adaptativo; só aplica piso/teto de segurança
        actual_dur = e - s
        if getattr(settings, "CLIP_ADAPTIVE_ENABLED", True):
            hard_min = float(getattr(settings, "CLIP_HARD_MIN_SEC", 20.0))
            hard_max = float(getattr(settings, "CLIP_HARD_MAX_SEC", 180.0))
            if actual_dur < hard_min:
                e = s + hard_min
            elif actual_dur > hard_max:
                e = s + hard_max
        else:
            if target_dur >= 65:
                if actual_dur < 68.0:
                    mid = (s + e) / 2.0
                    s = max(0.0, mid - 36.0)
                    e = s + 72.0
                elif actual_dur > 88.0:
                    e = s + 88.0
            elif actual_dur < (target_dur * 0.75):
                mid = (s + e) / 2.0
                s = max(0.0, mid - (target_dur / 2.0))
                e = s + target_dur

        if total_video_dur > 0 and e > total_video_dur:
            e = total_video_dur
            if (e - s) < float(getattr(settings, "CLIP_HARD_MIN_SEC", 20.0)):
                s = max(0.0, e - float(min_dur))

        # Penalização de patrocínio
        clip_segs = [seg for seg in chunk_segs if seg["end"] > s and seg["start"] < e]
        clip_speech = " ".join(seg.get("text", "") for seg in clip_segs)
        score = float(item.get("score", 8))
        if _has_heavy_sponsor(clip_speech):
            score -= 10.0

        # Detecção de risco de música comercial / Content ID
        try:
            from services.audio_manager import detect_music_risk
            if detect_music_risk(clip_segs):
                score -= 8.0
        except Exception:
            pass

        # Detecção de risco de segurança viária / infrações de trânsito (Diretrizes TikTok)
        if has_traffic_risk(clip_speech):
            score -= 12.0
            try:
                import structlog
                structlog.get_logger().info("ai_analyzer.traffic_risk_penalized", speech_snippet=clip_speech[:60])
            except Exception:
                pass

        processed.append({
            "start": round(s, 1),
            "end": round(e, 1),
            "score": round(score, 1),
        })

    return processed


def rank_segments_ai(
    segments: list[dict],
    max_duration: int = 60,
    max_clips: int = 3,
    niche_preset: str = "general",
    excluded_intervals: list[tuple[float, float]] | None = None,
) -> list[dict]:
    """
    Envia transcrição para LLM (Gemini, Groq, Cerebras, OpenRouter, OpenAI ou Ollama) e retorna segmentos rankeados.
    Usa Janela Deslizante (Sliding Window / Chunking) para vídeos médios e longos, evitando erro 413 (Payload Too Large).
    """
    if not segments:
        return []

    import structlog
    log = structlog.get_logger()

    _, min_dur, target_dur = _compute_duration_bounds(max_duration)
    total_video_dur = float(segments[-1]["end"]) if segments else 0.0
    niche_info = _get_niche_instructions(niche_preset)

    # Divide em blocos temporais de 10 min (600s) com 1 min (60s) de sobreposição
    windows = _split_segments_into_windows(segments, window_duration=600.0, overlap=60.0)
    log.info("ai_ranking.chunking_plan", total_windows=len(windows), total_duration=round(total_video_dur, 1))

    num_wins = len(windows)
    if max_clips > 0:
        # Distribui proporcionalmente entre as janelas com margem de 30% para sobreposições/anúncios
        needed_total = int(max_clips * 1.3) + 1
        per_window = max(2, (needed_total + num_wins - 1) // num_wins)
        qty_per_window = f"Encontre os {per_window} melhores momentos contínuos de maior CLÍMAX e retenção"
    else:
        per_window = 5
        qty_per_window = f"Encontre os {per_window} momentos de maior CLÍMAX contínuos com potencial viral"

    all_candidates = []
    successful_windows = 0

    for idx, win in enumerate(windows, 1):
        try:
            clips = _rank_window(
                chunk_segs=win,
                target_dur=target_dur,
                min_dur=min_dur,
                qty_instruction=qty_per_window,
                niche_info=niche_info,
                total_video_dur=total_video_dur,
                excluded_intervals=excluded_intervals,
            )
            if clips:
                all_candidates.extend(clips)
                successful_windows += 1
        except Exception as e:
            log.warning("ai_ranking.window_failed", window=f"{idx}/{len(windows)}", error=str(e)[:150])

    if not all_candidates:
        if successful_windows == 0 and len(windows) > 0:
            raise RuntimeError("Todas as janelas de IA falharam no ranqueamento.")
        return []

    # Desduplica momentos sobrepostos entre blocos adjacentes mantendo o melhor score
    unique_candidates = _deduplicate_clips(all_candidates, min_distance=25.0)

    # Ordena por score decrescente e remove intervalos já cortados anteriormente
    sorted_clips = sorted(unique_candidates, key=lambda x: x["score"], reverse=True)
    fresh_clips = _filter_excluded_clips(sorted_clips, excluded_intervals)
    if fresh_clips:
        sorted_clips = fresh_clips

    if max_clips == 0:
        return [c for c in sorted_clips if c["score"] >= 7.0]
    return sorted_clips[:max_clips]


def rank_segments_ollama(segments: list[dict], max_duration: int = 60) -> list[dict]:
    """Compatibilidade reversa: repassa para rank_segments_ai."""
    return rank_segments_ai(segments, max_duration=max_duration)


# ── 3. Fallback: energia de áudio com librosa (sem LLM) ───────

def find_highlights_by_energy(video_path: str, clip_duration: int = 60, max_clips: int = 1) -> list[dict]:
    """
    Detecta picos de energia de áudio e extrai cortes de clip_duration segundos.
    Não requer Whisper nem LLM — fallback seguro garantindo duração completa.
    """
    import librosa
    import numpy as np

    clip_dur = float(clip_duration or 60)
    if clip_dur >= 65:
        clip_dur = min(88.0, max(72.0, clip_dur))

    y, sr = librosa.load(video_path, mono=True, duration=1800)
    total_dur = len(y) / sr

    # Janelas de 5 segundos para achar os picos
    window = sr * 5
    if len(y) < window:
        return [{"start": 0.0, "end": total_dur, "score": 10.0}]

    energy = np.array([
        float(np.sum(np.abs(y[i: i + window]) ** 2))
        for i in range(0, len(y) - window, window)
    ])

    sorted_indices = np.argsort(energy)[::-1]
    results = []

    for idx in sorted_indices:
        peak_time = idx * 5.0
        start = max(0.0, peak_time - (clip_dur / 2.0))
        end = min(total_dur, start + clip_dur)
        if end - start < clip_dur and start > 0:
            start = max(0.0, end - clip_dur)

        # Evita sobreposição com clipes já selecionados
        overlap = False
        for r in results:
            if not (end <= r["start"] or start >= r["end"]):
                overlap = True
                break
        if not overlap:
            results.append({"start": round(start, 1), "end": round(end, 1), "score": 8.0})
            if len(results) >= max(1, max_clips):
                break

    if not results:
        results = [{"start": 0.0, "end": min(total_dur, clip_dur), "score": 10.0}]

    return results


_WHISPER_NOISE_PATTERNS = re.compile(
    r"^(?:obrigado(?:\s+por\s+assistir)?|thank\s+you|thanks\s+for\s+watching|"
    r"m[úu]sica|music|inscreva-se|subscribe|legendas?\s+pela\s+comunidade|"
    r"am[ée]m|uh|ah|oh|yeah|ok|sim|n[ãa]o|e\s+a[íi]|tchau)[.!?\s]*$",
    re.IGNORECASE,
)


def _clean_transcript_for_copy(transcript_text: str) -> str:
    """Remove alucinações curtas típicas do Whisper em vídeos com música/sem fala (ex: 'Obrigado', 'Música')."""
    txt = (transcript_text or "").strip()
    if not txt:
        return ""
    if _WHISPER_NOISE_PATTERNS.match(txt):
        return ""
    words = [w for w in re.split(r"\s+", txt) if len(w.strip(".,!?")) > 1]
    if len(words) <= 3 and any(_WHISPER_NOISE_PATTERNS.match(w) for w in words):
        return ""
    return txt


def _extract_clip_keyframes_b64(
    video_path: str,
    clip_start: float | None = None,
    clip_end: float | None = None,
    num_frames: int = 4,
) -> list[str]:
    """Extrai N frames JPEG leves distribuídos no intervalo [clip_start, clip_end] para análise visual no Gemini."""
    import base64
    import subprocess
    import tempfile

    vp = Path(video_path)
    if not vp.exists():
        return []

    start = max(0.0, float(clip_start or 0.0))
    end = float(clip_end) if clip_end is not None else (start + 20.0)
    dur = max(2.0, end - start)
    step = dur / (num_frames + 1)
    timestamps = [start + step * (i + 1) for i in range(num_frames)]

    frames_b64: list[str] = []
    with tempfile.TemporaryDirectory() as tmpdir:
        for idx, ts in enumerate(timestamps):
            out_jpg = Path(tmpdir) / f"f_{idx}.jpg"
            try:
                subprocess.run(
                    [
                        "ffmpeg", "-y", "-loglevel", "error",
                        "-ss", f"{ts:.2f}", "-i", str(vp),
                        "-frames:v", "1", "-vf", "scale=480:-2", "-q:v", "6",
                        str(out_jpg),
                    ],
                    check=True,
                    timeout=15,
                )
                if out_jpg.exists() and out_jpg.stat().st_size > 1000:
                    frames_b64.append(base64.b64encode(out_jpg.read_bytes()).decode("ascii"))
            except Exception:
                continue
    return frames_b64


def _call_gemini_vision_json(
    system_prompt: str,
    user_prompt: str,
    images_b64: list[str],
    temperature: float = 0.35,
) -> str:
    """Chama Gemini com texto + frames JPEG para gerar JSON estruturado fiel ao conteúdo visual."""
    if not settings.GEMINI_API_KEY or not images_b64:
        raise ValueError("GEMINI_API_KEY ou imagens ausentes.")
    model = getattr(settings, "GEMINI_MODEL", "gemini-3.8-flash")
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={settings.GEMINI_API_KEY}"
    parts: list[dict] = [{"text": f"{system_prompt}\n\n{user_prompt}"}]
    for b64 in images_b64:
        parts.append({"inline_data": {"mime_type": "image/jpeg", "data": b64}})
    payload = {
        "contents": [{"parts": parts}],
        "generationConfig": {
            "temperature": temperature,
            "responseMimeType": "application/json",
        },
    }
    resp = httpx.post(url, json=payload, timeout=40)
    resp.raise_for_status()
    candidates = resp.json().get("candidates", [])
    if not candidates:
        raise ValueError("Resposta vazia do Gemini Vision.")
    return candidates[0]["content"]["parts"][0]["text"]


def generate_viral_copy(
    transcript_text: str,
    niche_preset: str = "general",
    source_title: str | None = None,
    video_path: str | None = None,
    clip_start: float | None = None,
    clip_end: float | None = None,
) -> dict:
    """
    Gera hook visual de 5s, copy/legenda e título de alta retenção para TikTok, Reels e Shorts
    usando LLM com base no áudio transcrito, título do vídeo de origem e (quando aplicável) frames visuais.
    """
    niche_info = _get_niche_instructions(niche_preset)
    default_res = {
        "hook": niche_info["default_hook"],
        "title": niche_info["default_title"],
        "caption": niche_info["default_caption"],
    }

    clean_transcript = _clean_transcript_for_copy(transcript_text)
    is_visual_campaign = any(k in (niche_preset or "").lower() for k in ("rafa_junior", "futebol_lances"))

    if not (settings.GEMINI_API_KEY or settings.GROQ_API_KEY):
        return default_res
    if not clean_transcript and not source_title and not (video_path and settings.GEMINI_API_KEY):
        return default_res

    system_prompt = (
        "Você é um Copywriter Especialista em Vídeos Curtos Virais e Retenção (TikTok, Reels, Shorts).\n"
        "Sua missão é criar um gancho visual de retenção (hook), título e legenda magnética em português do Brasil (PT-BR).\n\n"
        f"{PT_BR_LANGUAGE_RULES}\n\n"
        "PERSPECTIVA MANDATÓRIA:\n"
        "- Você é um canal de cortes/curadoria compartilhando vídeos de outras pessoas.\n"
        "- PROIBIDO escrever em 1ª pessoa ('vi a moça', 'ajudei', 'parei', 'gravei').\n"
        "- OBRIGATÓRIO escrever em 3ª pessoa ('O motorista presenciou...', 'Ele ajudou...', 'Veja a atitude desse homem...').\n\n"
        "ANTI-CLICHÊ OBRIGATÓRIO NO GANCHO:\n"
        "- PROIBIDO usar clichês genéricos ou frases vazias como: 'NUNCA FAÇA ISSO', 'ISSO MUDA TUDO', 'PRESTE ATENÇÃO', 'VOCÊ NÃO VAI ACREDITAR', 'OLHA O QUE ACONTECEU', 'SURPRESA TOTAL'.\n"
        "- O gancho DEVE descrever o fato concreto, lance ou tensão específica visível/falada no trecho (3 a 5 palavras em CAIXA ALTA).\n\n"
        "Regras dos Campos:\n"
        f"1. 'hook': {niche_info['hook_directive']} NUNCA use nomes de patrocinadores no gancho.\n"
        f"2. 'title': {niche_info['title_directive']}\n"
        f"3. 'caption': {niche_info['caption_directive']}\n\n"
        "Retorne APENAS um JSON válido no formato:\n"
        "{\n"
        "  \"hook\": \"FRASE EM CAIXA ALTA (MÁX 6 PALAVRAS)\",\n"
        "  \"title\": \"Título curto\",\n"
        "  \"caption\": \"Legenda com quebras e hashtags\"\n"
        "}"
    )

    context_lines = []
    if source_title and source_title.strip():
        context_lines.append(f"Título do vídeo de origem: {source_title.strip()}")
    if clean_transcript:
        context_lines.append(f"Trecho falado/transcrito:\n{clean_transcript[:3500]}")
    else:
        context_lines.append("Áudio sem narração clara (vídeo visual / edit com música). Baseie-se nas imagens do vídeo e no título de origem.")
    user_prompt = "\n\n".join(context_lines)

    try:
        data = None
        if video_path and settings.GEMINI_API_KEY and (is_visual_campaign or not clean_transcript):
            frames = _extract_clip_keyframes_b64(video_path, clip_start, clip_end, num_frames=4)
            if frames:
                try:
                    data = _call_gemini_vision_json(system_prompt, user_prompt, frames, temperature=0.35)
                except Exception as ve:
                    structlog.get_logger().warning("ai_analyzer.viral_copy_vision.failed", error=str(ve)[:140])
        if not data:
            data = _call_llm_json(system_prompt, user_prompt, temperature=0.4)
        start_pos = data.find("{")
        end_pos = data.rfind("}") + 1
        if start_pos != -1 and end_pos > start_pos:
            res = json.loads(data[start_pos:end_pos])
            return {
                "hook": sanitize_ptbr_text(res.get("hook", default_res["hook"])).strip().upper(),
                "title": sanitize_ptbr_text(res.get("title", default_res["title"])).strip(),
                "caption": _enforce_niche_caption_rules(sanitize_ptbr_text(res.get("caption", default_res["caption"])).strip(), niche_preset),
            }
        return default_res
    except Exception as e:
        structlog.get_logger().warning("ai_analyzer.viral_copy.failed", error=str(e)[:150])
        return default_res


def generate_hook_text(transcript_text: str, niche_preset: str = "general") -> str:
    """Gera um gancho de retenção em caixa alta para os primeiros 5 segundos do vídeo."""
    res = generate_viral_copy(transcript_text, niche_preset=niche_preset)
    return res.get("hook", "PRESTE ATENÇÃO NISSO! 👀")


def generate_part_copy(transcript_text: str, part_num: int, total_parts: int | None = None, niche_preset: str = "general") -> dict:
    """
    Gera gancho contextual específico, título e legenda para uma parte sequencial conforme o nicho.
    """
    import structlog
    niche_info = _get_niche_instructions(niche_preset)
    part_label = f"PARTE {part_num}" + (f" DE {total_parts}" if total_parts else "")
    default_res = {
        "hook": f"{part_label} 🔥",
        "title": f"Cortes - {part_label} #Shorts",
        "caption": (
            f"{part_label} 🎬🔥\n\n"
            f"Assista com atenção e siga para não perder a sequência!\n\n"
            f"#cortes #viral #shorts #reels #tiktok #parte{part_num}"
        ),
    }

    if not transcript_text.strip():
        return default_res

    system_prompt = (
        "Você é um Copywriter Especialista em Vídeos Curtos Virais e Retenção (TikTok, Reels, Shorts).\n"
        f"Você está criando o gancho e a copy para a {part_label} de uma série de vídeos.\n\n"
        f"{PT_BR_LANGUAGE_RULES}\n\n"
        "PERSPECTIVA MANDATÓRIA:\n"
        "- Canal de cortes/curadoria: PROIBIDO escrever em 1ª pessoa ('eu vi', 'ajudei', 'parei').\n"
        "- OBRIGATÓRIO escrever em 3ª pessoa ('Ele viu', 'O motorista ajudou', 'Veja o que aconteceu').\n\n"
        f"Estilo do nicho selecionado:\n- Hook: {niche_info['hook_directive']}\n- Legenda: {niche_info['caption_directive']}\n\n"
        "Regras dos Campos:\n"
        "1. 'hook': Frase curta de 3 a 5 palavras em CAIXA ALTA destacando a tensão ou assunto principal deste trecho específico "
        f"(ex: 'ISSO NINGUÉM ESPERAVA 👀', 'O ERRO QUE ELE COMETEU 😱'). Pode terminar com | {part_label}.\n"
        f"2. 'title': Título curto e magnético indicando a parte (ex: 'O Momento Decisivo ({part_label}) #Shorts').\n"
        "3. 'caption': Legenda envolvente resumindo este trecho em 3ª pessoa, CTA para curtir/comentar e 5 hashtags relevantes ao tema.\n\n"
        "Retorne APENAS um JSON válido no formato:\n"
        "{\n"
        "  \"hook\": \"FRASE EM CAIXA ALTA (3 A 5 PALAVRAS)\",\n"
        "  \"title\": \"Título curto\",\n"
        "  \"caption\": \"Legenda completa\"\n"
        "}"
    )

    user_prompt = f"Crie a copy para a {part_label} com base neste trecho:\n\n{transcript_text[:3000]}"

    try:
        data = _call_llm_json(system_prompt, user_prompt, temperature=0.4)
        start_pos = data.find("{")
        end_pos = data.rfind("}") + 1
        if start_pos != -1 and end_pos > start_pos:
            res = json.loads(data[start_pos:end_pos])
            return {
                "hook": sanitize_ptbr_text(res.get("hook", default_res["hook"])).strip().upper(),
                "title": sanitize_ptbr_text(res.get("title", default_res["title"])).strip(),
                "caption": _enforce_niche_caption_rules(sanitize_ptbr_text(res.get("caption", default_res["caption"])).strip(), niche_preset),
            }
        return default_res
    except Exception as e:
        structlog.get_logger().warning("ai_analyzer.part_copy.failed", part=part_num, error=str(e)[:150])
        return default_res


def generate_batch_parts_copy(parts_info: list[dict], niche_preset: str = "general") -> dict[int, dict]:
    """
    Gera copy para todas as partes em UMA ÚNICA chamada LLM para evitar Rate Limit (429) e acelerar o pipeline.
    parts_info: [{"idx": 1, "text": "trecho de transcrição"}, ...]
    Retorna: {1: {"hook": "...", "title": "...", "caption": "..."}, ...}
    """
    import structlog
    niche_info = _get_niche_instructions(niche_preset)
    total_parts = len(parts_info)
    default_results = {}
    for p in parts_info:
        idx = p["idx"]
        part_label = f"PARTE {idx} DE {total_parts}" if total_parts > 1 else f"PARTE {idx}"
        default_results[idx] = {
            "hook": f"{part_label} 🔥",
            "title": f"Cortes - {part_label} #Shorts",
            "caption": (
                f"{part_label} 🎬🔥\n\n"
                f"Assista com atenção e siga para não perder a sequência!\n\n"
                f"#cortes #viral #shorts #reels #tiktok #parte{idx}"
            ),
        }

    if not parts_info:
        return default_results

    parts_text_block = []
    for p in parts_info:
        idx = p["idx"]
        txt = (p.get("text") or "").strip()[:400]
        parts_text_block.append(f"--- PARTE {idx} ---\n{txt}")

    full_context = "\n\n".join(parts_text_block)

    system_prompt = (
        "Você é um Copywriter Especialista em Séries Virais para TikTok, Reels e Shorts.\n"
        f"Gere ganchos, títulos e legendas para {total_parts} partes de uma série de vídeos contínuos.\n\n"
        f"{PT_BR_LANGUAGE_RULES}\n\n"
        "PERSPECTIVA MANDATÓRIA:\n"
        "- Canal de cortes/curadoria: PROIBIDO escrever em 1ª pessoa ('eu vi', 'ajudei', 'parei').\n"
        "- OBRIGATÓRIO escrever em 3ª pessoa ('Ele viu', 'O motorista ajudou', 'Veja o que aconteceu').\n\n"
        f"Estilo do nicho:\n- Hook: {niche_info['hook_directive']}\n- Legenda: {niche_info['caption_directive']}\n\n"
        "Retorne APENAS um JSON válido no formato:\n"
        "{\n"
        '  "1": {"hook": "FRASE CURTA | PARTE 1", "title": "Título Parte 1", "caption": "Legenda 1"},\n'
        '  "2": {"hook": "FRASE CURTA | PARTE 2", "title": "Título Parte 2", "caption": "Legenda 2"}\n'
        "}"
    )

    user_prompt = f"Gere as copies para as partes abaixo:\n\n{full_context}"

    try:
        data = _call_llm_json(system_prompt, user_prompt, temperature=0.4)
        start_pos = data.find("{")
        end_pos = data.rfind("}") + 1
        if start_pos != -1 and end_pos > start_pos:
            res_dict = json.loads(data[start_pos:end_pos])
            results = dict(default_results)
            for k, val in res_dict.items():
                try:
                    k_int = int(k)
                    if k_int in results and isinstance(val, dict):
                        results[k_int] = {
                            "hook": sanitize_ptbr_text(val.get("hook", default_results[k_int]["hook"])).strip().upper(),
                            "title": sanitize_ptbr_text(val.get("title", default_results[k_int]["title"])).strip(),
                            "caption": _enforce_niche_caption_rules(sanitize_ptbr_text(val.get("caption", default_results[k_int]["caption"])).strip(), niche_preset),
                        }
                except (ValueError, TypeError):
                    continue
            return results
        return default_results
    except Exception as e:
        structlog.get_logger().warning("ai_analyzer.batch_parts_copy.failed", error=str(e)[:150])
        return default_results



