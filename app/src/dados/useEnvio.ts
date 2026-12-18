import { useCallback, useRef, useState } from 'react';

import { mensagemDeErro } from '../sessao/mensagem';

export function useEnvio() {
  const [ocupado, setOcupado] = useState(false);
  const [aviso, setAviso] = useState<string | null>(null);
  const enviando = useRef(false);

  const enviar = useCallback(async (acao: () => Promise<void>) => {
    if (enviando.current) {
      return;
    }
    enviando.current = true;
    setAviso(null);
    setOcupado(true);
    try {
      await acao();
    } catch (erro) {
      setAviso(mensagemDeErro(erro));
    } finally {
      enviando.current = false;
      setOcupado(false);
    }
  }, []);

  return { ocupado, aviso, setAviso, enviar };
}
