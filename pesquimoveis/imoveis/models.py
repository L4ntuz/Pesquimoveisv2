from django.db import models
from django.core.validators import RegexValidator

# ---------------------------------------------------------
#  UF choices e validador de CEP
# ---------------------------------------------------------
UF_CHOICES = [
    ("AC","AC"),("AL","AL"),("AP","AP"),("AM","AM"),("BA","BA"),("CE","CE"),
    ("DF","DF"),("ES","ES"),("GO","GO"),("MA","MA"),("MT","MT"),("MS","MS"),
    ("MG","MG"),("PA","PA"),("PB","PB"),("PR","PR"),("PE","PE"),("PI","PI"),
    ("RJ","RJ"),("RN","RN"),("RS","RS"),("RO","RO"),("RR","RR"),("SC","SC"),
    ("SP","SP"),("SE","SE"),("TO","TO"),
]

cep_validator = RegexValidator(
    r'^\d{8}$',
    'O CEP deve conter 8 dígitos (somente números).'
)


# ---------------------------------------------------------
#  MODELO PRINCIPAL: Address (endereços / CEPs)
# ---------------------------------------------------------
class Address(models.Model):
    cep = models.CharField(max_length=8, validators=[cep_validator], db_index=True)
    logradouro = models.CharField(max_length=255, blank=True)
    complemento = models.CharField(max_length=255, blank=True)
    bairro = models.CharField(max_length=255, blank=True)
    localidade = models.CharField(max_length=255, db_index=True, help_text="Cidade/Município")
    uf = models.CharField(max_length=2, choices=UF_CHOICES, db_index=True)
    ibge = models.CharField(max_length=10, blank=True)
    ddd = models.CharField(max_length=3, blank=True)

    # Geolocalização
    latitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    longitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)

    # Controle
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "Endereço"
        verbose_name_plural = "Endereços"
        indexes = [
            models.Index(fields=['cep']),
            models.Index(fields=['uf', 'localidade']),
            models.Index(fields=['localidade', 'bairro']),
        ]

    def __str__(self):
        return f"{self.cep} - {self.logradouro or 'Sem logradouro'} ({self.localidade}/{self.uf})"


# ---------------------------------------------------------
#  MÓDULO 1 — Indicadores do bairro (São Paulo)
# ---------------------------------------------------------
class IndicadoresSP(models.Model):
    """
    Indicadores agregados por bairro de São Paulo.
    Você pode alimentar esses dados manualmente via admin ou por importação.
    """
    bairro = models.CharField(max_length=255, unique=True)

    # Saúde
    mortalidade = models.FloatField(
        null=True, blank=True,
        help_text="Óbitos por 100.000 habitantes (bairro)"
    )
    hospitais_proximos = models.IntegerField(
        null=True, blank=True,
        help_text="Número de hospitais/UBS na região (indicador agregado)"
    )

    # Segurança (indicador agregado, diferente do detalhado CriminalidadeSP)
    criminalidade = models.FloatField(
        null=True, blank=True,
        help_text="Índice geral de criminalidade para o bairro"
    )

    # Educação
    indice_educacao = models.FloatField(
        null=True, blank=True,
        help_text="Índice educacional (ex: baseado em escolas/IDEB)"
    )

    ano_base = models.IntegerField(default=2023)

    class Meta:
        verbose_name = "Indicador do Bairro (SP)"
        verbose_name_plural = "Indicadores dos Bairros (SP)"

    def __str__(self):
        return f"{self.bairro} - {self.ano_base}"


# ---------------------------------------------------------
#  MÓDULO 2 — Criminalidade mensal por bairro (SP)
# ---------------------------------------------------------
class CriminalidadeSP(models.Model):
    """
    Dados de criminalidade por bairro de São Paulo.
    Normalmente extraído de boletins da SSP-SP.
    """
    bairro = models.CharField(max_length=255, db_index=True)
    ano = models.IntegerField()
    mes = models.IntegerField()

    ocorrencias = models.IntegerField(
        help_text="Número de ocorrências registradas no mês"
    )
    taxa_100k = models.FloatField(
        help_text="Taxa de ocorrências por 100 mil habitantes no mês"
    )

    fonte = models.CharField(
        max_length=255,
        blank=True,
        help_text="Fonte do dado (SSP-SP, etc.)"
    )

    class Meta:
        verbose_name = "Criminalidade SP"
        verbose_name_plural = "Criminalidade SP"
        unique_together = ("bairro", "ano", "mes")
        ordering = ["-ano", "-mes"]
        indexes = [
            models.Index(fields=["bairro", "ano", "mes"]),
        ]

    def __str__(self):
        return f"{self.bairro} - {self.mes:02d}/{self.ano} ({self.taxa_100k} /100k)"
