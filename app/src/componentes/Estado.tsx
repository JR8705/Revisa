import { Text } from 'react-native';

import { Botao, Tela } from './Formulario';

export function Estado({
  titulo,
  erro = null,
  mensagem,
  tentar,
  voltar,
}: {
  titulo: string;
  erro?: string | null;
  mensagem?: string;
  tentar?: () => void;
  voltar: () => void;
}) {
  return (
    <Tela titulo={titulo}>
      <Text>{erro ?? mensagem ?? 'Carregando...'}</Text>
      {erro !== null && tentar ? <Botao texto="Tentar de novo" aoTocar={tentar} /> : null}
      <Botao texto="Voltar" variante="secundario" aoTocar={voltar} />
    </Tela>
  );
}
