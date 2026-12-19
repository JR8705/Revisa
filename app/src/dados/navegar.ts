import { useNavigation, useRouter } from 'expo-router';
import { useCallback } from 'react';

export function useVoltar() {
  const roteador = useRouter();
  const navegacao = useNavigation();

  const voltar = useCallback(() => {
    if (roteador.canGoBack()) {
      roteador.back();
    } else {
      roteador.replace('/');
    }
  }, [roteador]);

  const voltarSeAindaAqui = useCallback(() => {
    if (navegacao.isFocused()) {
      voltar();
    }
  }, [navegacao, voltar]);

  return { voltar, voltarSeAindaAqui };
}
