import { render } from '@testing-library/react-native';
import { act, renderRouter, screen } from 'expo-router/testing-library';
import { Text } from 'react-native';

import type { VeiculoResposta } from '../src/api/tipos';
import { useEnvio } from '../src/dados/useEnvio';
import { useLista } from '../src/dados/useLista';
import { cliente } from '../src/sessao/contexto';
import { dadosVazios, pedidos, servidorDoApp, veiculo } from './servidorApp';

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

afterEach(async () => {
  globalThis.fetch = servidorDoApp() as unknown as typeof fetch;
  await cliente.sair().catch(() => {});
  mockCofre.clear();
});

test('useEnvio: dois envios seguidos executam a ação uma vez só', async () => {
  let liberar: () => void = () => {};
  const acao = jest.fn(
    () =>
      new Promise<void>((pronto) => {
        liberar = pronto;
      }),
  );
  const exposto: { envio?: ReturnType<typeof useEnvio> } = {};
  function Formulario() {
    exposto.envio = useEnvio();
    return <Text>{exposto.envio.ocupado ? 'ocupado' : 'livre'}</Text>;
  }
  await render(<Formulario />);
  await act(async () => {
    exposto.envio?.enviar(acao);
    exposto.envio?.enviar(acao);
  });
  expect(acao).toHaveBeenCalledTimes(1);
  expect(screen.getByText('ocupado')).toBeTruthy();
  await act(async () => {
    liberar();
  });
  expect(screen.getByText('livre')).toBeTruthy();
});

test('useLista: página antiga que chega depois de recarregar não entra na lista', async () => {
  const dados = dadosVazios();
  for (let id = 1; id <= 25; id++) {
    dados.veiculos.push(veiculo(id));
  }
  const comum = servidorDoApp(dados);
  let liberarAntiga: () => void = () => {};
  const antiga = new Promise<void>((pronto) => {
    liberarAntiga = pronto;
  });
  const buscar = jest.fn(async (url: string, opcoes?: { method?: string }) => {
    if (url.includes('deslocamento=20')) {
      const respostaAntiga = await comum(url, opcoes);
      await antiga;
      return respostaAntiga;
    }
    return comum(url, opcoes);
  });
  globalThis.fetch = buscar as unknown as typeof fetch;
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
  });
  dados.veiculos.splice(3);
  await act(async () => {
    exposta.lista?.recarregar();
  });
  expect(await screen.findByText('itens: 3')).toBeTruthy();
  await act(async () => {
    liberarAntiga();
  });
  expect(screen.getByText('itens: 3')).toBeTruthy();
  expect(pedidos(buscar, 'GET').map((p) => p.busca)).toEqual([
    '?limite=20&deslocamento=0',
    '?limite=20&deslocamento=20',
    '?limite=20&deslocamento=0',
  ]);
});
