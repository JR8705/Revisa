import { useLocalSearchParams, useRouter } from 'expo-router';

import type { OrcamentoResumoResposta } from '../../../../api/tipos';
import { Estado } from '../../../../componentes/Estado';
import { Botao, Item, Tela } from '../../../../componentes/Formulario';
import { ListaPaginada } from '../../../../componentes/ListaPaginada';
import { useVoltar } from '../../../../dados/navegar';
import { lerId } from '../../../../dados/pagina';
import { useCarga } from '../../../../dados/useCarga';
import { useLista } from '../../../../dados/useLista';
import { formatarData, formatarReais } from '../../../../dados/valores';
import { caminhoDosOrcamentos, carregarOficinas } from '../../../../orcamentos/dados';
import { STATUS, nomeDaOficina } from '../../../../orcamentos/descrever';

export default function Orcamentos() {
  const { id } = useLocalSearchParams<{ id: string }>();
  const idVeiculo = lerId(id);
  const { voltar } = useVoltar();
  if (idVeiculo === null) {
    return <Estado titulo="Orçamentos" mensagem="Veículo não encontrado." voltar={voltar} />;
  }
  return <Lista idVeiculo={idVeiculo} voltar={voltar} />;
}

function Lista({ idVeiculo, voltar }: { idVeiculo: number; voltar: () => void }) {
  const roteador = useRouter();
  const orcamentos = useLista<OrcamentoResumoResposta>(caminhoDosOrcamentos(idVeiculo));
  const oficinas = useCarga(carregarOficinas);

  return (
    <Tela titulo="Orçamentos">
      <ListaPaginada
        lista={orcamentos}
        vazia="Nenhum orçamento deste veículo."
        renderizar={(orcamento) => (
          <Item
            titulo={`${formatarData(orcamento.data_emissao)} · ${formatarReais(orcamento.total)}`}
            detalhe={[
              STATUS[orcamento.status],
              oficinas.dados ? nomeDaOficina(oficinas.dados, orcamento.id_oficina) : null,
            ]
              .filter(Boolean)
              .join(' · ')}
            aoTocar={() =>
              roteador.push({
                pathname: '/veiculos/[id]/orcamentos/[orcamento]',
                params: { id: String(idVeiculo), orcamento: String(orcamento.id) },
              })
            }
          />
        )}
      />
      <Botao
        texto="Novo orçamento"
        aoTocar={() =>
          roteador.push({ pathname: '/veiculos/[id]/orcamentos/novo', params: { id: String(idVeiculo) } })
        }
      />
      <Botao texto="Voltar" variante="secundario" aoTocar={voltar} />
    </Tela>
  );
}
