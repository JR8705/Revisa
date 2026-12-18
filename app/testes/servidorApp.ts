import type { OficinaResposta, VeiculoResposta } from '../src/api/tipos';
import { resposta, tokens } from './apoio';

export const USUARIO = { id: 7, nome: 'Maria Teste', email: 'maria@teste.com' };

export type Dados = {
  veiculos: VeiculoResposta[];
  oficinas: OficinaResposta[];
  vinculados: Set<number>;
};

export function veiculo(id: number, parte: Partial<VeiculoResposta> = {}): VeiculoResposta {
  return {
    id,
    marca: 'Fiat',
    modelo: `Argo ${id}`,
    motor: null,
    combustivel: 'FLEX',
    cilindrada: '1.3',
    turbo: false,
    ano_fabricacao: 2020,
    ano_modelo: 2021,
    km_atual: 45000,
    ...parte,
  };
}

export function dadosVazios(): Dados {
  return { veiculos: [], oficinas: [], vinculados: new Set() };
}

export function servidorDoApp(dados: Dados = dadosVazios()) {
  let proximo = 1000;
  return jest.fn(async (url: string, opcoes: { method?: string; body?: string } = {}) => {
    const endereco = new URL(url);
    const caminho = endereco.pathname;
    const metodo = opcoes.method ?? 'GET';
    const corpo = opcoes.body ? JSON.parse(opcoes.body) : undefined;
    const pagina = <T>(lista: T[]) => {
      const limite = Number(endereco.searchParams.get('limite') ?? 50);
      const deslocamento = Number(endereco.searchParams.get('deslocamento') ?? 0);
      return resposta(200, lista.slice(deslocamento, deslocamento + limite));
    };
    if (caminho === '/login' || caminho === '/login/renovar') {
      return resposta(200, tokens(1));
    }
    if (caminho === '/usuarios/me') {
      return resposta(200, USUARIO);
    }
    if (caminho === '/logout' && metodo === 'POST') {
      return resposta(204);
    }
    if (caminho === '/veiculos' && metodo === 'GET') {
      return pagina(dados.veiculos);
    }
    if (caminho === '/veiculos' && metodo === 'POST') {
      const { placa: _placa, ...resto } = corpo;
      const novo = veiculo(proximo++, { motor: null, cilindrada: null, turbo: false, km_atual: 0, ...resto });
      dados.veiculos.push(novo);
      return resposta(201, novo);
    }
    const idVeiculo = caminho.match(/^\/veiculos\/([0-9]+)$/);
    if (idVeiculo) {
      const indice = dados.veiculos.findIndex((v) => v.id === Number(idVeiculo[1]));
      if (indice < 0) {
        return resposta(404, { detail: 'Veículo não encontrado.' });
      }
      if (metodo === 'GET') {
        return resposta(200, dados.veiculos[indice]);
      }
      if (metodo === 'PATCH') {
        const { placa: _placa, ...resto } = corpo;
        dados.veiculos[indice] = { ...dados.veiculos[indice], ...resto };
        return resposta(200, dados.veiculos[indice]);
      }
      if (metodo === 'DELETE') {
        if (dados.vinculados.has(dados.veiculos[indice].id)) {
          return resposta(409, {
            detail: 'Veículo possui orçamentos ou manutenções vinculados. Não é possível apagar o veículo.',
          });
        }
        dados.veiculos.splice(indice, 1);
        return resposta(204);
      }
    }
    if (caminho === '/oficinas' && metodo === 'GET') {
      return pagina(dados.oficinas);
    }
    if (caminho === '/oficinas' && metodo === 'POST') {
      const nova = { id: proximo++, cidade: null, telefone: null, ...corpo };
      dados.oficinas.push(nova);
      return resposta(201, nova);
    }
    return resposta(404, { detail: 'Não encontrado.' });
  });
}

export function pedidos(buscar: unknown, metodo?: string) {
  return (buscar as jest.Mock).mock.calls
    .filter(([, opcoes]) => metodo === undefined || (opcoes?.method ?? 'GET') === metodo)
    .map(([url, opcoes]) => {
      const endereco = new URL(url);
      return {
        metodo: opcoes?.method ?? 'GET',
        caminho: endereco.pathname,
        busca: endereco.search,
        corpo: opcoes?.body ? JSON.parse(opcoes.body) : undefined,
      };
    });
}
