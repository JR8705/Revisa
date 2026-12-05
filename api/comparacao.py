from decimal import Decimal
from statistics import median

CENTAVO = Decimal("0.01")
DECIMO = Decimal("0.1")


def referencia_comunidade(linhas, minimo):

    por_categoria = {}
    for id_usuario, id_categoria, valor in linhas:
        por_usuario = por_categoria.setdefault(id_categoria, {})
        por_usuario.setdefault(id_usuario, []).append(valor)

    referencias = {}
    for id_categoria, por_usuario in por_categoria.items():
        if len(por_usuario) < minimo:
            continue

        valores = []
        for valores_do_usuario in por_usuario.values():
            valores.append(median(valores_do_usuario))

        referencias[id_categoria] = {
            "mediana": median(valores).quantize(CENTAVO),
            "usuarios": len(por_usuario),
        }

    return referencias


def diferenca_percentual(valor, mediana):

    return ((valor - mediana) / mediana * 100).quantize(DECIMO)


def gerar_comparacao(itens, comunidade, faixas, sem_comparacao):

    resultado = []
    for item in itens:
        id_categoria = item["id_categoria"]
        referencia = None
        faixa = None

        if id_categoria not in sem_comparacao:
            referencia = comunidade.get(id_categoria)
            faixa = faixas.get(id_categoria)

        if referencia is not None:
            referencia = {
                **referencia,
                "diferenca_percentual": diferenca_percentual(
                    item["valor_unitario"], referencia["mediana"]
                ),
            }

        if faixa is not None:
            faixa = {"valor_min": faixa[0], "valor_max": faixa[1]}

        resultado.append({**item, "comunidade": referencia, "mercado": faixa})

    return resultado
