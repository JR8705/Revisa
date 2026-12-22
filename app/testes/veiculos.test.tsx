import { router } from 'expo-router';
import { act, fireEvent, renderRouter, screen, waitFor } from 'expo-router/testing-library';
import { Text } from 'react-native';

import type { VeiculoResposta } from '../src/api/tipos';
import { useLista } from '../src/dados/useLista';

import { cliente } from '../src/sessao/contexto';
import { resposta } from './apoio';
import { dadosVazios, pedidos, servidorDoApp, veiculo } from './servidorApp';
import type { Dados } from './servidorApp';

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

const ROTAS = './src/app';
let dados: Dados;

function usar(buscar: unknown) {
  globalThis.fetch = buscar as typeof fetch;
}

async function abrir(url: string) {
  mockCofre.set('revisa.refresh_token', 'renovacao-0');
  await renderRouter(ROTAS, { initialUrl: url });
}

async function preencher(rotulo: string, valor: string) {
  await fireEvent.changeText(screen.getByLabelText(rotulo), valor);
}

async function tocar(nome: string) {
  await fireEvent.press(screen.getByRole('button', { name: nome }));
}

beforeEach(() => {
  mockCofre.clear();
  dados = dadosVazios();
  usar(servidorDoApp(dados));
});

afterEach(async () => {
  usar(servidorDoApp());
  await cliente.sair().catch(() => {});
});

test('depois do login a tela inicial já lista os veículos', async () => {
  dados.veiculos.push(veiculo(1), veiculo(2, { marca: 'Honda', modelo: 'Fit' }));
  await renderRouter(ROTAS, { initialUrl: '/' });
  await fireEvent.changeText(await screen.findByLabelText('E-mail'), 'maria@teste.com');
  await preencher('Senha', 'senha-boa-123');
  await tocar('Entrar');
  expect(await screen.findByText('Fiat Argo 1')).toBeTruthy();
  expect(screen.getByText('Honda Fit')).toBeTruthy();
  expect(screen.getAllByText('2020/2021 · Flex · 45.000 km')).toHaveLength(2);
});

test('texto vindo da API aparece como texto puro', async () => {
  dados.veiculos.push(veiculo(1, { marca: '<img src=x onerror=alert(1)>', modelo: '<b>Gol</b>' }));
  await abrir('/');
  expect(await screen.findByText('<img src=x onerror=alert(1)> <b>Gol</b>')).toBeTruthy();
});

test('sem veículos mostra o aviso de lista vazia', async () => {
  await abrir('/');
  expect(await screen.findByText('Nenhum veículo cadastrado.')).toBeTruthy();
  expect(screen.queryByRole('button', { name: 'Carregar mais' })).toBeNull();
});

test('lista paginada: 20 por vez, "Carregar mais" até acabar', async () => {
  for (let id = 1; id <= 25; id++) {
    dados.veiculos.push(veiculo(id));
  }
  await abrir('/');
  expect(await screen.findByText('Fiat Argo 20')).toBeTruthy();
  expect(screen.queryByText('Fiat Argo 21')).toBeNull();
  await tocar('Carregar mais');
  expect(await screen.findByText('Fiat Argo 25')).toBeTruthy();
  expect(screen.getAllByText(/^Fiat Argo /)).toHaveLength(25);
  expect(screen.queryByRole('button', { name: 'Carregar mais' })).toBeNull();
  expect(pedidos(globalThis.fetch, 'GET').filter((p) => p.caminho === '/veiculos').map((p) => p.busca)).toEqual([
    '?limite=20&deslocamento=0',
    '?limite=20&deslocamento=20',
  ]);
});

test('dois pedidos seguidos de "Carregar mais" buscam a segunda página uma vez só', async () => {
  for (let id = 1; id <= 45; id++) {
    dados.veiculos.push(veiculo(id));
  }
  mockCofre.set('revisa.refresh_token', 'renovacao-0');
  const exposta: { lista?: ReturnType<typeof useLista<VeiculoResposta>> } = {};
  function Lista() {
    exposta.lista = useLista<VeiculoResposta>('/veiculos');
    return <Text>{`itens: ${exposta.lista.itens.length}`}</Text>;
  }
  await renderRouter({ index: Lista }, { initialUrl: '/' });
  expect(await screen.findByText('itens: 20')).toBeTruthy();
  await act(async () => {
    exposta.lista?.carregarMais();
    exposta.lista?.carregarMais();
  });
  expect(await screen.findByText('itens: 40')).toBeTruthy();
  expect(pedidos(globalThis.fetch, 'GET').filter((p) => p.caminho === '/veiculos').map((p) => p.busca)).toEqual([
    '?limite=20&deslocamento=0',
    '?limite=20&deslocamento=20',
  ]);
});

