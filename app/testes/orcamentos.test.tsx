import { act, fireEvent, renderRouter, screen, waitFor } from 'expo-router/testing-library';

import type { AlertaResposta, OrcamentoDetalheResposta } from '../src/api/tipos';
import { cliente } from '../src/sessao/contexto';
import { resposta } from './apoio';
import { item, orcamento, servidorDeOrcamentos } from './orcamentosApi';
import { pedidos, servidorDoApp } from './servidorApp';

const mockCofre = new Map<string, string>();

jest.mock('expo-secure-store', () => ({
  getItemAsync: async (chave: string) => mockCofre.get(chave) ?? null,
  setItemAsync: async (chave: string, valor: string) => {
    mockCofre.set(chave, valor);
  },
  deleteItemAsync: async (chave: string) => {
    mockCofre.delete(chave);
  },
}));

const LISTA = '/veiculos/5/orcamentos';
const DETALHE = '/veiculos/5/orcamentos/10';

function usar(buscar: unknown) {
  globalThis.fetch = buscar as typeof fetch;
}

async function abrir(url: string, orcamentos: OrcamentoDetalheResposta[], alertas: AlertaResposta[] = []) {
  const servidor = servidorDeOrcamentos(orcamentos, alertas);
  usar(servidor.buscar);
  mockCofre.set('revisa.refresh_token', 'renovacao-0');
  await renderRouter('./src/app', { initialUrl: url });
  return servidor;
}

async function preencher(rotulo: string, valor: string) {
  await fireEvent.changeText(screen.getByLabelText(rotulo), valor);
}

async function tocar(nome: string) {
  await fireEvent.press(await screen.findByRole('button', { name: nome }));
}

async function marcar(nome: string) {
  await fireEvent.press(await screen.findByRole('radio', { name: nome }));
}

function escritas() {
  return pedidos(globalThis.fetch)
    .filter((p) => p.metodo !== 'GET' && p.caminho.startsWith('/veiculos'))
    .map(({ metodo, caminho, corpo }) => ({ metodo, caminho, corpo }));
}

beforeEach(() => mockCofre.clear());

afterEach(async () => {
  usar(servidorDoApp());
  await cliente.sair().catch(() => {});
});

test('a lista mostra data, total, situação e oficina', async () => {
  await abrir(LISTA, [orcamento(10, { total: '2146.00' })]);
  expect(await screen.findByText('03/11/2026 · R$ 2.146,00')).toBeTruthy();
  expect(await screen.findByText('Pendente · Oficina do Zé')).toBeTruthy();
});

test('da tela do veículo até um orçamento novo com item', async () => {
  const orcamentos: OrcamentoDetalheResposta[] = [];
  await abrir('/veiculos/5', orcamentos);
  await tocar('Orçamentos');
  expect(await screen.findByText('Nenhum orçamento deste veículo.')).toBeTruthy();
  await tocar('Novo orçamento');
  await marcar('Oficina do Zé');
  await preencher('Data do orçamento (dia/mês/ano)', '03/11/2026');
  await preencher('Quilometragem do carro', '31000');
  await tocar('Salvar');
  expect(await screen.findByText('Nenhum item. Adicione pelo menos um para poder aprovar.')).toBeTruthy();
  await tocar('Adicionar item');
  await marcar('Peça');
  await preencher('Buscar categoria', 'oleo');
  expect(screen.queryByRole('radio', { name: 'Pastilha de freio' })).toBeNull();
  await marcar('Óleo do motor');
  await preencher('Descrição', 'Óleo 5W30');
  await preencher('Quantidade', '3,5');
  await preencher('Valor unitário (R$)', '1.250,90');
  await tocar('Salvar');
  expect(await screen.findByText('Óleo 5W30')).toBeTruthy();
  expect(escritas()).toEqual([
    { metodo: 'POST', caminho: LISTA, corpo: { id_oficina: 1, data_emissao: '2026-11-03', km: 31000 } },
    {
      metodo: 'POST',
      caminho: `${LISTA}/500/itens`,
      corpo: { id_categoria: 1, descricao: 'Óleo 5W30', tipo: 'PECA', quantidade: '3.5', valor_unitario: '1250.90' },
    },
  ]);
});

test('o detalhe mostra alertas, itens e total', async () => {
  await abrir(DETALHE, [orcamento(10, { itens: [item(1), item(2)], total: '200.00' })], [
    { tipo: 'VALOR_ZERADO', severidade: 'ALTA', id_item: 2, mensagem: 'Mensagem do alerta.' },
  ]);
  expect(await screen.findByText('Mensagem do alerta.')).toBeTruthy();
  expect(screen.getByText('Atenção alta')).toBeTruthy();
  expect(screen.getByText('Total: R$ 200,00')).toBeTruthy();
  expect(screen.getAllByText(/Este item tem alerta/)).toHaveLength(1);
});

