import { useCallback, useState } from 'react';
import { Text } from 'react-native';

import type { CategoriaResposta, ItemOrcamentoResposta, OrcamentoDetalheResposta } from '../api/tipos';
import { Estado } from '../componentes/Estado';
import { Aviso, Botao, Tela } from '../componentes/Formulario';
import { useVoltar } from '../dados/navegar';
import { useCarga } from '../dados/useCarga';
import { useEnvio } from '../dados/useEnvio';
import { cliente } from '../sessao/contexto';
import { CamposItem } from './CamposItem';
import { caminhoDoOrcamento, carregarCategorias } from './dados';
import { formDeItem, lerItem } from './formulario';

export function TelaItem({
  idVeiculo,
  idOrcamento,
  idItem,
}: {
  idVeiculo: number;
  idOrcamento: number;
  idItem?: number;
}) {
  const { voltar, voltarSeAindaAqui } = useVoltar();
  const caminho = caminhoDoOrcamento(idVeiculo, idOrcamento);
  const titulo = idItem === undefined ? 'Novo item' : 'Editar item';
  const buscar = useCallback(async () => {
    const [orcamento, categorias] = await Promise.all([
      cliente.pedir<OrcamentoDetalheResposta>('GET', caminho),
      carregarCategorias(),
    ]);
    return { orcamento, categorias };
  }, [caminho]);
  const carga = useCarga(buscar);

  if (carga.dados === null) {
    return <Estado titulo={titulo} erro={carga.erro} tentar={carga.recarregar} voltar={voltar} />;
  }
  const { orcamento, categorias } = carga.dados;
  const item = orcamento.itens.find((atual) => atual.id === idItem);
  if (idItem !== undefined && !item) {
    return <Estado titulo={titulo} mensagem="Item não encontrado." voltar={voltar} />;
  }
  if (orcamento.status !== 'PENDENTE') {
    return <Estado titulo={titulo} mensagem="Este orçamento já foi decidido e não muda mais." voltar={voltar} />;
  }
  return (
    <FormularioItem
      titulo={titulo}
      caminho={caminho}
      item={item}
      categorias={categorias}
      voltar={voltar}
      voltarSeAindaAqui={voltarSeAindaAqui}
    />
  );
}

function FormularioItem({
  titulo,
  caminho,
  item,
  categorias,
  voltar,
  voltarSeAindaAqui,
}: {
  titulo: string;
  caminho: string;
  item?: ItemOrcamentoResposta;
  categorias: CategoriaResposta[];
  voltar: () => void;
  voltarSeAindaAqui: () => void;
}) {
  const [form, setForm] = useState(() => formDeItem(item));
  const [confirmando, setConfirmando] = useState(false);
  const envio = useEnvio();

  function salvar() {
    envio.enviar(async () => {
      const leitura = lerItem(form);
      if (leitura.erro !== undefined) {
        envio.setAviso(leitura.erro);
        return;
      }
      if (item) {
        await cliente.pedir('PATCH', `${caminho}/itens/${item.id}`, leitura.dados);
      } else {
        await cliente.pedir('POST', `${caminho}/itens`, leitura.dados);
      }
      voltarSeAindaAqui();
    });
  }

  function apagar() {
    envio.enviar(async () => {
      await cliente.pedir('DELETE', `${caminho}/itens/${item?.id}`);
      voltarSeAindaAqui();
    });
  }

  return (
    <Tela titulo={titulo}>
      <CamposItem form={form} mudar={(parte) => setForm((atual) => ({ ...atual, ...parte }))} categorias={categorias} />
      <Aviso texto={envio.aviso} />
      <Botao texto="Salvar" aoTocar={salvar} ocupado={envio.ocupado} />
      {!item ? null : confirmando ? (
        <>
          <Text>Apagar este item?</Text>
          <Botao texto="Confirmar exclusão" variante="perigo" aoTocar={apagar} ocupado={envio.ocupado} />
          <Botao texto="Cancelar" variante="secundario" aoTocar={() => setConfirmando(false)} desativado={envio.ocupado} />
        </>
      ) : (
        <Botao texto="Apagar item" variante="perigo" aoTocar={() => setConfirmando(true)} desativado={envio.ocupado} />
      )}
      <Botao texto="Voltar" variante="secundario" aoTocar={voltar} desativado={envio.ocupado} />
    </Tela>
  );
}