test('cadastrar veículo: manda o corpo certo e a lista volta atualizada', async () => {
  await abrir('/');
  await screen.findByText('Nenhum veículo cadastrado.');
  await tocar('Novo veículo');
  await preencher('Marca', 'Toyota');
  await preencher('Modelo', 'Corolla');
  await fireEvent.press(screen.getByRole('radio', { name: 'Híbrido' }));
  await preencher('Cilindrada (opcional, ex.: 1.6)', '1,8');
  await preencher('Placa (opcional)', 'abc1d23');
  await preencher('Ano de fabricação', '2023');
  await preencher('Ano do modelo', '2024');
  await preencher('Quilometragem atual', '12000');
  await tocar('Salvar');
  expect(await screen.findByText('Toyota Corolla')).toBeTruthy();
  expect(pedidos(globalThis.fetch, 'POST').filter((p) => p.caminho === '/veiculos')).toEqual([
    {
      metodo: 'POST',
      caminho: '/veiculos',
      busca: '',
      corpo: {
        marca: 'Toyota',
        modelo: 'Corolla',
        motor: null,
        combustivel: 'HIBRIDO',
        cilindrada: '1.8',
        turbo: false,
        placa: 'abc1d23',
        ano_fabricacao: 2023,
        ano_modelo: 2024,
        km_atual: 12000,
      },
    },
  ]);
});

test('formulário inválido não chama a API', async () => {
  await abrir('/veiculos/novo');
  await preencher('Marca', 'Toyota');
  await preencher('Modelo', 'Corolla');
  await tocar('Salvar');
  expect(await screen.findByText('Escolha o combustível.')).toBeTruthy();
  expect(pedidos(globalThis.fetch, 'POST').filter((p) => p.caminho === '/veiculos')).toEqual([]);
});

test('editar veículo: começa preenchido e não manda placa em branco', async () => {
  dados.veiculos.push(veiculo(5, { motor: 'Firefly' }));
  await abrir('/');
  await fireEvent.press(await screen.findByRole('button', { name: 'Fiat Argo 5' }));
  expect((await screen.findByLabelText('Motor (opcional)')).props.value).toBe('Firefly');
  await preencher('Quilometragem atual', '50000');
  await tocar('Salvar');
  expect(await screen.findByText('2020/2021 · Flex · 50.000 km')).toBeTruthy();
  const [patch] = pedidos(globalThis.fetch, 'PATCH');
  expect(patch.caminho).toBe('/veiculos/5');
  expect(patch.corpo).toMatchObject({ km_atual: 50000, motor: 'Firefly' });
  expect(patch.corpo).not.toHaveProperty('placa');
});

test('editar veículo com placa nova manda a placa', async () => {
  dados.veiculos.push(veiculo(5));
  await abrir('/veiculos/5');
  await preencher('Nova placa (em branco mantém a atual)', 'XYZ9A88');
  await tocar('Salvar');
  await waitFor(() => expect(pedidos(globalThis.fetch, 'PATCH')).toHaveLength(1));
  expect(pedidos(globalThis.fetch, 'PATCH')[0].corpo.placa).toBe('XYZ9A88');
});

test('apagar pede confirmação; cancelar não apaga', async () => {
  dados.veiculos.push(veiculo(5));
  await abrir('/veiculos/5');
  await tocar('Apagar veículo');
  expect(await screen.findByText('Apagar este veículo? Não dá para desfazer.')).toBeTruthy();
  await tocar('Cancelar');
  expect(pedidos(globalThis.fetch, 'DELETE')).toEqual([]);
  expect(screen.getByRole('button', { name: 'Apagar veículo' })).toBeTruthy();
});

test('apagar confirmado chama DELETE e volta para a lista sem o veículo', async () => {
  dados.veiculos.push(veiculo(5), veiculo(6));
  await abrir('/');
  await fireEvent.press(await screen.findByRole('button', { name: 'Fiat Argo 5' }));
  await screen.findByRole('button', { name: 'Apagar veículo' });
  await tocar('Apagar veículo');
  await tocar('Confirmar exclusão');
  expect(await screen.findByText('Fiat Argo 6')).toBeTruthy();
  await waitFor(() => expect(screen.queryByText('Fiat Argo 5')).toBeNull());
  expect(pedidos(globalThis.fetch, 'DELETE').map((p) => p.caminho)).toEqual(['/veiculos/5']);
});

