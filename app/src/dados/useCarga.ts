import { useNavigation } from 'expo-router';
import { useCallback, useEffect, useRef, useState } from 'react';

import { mensagemDeErro } from '../sessao/mensagem';

export function useCarga<T>(buscar: () => Promise<T>) {
  const navegacao = useNavigation();
  const [resultado, setResultado] = useState<{ de: () => Promise<T>; dados?: T; erro?: string } | null>(null);
  const geracao = useRef(0);

  const pedir = useCallback(() => {
    const minha = ++geracao.current;
    const guardar = (parte: { dados?: T; erro?: string }) => {
      if (minha === geracao.current) {
        setResultado({ de: buscar, ...parte });
      }
    };
    buscar().then(
      (dados) => guardar({ dados }),
      (falha) => guardar({ erro: mensagemDeErro(falha) }),
    );
  }, [buscar]);

  const recarregar = useCallback(() => {
    setResultado(null);
    pedir();
  }, [pedir]);

  useEffect(() => {
    pedir();
    let saiu = false;
    const tirarSaida = navegacao.addListener('blur', () => {
      saiu = true;
    });
    const tirarVolta = navegacao.addListener('focus', () => {
      if (saiu) {
        saiu = false;
        recarregar();
      }
    });
    return () => {
      tirarSaida();
      tirarVolta();
    };
  }, [pedir, recarregar, navegacao]);

  const atual = resultado?.de === buscar ? resultado : null;
  return { dados: atual?.dados ?? null, erro: atual?.erro ?? null, recarregar };
}