test.each(['/alertas', '/comparacao'])('sem %s não dá para aprovar nem recusar', async (rota) => {
  const servidor = servidorDeOrcamentos([orcamento(10, { itens: [item(1)] })]);
  usar(
    jest.fn(async (url: string, opcoes?: { method?: string }) =>
      new URL(url).pathname.endsWith(rota) ? resposta(503, { detail: 'Fora do ar.' }) : servidor.buscar(url, opcoes),
    ),
  );
  mockCofre.set('revisa.refresh_token', 'renovacao-0');
  await renderRouter('./src/app', { initialUrl: DETALHE });
  expect(await screen.findByText('Fora do ar.')).toBeTruthy();
  expect(screen.queryByRole('button', { name: 'Aprovar' })).toBeNull();
  expect(screen.queryByRole('button', { name: 'Recusar' })).toBeNull();
});

test.each([
  ['Aprovar', 'APROVADO', 'Aprovado'],
  ['Recusar', 'RECUSADO', 'Recusado'],
])('%s pede confirmação e trava o orçamento', async (botao, status, rotulo) => {
  await abrir(DETALHE, [orcamento(10, { itens: [item(1)] })]);
  await tocar(botao);
  await tocar('Cancelar');
  expect(escritas()).toEqual([]);
  await tocar(botao);
  await tocar('Confirmar');
  expect(await screen.findByText(`${rotulo} · 03/11/2026 · 31.000 km`)).toBeTruthy();
  expect(escritas()).toEqual([{ metodo: 'PATCH', caminho: DETALHE, corpo: { status } }]);
  for (const nome of ['Aprovar', 'Recusar', 'Adicionar item', 'Editar orçamento', 'Apagar orçamento']) {
    expect(screen.queryByRole('button', { name: nome })).toBeNull();
  }
  expect(screen.queryByRole('button', { name: 'Item 1' })).toBeNull();
});

test('orçamento sem item não pode ser aprovado', async () => {
  await abrir(DETALHE, [orcamento(10)]);
  await tocar('Aprovar');
  expect(screen.queryByRole('button', { name: 'Confirmar' })).toBeNull();
  expect(escritas()).toEqual([]);
});

test('409 ao aprovar mostra o aviso e recarrega a situação real', async () => {
  const orcamentos = [orcamento(10, { itens: [item(1)] })];
  const servidor = servidorDeOrcamentos(orcamentos);
  usar(
    jest.fn(async (url: string, opcoes?: { method?: string }) => {
      if (opcoes?.method === 'PATCH') {
        orcamentos[0].status = 'RECUSADO';
        return resposta(409, { detail: 'Não é possível alterar este orçamento.' });
      }
      return servidor.buscar(url, opcoes);
    }),
  );
  mockCofre.set('revisa.refresh_token', 'renovacao-0');
  await renderRouter('./src/app', { initialUrl: DETALHE });
  await tocar('Aprovar');
  await tocar('Confirmar');
  expect(await screen.findByText('Não é possível alterar este orçamento.')).toBeTruthy();
  expect(await screen.findByText('Recusado · 03/11/2026 · 31.000 km')).toBeTruthy();
});

test('editar item começa preenchido e a tela do orçamento recarrega', async () => {
  await abrir(DETALHE, [orcamento(10, { itens: [item(1, { descricao: 'Pastilha' })] })]);
  await tocar('Pastilha');
  expect((await screen.findByLabelText('Valor unitário (R$)')).props.value).toBe('100,00');
  await preencher('Descrição', 'Pastilha dianteira');
  await tocar('Salvar');
  expect(await screen.findByText('Pastilha dianteira')).toBeTruthy();
  expect(escritas()).toEqual([
    {
      metodo: 'PATCH',
      caminho: `${DETALHE}/itens/1`,
      corpo: { id_categoria: 1, descricao: 'Pastilha dianteira', tipo: 'PECA', quantidade: '1', valor_unitario: '100.00' },
    },
  ]);
});

test('apagar item pede confirmação', async () => {
  await abrir(DETALHE, [orcamento(10, { itens: [item(1)] })]);
  await tocar('Item 1');
  await tocar('Apagar item');
  expect(escritas()).toEqual([]);
  await tocar('Confirmar exclusão');
  expect(await screen.findByText('Nenhum item. Adicione pelo menos um para poder aprovar.')).toBeTruthy();
  expect(escritas()).toEqual([{ metodo: 'DELETE', caminho: `${DETALHE}/itens/1`, corpo: undefined }]);
});

test('editar orçamento sem trocar a oficina não manda id_oficina', async () => {
  await abrir(DETALHE, [orcamento(10, { id_oficina: 99 })]);
  expect(await screen.findByText('Oficina não cadastrada')).toBeTruthy();
  await tocar('Editar orçamento');
  await preencher('Quilometragem do carro', '32000');
  await tocar('Salvar');
  expect(await screen.findByText('Pendente · 03/11/2026 · 32.000 km')).toBeTruthy();
  expect(escritas()).toEqual([{ metodo: 'PATCH', caminho: DETALHE, corpo: { data_emissao: '2026-11-03', km: 32000 } }]);
});