test('veículo com orçamento: mostra o 409 e continua na tela', async () => {
  dados.veiculos.push(veiculo(5));
  dados.vinculados.add(5);
  await abrir('/veiculos/5');
  await screen.findByRole('button', { name: 'Apagar veículo' });
  await tocar('Apagar veículo');
  await tocar('Confirmar exclusão');
  expect(
    await screen.findByText('Veículo possui orçamentos ou manutenções vinculados. Não é possível apagar o veículo.'),
  ).toBeTruthy();
  expect(dados.veiculos).toHaveLength(1);
});

test.each(['/veiculos/abc', '/veiculos/0', '/veiculos/99999999999'])(
  'id inválido na URL (%s) não chega à API',
  async (url) => {
    await abrir(url);
    expect(await screen.findByText('Veículo não encontrado.')).toBeTruthy();
    expect(pedidos(globalThis.fetch).filter((p) => p.caminho.startsWith('/veiculos/'))).toEqual([]);
  },
);

test('veículo de outra pessoa (404 da API) mostra "não encontrado"', async () => {
  await abrir('/veiculos/77');
  expect(await screen.findByText('Veículo não encontrado.')).toBeTruthy();
  expect(screen.queryByRole('button', { name: 'Salvar' })).toBeNull();
});

test('"Voltar" fica bloqueado enquanto salva; no fim, volta uma tela só', async () => {
  const comum = servidorDoApp(dados);
  let liberar: () => void = () => {};
  const portao = new Promise<void>((pronto) => {
    liberar = pronto;
  });
  usar(
    jest.fn(async (url: string, opcoes?: { method?: string }) => {
      if (new URL(url).pathname === '/oficinas' && opcoes?.method === 'POST') {
        await portao;
      }
      return comum(url, opcoes);
    }),
  );
  await abrir('/');
  await screen.findByRole('button', { name: 'Oficinas' });
  await tocar('Oficinas');
  await screen.findByText('Nenhuma oficina cadastrada.');
  await tocar('Nova oficina');
  await preencher('Nome', 'Auto Center Sul');
  await tocar('Salvar');
  await tocar('Voltar');
  expect(screen.getByLabelText('Nome')).toBeTruthy();
  await act(async () => {
    liberar();
  });
  expect(await screen.findByText('Auto Center Sul')).toBeTruthy();
  expect(screen.getByRole('button', { name: 'Nova oficina' })).toBeTruthy();
  expect(screen.queryByRole('button', { name: 'Novo veículo' })).toBeNull();
});

test('se o usuário saiu da tela enquanto salvava, o fim do envio não navega de novo', async () => {
  const comum = servidorDoApp(dados);
  let liberar: () => void = () => {};
  const portao = new Promise<void>((pronto) => {
    liberar = pronto;
  });
  usar(
    jest.fn(async (url: string, opcoes?: { method?: string }) => {
      if (new URL(url).pathname === '/oficinas' && opcoes?.method === 'POST') {
        await portao;
      }
      return comum(url, opcoes);
    }),
  );
  await abrir('/');
  await screen.findByRole('button', { name: 'Oficinas' });
  await tocar('Oficinas');
  await screen.findByText('Nenhuma oficina cadastrada.');
  await tocar('Nova oficina');
  await preencher('Nome', 'Auto Center Sul');
  await tocar('Salvar');
  await act(async () => {
    router.back();
  });
  expect(await screen.findByRole('button', { name: 'Nova oficina' })).toBeTruthy();
  await act(async () => {
    liberar();
  });
  expect(screen.getByRole('button', { name: 'Nova oficina' })).toBeTruthy();
  expect(screen.queryByRole('button', { name: 'Novo veículo' })).toBeNull();
});

test('detalhe: enquanto carrega mostra "Carregando..." e "Voltar"', async () => {
  dados.veiculos.push(veiculo(5));
  const comum = servidorDoApp(dados);
  let liberar: () => void = () => {};
  const portao = new Promise<void>((pronto) => {
    liberar = pronto;
  });
  usar(
    jest.fn(async (url: string, opcoes?: { method?: string }) => {
      if (new URL(url).pathname === '/veiculos/5') {
        await portao;
      }
      return comum(url, opcoes);
    }),
  );
  await abrir('/veiculos/5');
  expect(await screen.findByText('Carregando...')).toBeTruthy();
  expect(screen.getByRole('button', { name: 'Voltar' })).toBeTruthy();
  await act(async () => {
    liberar();
  });
  expect((await screen.findByLabelText('Marca')).props.value).toBe('Fiat');
});

