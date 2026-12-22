import type {
  AlertaResposta,
  CategoriaResposta,
  ItemOrcamentoResposta,
  OrcamentoDetalheResposta,
} from '../src/api/tipos';
import { resposta } from './apoio';
import { dadosVazios, servidorDoApp, veiculo } from './servidorApp';

export const CATEGORIAS: CategoriaResposta[] = [
  { id: 1, nome: 'Óleo do motor', grupo: 'FLUIDOS', intervalo_km: 10000, intervalo_meses: 12 },
  { id: 2, nome: 'Pastilha de freio', grupo: 'FREIOS', intervalo_km: 30000, intervalo_meses: null },
];

export function item(id: number, parte: Partial<ItemOrcamentoResposta> = {}): ItemOrcamentoResposta {
  return {
    id,
    id_categoria: 1,
    descricao: `Item ${id}`,
    tipo: 'PECA',
    quantidade: '1.00',
    valor_unitario: '100.00',
    subtotal: '100.00',
    ...parte,
  };
}

export function orcamento(id: number, parte: Partial<OrcamentoDetalheResposta> = {}): OrcamentoDetalheResposta {
  return {
    id,
    id_veiculo: 5,
    id_oficina: 1,
    data_emissao: '2026-11-03',
    km: 31000,
    status: 'PENDENTE',
    itens: [],
    total: '0.00',
    ...parte,
  };
}

function copia(status: number, corpo: unknown) {
  return resposta(status, JSON.parse(JSON.stringify(corpo)));
}

export function servidorDeOrcamentos(orcamentos: OrcamentoDetalheResposta[], alertas: AlertaResposta[] = []) {
  const dados = dadosVazios();
  dados.veiculos.push(veiculo(5));
  dados.oficinas.push({ id: 1, nome: 'Oficina do Zé', cidade: null, telefone: null });
  const comum = servidorDoApp(dados);
  let proximo = 500;
  const buscar = jest.fn(async (url: string, opcoes: { method?: string; body?: string } = {}) => {
    const caminho = new URL(url).pathname;
    const metodo = opcoes.method ?? 'GET';
    const corpo = opcoes.body ? JSON.parse(opcoes.body) : undefined;
    if (caminho === '/categorias') {
      return copia(200, CATEGORIAS);
    }
    const partes = caminho.match(/^\/veiculos\/5\/orcamentos(?:\/([0-9]+))?(?:\/(alertas|comparacao|itens)(?:\/([0-9]+))?)?$/);
    if (!partes) {
      return comum(url, opcoes);
    }
    const [, id, parte, idItem] = partes;
    if (id === undefined) {
      if (metodo === 'GET') {
        return copia(200, orcamentos.map(({ itens: _itens, ...resumo }) => resumo));
      }
      const novo = orcamento(proximo++, corpo);
      orcamentos.push(novo);
      const { itens: _itens, total: _total, ...criado } = novo;
      return copia(201, criado);
    }
    const atual = orcamentos.find((o) => o.id === Number(id));
    if (!atual) {
      return resposta(404, { detail: 'Orçamento não encontrado.' });
    }
    if (parte === 'alertas') {
      return copia(200, alertas);
    }
    if (parte === 'comparacao') {
      return copia(200, atual.itens.map((i) => ({ ...i, comunidade: null, mercado: null })));
    }
    if (parte === 'itens') {
      if (metodo === 'POST') {
        const criado = item(proximo++, corpo);
        atual.itens.push(criado);
        return copia(201, criado);
      }
      const posicao = atual.itens.findIndex((i) => i.id === Number(idItem));
      if (metodo === 'DELETE') {
        atual.itens.splice(posicao, 1);
        return resposta(204);
      }
      atual.itens[posicao] = { ...atual.itens[posicao], ...corpo };
      return copia(200, atual.itens[posicao]);
    }
    if (metodo === 'DELETE') {
      orcamentos.splice(orcamentos.indexOf(atual), 1);
      return resposta(204);
    }
    if (metodo === 'PATCH') {
      Object.assign(atual, corpo);
    }
    return copia(200, atual);
  });
  return { buscar, dados };
}