test('apagar orçamento volta para a lista', async () => {
  await abrir(LISTA, [orcamento(10, { total: '50.00' })]);
  await tocar('03/11/2026 · R$ 50,00');
  await tocar('Apagar orçamento');
  await tocar('Confirmar');
  expect(await screen.findByText('Nenhum orçamento deste veículo.')).toBeTruthy();
  expect(escritas()).toEqual([{ metodo: 'DELETE', caminho: DETALHE, corpo: undefined }]);
});

test.each([`${DETALHE}/editar`, `${DETALHE}/itens/novo`, `${DETALHE}/itens/1`])(
  'orçamento decidido não abre formulário em %s',
  async (url) => {
    await abrir(url, [orcamento(10, { status: 'APROVADO', itens: [item(1)] })]);
    expect(await screen.findByText('Este orçamento já foi decidido e não muda mais.')).toBeTruthy();
    expect(screen.queryByRole('button', { name: 'Salvar' })).toBeNull();
  },
);

test.each([
  '/veiculos/abc/orcamentos',
  '/veiculos/5/orcamentos/0',
  '/veiculos/5/orcamentos/abc/editar',
  '/veiculos/5/orcamentos/10/itens/99999999999',
])('id inválido na URL (%s) não chega à API', async (url) => {
  await abrir(url, []);
  expect(await screen.findByText(/não encontrado\./)).toBeTruthy();
  await waitFor(() =>
    expect(pedidos(globalThis.fetch).filter((p) => p.caminho.startsWith('/veiculos'))).toEqual([]),
  );
});

test('orçamento de outra pessoa (404) mostra só o erro', async () => {
  await abrir('/veiculos/5/orcamentos/77', []);
  expect(await screen.findByText('Orçamento não encontrado.')).toBeTruthy();
  expect(screen.queryByRole('button', { name: 'Aprovar' })).toBeNull();
});

test('com a confirmação aberta, o item não pode ser aberto', async () => {
  await abrir(DETALHE, [orcamento(10, { itens: [item(1)] })]);
  await tocar('Aprovar');
  expect(screen.queryByRole('button', { name: 'Item 1' })).toBeNull();
  await tocar('Cancelar');
  expect(screen.getByRole('button', { name: 'Item 1' })).toBeTruthy();
});

test('409 ao apagar mostra o aviso e recarrega a situação real', async () => {
  const orcamentos = [orcamento(10, { itens: [item(1)] })];
  const servidor = servidorDeOrcamentos(orcamentos);
  usar(
    jest.fn(async (url: string, opcoes?: { method?: string }) => {
      if (opcoes?.method === 'DELETE') {
        orcamentos[0].status = 'APROVADO';
        return resposta(409, { detail: 'Não é possível alterar este orçamento.' });
      }
      return servidor.buscar(url, opcoes);
    }),
  );
  mockCofre.set('revisa.refresh_token', 'renovacao-0');
  await renderRouter('./src/app', { initialUrl: DETALHE });
  await tocar('Apagar orçamento');
  await tocar('Confirmar');
  expect(await screen.findByText('Aprovado · 03/11/2026 · 31.000 km')).toBeTruthy();
  expect(screen.getByText('Não é possível alterar este orçamento.')).toBeTruthy();
  expect(screen.queryByRole('button', { name: 'Confirmar' })).toBeNull();
});

test('enquanto o orçamento novo é salvo, "Nova oficina" fica bloqueado', async () => {
  const servidor = servidorDeOrcamentos([]);
  let liberar: () => void = () => {};
  const portao = new Promise<void>((pronto) => {
    liberar = pronto;
  });
  usar(
    jest.fn(async (url: string, opcoes?: { method?: string }) => {
      if (opcoes?.method === 'POST' && new URL(url).pathname === LISTA) {
        await portao;
      }
      return servidor.buscar(url, opcoes);
    }),
  );
  mockCofre.set('revisa.refresh_token', 'renovacao-0');
  await renderRouter('./src/app', { initialUrl: `${LISTA}/novo` });
  await marcar('Oficina do Zé');
  await preencher('Quilometragem do carro', '31000');
  await tocar('Salvar');
  await tocar('Nova oficina');
  expect(screen.queryByLabelText('Nome')).toBeNull();
  await act(async () => {
    liberar();
  });
  expect(await screen.findByRole('button', { name: 'Adicionar item' })).toBeTruthy();
});

test('os alertas são buscados de novo depois de mudar um item', async () => {
  const alertas: AlertaResposta[] = [];
  await abrir(DETALHE, [orcamento(10, { itens: [item(1)] })], alertas);
  expect(await screen.findByText('Nenhum alerta para este orçamento.')).toBeTruthy();
  await tocar('Item 1');
  await preencher('Valor unitário (R$)', '0');
  alertas.push({ tipo: 'VALOR_ZERADO', severidade: 'ALTA', id_item: 1, mensagem: 'Item com valor zerado.' });
  await tocar('Salvar');
  expect(await screen.findByText('Item com valor zerado.')).toBeTruthy();
});
