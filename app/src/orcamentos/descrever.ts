import type {
  ComparacaoItemResposta,
  OficinaResposta,
  Severidade,
  StatusOrcamento,
  TipoItem,
} from '../api/tipos';
import { formatarQuantidade, formatarReais } from '../dados/valores';

export const STATUS: Record<StatusOrcamento, string> = {
  PENDENTE: 'Pendente',
  APROVADO: 'Aprovado',
  RECUSADO: 'Recusado',
};

export const SEVERIDADES: Record<Severidade, string> = {
  ALTA: 'Atenção alta',
  MEDIA: 'Atenção média',
  BAIXA: 'Atenção baixa',
};

export const TIPOS_ITEM: { valor: TipoItem; rotulo: string }[] = [
  { valor: 'PECA', rotulo: 'Peça' },
  { valor: 'MAO_OBRA', rotulo: 'Mão de obra' },
];

export function nomeDaOficina(oficinas: OficinaResposta[], id: number): string {
  return oficinas.find((oficina) => oficina.id === id)?.nome ?? 'Oficina não cadastrada';
}

export function detalheDoItem(item: ComparacaoItemResposta): string {
  const tipo = TIPOS_ITEM.find((opcao) => opcao.valor === item.tipo)?.rotulo ?? item.tipo;
  return `${tipo} · ${formatarQuantidade(item.quantidade)} × ${formatarReais(item.valor_unitario)} = ${formatarReais(item.subtotal)}`;
}

export function referenciasDoItem(item: ComparacaoItemResposta): string[] {
  const linhas: string[] = [];
  if (item.mercado) {
    linhas.push(`Mercado: de ${formatarReais(item.mercado.valor_min)} a ${formatarReais(item.mercado.valor_max)}`);
  }
  if (item.comunidade) {
    const { mediana, usuarios, diferenca_percentual } = item.comunidade;
    const abaixo = diferenca_percentual.startsWith('-');
    const diferenca = diferenca_percentual.replace('-', '').replace('.', ',');
    const comparado = Number(diferenca_percentual) === 0 ? 'igual' : `${diferenca}% ${abaixo ? 'abaixo' : 'acima'}`;
    linhas.push(`Comunidade (${usuarios} usuários): mediana ${formatarReais(mediana)}, este item está ${comparado}`);
  }
  return linhas;
}
