import { ClienteApi } from '../src/sessao/cliente';
import type { Cofre } from '../src/sessao/cofre';

export const BASE = 'http://api.teste';

export type Chamada = {
  metodo: string;
  caminho: string;
  corpo: any;
  token: string | null;
};

export function resposta(status: number, corpo?: unknown, cabecalhos: Record<string, string> = {}) {
  return {
    status,
    ok: status >= 200 && status < 300,
    headers: { get: (nome: string) => cabecalhos[nome] ?? null },
    json: async () => {
      if (corpo === undefined) {
        throw new Error('sem corpo');
      }
      return corpo;
    },
  } as unknown as Response;
}

export function tokens(n: number, expiraEm = 900) {
  return {
    access_token: `acesso-${n}`,
    refresh_token: `renovacao-${n}`,
    token_type: 'bearer',
    expires_in: expiraEm,
  };
}

export function esperar(ms: number) {
  return new Promise((resolver) => setTimeout(resolver, ms));
}

export function montar(
  tratar: (chamada: Chamada) => Response | Promise<Response>,
  tokenGuardado: string | null = null,
) {
  const linha: string[] = [];
  const chamadas: Chamada[] = [];
  let guardado = tokenGuardado;
  let relogio = 1_000_000;
  const perdas = { total: 0 };

  const cofre: Cofre & { atual(): string | null } = {
    atual: () => guardado,
    ler: async () => guardado,
    guardar: async (token) => {
      linha.push(`guardar ${token}`);
      guardado = token;
    },
    apagar: async () => {
      linha.push('apagar');
      guardado = null;
    },
  };

  const buscar = async (url: string, opcoes: RequestInit) => {
    const cabecalhos = (opcoes.headers ?? {}) as Record<string, string>;
    const chamada: Chamada = {
      metodo: String(opcoes.method),
      caminho: url.slice(BASE.length),
      corpo: opcoes.body ? JSON.parse(String(opcoes.body)) : undefined,
      token: cabecalhos.Authorization?.replace('Bearer ', '') ?? null,
    };
    chamadas.push(chamada);
    linha.push(`${chamada.metodo} ${chamada.caminho} ${chamada.token ?? chamada.corpo?.refresh_token ?? ''}`.trim());
    return tratar(chamada);
  };

  const cliente = new ClienteApi(BASE, cofre, buscar, () => relogio);
  cliente.aoPerderSessao = () => {
    perdas.total += 1;
  };

  return {
    cliente,
    cofre,
    chamadas,
    linha,
    perdas,
    avancar: (segundos: number) => {
      relogio += segundos * 1000;
    },
    renovacoes: () => chamadas.filter((c) => c.caminho === '/login/renovar'),
  };
}
