import math
import requests

from django.db.models import Q
from django.http import JsonResponse
from django.shortcuts import render
from django.views import View

from .models import Address, CriminalidadeSP

# ==========================================================
#  TABELA FIXA DE PREÇO POR M² (2025 - faixas realistas)
#  (baseada em valores médios observados em portais imobiliários)
# ==========================================================

VALOR_M2_FIXO = {
    "Moema": 11000,
    "Itaim Bibi": 11500,
    "Pinheiros": 11000,
    "Vila Mariana": 11800,
    "Perdizes": 11000,
    "Jardins": 15500,
    "Bela Vista": 9800,
    "Brooklin": 11200,
    "Tatuapé": 7000,
    "Vila Carrão": 5500,
    "Vila Formosa": 5200,
    "Vila Prudente": 5500,
    "Anália Franco": 9500,
    "Santana": 5800,
    "Casa Verde": 6200,
    "Morumbi": 4900,
    "Butantã": 5000,
    "Liberdade": 9500,
    "Aclimação": 9200,
    "Lapa": 9000,
    "Artur Alvim": 6000,
    "Capão Redondo": 3800,
}

# ==========================================================
#  RANKING FIXO (EXEMPLO PARA TCC)
# ==========================================================

RANKING_BAIRROS_TOP10 = [
    {"bairro": "Moema",        "saude": 9.5, "educacao": 9.2, "mortalidade": 4.1, "nota": 9.4},
    {"bairro": "Vila Mariana", "saude": 9.0, "educacao": 9.0, "mortalidade": 4.5, "nota": 9.1},
    {"bairro": "Pinheiros",    "saude": 8.8, "educacao": 8.9, "mortalidade": 5.0, "nota": 8.9},
    {"bairro": "Perdizes",     "saude": 8.6, "educacao": 8.7, "mortalidade": 5.2, "nota": 8.7},
    {"bairro": "Itaim Bibi",   "saude": 8.5, "educacao": 8.5, "mortalidade": 5.5, "nota": 8.5},
    {"bairro": "Tatuapé",      "saude": 8.0, "educacao": 8.2, "mortalidade": 6.0, "nota": 8.1},
    {"bairro": "Vila Carrão",  "saude": 7.8, "educacao": 8.0, "mortalidade": 6.2, "nota": 7.9},
    {"bairro": "Vila Prudente","saude": 7.7, "educacao": 7.9, "mortalidade": 6.5, "nota": 7.8},
    {"bairro": "Santana",      "saude": 7.6, "educacao": 7.8, "mortalidade": 6.8, "nota": 7.7},
    {"bairro": "Morumbi",      "saude": 7.5, "educacao": 7.7, "mortalidade": 7.0, "nota": 7.6},
]


# ==========================================================
#  HELPERS
# ==========================================================

def normalizar_cep(cep: str) -> str:
    return cep.replace("-", "").strip() if cep else ""


def geocodificar_endereco(endereco: Address):
    """
    Se ainda não tiver latitude/longitude, tenta geocodificar no Nominatim.
    """
    if endereco.latitude and endereco.longitude:
        return endereco

    try:
        query = f"{endereco.logradouro}, {endereco.bairro}, {endereco.localidade} - {endereco.uf}, Brasil"
        r = requests.get(
            "https://nominatim.openstreetmap.org/search",
            params={"q": query, "format": "json", "limit": 1},
            headers={"User-Agent": "tcc-pesquimoveis"},
            timeout=10,
        )
        r.raise_for_status()
        data = r.json()
        if data:
            endereco.latitude = data[0]["lat"]
            endereco.longitude = data[0]["lon"]
            endereco.save(update_fields=["latitude", "longitude"])
    except Exception:
        pass

    return endereco


def haversine_km(lat1, lon1, lat2, lon2):
    R = 6371
    p = math.pi / 180
    a = (0.5 - math.cos((lat2 - lat1) * p) / 2 +
         math.cos(lat1 * p) * math.cos(lat2 * p) *
         (1 - math.cos((lon2 - lon1) * p)) / 2)
    return R * 2 * math.asin(math.sqrt(a))


# ----------------------------------------------------------
# Overpass (Saúde e Educação)
# ----------------------------------------------------------

