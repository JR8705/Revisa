import { useLocalSearchParams, useRouter } from 'expo-router';
import { useCallback, useState } from 'react';
import { Text } from 'react-native';

import type { AlertaResposta, ComparacaoItemResposta, OrcamentoDetalheResposta } from '../../../../../api/tipos';
import { Estado } from '../../../../../componentes/Estado';
import { Aviso, Botao, Item, Subtitulo, Tela } from '../../../../../componentes/Formulario';
import { useVoltar } from '../../../../../dados/navegar';
import { lerId } from '../../../../../dados/pagina';
import { useCarga } from '../../../../../dados/useCarga';
import { useEnvio } from '../../../../../dados/useEnvio';
import { formatarData, formatarReais } from '../../../../../dados/valores';
import { caminhoDoOrcamento, carregarOficinas } from '../../../../../orcamentos/dados';
import {
  SEVERIDADES,
  STATUS,
  detalheDoItem,
  nomeDaOficina,
  referenciasDoItem,
} from '../../../../../orcamentos/descrever';
import { cliente } from '../../../../../sessao/contexto';

export default function Orcamento() {
  const params = useLocalSearchParams<{ id: string; orcamento: string }>();
  const idVeiculo = lerId(params.id);
  const idOrcamento = lerId(params.orcamento);
  const { voltar, voltarSeAindaAqui } = useVoltar();
  if (idVeiculo === null || idOrcamento === null) {
    return <Estado titulo="Orçamento" mensagem="Orçamento não encontrado." voltar={voltar} />;
  }
  return (
    <Detalhe
      idVeiculo={idVeiculo}
      idOrcamento={idOrcamento}
      voltar={voltar}
      voltarSeAindaAqui={voltarSeAindaAqui}
    />
  );
}

type Confirmacao = 'APROVADO' | 'RECUSADO' | 'apagar' | null;

const PERGUNTAS = {
  APROVADO: 'Aprovar este orçamento? Depois disso ele não muda mais.',
  RECUSADO: 'Recusar este orçamento? Depois disso ele não muda mais.',
  apagar: 'Apagar este orçamento e os itens dele? Não dá para desfazer.',
};

function Detalhe({
  idVeiculo,
  idOrcamento,
  voltar,
  voltarSeAindaAqui,
}: {
  idVeiculo: number;
  idOrcamento: number;
  voltar: () => void;
  voltarSeAindaAqui: () => void;
}) {
  const roteador = useRouter();
  const caminho = caminhoDoOrcamento(idVeiculo, idOrcamento);
  const buscar = useCallback(async () => {
    const [orcamento, alertas, itens, oficinas] = await Promise.all([
      cliente.pedir<OrcamentoDetalheResposta>('GET', caminho),
      cliente.pedir<AlertaResposta[]>('GET', `${caminho}/alertas`),
      cliente.pedir<ComparacaoItemResposta[]>('GET', `${caminho}/comparacao`),
      carregarOficinas(),
    ]);
    return { orcamento, alertas, itens, oficinas };
  }, [caminho]);
  const carga = useCarga(buscar);
  const [confirmando, setConfirmando] = useState<Confirmacao>(null);
  const envio = useEnvio();

  if (carga.dados === null) {
    return <Estado titulo="Orçamento" erro={carga.erro} tentar={carga.recarregar} voltar={voltar} />;
  }
  const { orcamento, alertas, itens, oficinas } = carga.dados;
  const pendente = orcamento.status === 'PENDENTE';
  const params = { id: String(idVeiculo), orcamento: String(idOrcamento) };

  function confirmar(acao: Exclude<Confirmacao, null>) {
    envio.enviar(async () => {
      try {
        if (acao === 'apagar') {
          await cliente.pedir('DELETE', caminho);
        } else {
          await cliente.pedir('PATCH', caminho, { status: acao });
        }
      } catch (erro) {
        setConfirmando(null);
        carga.recarregar();
        throw erro;
      }
      if (acao === 'apagar') {
        voltarSeAindaAqui();
        return;
      }
      setConfirmando(null);
      carga.recarregar();
    });
  }

  return (
    <Tela titulo="Orçamento">
      <Text>{`${STATUS[orcamento.status]} · ${formatarData(orcamento.data_emissao)} · ${orcamento.km.toLocaleString('pt-BR')} km`}</Text>
      <Text>{nomeDaOficina(oficinas, orcamento.id_oficina)}</Text>

      <Subtitulo texto="Alertas" />
      {alertas.length === 0 ? <Text>Nenhum alerta para este orçamento.</Text> : null}
      {alertas.map((alerta, posicao) => (
        <Item key={posicao} titulo={SEVERIDADES[alerta.severidade]} detalhe={alerta.mensagem} />
      ))}

      <Subtitulo texto="Itens" />
      {itens.length === 0 ? <Text>Nenhum item. Adicione pelo menos um para poder aprovar.</Text> : null}
      {itens.map((item) => (
        <Item
          key={item.id}
          titulo={item.descricao}
          detalhe={[
            detalheDoItem(item),
            ...referenciasDoItem(item),
            ...(alertas.some((alerta) => alerta.id_item === item.id) ? ['Este item tem alerta'] : []),
          ].join('\n')}
          aoTocar={
            pendente && confirmando === null
              ? () =>
                  roteador.push({
                    pathname: '/veiculos/[id]/orcamentos/[orcamento]/itens/[item]',
                    params: { ...params, item: String(item.id) },
                  })
              : undefined
          }
        />
      ))}
      <Subtitulo texto={`Total: ${formatarReais(orcamento.total)}`} />

      <Aviso texto={envio.aviso} />
      {confirmando !== null ? (
        <>
          <Text>{PERGUNTAS[confirmando]}</Text>
          <Botao
            texto="Confirmar"
            variante={confirmando === 'apagar' ? 'perigo' : 'principal'}
            aoTocar={() => confirmar(confirmando)}
            ocupado={envio.ocupado}
          />
          <Botao texto="Cancelar" variante="secundario" aoTocar={() => setConfirmando(null)} desativado={envio.ocupado} />
        </>
      ) : pendente ? (
        <>
          <Botao
            texto="Adicionar item"
            aoTocar={() =>
              roteador.push({ pathname: '/veiculos/[id]/orcamentos/[orcamento]/itens/novo', params })
            }
          />
          <Botao texto="Aprovar" aoTocar={() => setConfirmando('APROVADO')} desativado={itens.length === 0} />
          <Botao texto="Recusar" variante="secundario" aoTocar={() => setConfirmando('RECUSADO')} />
          <Botao
            texto="Editar orçamento"
            variante="secundario"
            aoTocar={() => roteador.push({ pathname: '/veiculos/[id]/orcamentos/[orcamento]/editar', params })}
          />
          <Botao texto="Apagar orçamento" variante="perigo" aoTocar={() => setConfirmando('apagar')} />
        </>
      ) : null}
      <Botao texto="Voltar" variante="secundario" aoTocar={voltar} desativado={envio.ocupado} />
    </Tela>
  );
}
