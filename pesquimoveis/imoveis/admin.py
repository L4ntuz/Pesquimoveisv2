from django.contrib import admin
from .models import Address, IndicadoresSP, CriminalidadeSP


@admin.register(Address)
class AddressAdmin(admin.ModelAdmin):
    list_display = ('cep', 'logradouro', 'bairro', 'localidade', 'uf')
    search_fields = ('cep', 'logradouro', 'bairro', 'localidade', 'ibge')
    list_filter = ('uf', 'localidade')


@admin.register(IndicadoresSP)
class IndicadoresSPAdmin(admin.ModelAdmin):
    list_display = ('bairro', 'ano_base', 'mortalidade', 'criminalidade', 'indice_educacao')
    search_fields = ('bairro',)
    list_filter = ('ano_base',)


@admin.register(CriminalidadeSP)
class CriminalidadeSPAdmin(admin.ModelAdmin):
    list_display = ('bairro', 'ano', 'mes', 'ocorrencias', 'taxa_100k', 'fonte')
    list_filter = ('ano', 'mes')
    search_fields = ('bairro', 'fonte')