OVERPASS_URL = "https://overpass-api.de/api/interpreter"


def buscar_pois(lat, lon, filtro, raio=3000):
    """
    Consulta o Overpass para buscar POIs perto do ponto informado.
    """
    if not lat or not lon:
        return []

    query = f"""
    [out:json][timeout:25];
    (
      node{filtro}(around:{raio},{lat},{lon});
      way{filtro}(around:{raio},{lat},{lon});
      relation{filtro}(around:{raio},{lat},{lon});
    );
    out center;
    """

    try:
        r = requests.post(
            OVERPASS_URL,
            data=query.encode("utf-8"),
            headers={"User-Agent": "tcc-pesquimoveis"},
            timeout=25,
        )
        r.raise_for_status()
        data = r.json()
    except Exception:
        return []

    results = []
    for el in data.get("elements", []):
        tags = el.get("tags", {})
        nome = tags.get("name")
        if not nome:
            continue

        if el["type"] in ("way", "relation"):
            lat2 = el["center"]["lat"]
            lon2 = el["center"]["lon"]
        else:
            lat2 = el.get("lat")
            lon2 = el.get("lon")

        if lat2 is None or lon2 is None:
            continue

        dist = haversine_km(float(lat), float(lon), float(lat2), float(lon2))

        results.append({
            "nome": nome,
            "tipo": tags.get("amenity") or tags.get("healthcare") or "desconhecido",
            "lat": lat2,
            "lon": lon2,
            "distancia_km": round(dist, 2),
        })

    results.sort(key=lambda x: x["distancia_km"])
    return results


def buscar_hospitais(lat, lon):
    # inclui hospital, clínica, UBS, médicos e farmácias
    return buscar_pois(lat, lon, '["amenity"~"hospital|clinic|doctors|pharmacy"]')


def buscar_escolas(lat, lon):
    return buscar_pois(lat, lon, '["amenity"~"school|kindergarten|college|university"]')


# ----------------------------------------------------------
# VALOR POR M² FIXO
# ----------------------------------------------------------

def consultar_valor_m2(bairro: str):
    """
    Retorna valor do m² baseado na tabela fixa.
    Média e mediana iguais (modelo simples para TCC).
    """
    if not bairro:
        return None

    bairro_norm = bairro.strip()

    if bairro_norm not in VALOR_M2_FIXO:
        # bairro não mapeado, mas ainda assim devolvemos uma estrutura,
        # para o card exibir mensagem no template
        return {
            "media_m2": None,
            "mediana_m2": None,
            "amostras": 0,
            "fonte": "Tabela de referência interna (sem dados para este bairro)",
        }

    preco = VALOR_M2_FIXO[bairro_norm]
    return {
        "media_m2": preco,
        "mediana_m2": preco,
        "amostras": 1,
        "fonte": "Tabela de referência interna (valores aproximados - 2025)",
    }


# ==========================================================
# BUSCAR CEP (JSON)
# ==========================================================

class BuscarCEP(View):
    def get(self, request, cep):
        cep = normalizar_cep(cep)

        if not (cep.isdigit() and len(cep) == 8):
            return JsonResponse({"error": "CEP inválido"}, status=400)

        endereco = Address.objects.filter(cep=cep).first()

        if not endereco:
            r = requests.get(f"https://viacep.com.br/ws/{cep}/json/", timeout=10)
            data = r.json()
            if data.get("erro"):
                return JsonResponse({"error": "CEP não encontrado"}, status=404)

            endereco = Address.objects.create(
                cep=cep,
                logradouro=data.get("logradouro", ""),
                complemento=data.get("complemento", ""),
                bairro=data.get("bairro", ""),
                localidade=data.get("localidade", ""),
                uf=data.get("uf", ""),
                ibge=data.get("ibge", ""),
                ddd=data.get("ddd", ""),
            )

        geocodificar_endereco(endereco)

        return JsonResponse({
            "cep": endereco.cep,
            "bairro": endereco.bairro,
            "localidade": endereco.localidade,
            "uf": endereco.uf,
            "lat": endereco.latitude,
            "lon": endereco.longitude,
        })