test('detalhe: "Tentar de novo" depois de erro', async () => {
  dados.veiculos.push(veiculo(5));
  const comum = servidorDoApp(dados);
  let falhar = true;
  usar(
    jest.fn(async (url: string, opcoes?: { method?: string }) =>
      falhar && new URL(url).pathname === '/veiculos/5' ? resposta(503, { detail: 'Fora do ar.' }) : comum(url, opcoes),
    ),
  );
  await abrir('/veiculos/5');
  expect(await screen.findByText('Fora do ar.')).toBeTruthy();
  expect(screen.getByRole('button', { name: 'Voltar' })).toBeTruthy();
  falhar = false;
  await tocar('Tentar de novo');
  expect((await screen.findByLabelText('Marca')).props.value).toBe('Fiat');
});

test('oficinas: lista e cadastro', async () => {
  dados.oficinas.push({ id: 1, nome: 'Oficina do Zé', cidade: 'Curitiba', telefone: '41 99999-0000' });
  await abrir('/');
  await screen.findByRole('button', { name: 'Oficinas' });
  await tocar('Oficinas');
  expect(await screen.findByText('Oficina do Zé')).toBeTruthy();
  expect(screen.getByText('Curitiba · 41 99999-0000')).toBeTruthy();
  await tocar('Nova oficina');
  await preencher('Nome', 'Auto Center Sul');
  await tocar('Salvar');
  expect(await screen.findByText('Auto Center Sul')).toBeTruthy();
  expect(pedidos(globalThis.fetch, 'POST').filter((p) => p.caminho === '/oficinas')[0].corpo).toEqual({
    nome: 'Auto Center Sul',
    cidade: null,
    telefone: null,
  });
});

const fs = jest.requireActual<{ readdirSync(caminho: string, opcoes: { recursive: true }): string[] }>('fs');

const PUBLICAS = ['login', 'cadastro'];

function rotasDoApp(): string[] {
  return fs
    .readdirSync('src/app', { recursive: true })
    .map((arquivo) => arquivo.replace(/\\/g, '/'))
    .filter((arquivo) => arquivo.endsWith('.tsx') && !arquivo.split('/').pop()!.startsWith('_'))
    .map((arquivo) => arquivo.replace(/\.tsx$/, '').replace(/(^|\/)index$/, ''))
    .filter((rota) => !PUBLICAS.includes(rota))
    .map((rota) => `/${rota.replace(/\[[^\]]+\]/g, '5')}`)
    .sort();
}

test('a lista de telas protegidas vem dos arquivos de src/app', () => {
  expect(rotasDoApp()).toEqual([
    '/',
    '/oficinas',
    '/oficinas/nova',
    '/veiculos/5',
    '/veiculos/5/orcamentos',
    '/veiculos/5/orcamentos/5',
    '/veiculos/5/orcamentos/5/editar',
    '/veiculos/5/orcamentos/5/itens/5',
    '/veiculos/5/orcamentos/5/itens/novo',
    '/veiculos/5/orcamentos/novo',
    '/veiculos/novo',
  ]);
});

test.each(rotasDoApp())(
  'sem sessão, %s abre no login e não pede dados',
  async (url) => {
    await renderRouter(ROTAS, { initialUrl: url });
    expect(await screen.findByText('Entrar')).toBeTruthy();
    expect(pedidos(globalThis.fetch)).toEqual([]);
  },
);

test('sessão perdida numa tela interna volta para o login', async () => {
  const comum = servidorDoApp(dados);
  let renovacoes = 0;
  usar(
    jest.fn(async (url: string, opcoes?: { method?: string }) => {
      const caminho = new URL(url).pathname;
      if (caminho === '/login/renovar' && ++renovacoes > 1) {
        return resposta(401, { detail: 'Sessão inválida.' });
      }
      if (caminho === '/oficinas') {
        return resposta(401, { detail: 'Token inválido.' });
      }
      return comum(url, opcoes);
    }),
  );
  await abrir('/oficinas');
  expect(await screen.findByText('Entrar')).toBeTruthy();
  expect(mockCofre.size).toBe(0);
});
