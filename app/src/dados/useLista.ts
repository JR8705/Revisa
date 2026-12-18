import { useNavigation } from 'expo-router';
import { useCallback, useEffect, useRef, useState } from 'react';

import { cliente } from '../sessao/contexto';
import { mensagemDeErro } from '../sessao/mensagem';
import { TAMANHO_PAGINA, caminhoDaPagina, juntarPagina } from './pagina';

export function useLista<T extends { id: number }>(caminho: string, limite = TAMANHO_PAGINA) {
  const navegacao = useNavigation();
  const [itens, setItens] = useState<T[]>([]);
  const [fim, setFim] = useState(false);
  const [carregando, setCarregando] = useState(true);
  const [aviso, setAviso] = useState<string | null>(null);
  const atuais = useRef<T[]>([]);
  const geracao = useRef(0);
  const ocupado = useRef(false);

  const carregar = useCallback(
    async (deslocamento: number) => {
      if (deslocamento > 0 && ocupado.current) {
        return;
      }
      const minha = deslocamento === 0 ? ++geracao.current : geracao.current;
      ocupado.current = true;
      setCarregando(true);
      setAviso(null);
      try {
        const nova = await cliente.pedir<T[]>('GET', caminhoDaPagina(caminho, deslocamento, limite));
        if (minha !== geracao.current) {
          return;
        }
        const pagina = juntarPagina(atuais.current, nova, deslocamento, limite);
        atuais.current = pagina.itens;
        setItens(pagina.itens);
        setFim(pagina.fim);
      } catch (erro) {
        if (minha === geracao.current) {
          setAviso(mensagemDeErro(erro));
        }
      } finally {
        if (minha === geracao.current) {
          ocupado.current = false;
          setCarregando(false);
        }
      }
    },
    [caminho, limite],
  );

  useEffect(() => {
    carregar(0);
    let saiu = false;
    const tirarSaida = navegacao.addListener('blur', () => {
      saiu = true;
    });
    const tirarVolta = navegacao.addListener('focus', () => {
      if (saiu) {
        saiu = false;
        carregar(0);
      }
    });
    return () => {
      tirarSaida();
      tirarVolta();
    };
  }, [carregar, navegacao]);

  return {
    itens,
    fim,
    carregando,
    aviso,
    carregarMais: () => carregar(atuais.current.length),
    recarregar: () => carregar(0),
  };
}