# ==========================================================
# AUTOCOMPLETE
# ==========================================================

def buscar_inteligente(request):
    q = request.GET.get("q", "").strip()

    if len(q) < 2:
        return JsonResponse({"resultados": []})

    results = Address.objects.filter(
        Q(cep__icontains=q) |
        Q(logradouro__icontains=q) |
        Q(bairro__icontains=q) |
        Q(localidade__icontains=q)
    ).values("cep", "logradouro", "bairro", "localidade", "uf")[:20]

    return JsonResponse({"resultados": list(results)})


# ==========================================================
# HOME (BUSCA + MÓDULOS)
# ==========================================================

def pagina_busca_cep(request):
    ctx = {
        "resultado": None,
        "erro": None,
        "cep_digitado": "",
        "origem": None,
        "preco_m2": None,
        "crime_stats": None,
        "hospitais": [],
        "escolas": [],
        "ranking_top10": RANKING_BAIRROS_TOP10,
    }

    if request.method != "POST":
        return render(request, "imoveis/buscar_cep.html", ctx)

    entrada = request.POST.get("cep", "").strip()
    ctx["cep_digitado"] = entrada

    cep = normalizar_cep(entrada)

    if not (cep.isdigit() and len(cep) == 8):
        ctx["erro"] = "Digite um CEP válido (8 números)."
        return render(request, "imoveis/buscar_cep.html", ctx)

    endereco = Address.objects.filter(cep=cep).first()

    if not endereco:
        try:
            r = requests.get(f"https://viacep.com.br/ws/{cep}/json/", timeout=10)
            r.raise_for_status()
            data = r.json()
        except Exception:
            ctx["erro"] = "Erro ao consultar o serviço ViaCEP."
            return render(request, "imoveis/buscar_cep.html", ctx)

        if data.get("erro"):
            ctx["erro"] = "CEP não encontrado."
            return render(request, "imoveis/buscar_cep.html", ctx)

        endereco = Address.objects.create(
            cep=cep,
            logradouro=data.get("logradouro", ""),
            complemento=data.get("complemento", ""),
            bairro=data.get("bairro", ""),
            localidade=data.get("localidade", ""),
            uf=data.get("uf", ""),
            ibge=data.get("ibge", ""),
            ddd=data.get("ddd", ""),
        )
        ctx["origem"] = "ViaCEP (novo)"
    else:
        ctx["origem"] = "Base interna"

    geocodificar_endereco(endereco)

    ctx["resultado"] = {
        "cep": endereco.cep,
        "logradouro": endereco.logradouro,
        "complemento": endereco.complemento,
        "bairro": endereco.bairro,
        "localidade": endereco.localidade,
        "uf": endereco.uf,
        "latitude": endereco.latitude,
        "longitude": endereco.longitude,
    }

    # --------- VALOR POR M² (FIXO) ---------
    ctx["preco_m2"] = consultar_valor_m2(endereco.bairro)

    # --------- CRIMINALIDADE ---------
    crime = CriminalidadeSP.objects.filter(
        bairro__iexact=endereco.bairro
    ).order_by("-ano", "-mes").first()

    if crime:
        if crime.taxa_100k is not None:
            if crime.taxa_100k < 3:
                nivel = "Baixa"
            elif crime.taxa_100k < 10:
                nivel = "Média"
            else:
                nivel = "Alta"
        else:
            nivel = "Não classificado"

        # esses dois atributos são usados pelo template
        crime.nivel = nivel
        crime.nivel_calculado = nivel

    ctx["crime_stats"] = crime

    # --------- SAÚDE E ESCOLAS ---------
    if endereco.latitude and endereco.longitude:
        lat = float(endereco.latitude)
        lon = float(endereco.longitude)
        ctx["hospitais"] = buscar_hospitais(lat, lon)
        ctx["escolas"] = buscar_escolas(lat, lon)
    else:
        ctx["hospitais"] = []
        ctx["escolas"] = []

    return render(request, "imoveis/buscar_cep.html", ctx)


# DASHBOARD OPCIONAL (não é obrigatório para o TCC)
def dashboard(request):
    return render(request, "imoveis/dashboard.html", {"ranking": RANKING_BAIRROS_TOP10})
