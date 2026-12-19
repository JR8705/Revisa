import { Fragment } from 'react';
import type { ReactNode } from 'react';
import { Text } from 'react-native';

import { Aviso, Botao } from './Formulario';

type Lista<T> = {
  itens: T[];
  fim: boolean;
  carregando: boolean;
  aviso: string | null;
  carregarMais: () => void;
  recarregar: () => void;
};

export function ListaPaginada<T extends { id: number }>({
  lista,
  vazia,
  renderizar,
}: {
  lista: Lista<T>;
  vazia: string;
  renderizar: (item: T) => ReactNode;
}) {
  const semItens = lista.itens.length === 0;
  return (
    <>
      {lista.itens.map((item) => (
        <Fragment key={item.id}>{renderizar(item)}</Fragment>
      ))}
      {lista.carregando ? <Text>Carregando...</Text> : null}
      {!lista.carregando && !lista.aviso && semItens ? <Text>{vazia}</Text> : null}
      <Aviso texto={lista.aviso} />
      {lista.aviso ? <Botao texto="Tentar de novo" variante="secundario" aoTocar={lista.recarregar} /> : null}
      {!lista.carregando && !lista.aviso && !lista.fim && !semItens ? (
        <Botao texto="Carregar mais" variante="secundario" aoTocar={lista.carregarMais} />
      ) : null}
    </>
  );
}
