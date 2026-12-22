import { useLocalSearchParams } from 'expo-router';

import { Estado } from '../../../../../../componentes/Estado';
import { useVoltar } from '../../../../../../dados/navegar';
import { lerId } from '../../../../../../dados/pagina';
import { TelaItem } from '../../../../../../orcamentos/TelaItem';

export default function NovoItem() {
  const params = useLocalSearchParams<{ id: string; orcamento: string }>();
  const idVeiculo = lerId(params.id);
  const idOrcamento = lerId(params.orcamento);
  const { voltar } = useVoltar();
  if (idVeiculo === null || idOrcamento === null) {
    return <Estado titulo="Novo item" mensagem="Orçamento não encontrado." voltar={voltar} />;
  }
  return <TelaItem idVeiculo={idVeiculo} idOrcamento={idOrcamento} />;
}
