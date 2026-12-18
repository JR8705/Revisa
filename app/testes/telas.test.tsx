import { fireEvent, renderRouter, screen } from 'expo-router/testing-library';

import { resposta, tokens } from './apoio';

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

const USUARIO = { id: 7, nome: 'Maria Teste', email: 'maria@teste.com' };
const ROTAS = './src/app';

function servidor() {
  return jest.fn(async (url: string, opcoes: { method?: string } = {}) => {
    const caminho = new URL(url).pathname;
    if (caminho === '/login' || caminho === '/login/renovar') {
      return resposta(200, tokens(1));
    }
    if (caminho === '/usuarios/me') {
      return resposta(200, USUARIO);
    }
    if (caminho === '/logout' && opcoes.method === 'POST') {
      return resposta(204);
    }
    return resposta(404, { detail: 'Não encontrado.' });
  });
}

beforeEach(() => {
  mockCofre.clear();
  globalThis.fetch = servidor() as unknown as typeof fetch;
});

test('sem sessão guardada: abre no login', async () => {
  await renderRouter(ROTAS, { initialUrl: '/' });
  expect(await screen.findByText('Entrar')).toBeTruthy();
});

test('depois do login mostra a tela inicial com nome, e-mail e Sair', async () => {
  await renderRouter(ROTAS, { initialUrl: '/' });
  await fireEvent.changeText(await screen.findByLabelText('E-mail'), USUARIO.email);
  await fireEvent.changeText(screen.getByLabelText('Senha'), 'senha-boa-123');
  await fireEvent.press(screen.getByRole('button', { name: 'Entrar' }));
  expect(await screen.findByText(`Olá, ${USUARIO.nome}`)).toBeTruthy();
  expect(screen.getByText(USUARIO.email)).toBeTruthy();
  expect(screen.getByRole('button', { name: 'Sair' })).toBeTruthy();
});

test('com sessão guardada: abre direto na tela inicial', async () => {
  mockCofre.set('revisa.refresh_token', 'renovacao-0');
  await renderRouter(ROTAS, { initialUrl: '/' });
  expect(await screen.findByText(`Olá, ${USUARIO.nome}`)).toBeTruthy();
});

test('sair volta para o login', async () => {
  mockCofre.set('revisa.refresh_token', 'renovacao-0');
  await renderRouter(ROTAS, { initialUrl: '/' });
  await fireEvent.press(await screen.findByRole('button', { name: 'Sair' }));
  expect(await screen.findByText('Entrar')).toBeTruthy();
  expect(mockCofre.size).toBe(0);
});

test('enquanto restaura a sessão mostra "Carregando..."', async () => {
  mockCofre.set('revisa.refresh_token', 'renovacao-0');
  let liberar: () => void = () => {};
  const portao = new Promise<void>((pronto) => {
    liberar = pronto;
  });
  const comum = servidor();
  globalThis.fetch = jest.fn(async (url: string, opcoes?: { method?: string }) => {
    await portao;
    return comum(url, opcoes);
  }) as unknown as typeof fetch;
  await renderRouter(ROTAS, { initialUrl: '/' });
  expect(await screen.findByText('Carregando...')).toBeTruthy();
  liberar();
  expect(await screen.findByText(`Olá, ${USUARIO.nome}`)).toBeTruthy();
});

test('erro do servidor ao abrir: aviso e "Tentar de novo", sem mandar para o login', async () => {
  mockCofre.set('revisa.refresh_token', 'renovacao-0');
  const comum = servidor();
  let fora = true;
  globalThis.fetch = jest.fn(async (url: string, opcoes?: { method?: string }) =>
    fora ? resposta(503, { detail: 'Fora do ar.' }) : comum(url, opcoes),
  ) as unknown as typeof fetch;
  await renderRouter(ROTAS, { initialUrl: '/' });
  expect(await screen.findByText('Fora do ar.')).toBeTruthy();
  expect(screen.queryByText('Entrar')).toBeNull();
  expect(mockCofre.get('revisa.refresh_token')).toBe('renovacao-0');
  fora = false;
  await fireEvent.press(screen.getByRole('button', { name: 'Tentar de novo' }));
  expect(await screen.findByText(`Olá, ${USUARIO.nome}`)).toBeTruthy();
});

test('depois do cadastro mostra a tela inicial', async () => {
  const comum = servidor();
  globalThis.fetch = jest.fn(async (url: string, opcoes?: { method?: string }) =>
    new URL(url).pathname === '/usuarios' ? resposta(201, USUARIO) : comum(url, opcoes),
  ) as unknown as typeof fetch;
  await renderRouter(ROTAS, { initialUrl: '/cadastro' });
  await fireEvent.changeText(await screen.findByLabelText('Nome'), USUARIO.nome);
  await fireEvent.changeText(screen.getByLabelText('E-mail'), USUARIO.email);
  await fireEvent.changeText(screen.getByLabelText('Senha (mínimo de 8 caracteres)'), 'senha-boa-123');
  await fireEvent.press(screen.getByRole('button', { name: 'Criar conta' }));
  expect(await screen.findByText(`Olá, ${USUARIO.nome}`)).toBeTruthy();
});
