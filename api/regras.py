import calendar
import math
from datetime import date, timedelta
from decimal import Decimal

from api.enums import StatusOrcamentoEnum, TipoCombustivelEnum


def emissao_valida(data: date) -> bool:
    return data <= date.today()


def ano_valido(ano_fabricacao, ano_modelo):

    return ano_fabricacao <= ano_modelo <= ano_fabricacao + 1


def combustivel_valido(combustivel, cilindrada):

    return not (combustivel == TipoCombustivelEnum.ELETRICO and cilindrada is not None)


def calcular_subtotal(quantidade, valor_unitario):

    subtotal_orcamento = quantidade * valor_unitario

    return subtotal_orcamento.quantize(Decimal("0.01"))


def calcular_total(subtotais):

    total_orcamento = Decimal("0.00")

    for item in subtotais:
        total_orcamento += item

    return total_orcamento


def transicao_valida(atual, novo) -> bool:

    return (
        atual == StatusOrcamentoEnum.PENDENTE and novo != StatusOrcamentoEnum.PENDENTE
    )


def data_manutencao_valida(data, data_emissao) -> bool:

    return data_emissao <= data


def km_manutencao_valido(km, km_orcamento) -> bool:

    return km_orcamento <= km


def inicio_janela(hoje, meses):

    total = hoje.year * 12 + hoje.month - 1 - meses
    ano, mes = divmod(total, 12)
    mes += 1
    dia = min(hoje.day, calendar.monthrange(ano, mes)[1])
    return date(ano, mes, dia)


def texto_sem_nulo(texto):

    return "\x00" not in texto


def tentativas_recentes(tentativas, agora, janela):

    tentativas_validas = []

    for momento in tentativas:
        if agora - momento < janela:
            tentativas_validas.append(momento)

    return tentativas_validas


def espera_em_segundos(tentativas, agora, limite, janela):

    recentes = tentativas_recentes(tentativas, agora, janela)

    if len(recentes) < limite:
        return 0

    mais_antiga = min(recentes)
    tempo_espera = mais_antiga + janela - agora
    return math.ceil(tempo_espera)


def ip_do_pedido(ip_conexao, encaminhado, saltos):

    if saltos == 0 or not encaminhado:
        return ip_conexao

    lista_salto = []
    partes = encaminhado.split(",")

    if len(partes) < saltos:
        return ip_conexao

    for item in partes:
        lista_salto.append(item.strip())

    resultado = lista_salto[-saltos]
    if not resultado:
        return ip_conexao

    return resultado


def sessao_aberta(revogada_em, expira_em, agora) -> bool:

    return revogada_em is None and agora < expira_em


def prazo_sem_uso(agora, expira_maximo_em, dias):

    return min(agora + timedelta(days=dias), expira_maximo_em)
