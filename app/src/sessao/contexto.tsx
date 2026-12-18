import { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react';
import type { ReactNode } from 'react';

import type { UsuarioCriar, UsuarioResposta } from '../api/tipos';
import { ClienteApi } from './cliente';
import { cofre } from './cofre';
import { restaurarSessao } from './restaurar';
import type { Restauracao } from './restaurar';

const URL_API = process.env.EXPO_PUBLIC_API_URL ?? 'http://localhost:8000';

export const cliente = new ClienteApi(URL_API, cofre);

type Situacao = 'carregando' | 'fora' | 'dentro' | 'erro';

type ValorSessao = {
  situacao: Situacao;
  usuario: UsuarioResposta | null;
  aviso: string | null;
  tentarDeNovo(): Promise<void>;
  entrar(email: string, senha: string): Promise<void>;
  cadastrar(dados: UsuarioCriar): Promise<void>;
  sair(): Promise<void>;
};

const ContextoSessao = createContext<ValorSessao | null>(null);

export function ProvedorSessao({ children }: { children: ReactNode }) {
  const [situacao, setSituacao] = useState<Situacao>('carregando');
  const [usuario, setUsuario] = useState<UsuarioResposta | null>(null);
  const [aviso, setAviso] = useState<string | null>(null);

  const ficarFora = useCallback(() => {
    setUsuario(null);
    setSituacao('fora');
  }, []);

  const carregarUsuario = useCallback(async () => {
    setUsuario(await cliente.pedir<UsuarioResposta>('GET', '/usuarios/me'));
    setSituacao('dentro');
  }, []);

  const aplicar = useCallback((resultado: Restauracao) => {
    setUsuario(resultado.situacao === 'dentro' ? resultado.usuario : null);
    setAviso(resultado.situacao === 'erro' ? resultado.aviso : null);
    setSituacao(resultado.situacao);
  }, []);

  const restaurar = useCallback(async () => {
    setSituacao('carregando');
    aplicar(await restaurarSessao(cliente));
  }, [aplicar]);

  useEffect(() => {
    cliente.aoPerderSessao = ficarFora;
    restaurarSessao(cliente).then(aplicar);
  }, [aplicar, ficarFora]);

  const valor = useMemo<ValorSessao>(
    () => ({
      situacao,
      usuario,
      aviso,
      tentarDeNovo: restaurar,
      entrar: async (email, senha) => {
        await cliente.entrar(email, senha);
        await carregarUsuario();
      },
      cadastrar: async (dados) => {
        await cliente.cadastrar(dados);
        await carregarUsuario();
      },
      sair: async () => {
        await cliente.sair();
        ficarFora();
      },
    }),
    [situacao, usuario, aviso, restaurar, carregarUsuario, ficarFora],
  );

  return <ContextoSessao.Provider value={valor}>{children}</ContextoSessao.Provider>;
}

export function useSessao(): ValorSessao {
  const valor = useContext(ContextoSessao);
  if (!valor) {
    throw new Error('useSessao fora do ProvedorSessao');
  }
  return valor;
}
