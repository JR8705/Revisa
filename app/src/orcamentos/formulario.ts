import type { ItemOrcamentoCriar, ItemOrcamentoResposta, OrcamentoCriar, OrcamentoResposta, TipoItem } from '../api/tipos';
import { LIMITES } from '../dados/limites';
import { formatarData, formatarQuantidade, lerData, lerDecimal, textoDeHoje } from '../dados/valores';
import type { Leitura } from '../veiculos/formulario';

export type FormOrcamento = {
  id_oficina: number | null;
  data: string;
  km: string;
};

export function formDeOrcamento(orcamento?: OrcamentoResposta): FormOrcamento {
  return {
    id_oficina: orcamento?.id_oficina ?? null,
    data: orcamento ? formatarData(orcamento.data_emissao) : textoDeHoje(),
    km: orcamento ? String(orcamento.km) : '',
  };
}

export function lerOrcamento(form: FormOrcamento): Leitura<OrcamentoCriar> {
  if (form.id_oficina === null) {
    return { erro: 'Escolha a oficina.' };
  }
  const data = lerData(form.data);
  if (data === null) {
    return { erro: 'Data inválida. Use dia/mês/ano, sem passar de hoje.' };
  }
  const km = form.km.trim();
  if (!/^[0-9]{1,7}$/.test(km) || Number(km) > LIMITES.kmMaximo) {
    return { erro: `Informe a quilometragem, só números, até ${LIMITES.kmMaximo.toLocaleString('pt-BR')}.` };
  }
  return { dados: { id_oficina: form.id_oficina, data_emissao: data, km: Number(km) } };
}

export type FormItem = {
  id_categoria: number | null;
  descricao: string;
  tipo: TipoItem | null;
  quantidade: string;
  valor_unitario: string;
};

export function formDeItem(item?: ItemOrcamentoResposta): FormItem {
  return {
    id_categoria: item?.id_categoria ?? null,
    descricao: item?.descricao ?? '',
    tipo: item?.tipo ?? null,
    quantidade: item ? formatarQuantidade(item.quantidade) : '1',
    valor_unitario: item ? item.valor_unitario.replace('.', ',') : '',
  };
}

export function lerItem(form: FormItem): Leitura<ItemOrcamentoCriar> {
  const descricao = form.descricao.trim();
  if (form.tipo === null) {
    return { erro: 'Escolha se é peça ou mão de obra.' };
  }
  if (form.id_categoria === null) {
    return { erro: 'Escolha a categoria.' };
  }
  if (descricao.length < 1 || descricao.length > LIMITES.descricao) {
    return { erro: `Informe a descrição (até ${LIMITES.descricao} caracteres).` };
  }
  const quantidade = lerDecimal(form.quantidade);
  if (quantidade === null || Number(quantidade) <= 0) {
    return { erro: 'Quantidade inválida. Use, por exemplo, 1 ou 3,5.' };
  }
  const valor = lerDecimal(form.valor_unitario);
  if (valor === null) {
    return { erro: 'Valor inválido. Use, por exemplo, 1.250,90.' };
  }
  return {
    dados: { id_categoria: form.id_categoria, descricao, tipo: form.tipo, quantidade, valor_unitario: valor },
  };
}
